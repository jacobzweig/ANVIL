"""Browser-based E2E testing integration."""

import asyncio
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Any
from enum import Enum


class BrowserType(Enum):
    """Supported browser types."""

    CHROMIUM = "chromium"
    FIREFOX = "firefox"
    WEBKIT = "webkit"


@dataclass
class E2ETestCase:
    """A single E2E test case."""

    name: str
    file: str
    status: str  # passed, failed, skipped, timedout
    duration_ms: float = 0.0
    error: Optional[str] = None
    screenshot: Optional[str] = None
    trace: Optional[str] = None


@dataclass
class E2ETestResult:
    """Result of E2E testing."""

    passed: bool
    total_tests: int = 0
    passed_tests: int = 0
    failed_tests: int = 0
    skipped_tests: int = 0
    flaky_tests: int = 0
    duration_seconds: float = 0.0
    test_cases: list[E2ETestCase] = field(default_factory=list)
    failures: list[E2ETestCase] = field(default_factory=list)
    output: str = ""
    report_path: Optional[str] = None

    @property
    def pass_rate(self) -> float:
        """Get pass rate as percentage."""
        if self.total_tests == 0:
            return 0.0
        return (self.passed_tests / self.total_tests) * 100


class BrowserTester:
    """Runs browser-based E2E tests using Playwright."""

    def __init__(
        self,
        project_path: Path,
        framework: str = "playwright",
        browsers: list[BrowserType] = None,
    ):
        self.project_path = project_path
        self.framework = framework
        self.browsers = browsers or [BrowserType.CHROMIUM]

    async def run(
        self,
        test_path: Optional[str] = None,
        headed: bool = False,
        timeout: int = 600,
        retries: int = 0,
        workers: int = 1,
    ) -> E2ETestResult:
        """Run E2E tests.

        Args:
            test_path: Specific test file or directory.
            headed: Run in headed mode (show browser).
            timeout: Timeout in seconds.
            retries: Number of retries for flaky tests.
            workers: Number of parallel workers.

        Returns:
            E2ETestResult with pass/fail status and details.
        """
        if self.framework == "playwright":
            return await self._run_playwright(
                test_path, headed, timeout, retries, workers
            )
        elif self.framework == "cypress":
            return await self._run_cypress(test_path, headed, timeout)
        elif self.framework == "selenium":
            return await self._run_selenium(test_path, timeout)
        else:
            return E2ETestResult(
                passed=False,
                output=f"E2E framework not supported: {self.framework}",
            )

    async def _run_playwright(
        self,
        test_path: Optional[str],
        headed: bool,
        timeout: int,
        retries: int,
        workers: int,
    ) -> E2ETestResult:
        """Run Playwright tests."""
        # Check if playwright is available
        try:
            check = await asyncio.create_subprocess_exec(
                "npx", "playwright", "--version",
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return E2ETestResult(
                passed=False,
                output="Playwright is not installed. Install with: npm install @playwright/test",
            )

        # Build command
        cmd = ["npx", "playwright", "test"]

        if test_path:
            cmd.append(test_path)

        if headed:
            cmd.append("--headed")

        if retries > 0:
            cmd.extend(["--retries", str(retries)])

        if workers > 1:
            cmd.extend(["--workers", str(workers)])

        # Add JSON reporter for parsing
        cmd.extend(["--reporter", "json"])

        # Add browser projects
        for browser in self.browsers:
            cmd.extend(["--project", browser.value])

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode()
            return self._parse_playwright_output(output, process.returncode == 0)

        except asyncio.TimeoutError:
            return E2ETestResult(
                passed=False,
                output=f"E2E tests timed out after {timeout} seconds",
            )
        except Exception as e:
            return E2ETestResult(
                passed=False,
                output=f"Error running E2E tests: {e}",
            )

    def _parse_playwright_output(self, output: str, success: bool) -> E2ETestResult:
        """Parse Playwright JSON output."""
        result = E2ETestResult(passed=success, output=output)

        try:
            # Find JSON in output
            json_match = re.search(r"\{.*\"suites\".*\}", output, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())

                # Parse stats
                stats = data.get("stats", {})
                result.total_tests = stats.get("expected", 0) + stats.get("unexpected", 0) + stats.get("skipped", 0)
                result.passed_tests = stats.get("expected", 0)
                result.failed_tests = stats.get("unexpected", 0)
                result.skipped_tests = stats.get("skipped", 0)
                result.flaky_tests = stats.get("flaky", 0)
                result.duration_seconds = stats.get("duration", 0) / 1000

                # Parse suites for detailed results
                self._parse_playwright_suites(data.get("suites", []), result)

        except json.JSONDecodeError:
            # Fallback to regex parsing
            self._parse_playwright_text_output(output, result)

        result.passed = result.failed_tests == 0

        return result

    def _parse_playwright_suites(
        self, suites: list[dict], result: E2ETestResult
    ) -> None:
        """Recursively parse Playwright test suites."""
        for suite in suites:
            file = suite.get("file", "")

            # Parse specs (test cases)
            for spec in suite.get("specs", []):
                for test in spec.get("tests", []):
                    for test_result in test.get("results", []):
                        test_case = E2ETestCase(
                            name=spec.get("title", ""),
                            file=file,
                            status=test_result.get("status", "unknown"),
                            duration_ms=test_result.get("duration", 0),
                        )

                        # Capture error info
                        if test_result.get("error"):
                            test_case.error = test_result["error"].get("message", "")

                        # Capture attachments
                        for attachment in test_result.get("attachments", []):
                            if attachment.get("name") == "screenshot":
                                test_case.screenshot = attachment.get("path")
                            elif attachment.get("name") == "trace":
                                test_case.trace = attachment.get("path")

                        result.test_cases.append(test_case)

                        if test_case.status in ("failed", "timedOut"):
                            result.failures.append(test_case)

            # Recurse into nested suites
            self._parse_playwright_suites(suite.get("suites", []), result)

    def _parse_playwright_text_output(
        self, output: str, result: E2ETestResult
    ) -> None:
        """Parse Playwright text output as fallback."""
        # Parse summary: "X passed, Y failed"
        passed_match = re.search(r"(\d+) passed", output)
        failed_match = re.search(r"(\d+) failed", output)
        skipped_match = re.search(r"(\d+) skipped", output)

        if passed_match:
            result.passed_tests = int(passed_match.group(1))
        if failed_match:
            result.failed_tests = int(failed_match.group(1))
        if skipped_match:
            result.skipped_tests = int(skipped_match.group(1))

        result.total_tests = (
            result.passed_tests + result.failed_tests + result.skipped_tests
        )

    async def _run_cypress(
        self,
        test_path: Optional[str],
        headed: bool,
        timeout: int,
    ) -> E2ETestResult:
        """Run Cypress tests."""
        # Check if cypress is available
        try:
            check = await asyncio.create_subprocess_exec(
                "npx", "cypress", "--version",
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return E2ETestResult(
                passed=False,
                output="Cypress is not installed. Install with: npm install cypress",
            )

        cmd = ["npx", "cypress", "run"]

        if test_path:
            cmd.extend(["--spec", test_path])

        if headed:
            cmd.append("--headed")

        # JSON reporter
        cmd.extend(["--reporter", "json"])

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode()
            return self._parse_cypress_output(output, process.returncode == 0)

        except asyncio.TimeoutError:
            return E2ETestResult(
                passed=False,
                output=f"E2E tests timed out after {timeout} seconds",
            )
        except Exception as e:
            return E2ETestResult(
                passed=False,
                output=f"Error running E2E tests: {e}",
            )

    def _parse_cypress_output(self, output: str, success: bool) -> E2ETestResult:
        """Parse Cypress output."""
        result = E2ETestResult(passed=success, output=output)

        try:
            data = json.loads(output)
            stats = data.get("stats", {})

            result.total_tests = stats.get("tests", 0)
            result.passed_tests = stats.get("passes", 0)
            result.failed_tests = stats.get("failures", 0)
            result.skipped_tests = stats.get("pending", 0)
            result.duration_seconds = stats.get("duration", 0) / 1000

            # Parse failures
            for failure in data.get("failures", []):
                result.failures.append(E2ETestCase(
                    name=failure.get("title", ""),
                    file=failure.get("file", ""),
                    status="failed",
                    error=failure.get("err", {}).get("message", ""),
                ))

        except json.JSONDecodeError:
            # Fallback parsing
            pass

        result.passed = result.failed_tests == 0

        return result

    async def _run_selenium(
        self,
        test_path: Optional[str],
        timeout: int,
    ) -> E2ETestResult:
        """Run Selenium tests (via pytest)."""
        cmd = ["python", "-m", "pytest"]

        if test_path:
            cmd.append(test_path)
        else:
            # Look for common selenium test patterns
            cmd.append("tests/e2e")

        cmd.extend(["--tb=short", "-v"])

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode() + stderr.decode()
            return self._parse_selenium_output(output, process.returncode == 0)

        except asyncio.TimeoutError:
            return E2ETestResult(
                passed=False,
                output=f"E2E tests timed out after {timeout} seconds",
            )
        except Exception as e:
            return E2ETestResult(
                passed=False,
                output=f"Error running E2E tests: {e}",
            )

    def _parse_selenium_output(self, output: str, success: bool) -> E2ETestResult:
        """Parse Selenium/pytest output."""
        result = E2ETestResult(passed=success, output=output)

        # Parse pytest summary
        summary_match = re.search(
            r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) skipped)? in ([\d.]+)s",
            output,
        )

        if summary_match:
            result.passed_tests = int(summary_match.group(1) or 0)
            result.failed_tests = int(summary_match.group(2) or 0)
            result.skipped_tests = int(summary_match.group(3) or 0)
            result.duration_seconds = float(summary_match.group(4) or 0)
            result.total_tests = (
                result.passed_tests + result.failed_tests + result.skipped_tests
            )

        result.passed = result.failed_tests == 0

        return result

    async def check_browser_install(self) -> dict[str, bool]:
        """Check which browsers are installed for Playwright."""
        installed = {}

        for browser in BrowserType:
            try:
                # Playwright stores browsers in specific locations
                cmd = [
                    "npx", "playwright", "install", "--dry-run", browser.value
                ]
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    cwd=self.project_path,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                await process.communicate()
                installed[browser.value] = process.returncode == 0
            except Exception:
                installed[browser.value] = False

        return installed

    async def install_browsers(self) -> bool:
        """Install Playwright browsers."""
        try:
            process = await asyncio.create_subprocess_exec(
                "npx", "playwright", "install",
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await process.communicate()
            return process.returncode == 0
        except Exception:
            return False

    def get_failure_analysis(self, result: E2ETestResult) -> list[str]:
        """Analyze failures and provide suggestions.

        Args:
            result: E2E test result.

        Returns:
            List of suggestions for fixing failures.
        """
        suggestions = []

        if not result.failures:
            return suggestions

        # Group failures by type
        timeout_failures = [f for f in result.failures if "timeout" in (f.error or "").lower()]
        selector_failures = [f for f in result.failures if "selector" in (f.error or "").lower()]
        network_failures = [f for f in result.failures if "network" in (f.error or "").lower()]

        if timeout_failures:
            suggestions.append(
                f"{len(timeout_failures)} test(s) timed out. Consider:\n"
                "  - Increasing timeout values\n"
                "  - Using waitFor* methods\n"
                "  - Checking for slow loading elements"
            )

        if selector_failures:
            suggestions.append(
                f"{len(selector_failures)} selector error(s). Consider:\n"
                "  - Using more robust selectors (data-testid)\n"
                "  - Checking if elements exist before interaction\n"
                "  - Using getByRole/getByText for better accessibility"
            )

        if network_failures:
            suggestions.append(
                f"{len(network_failures)} network error(s). Consider:\n"
                "  - Mocking API responses\n"
                "  - Checking backend service availability\n"
                "  - Adding retry logic for flaky requests"
            )

        # Check for flaky tests
        if result.flaky_tests > 0:
            suggestions.append(
                f"{result.flaky_tests} flaky test(s) detected. Consider:\n"
                "  - Adding explicit waits\n"
                "  - Using test isolation\n"
                "  - Investigating race conditions"
            )

        # General suggestions for failed tests
        for failure in result.failures[:5]:  # Limit to first 5
            if failure.screenshot:
                suggestions.append(f"Screenshot available for '{failure.name}': {failure.screenshot}")
            if failure.trace:
                suggestions.append(f"Trace available for '{failure.name}': {failure.trace}")

        return suggestions

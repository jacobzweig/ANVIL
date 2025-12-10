"""Test runner integration."""

import asyncio
import os
import resource
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import re


# Resource limits for test processes
MAX_MEMORY_MB = 2048  # 2GB max memory per test process
MAX_CPU_TIME_SECONDS = 300  # 5 minute CPU time limit
MAX_PROCESSES = 10  # Maximum child processes


def _set_resource_limits():
    """Set resource limits for child processes to prevent memory explosion."""
    try:
        # Memory limit (soft, hard) in bytes
        memory_bytes = MAX_MEMORY_MB * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))

        # CPU time limit
        resource.setrlimit(resource.RLIMIT_CPU, (MAX_CPU_TIME_SECONDS, MAX_CPU_TIME_SECONDS))

        # Process limit to prevent fork bombs
        resource.setrlimit(resource.RLIMIT_NPROC, (MAX_PROCESSES, MAX_PROCESSES))
    except (ValueError, resource.error):
        # Resource limits not supported on this platform (e.g., Windows)
        pass


@dataclass
class TestResult:
    """Result of running tests."""

    passed: bool
    total_tests: int = 0
    passed_tests: int = 0
    failed_tests: int = 0
    skipped_tests: int = 0
    error_tests: int = 0
    duration_seconds: float = 0.0
    coverage_percentage: Optional[float] = None
    output: str = ""
    failures: list[dict] = field(default_factory=list)

    @property
    def failure_rate(self) -> float:
        """Get failure rate as percentage."""
        if self.total_tests == 0:
            return 0.0
        return (self.failed_tests / self.total_tests) * 100


class TestRunner:
    """Runs tests and parses results."""

    def __init__(self, project_path: Path, framework: str = "pytest"):
        self.project_path = project_path
        self.framework = framework

    async def run_tests(
        self,
        test_path: Optional[str] = None,
        coverage: bool = True,
        verbose: bool = False,
        timeout: int = 300,
    ) -> TestResult:
        """Run tests and return results.

        Args:
            test_path: Specific test path to run (default: all tests).
            coverage: Whether to collect coverage.
            verbose: Verbose output.
            timeout: Timeout in seconds.

        Returns:
            TestResult with pass/fail status and details.
        """
        if self.framework == "pytest":
            return await self._run_pytest(test_path, coverage, verbose, timeout)
        elif self.framework == "jest":
            return await self._run_jest(test_path, coverage, verbose, timeout)
        elif self.framework == "go":
            return await self._run_go_test(test_path, coverage, verbose, timeout)
        else:
            return await self._run_generic(test_path, timeout)

    async def _run_pytest(
        self,
        test_path: Optional[str],
        coverage: bool,
        verbose: bool,
        timeout: int,
    ) -> TestResult:
        """Run pytest tests."""
        cmd = ["python", "-m", "pytest"]

        if verbose:
            cmd.append("-v")

        if coverage:
            cmd.extend(["--cov", "--cov-report=term-missing"])

        if test_path:
            cmd.append(test_path)

        # Add JSON output for parsing
        cmd.extend(["--tb=short", "-q"])

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                preexec_fn=_set_resource_limits,  # Apply resource limits
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode() + stderr.decode()
            return self._parse_pytest_output(output, process.returncode == 0)

        except asyncio.TimeoutError:
            if process:
                process.kill()
            return TestResult(
                passed=False,
                output=f"Tests timed out after {timeout} seconds (killed to prevent resource exhaustion)",
            )
        except MemoryError:
            return TestResult(
                passed=False,
                output=f"Tests exceeded memory limit ({MAX_MEMORY_MB}MB)",
            )
        except Exception as e:
            return TestResult(
                passed=False,
                output=f"Error running tests: {e}",
            )

    def _parse_pytest_output(self, output: str, success: bool) -> TestResult:
        """Parse pytest output."""
        result = TestResult(passed=success, output=output)

        # Parse summary line: "X passed, Y failed, Z skipped in N.NNs"
        summary_match = re.search(
            r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) skipped)?(?:, (\d+) error)? in ([\d.]+)s",
            output,
        )

        if summary_match:
            result.passed_tests = int(summary_match.group(1) or 0)
            result.failed_tests = int(summary_match.group(2) or 0)
            result.skipped_tests = int(summary_match.group(3) or 0)
            result.error_tests = int(summary_match.group(4) or 0)
            result.duration_seconds = float(summary_match.group(5) or 0)
            result.total_tests = (
                result.passed_tests
                + result.failed_tests
                + result.skipped_tests
                + result.error_tests
            )

        # Parse coverage if present
        coverage_match = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", output)
        if coverage_match:
            result.coverage_percentage = float(coverage_match.group(1))

        # Parse failures
        failure_pattern = re.compile(
            r"FAILED ([^\s]+)::([^\s]+) - (.+?)(?=\n(?:FAILED|=|$))",
            re.DOTALL,
        )
        for match in failure_pattern.finditer(output):
            result.failures.append({
                "file": match.group(1),
                "test": match.group(2),
                "reason": match.group(3).strip(),
            })

        result.passed = result.failed_tests == 0 and result.error_tests == 0

        return result

    async def _run_jest(
        self,
        test_path: Optional[str],
        coverage: bool,
        verbose: bool,
        timeout: int,
    ) -> TestResult:
        """Run Jest tests."""
        cmd = ["npx", "jest"]

        if coverage:
            cmd.append("--coverage")

        if test_path:
            cmd.append(test_path)

        cmd.append("--json")

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                preexec_fn=_set_resource_limits,  # Apply resource limits
                env={
                    **os.environ,
                    # Limit Jest/Node workers
                    "JEST_WORKER_LIMIT": "2",
                    "NODE_OPTIONS": "--max-old-space-size=1024",  # 1GB heap limit
                },
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode()
            return self._parse_jest_output(output, process.returncode == 0)

        except asyncio.TimeoutError:
            if process:
                process.kill()
            return TestResult(
                passed=False,
                output=f"Tests timed out after {timeout} seconds (killed to prevent resource exhaustion)",
            )
        except MemoryError:
            return TestResult(
                passed=False,
                output=f"Tests exceeded memory limit",
            )
        except Exception as e:
            return TestResult(
                passed=False,
                output=f"Error running tests: {e}",
            )

    def _parse_jest_output(self, output: str, success: bool) -> TestResult:
        """Parse Jest JSON output."""
        import json

        result = TestResult(passed=success, output=output)

        try:
            data = json.loads(output)
            result.total_tests = data.get("numTotalTests", 0)
            result.passed_tests = data.get("numPassedTests", 0)
            result.failed_tests = data.get("numFailedTests", 0)
            result.skipped_tests = data.get("numPendingTests", 0)

            # Parse failures
            for test_result in data.get("testResults", []):
                for assertion in test_result.get("assertionResults", []):
                    if assertion.get("status") == "failed":
                        result.failures.append({
                            "file": test_result.get("name", ""),
                            "test": assertion.get("title", ""),
                            "reason": "\n".join(assertion.get("failureMessages", [])),
                        })

        except json.JSONDecodeError:
            # Fallback to basic parsing
            pass

        return result

    async def _run_go_test(
        self,
        test_path: Optional[str],
        coverage: bool,
        verbose: bool,
        timeout: int,
    ) -> TestResult:
        """Run Go tests."""
        cmd = ["go", "test"]

        if verbose:
            cmd.append("-v")

        if coverage:
            cmd.append("-cover")

        if test_path:
            cmd.append(test_path)
        else:
            cmd.append("./...")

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
            return self._parse_go_output(output, process.returncode == 0)

        except asyncio.TimeoutError:
            return TestResult(
                passed=False,
                output=f"Tests timed out after {timeout} seconds",
            )
        except Exception as e:
            return TestResult(
                passed=False,
                output=f"Error running tests: {e}",
            )

    def _parse_go_output(self, output: str, success: bool) -> TestResult:
        """Parse Go test output."""
        result = TestResult(passed=success, output=output)

        # Count PASS/FAIL
        result.passed_tests = len(re.findall(r"--- PASS:", output))
        result.failed_tests = len(re.findall(r"--- FAIL:", output))
        result.skipped_tests = len(re.findall(r"--- SKIP:", output))
        result.total_tests = result.passed_tests + result.failed_tests + result.skipped_tests

        # Parse coverage
        coverage_match = re.search(r"coverage: ([\d.]+)%", output)
        if coverage_match:
            result.coverage_percentage = float(coverage_match.group(1))

        return result

    async def _run_generic(self, test_path: Optional[str], timeout: int) -> TestResult:
        """Run generic test command."""
        # Try common test commands
        commands = [
            ["make", "test"],
            ["npm", "test"],
            ["cargo", "test"],
        ]

        for cmd in commands:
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
                return TestResult(
                    passed=process.returncode == 0,
                    output=output,
                )

            except (FileNotFoundError, asyncio.TimeoutError):
                continue

        return TestResult(
            passed=False,
            output="No test framework detected",
        )

    async def check_tests_exist(self) -> bool:
        """Check if tests exist in the project."""
        test_patterns = [
            "tests/**/*.py",
            "test/**/*.py",
            "**/test_*.py",
            "**/*_test.py",
            "**/*.test.ts",
            "**/*.test.js",
            "**/*.spec.ts",
            "**/*.spec.js",
            "**/*_test.go",
        ]

        for pattern in test_patterns:
            if list(self.project_path.glob(pattern)):
                return True

        return False

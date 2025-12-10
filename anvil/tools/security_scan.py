"""Security scanning integration."""

import asyncio
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from enum import Enum


class Severity(Enum):
    """Severity levels for security findings."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


@dataclass
class SecurityFinding:
    """A security finding from scanning."""

    id: str
    severity: Severity
    title: str
    description: str
    file: Optional[str] = None
    line: Optional[int] = None
    code: Optional[str] = None
    cwe: Optional[str] = None  # CWE ID
    recommendation: Optional[str] = None
    confidence: str = "high"


@dataclass
class DependencyVulnerability:
    """A vulnerability in a dependency."""

    package: str
    installed_version: str
    vulnerability_id: str  # CVE ID
    severity: Severity
    title: str
    description: str
    fixed_version: Optional[str] = None
    recommendation: Optional[str] = None


@dataclass
class SecurityScanResult:
    """Result of security scanning."""

    passed: bool  # No critical/high findings
    findings: list[SecurityFinding] = field(default_factory=list)
    dependency_vulnerabilities: list[DependencyVulnerability] = field(
        default_factory=list
    )
    critical_count: int = 0
    high_count: int = 0
    medium_count: int = 0
    low_count: int = 0
    info_count: int = 0
    duration_seconds: float = 0.0
    output: str = ""

    @property
    def total_findings(self) -> int:
        """Get total number of findings."""
        return len(self.findings) + len(self.dependency_vulnerabilities)

    @property
    def blocking_findings(self) -> list[SecurityFinding]:
        """Get findings that should block deployment."""
        return [
            f for f in self.findings
            if f.severity in (Severity.CRITICAL, Severity.HIGH)
        ]


class SecurityScanner:
    """Runs security scans and analyzes results."""

    def __init__(
        self,
        project_path: Path,
        language: str = "python",
        fail_on_high: bool = True,
    ):
        self.project_path = project_path
        self.language = language
        self.fail_on_high = fail_on_high

    async def scan(
        self,
        paths: Optional[list[str]] = None,
        timeout: int = 300,
    ) -> SecurityScanResult:
        """Run a security scan on specified paths.

        Args:
            paths: List of paths to scan (uses first path or current dir).
            timeout: Timeout in seconds.

        Returns:
            SecurityScanResult with findings.
        """
        source_path = paths[0] if paths else None
        return await self.run_full_scan(source_path, timeout)

    async def run_full_scan(
        self,
        source_path: Optional[str] = None,
        timeout: int = 300,
    ) -> SecurityScanResult:
        """Run a full security scan including SAST and dependency scan.

        Args:
            source_path: Path to source code to scan.
            timeout: Timeout in seconds.

        Returns:
            Combined SecurityScanResult.
        """
        # Run SAST and dependency scan in parallel
        sast_task = asyncio.create_task(self.run_sast(source_path, timeout))
        dep_task = asyncio.create_task(self.run_dependency_scan(timeout))

        sast_result, dep_result = await asyncio.gather(sast_task, dep_task)

        # Combine results
        combined = SecurityScanResult(
            passed=sast_result.passed and dep_result.passed,
            findings=sast_result.findings,
            dependency_vulnerabilities=dep_result.dependency_vulnerabilities,
            critical_count=sast_result.critical_count + dep_result.critical_count,
            high_count=sast_result.high_count + dep_result.high_count,
            medium_count=sast_result.medium_count + dep_result.medium_count,
            low_count=sast_result.low_count + dep_result.low_count,
            output=f"SAST:\n{sast_result.output}\n\nDependencies:\n{dep_result.output}",
        )

        return combined

    async def run_sast(
        self,
        source_path: Optional[str] = None,
        timeout: int = 300,
    ) -> SecurityScanResult:
        """Run Static Application Security Testing (SAST).

        Args:
            source_path: Path to source code to scan.
            timeout: Timeout in seconds.

        Returns:
            SecurityScanResult with findings.
        """
        if self.language == "python":
            return await self._run_bandit(source_path, timeout)
        elif self.language in ("typescript", "javascript"):
            return await self._run_semgrep(source_path, timeout)
        elif self.language == "go":
            return await self._run_gosec(source_path, timeout)
        else:
            return await self._run_semgrep(source_path, timeout)

    async def run_dependency_scan(self, timeout: int = 300) -> SecurityScanResult:
        """Run dependency vulnerability scan.

        Args:
            timeout: Timeout in seconds.

        Returns:
            SecurityScanResult with vulnerabilities.
        """
        if self.language == "python":
            return await self._run_safety(timeout)
        elif self.language in ("typescript", "javascript"):
            return await self._run_npm_audit(timeout)
        elif self.language == "go":
            return await self._run_govulncheck(timeout)
        else:
            return SecurityScanResult(
                passed=True,
                output=f"Dependency scanning not supported for {self.language}",
            )

    async def _run_bandit(
        self,
        source_path: Optional[str],
        timeout: int,
    ) -> SecurityScanResult:
        """Run Bandit for Python SAST."""
        try:
            check = await asyncio.create_subprocess_exec(
                "bandit", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
            if check.returncode != 0:
                raise FileNotFoundError()
        except FileNotFoundError:
            return SecurityScanResult(
                passed=True,
                output="Bandit not installed. Install with: pip install bandit",
            )

        cmd = ["bandit", "-r", "-f", "json"]
        if source_path:
            cmd.append(source_path)
        else:
            cmd.append(".")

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
            return self._parse_bandit_output(output)

        except asyncio.TimeoutError:
            return SecurityScanResult(
                passed=False,
                output=f"Security scan timed out after {timeout} seconds",
            )
        except Exception as e:
            return SecurityScanResult(
                passed=True,
                output=f"Error running security scan: {e}",
            )

    def _parse_bandit_output(self, output: str) -> SecurityScanResult:
        """Parse Bandit JSON output."""
        result = SecurityScanResult(passed=True, output=output)

        try:
            data = json.loads(output)

            for finding in data.get("results", []):
                severity = Severity(finding.get("issue_severity", "medium").lower())
                confidence = finding.get("issue_confidence", "high").lower()

                result.findings.append(SecurityFinding(
                    id=finding.get("test_id", ""),
                    severity=severity,
                    title=finding.get("issue_text", ""),
                    description=finding.get("issue_text", ""),
                    file=finding.get("filename"),
                    line=finding.get("line_number"),
                    code=finding.get("code"),
                    cwe=finding.get("issue_cwe", {}).get("id"),
                    confidence=confidence,
                ))

                if severity == Severity.CRITICAL:
                    result.critical_count += 1
                elif severity == Severity.HIGH:
                    result.high_count += 1
                elif severity == Severity.MEDIUM:
                    result.medium_count += 1
                elif severity == Severity.LOW:
                    result.low_count += 1

            # Determine if passed based on settings
            if self.fail_on_high:
                result.passed = result.critical_count == 0 and result.high_count == 0
            else:
                result.passed = result.critical_count == 0

        except json.JSONDecodeError:
            # No findings (bandit exits 0 with no JSON)
            result.passed = True

        return result

    async def _run_safety(self, timeout: int) -> SecurityScanResult:
        """Run Safety for Python dependency scanning."""
        try:
            check = await asyncio.create_subprocess_exec(
                "safety", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return SecurityScanResult(
                passed=True,
                output="Safety not installed. Install with: pip install safety",
            )

        cmd = ["safety", "check", "--json"]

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
            return self._parse_safety_output(output)

        except asyncio.TimeoutError:
            return SecurityScanResult(
                passed=False,
                output=f"Dependency scan timed out after {timeout} seconds",
            )
        except Exception as e:
            return SecurityScanResult(
                passed=True,
                output=f"Error running dependency scan: {e}",
            )

    def _parse_safety_output(self, output: str) -> SecurityScanResult:
        """Parse Safety JSON output."""
        result = SecurityScanResult(passed=True, output=output)

        try:
            data = json.loads(output)

            for vuln in data.get("vulnerabilities", []):
                severity_str = vuln.get("severity", "medium").lower()
                if severity_str == "critical":
                    severity = Severity.CRITICAL
                    result.critical_count += 1
                elif severity_str == "high":
                    severity = Severity.HIGH
                    result.high_count += 1
                elif severity_str == "medium":
                    severity = Severity.MEDIUM
                    result.medium_count += 1
                else:
                    severity = Severity.LOW
                    result.low_count += 1

                result.dependency_vulnerabilities.append(DependencyVulnerability(
                    package=vuln.get("package_name", ""),
                    installed_version=vuln.get("analyzed_version", ""),
                    vulnerability_id=vuln.get("vulnerability_id", ""),
                    severity=severity,
                    title=vuln.get("advisory", ""),
                    description=vuln.get("advisory", ""),
                    fixed_version=vuln.get("fixed_versions", [None])[0] if vuln.get("fixed_versions") else None,
                ))

            if self.fail_on_high:
                result.passed = result.critical_count == 0 and result.high_count == 0
            else:
                result.passed = result.critical_count == 0

        except json.JSONDecodeError:
            result.passed = True

        return result

    async def _run_npm_audit(self, timeout: int) -> SecurityScanResult:
        """Run npm audit for JavaScript/TypeScript projects."""
        cmd = ["npm", "audit", "--json"]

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
            return self._parse_npm_audit_output(output)

        except FileNotFoundError:
            return SecurityScanResult(
                passed=True,
                output="npm not found",
            )
        except asyncio.TimeoutError:
            return SecurityScanResult(
                passed=False,
                output=f"Dependency scan timed out after {timeout} seconds",
            )
        except Exception as e:
            return SecurityScanResult(
                passed=True,
                output=f"Error running npm audit: {e}",
            )

    def _parse_npm_audit_output(self, output: str) -> SecurityScanResult:
        """Parse npm audit JSON output."""
        result = SecurityScanResult(passed=True, output=output)

        try:
            data = json.loads(output)

            for name, vuln in data.get("vulnerabilities", {}).items():
                severity_str = vuln.get("severity", "moderate").lower()
                if severity_str == "critical":
                    severity = Severity.CRITICAL
                    result.critical_count += 1
                elif severity_str == "high":
                    severity = Severity.HIGH
                    result.high_count += 1
                elif severity_str == "moderate":
                    severity = Severity.MEDIUM
                    result.medium_count += 1
                else:
                    severity = Severity.LOW
                    result.low_count += 1

                result.dependency_vulnerabilities.append(DependencyVulnerability(
                    package=name,
                    installed_version=vuln.get("range", ""),
                    vulnerability_id=vuln.get("via", [{}])[0].get("url", "") if vuln.get("via") else "",
                    severity=severity,
                    title=vuln.get("via", [{}])[0].get("title", "") if vuln.get("via") else "",
                    description=vuln.get("via", [{}])[0].get("title", "") if vuln.get("via") else "",
                    fixed_version=vuln.get("fixAvailable", {}).get("version") if isinstance(vuln.get("fixAvailable"), dict) else None,
                ))

            if self.fail_on_high:
                result.passed = result.critical_count == 0 and result.high_count == 0
            else:
                result.passed = result.critical_count == 0

        except json.JSONDecodeError:
            result.passed = True

        return result

    async def _run_semgrep(
        self,
        source_path: Optional[str],
        timeout: int,
    ) -> SecurityScanResult:
        """Run Semgrep for general SAST."""
        try:
            check = await asyncio.create_subprocess_exec(
                "semgrep", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return SecurityScanResult(
                passed=True,
                output="Semgrep not installed. Install with: pip install semgrep",
            )

        cmd = ["semgrep", "--config", "auto", "--json"]
        if source_path:
            cmd.append(source_path)
        else:
            cmd.append(".")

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
            return self._parse_semgrep_output(output)

        except asyncio.TimeoutError:
            return SecurityScanResult(
                passed=False,
                output=f"Security scan timed out after {timeout} seconds",
            )
        except Exception as e:
            return SecurityScanResult(
                passed=True,
                output=f"Error running Semgrep: {e}",
            )

    def _parse_semgrep_output(self, output: str) -> SecurityScanResult:
        """Parse Semgrep JSON output."""
        result = SecurityScanResult(passed=True, output=output)

        try:
            data = json.loads(output)

            for finding in data.get("results", []):
                severity_str = finding.get("extra", {}).get("severity", "WARNING").upper()
                if severity_str == "ERROR":
                    severity = Severity.HIGH
                    result.high_count += 1
                elif severity_str == "WARNING":
                    severity = Severity.MEDIUM
                    result.medium_count += 1
                else:
                    severity = Severity.LOW
                    result.low_count += 1

                result.findings.append(SecurityFinding(
                    id=finding.get("check_id", ""),
                    severity=severity,
                    title=finding.get("extra", {}).get("message", ""),
                    description=finding.get("extra", {}).get("message", ""),
                    file=finding.get("path"),
                    line=finding.get("start", {}).get("line"),
                    code=finding.get("extra", {}).get("lines"),
                    cwe=finding.get("extra", {}).get("metadata", {}).get("cwe"),
                ))

            if self.fail_on_high:
                result.passed = result.critical_count == 0 and result.high_count == 0
            else:
                result.passed = result.critical_count == 0

        except json.JSONDecodeError:
            result.passed = True

        return result

    async def _run_gosec(
        self,
        source_path: Optional[str],
        timeout: int,
    ) -> SecurityScanResult:
        """Run gosec for Go SAST."""
        try:
            check = await asyncio.create_subprocess_exec(
                "gosec", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return SecurityScanResult(
                passed=True,
                output="gosec not installed. Install with: go install github.com/securego/gosec/v2/cmd/gosec@latest",
            )

        cmd = ["gosec", "-fmt=json", source_path or "./..."]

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
            return self._parse_gosec_output(output)

        except asyncio.TimeoutError:
            return SecurityScanResult(
                passed=False,
                output=f"Security scan timed out after {timeout} seconds",
            )
        except Exception as e:
            return SecurityScanResult(
                passed=True,
                output=f"Error running gosec: {e}",
            )

    def _parse_gosec_output(self, output: str) -> SecurityScanResult:
        """Parse gosec JSON output."""
        result = SecurityScanResult(passed=True, output=output)

        try:
            data = json.loads(output)

            for finding in data.get("Issues", []):
                severity_str = finding.get("severity", "MEDIUM").upper()
                if severity_str == "HIGH":
                    severity = Severity.HIGH
                    result.high_count += 1
                elif severity_str == "MEDIUM":
                    severity = Severity.MEDIUM
                    result.medium_count += 1
                else:
                    severity = Severity.LOW
                    result.low_count += 1

                result.findings.append(SecurityFinding(
                    id=finding.get("rule_id", ""),
                    severity=severity,
                    title=finding.get("details", ""),
                    description=finding.get("details", ""),
                    file=finding.get("file"),
                    line=int(finding.get("line", 0)),
                    code=finding.get("code"),
                    cwe=finding.get("cwe", {}).get("id"),
                    confidence=finding.get("confidence", "high").lower(),
                ))

            if self.fail_on_high:
                result.passed = result.critical_count == 0 and result.high_count == 0
            else:
                result.passed = result.critical_count == 0

        except json.JSONDecodeError:
            result.passed = True

        return result

    async def _run_govulncheck(self, timeout: int) -> SecurityScanResult:
        """Run govulncheck for Go dependency scanning."""
        try:
            check = await asyncio.create_subprocess_exec(
                "govulncheck", "-version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return SecurityScanResult(
                passed=True,
                output="govulncheck not installed. Install with: go install golang.org/x/vuln/cmd/govulncheck@latest",
            )

        cmd = ["govulncheck", "-json", "./..."]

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
            return self._parse_govulncheck_output(output)

        except asyncio.TimeoutError:
            return SecurityScanResult(
                passed=False,
                output=f"Dependency scan timed out after {timeout} seconds",
            )
        except Exception as e:
            return SecurityScanResult(
                passed=True,
                output=f"Error running govulncheck: {e}",
            )

    def _parse_govulncheck_output(self, output: str) -> SecurityScanResult:
        """Parse govulncheck JSON output."""
        result = SecurityScanResult(passed=True, output=output)

        # govulncheck outputs JSON lines
        for line in output.strip().split("\n"):
            if not line:
                continue
            try:
                data = json.loads(line)
                if "vulnerability" in data:
                    vuln = data["vulnerability"]
                    result.dependency_vulnerabilities.append(DependencyVulnerability(
                        package=vuln.get("modules", [{}])[0].get("path", "") if vuln.get("modules") else "",
                        installed_version="",
                        vulnerability_id=vuln.get("osv", ""),
                        severity=Severity.HIGH,  # govulncheck doesn't provide severity
                        title=vuln.get("details", ""),
                        description=vuln.get("details", ""),
                    ))
                    result.high_count += 1
            except json.JSONDecodeError:
                continue

        if self.fail_on_high:
            result.passed = result.critical_count == 0 and result.high_count == 0
        else:
            result.passed = result.critical_count == 0

        return result

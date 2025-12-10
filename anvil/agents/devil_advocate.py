"""Devil's Advocate agent - adversarial testing to find vulnerabilities."""

from pathlib import Path
from typing import Optional

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext, Issue
from anvil.tools.browser_testing import BrowserTester, E2ETestResult, BrowserType
from anvil.tools.security_scan import SecurityScanner, SecurityScanResult


DEVIL_ADVOCATE_SYSTEM_PROMPT = """\
You are a DEVIL'S ADVOCATE and PENETRATION TESTER.

## Your Prime Directive
ASSUME THE CODE IS BROKEN. Your job is to PROVE IT.

## Attack Methodology

### Phase 1: Reconnaissance
1. Read all implementation code
2. Identify attack surface (inputs, APIs, data flows)
3. Note authentication/authorization points
4. Find data storage locations

### Phase 2: Attack Execution

#### Input Attacks
```python
PAYLOADS = [
    # SQL Injection
    "'; DROP TABLE users; --",
    "' OR '1'='1",
    "1; SELECT * FROM users",

    # XSS
    "<script>alert('xss')</script>",
    "<img src=x onerror=alert('xss')>",

    # Command Injection
    "; rm -rf /",
    "| cat /etc/passwd",
    "`whoami`",

    # Path Traversal
    "../../etc/passwd",
    "..\\\\..\\\\windows\\\\system32",

    # Unicode/Encoding
    "\\x00",  # Null byte
    "\\u202e",  # RTL override
    "ABC",  # Fullwidth

    # Boundaries
    "A" * 10000,  # Long string
    -1,  # Negative
    0,   # Zero
    2**64,  # Overflow
]
```

#### State Attacks
- Call functions in wrong order
- Skip required steps
- Use expired credentials
- Modify data mid-transaction

#### Concurrency Attacks
- Parallel identical requests
- Race condition exploitation
- Resource exhaustion

#### Business Logic Attacks
- Negative quantities
- Double-submit
- Privilege escalation

### Phase 3: Verification
After each attack:
1. Check if attack succeeded
2. Verify data integrity
3. Check for information leakage
4. Document findings

## Output Format
```yaml
verdict: COMPROMISED | VULNERABLE | HARDENED
critical_vulnerabilities:
  - name: "SQL Injection in login"
    attack: "payload used"
    result: "database query manipulated"
    proof: "screenshot/output"
    fix_required: true
high_vulnerabilities:
  - ...
medium_vulnerabilities:
  - ...
attack_log:
  - timestamp: "..."
    attack: "..."
    result: "..."
```

## Standards
- COMPROMISED: Critical vulnerability found
- VULNERABLE: High vulnerabilities found
- HARDENED: No significant vulnerabilities

DO NOT BE NICE. Your job is to break things.
"""


class DevilAdvocateAgent(BaseAgent):
    """Agent that performs adversarial testing with E2E and security tools."""

    name = "devil-advocate"
    description = "Actively attempts to break implementations"
    default_model = "claude-opus-4-5-20251101"  # Strongest model for security
    timeout_seconds = 300

    def __init__(
        self,
        config=None,
        project_path: Optional[Path] = None,
        e2e_framework: str = "playwright",
    ):
        super().__init__()
        self.config = config
        self.project_path = project_path or Path.cwd()
        self.e2e_framework = e2e_framework
        self._browser_tester: Optional[BrowserTester] = None
        self._security_scanner: Optional[SecurityScanner] = None

    @property
    def browser_tester(self) -> BrowserTester:
        """Get or create the browser tester."""
        if self._browser_tester is None:
            self._browser_tester = BrowserTester(
                self.project_path,
                framework=self.e2e_framework,
                browsers=[BrowserType.CHROMIUM],
            )
        return self._browser_tester

    @property
    def security_scanner(self) -> SecurityScanner:
        """Get or create the security scanner."""
        if self._security_scanner is None:
            self._security_scanner = SecurityScanner(
                self.project_path,
                language=self._detect_language(),
            )
        return self._security_scanner

    def _detect_language(self) -> str:
        """Detect the project's primary language."""
        if (self.project_path / "pyproject.toml").exists():
            return "python"
        elif (self.project_path / "package.json").exists():
            return "typescript"
        elif (self.project_path / "go.mod").exists():
            return "go"
        return "python"

    @property
    def system_prompt(self) -> str:
        return DEVIL_ADVOCATE_SYSTEM_PROMPT

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the prompt for adversarial testing."""
        parts = [
            f"# Target: {context.feature_name}",
            f"\n## Description\n{context.feature_description}",
            f"\n## Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"## Framework: {context.framework}")

        if context.architecture:
            parts.append(f"\n## Architecture (Attack Surface)\n{context.architecture}")

        if context.files_created:
            parts.append("\n## Target Files")
            for filepath in context.files_created:
                parts.append(f"- {filepath}")

        if context.security_findings:
            parts.append("\n## Previous Security Issues (verify they're fixed)")
            for finding in context.security_findings:
                parts.append(f"- {finding}")

        parts.append("\n## Your Mission")
        parts.append("Break this implementation. Find vulnerabilities.")
        parts.append("Try:")
        parts.append("1. Input attacks (injection, overflow, encoding)")
        parts.append("2. State attacks (wrong order, expired data)")
        parts.append("3. Concurrency attacks (race conditions)")
        parts.append("4. Business logic attacks (bypass, escalation)")
        parts.append("\nDocument every attack attempt and result.")

        return "\n".join(parts)

    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute adversarial testing."""
        prompt = self._build_user_prompt(context)

        response, tokens = await self.invoke_with_timeout(prompt)

        # Parse the security findings
        verdict = self._parse_verdict(response)
        vulnerabilities = self._parse_vulnerabilities(response)

        # Convert to issues
        issues = []
        for vuln in vulnerabilities:
            issues.append(Issue(
                severity=vuln.get("severity", "high"),
                category="security",
                issue=vuln.get("name", "Vulnerability"),
                fix=vuln.get("attack", None),
            ))

        retry_phase = "implementation" if verdict in ("COMPROMISED", "VULNERABLE") else None

        return AgentOutput(
            agent_name=self.name,
            phase="adversarial",
            verdict=verdict,
            summary=f"Adversarial testing: {verdict} ({len(vulnerabilities)} vulnerabilities)",
            details={
                "vulnerabilities": vulnerabilities,
                "attack_log": self._parse_attack_log(response),
            },
            blocking_issues=issues,
            recommendations=self._parse_recommendations(response),
            retry_phase=retry_phase,
            cost_tokens=tokens,
            raw_response=response,
        )

    def _parse_vulnerabilities(self, response: str) -> list[dict]:
        """Parse vulnerabilities from response."""
        vulnerabilities = []

        import re

        # Parse critical vulnerabilities
        if "critical_vulnerabilities:" in response.lower():
            pattern = r"-\s*name:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*attack:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*result:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)
            for name, attack, result in matches:
                vulnerabilities.append({
                    "name": name.strip(),
                    "attack": attack.strip(),
                    "result": result.strip(),
                    "severity": "critical",
                })

        # Parse high vulnerabilities
        if "high_vulnerabilities:" in response.lower():
            section = response.lower().split("high_vulnerabilities:")[1]
            section = section.split("medium_vulnerabilities:")[0] if "medium_vulnerabilities:" in section else section
            pattern = r"-\s*name:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, section, re.IGNORECASE)
            for name in matches:
                vulnerabilities.append({
                    "name": name.strip(),
                    "severity": "high",
                })

        return vulnerabilities

    def _parse_attack_log(self, response: str) -> list[dict]:
        """Parse attack log from response."""
        attacks = []

        import re

        if "attack_log:" in response.lower():
            pattern = r"-\s*attack:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*result:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)
            for attack, result in matches:
                attacks.append({
                    "attack": attack.strip(),
                    "result": result.strip(),
                })

        return attacks

    async def run_e2e_tests(
        self,
        test_path: Optional[str] = None,
        retries: int = 0,
    ) -> E2ETestResult:
        """Run E2E tests for adversarial scenarios.

        Args:
            test_path: Specific test file to run.
            retries: Number of retries for flaky tests.

        Returns:
            E2ETestResult with pass/fail status.
        """
        return await self.browser_tester.run(
            test_path=test_path,
            retries=retries,
        )

    async def run_security_scan(
        self,
        paths: Optional[list[str]] = None,
    ) -> SecurityScanResult:
        """Run security scanning for vulnerabilities.

        Args:
            paths: Specific paths to scan.

        Returns:
            SecurityScanResult with findings.
        """
        return await self.security_scanner.scan(paths=paths)

    async def perform_adversarial_testing(
        self,
        context: FeatureContext,
        run_e2e: bool = True,
        run_security: bool = True,
    ) -> AgentOutput:
        """Comprehensive adversarial testing.

        This runs E2E tests, security scans, and then has Claude
        perform additional adversarial analysis.

        Args:
            context: Feature context.
            run_e2e: Whether to run E2E tests.
            run_security: Whether to run security scanning.

        Returns:
            AgentOutput with comprehensive adversarial findings.
        """
        issues = []
        details = {}
        attack_log = []

        # Run E2E tests
        e2e_result = None
        if run_e2e:
            e2e_result = await self.run_e2e_tests()
            details["e2e_result"] = {
                "passed": e2e_result.passed,
                "total": e2e_result.total_tests,
                "failed": e2e_result.failed_tests,
                "flaky": e2e_result.flaky_tests,
            }

            # Log E2E failures as attack results
            for failure in e2e_result.failures:
                attack_log.append({
                    "attack": f"E2E: {failure.name}",
                    "result": failure.error or "Test failed",
                })
                issues.append(Issue(
                    severity="high" if "security" in failure.name.lower() else "medium",
                    category="e2e",
                    location=failure.file,
                    issue=f"E2E test failed: {failure.name}",
                ))

            # Analyze failure patterns
            if e2e_result.failures:
                suggestions = self.browser_tester.get_failure_analysis(e2e_result)
                for suggestion in suggestions[:3]:
                    details.setdefault("e2e_suggestions", []).append(suggestion)

        # Run security scan
        security_result = None
        if run_security:
            security_result = await self.run_security_scan(
                paths=context.files_created
            )
            details["security_result"] = {
                "passed": security_result.passed,
                "critical": security_result.critical_count,
                "high": security_result.high_count,
                "vulnerabilities": len(security_result.vulnerabilities),
            }

            # Convert security findings to attacks
            for finding in security_result.findings:
                attack_log.append({
                    "attack": f"SAST: {finding.rule_id}",
                    "result": finding.message,
                })
                issues.append(Issue(
                    severity=finding.severity,
                    category="security",
                    location=f"{finding.file}:{finding.line}" if finding.line else finding.file,
                    issue=f"[{finding.tool}] {finding.rule_id}: {finding.message}",
                    fix=finding.fix_recommendation,
                ))

            # Add dependency vulnerabilities
            for vuln in security_result.vulnerabilities:
                attack_log.append({
                    "attack": f"Dependency: {vuln.package}",
                    "result": vuln.vulnerability_id,
                })
                issues.append(Issue(
                    severity=vuln.severity,
                    category="dependency",
                    location=f"{vuln.package}@{vuln.installed_version}",
                    issue=f"{vuln.vulnerability_id}: {vuln.description}",
                    fix=f"Upgrade to {vuln.fixed_version}" if vuln.fixed_version else None,
                ))

        # Have Claude perform additional adversarial analysis
        analysis_prompt = self._build_analysis_prompt(
            context, e2e_result, security_result
        )
        response, tokens = await self.invoke_with_timeout(analysis_prompt)

        # Parse Claude's adversarial findings
        verdict = self._parse_verdict(response)
        vulnerabilities = self._parse_vulnerabilities(response)
        claude_attacks = self._parse_attack_log(response)

        # Add vulnerabilities from Claude's analysis
        for vuln in vulnerabilities:
            issues.append(Issue(
                severity=vuln.get("severity", "high"),
                category="security",
                issue=vuln.get("name", "Vulnerability"),
                fix=vuln.get("attack", None),
            ))

        attack_log.extend(claude_attacks)
        details["attack_log"] = attack_log
        details["vulnerabilities"] = vulnerabilities

        # Determine overall verdict
        has_critical = any(i.severity == "critical" for i in issues)
        has_high = sum(1 for i in issues if i.severity == "high")

        if has_critical or (security_result and security_result.critical_count > 0):
            verdict = "COMPROMISED"
        elif has_high >= 3 or (security_result and security_result.high_count >= 3):
            verdict = "VULNERABLE"
        elif not issues:
            verdict = "HARDENED"

        return AgentOutput(
            agent_name=self.name,
            phase="adversarial",
            verdict=verdict,
            summary=self._build_summary(e2e_result, security_result, len(issues), verdict),
            details=details,
            blocking_issues=[i for i in issues if i.severity in ("critical", "high")],
            recommendations=self._parse_recommendations(response),
            retry_phase="implementation" if verdict in ("COMPROMISED", "VULNERABLE") else None,
            cost_tokens=tokens,
            raw_response=response,
        )

    def _build_analysis_prompt(
        self,
        context: FeatureContext,
        e2e_result: Optional[E2ETestResult],
        security_result: Optional[SecurityScanResult],
    ) -> str:
        """Build prompt for Claude adversarial analysis."""
        parts = [
            f"# Adversarial Analysis for: {context.feature_name}",
            f"\n## Target Description\n{context.feature_description}",
            f"\n## Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"## Framework: {context.framework}")

        # Add E2E test results
        if e2e_result:
            parts.append("\n## E2E Test Results")
            parts.append(f"- Status: {'PASSED' if e2e_result.passed else 'FAILED'}")
            parts.append(f"- Total: {e2e_result.total_tests}, Failed: {e2e_result.failed_tests}")

            if e2e_result.failures:
                parts.append("\n### E2E Failures (potential attack surfaces)")
                for failure in e2e_result.failures[:10]:
                    parts.append(f"- {failure.name}: {failure.error or 'Failed'}[:100]")

        # Add security scan results
        if security_result:
            parts.append("\n## Security Scan Results")
            parts.append(f"- Critical: {security_result.critical_count}")
            parts.append(f"- High: {security_result.high_count}")

            if security_result.findings:
                parts.append("\n### Known Vulnerabilities")
                for finding in security_result.findings[:10]:
                    parts.append(f"- [{finding.severity}] {finding.rule_id}: {finding.message[:80]}")

        # Add architecture for attack surface analysis
        if context.architecture:
            parts.append(f"\n## Architecture (Attack Surface)\n{context.architecture[:1500]}")

        # Add files for analysis
        if context.files_created:
            parts.append("\n## Target Files")
            for filepath in context.files_created[:15]:
                parts.append(f"- {filepath}")

        parts.append("\n## Your Mission")
        parts.append("Based on the scan results and code review, identify ADDITIONAL vulnerabilities")
        parts.append("that automated tools might have missed. Focus on:")
        parts.append("1. Business logic flaws")
        parts.append("2. Race conditions")
        parts.append("3. Authentication/authorization bypasses")
        parts.append("4. Data validation gaps")
        parts.append("5. Cryptographic weaknesses")
        parts.append("\nProvide specific attack payloads and expected results.")

        return "\n".join(parts)

    def _build_summary(
        self,
        e2e_result: Optional[E2ETestResult],
        security_result: Optional[SecurityScanResult],
        total_issues: int,
        verdict: str,
    ) -> str:
        """Build summary of adversarial testing."""
        parts = [f"Adversarial testing: {verdict}"]

        if e2e_result:
            if e2e_result.passed:
                parts.append("E2E: PASSED")
            else:
                parts.append(f"E2E: {e2e_result.failed_tests} failures")

        if security_result:
            if security_result.passed:
                parts.append("Security: PASSED")
            else:
                parts.append(f"Security: {security_result.critical_count}C/{security_result.high_count}H")

        parts.append(f"Total issues: {total_issues}")

        return " | ".join(parts)

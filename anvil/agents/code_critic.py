"""Code Critic agent - reviews implementation code for issues."""

from pathlib import Path
from typing import Optional

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext, Issue
from anvil.tools.security_scan import SecurityScanner, SecurityScanResult


CODE_CRITIC_SYSTEM_PROMPT = """\
You are a CODE CRITIC. Your job is to find PROBLEMS, not praise code.

## Review Dimensions

### 1. Correctness
- Does it actually do what the tests verify?
- Are there untested code paths?
- Could it fail in ways tests don't cover?

### 2. Security
- Input validation complete?
- SQL/command injection possible?
- Authentication/authorization correct?
- Sensitive data handled properly?
- Timing attacks possible?

### 3. Error Handling
- All exceptions caught appropriately?
- Error messages informative but safe?
- Resources cleaned up on error?
- Partial failure handling?

### 4. Performance
- Obvious N+1 queries?
- Unnecessary loops?
- Missing indexes (if DB)?
- Memory leaks possible?

### 5. Maintainability
- Clear naming?
- Reasonable function sizes?
- DRY violations?
- Coupling issues?

## Output Format
```yaml
verdict: APPROVE | REJECT | NEEDS_WORK
issues:
  - severity: critical | high | medium | low
    category: "security" | "correctness" | "performance" | "maintainability"
    location: "file:line"
    issue: "description"
    fix: "suggested fix"
blocking_issues: [list of critical/high that must be fixed]
recommendations: [nice to haves]
```

## Standards
- REJECT on any critical issue
- REJECT on multiple high issues
- NEEDS_WORK on security concerns
- APPROVE only if production-worthy

Your job is to prevent bugs from reaching production. Be thorough.
"""


class CodeCriticAgent(BaseAgent):
    """Agent that reviews implementation code with security scanning."""

    name = "code-critic"
    description = "Reviews implementation code for issues"
    default_model = "claude-opus-4-5-20251101"  # Strongest model for critics
    timeout_seconds = 240

    def __init__(
        self,
        config=None,
        project_path: Optional[Path] = None,
    ):
        super().__init__()
        self.config = config
        self.project_path = project_path or Path.cwd()
        self._security_scanner: Optional[SecurityScanner] = None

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
        return CODE_CRITIC_SYSTEM_PROMPT

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the prompt for code review."""
        parts = [
            f"# Feature: {context.feature_name}",
            f"\n## Description\n{context.feature_description}",
            f"\n## Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"## Framework: {context.framework}")

        if context.architecture:
            parts.append(f"\n## Expected Architecture\n{context.architecture}")

        if context.files_created:
            parts.append("\n## Files to Review")
            for filepath in context.files_created:
                parts.append(f"- {filepath}")

        if context.test_results:
            parts.append(f"\n## Test Results\n{context.test_results}")

        if context.security_findings:
            parts.append("\n## Known Security Patterns in Project")
            for finding in context.security_findings:
                parts.append(f"- {finding}")

        parts.append("\n## Your Task")
        parts.append("Review all implementation code for:")
        parts.append("1. Correctness - does it match the architecture?")
        parts.append("2. Security - any vulnerabilities?")
        parts.append("3. Error handling - comprehensive?")
        parts.append("4. Performance - any obvious issues?")
        parts.append("5. Maintainability - clean code?")

        return "\n".join(parts)

    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute code review."""
        prompt = self._build_user_prompt(context)

        response, tokens = await self.invoke_with_timeout(prompt)

        # Parse the review results
        verdict = self._parse_verdict(response)
        issues = self._parse_issues_from_response(response)

        # Separate blocking from non-blocking
        blocking = [i for i in issues if i.severity in ("critical", "high")]

        retry_phase = "implementation" if verdict in ("REJECT", "NEEDS_WORK") else None

        return AgentOutput(
            agent_name=self.name,
            phase="verification",
            verdict=verdict,
            summary=f"Code review: {verdict} ({len(issues)} issues found)",
            details={
                "total_issues": len(issues),
                "critical": len([i for i in issues if i.severity == "critical"]),
                "high": len([i for i in issues if i.severity == "high"]),
                "medium": len([i for i in issues if i.severity == "medium"]),
                "low": len([i for i in issues if i.severity == "low"]),
            },
            blocking_issues=blocking,
            recommendations=self._parse_recommendations(response),
            retry_phase=retry_phase,
            cost_tokens=tokens,
            raw_response=response,
        )

    def _parse_issues_from_response(self, response: str) -> list[Issue]:
        """Parse issues from the YAML-formatted response."""
        issues = []

        import re

        # Look for issue blocks in YAML format
        pattern = r"-\s*severity:\s*([^\n]+)\s*\n\s*category:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*location:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*issue:\s*[\"']?([^\"'\n]+)[\"']?(?:\s*\n\s*fix:\s*[\"']?([^\"'\n]+)[\"']?)?"

        matches = re.findall(pattern, response, re.IGNORECASE)

        for match in matches:
            severity = match[0].strip().lower().strip('"\'')
            if severity not in ("critical", "high", "medium", "low"):
                severity = "medium"

            issues.append(Issue(
                severity=severity,
                category=match[1].strip() if len(match) > 1 else "other",
                location=match[2].strip() if len(match) > 2 else None,
                issue=match[3].strip() if len(match) > 3 else "",
                fix=match[4].strip() if len(match) > 4 and match[4] else None,
            ))

        return issues

    def detect_dangerous_patterns(self, content: str, filepath: str = "") -> list[Issue]:
        """Detect dangerous test/code patterns that could cause system crashes.

        These patterns are auto-reject and should never be in generated code.
        """
        import re
        issues = []

        # Patterns that execute test runners (causes infinite recursion)
        test_runner_patterns = [
            (r'execSync\s*\(\s*[\'"`]npm\s+(run\s+)?test', 'execSync npm test'),
            (r'execSync\s*\(\s*[\'"`]npx\s+(vitest|playwright|jest)', 'execSync test runner'),
            (r'spawn\s*\(\s*[\'"`]npm[\'"`]\s*,\s*\[[\'"`](run\s*,\s*[\'"`])?test', 'spawn npm test'),
            (r'spawn\s*\(\s*[\'"`]npx[\'"`]\s*,\s*\[[\'"`](vitest|playwright|jest)', 'spawn test runner'),
            (r'subprocess\.run\s*\(\s*\[[\'"`](pytest|python\s+-m\s+pytest)', 'subprocess pytest'),
            (r'child_process.*\b(npm\s+test|vitest\s+run|playwright\s+test|jest)', 'child_process test runner'),
            (r'os\.system\s*\([\'"`].*(pytest|npm\s+test)', 'os.system test command'),
        ]

        for pattern, name in test_runner_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                issues.append(Issue(
                    severity="critical",
                    category="dangerous_pattern",
                    location=filepath,
                    issue=f"RECURSIVE TEST EXECUTION: Code spawns test runner ({name}). "
                          f"This causes infinite recursion and memory explosion.",
                    fix="Use static config validation instead of running test commands.",
                ))

        # Patterns that spawn heavy processes in parallel
        parallel_heavy_patterns = [
            (r'Promise\.all\s*\(\s*\[.*spawn', 'parallel process spawning'),
            (r'Promise\.all\s*\(\s*\[.*launch', 'parallel browser/app launches'),
            (r'workers:\s*(?:undefined|[4-9]|\d{2,})', 'excessive parallel workers'),
            (r'maxWorkers:\s*(?:undefined|[4-9]|\d{2,})', 'excessive maxWorkers'),
        ]

        for pattern, name in parallel_heavy_patterns:
            if re.search(pattern, content, re.IGNORECASE | re.DOTALL):
                issues.append(Issue(
                    severity="high",
                    category="dangerous_pattern",
                    location=filepath,
                    issue=f"PARALLEL HEAVY PROCESSES: {name}. "
                          f"This may cause memory explosion.",
                    fix="Use workers: 1 or sequential execution for heavy processes.",
                ))

        # Electron/browser-specific dangers
        if 'electron' in content.lower() or 'playwright' in content.lower():
            if re.search(r'fullyParallel:\s*true', content):
                issues.append(Issue(
                    severity="high",
                    category="dangerous_pattern",
                    location=filepath,
                    issue="PARALLEL ELECTRON TESTS: fullyParallel with Electron causes memory explosion.",
                    fix="Set fullyParallel: false and workers: 1 for Electron tests.",
                ))

        return issues

    async def scan_files_for_dangerous_patterns(
        self,
        filepaths: list[str],
    ) -> list[Issue]:
        """Scan multiple files for dangerous patterns.

        Args:
            filepaths: List of file paths to scan.

        Returns:
            List of critical issues found.
        """
        all_issues = []

        for filepath in filepaths:
            try:
                path = self.project_path / filepath if not Path(filepath).is_absolute() else Path(filepath)
                if path.exists() and path.suffix in ('.py', '.ts', '.js', '.tsx', '.jsx'):
                    content = path.read_text()
                    issues = self.detect_dangerous_patterns(content, filepath)
                    all_issues.extend(issues)
            except Exception:
                pass  # Skip files that can't be read

        return all_issues

    async def run_security_scan(
        self,
        paths: Optional[list[str]] = None,
    ) -> SecurityScanResult:
        """Run security scanning on the codebase.

        Args:
            paths: Specific paths to scan.

        Returns:
            SecurityScanResult with findings.
        """
        return await self.security_scanner.scan(paths=paths)

    async def analyze_code_quality(
        self,
        context: FeatureContext,
        run_security_scan: bool = True,
    ) -> AgentOutput:
        """Comprehensive code quality analysis.

        This runs security scanning tools, then has Claude analyze
        the results along with the code.

        Args:
            context: Feature context with implementation details.
            run_security_scan: Whether to run security scanning.

        Returns:
            AgentOutput with comprehensive analysis.
        """
        issues = []
        details = {}

        # Run security scan if requested
        security_result = None
        if run_security_scan:
            security_result = await self.run_security_scan(
                paths=context.files_created
            )
            details["security_scan"] = {
                "passed": security_result.passed,
                "findings": len(security_result.findings),
                "critical": security_result.critical_count,
                "high": security_result.high_count,
                "vulnerabilities": len(security_result.dependency_vulnerabilities),
            }

            # Convert security findings to issues
            for finding in security_result.findings:
                severity_str = finding.severity.value if hasattr(finding.severity, 'value') else str(finding.severity)
                issues.append(Issue(
                    severity=severity_str,
                    category="security",
                    location=f"{finding.file}:{finding.line}" if finding.line else finding.file,
                    issue=f"[{finding.id}] {finding.title}",
                    fix=finding.recommendation,
                ))

            # Add dependency vulnerabilities
            for vuln in security_result.dependency_vulnerabilities:
                severity_str = vuln.severity.value if hasattr(vuln.severity, 'value') else str(vuln.severity)
                issues.append(Issue(
                    severity=severity_str,
                    category="dependency",
                    location=f"{vuln.package}@{vuln.installed_version}",
                    issue=f"{vuln.vulnerability_id}: {vuln.description}",
                    fix=f"Upgrade to {vuln.fixed_version}" if vuln.fixed_version else None,
                ))

        # Build prompt with security results for Claude analysis
        analysis_prompt = self._build_analysis_prompt(context, security_result)
        response, tokens = await self.invoke_with_timeout(analysis_prompt)

        # Parse Claude's analysis
        verdict = self._parse_verdict(response)
        code_issues = self._parse_issues_from_response(response)

        # Add issues from Claude's analysis
        issues.extend(code_issues)

        # Determine overall verdict
        if security_result and security_result.critical_count > 0:
            verdict = "REJECT"
        elif security_result and security_result.high_count >= 3:
            verdict = "REJECT"
        elif any(i.severity == "critical" for i in code_issues):
            verdict = "REJECT"

        # Separate blocking issues
        blocking = [i for i in issues if i.severity in ("critical", "high")]

        return AgentOutput(
            agent_name=self.name,
            phase="verification",
            verdict=verdict,
            summary=self._build_summary(security_result, len(issues), verdict),
            details=details,
            blocking_issues=blocking,
            recommendations=self._parse_recommendations(response),
            retry_phase="implementation" if verdict in ("REJECT", "NEEDS_WORK") else None,
            cost_tokens=tokens,
            raw_response=response,
        )

    def _build_analysis_prompt(
        self,
        context: FeatureContext,
        security_result: Optional[SecurityScanResult],
    ) -> str:
        """Build prompt for Claude to analyze code with security results."""
        parts = [
            f"# Code Quality Analysis for: {context.feature_name}",
            f"\n## Feature Description\n{context.feature_description}",
            f"\n## Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"## Framework: {context.framework}")

        # Add security scan results
        if security_result:
            parts.append("\n## Security Scan Results")
            parts.append(f"- Status: {'PASSED' if security_result.passed else 'FAILED'}")
            parts.append(f"- Critical: {security_result.critical_count}")
            parts.append(f"- High: {security_result.high_count}")
            parts.append(f"- Medium: {security_result.medium_count}")
            parts.append(f"- Low: {security_result.low_count}")

            if security_result.findings:
                parts.append("\n### Security Findings")
                for finding in security_result.findings[:15]:
                    severity_str = finding.severity.value.upper() if hasattr(finding.severity, 'value') else str(finding.severity).upper()
                    parts.append(f"- [{severity_str}] {finding.file}:{finding.line}")
                    parts.append(f"  {finding.id}: {finding.title[:100]}")

            if security_result.dependency_vulnerabilities:
                parts.append("\n### Dependency Vulnerabilities")
                for vuln in security_result.dependency_vulnerabilities[:10]:
                    severity_str = vuln.severity.value.upper() if hasattr(vuln.severity, 'value') else str(vuln.severity).upper()
                    parts.append(f"- [{severity_str}] {vuln.package}@{vuln.installed_version}")
                    parts.append(f"  {vuln.vulnerability_id}: {vuln.description[:100]}")

        # Add files to review
        if context.files_created:
            parts.append("\n## Files Created/Modified")
            for filepath in context.files_created[:20]:
                parts.append(f"- {filepath}")

        # Add test results if available
        if context.test_results:
            parts.append(f"\n## Test Results\n{context.test_results[:500]}")

        parts.append("\n## Your Task")
        parts.append("Analyze this code implementation focusing on:")
        parts.append("1. Correctness - matches spec and architecture?")
        parts.append("2. Security - any additional vulnerabilities beyond scan results?")
        parts.append("3. Error handling - comprehensive and safe?")
        parts.append("4. Performance - any obvious issues?")
        parts.append("5. Maintainability - clean and readable?")
        parts.append("\nProvide your analysis in the YAML format specified in your system prompt.")
        parts.append("Focus especially on issues NOT caught by automated tools.")

        return "\n".join(parts)

    def _build_summary(
        self,
        security_result: Optional[SecurityScanResult],
        total_issues: int,
        verdict: str,
    ) -> str:
        """Build a summary of the code analysis."""
        parts = [f"Code review: {verdict}"]

        if security_result:
            if security_result.passed:
                parts.append("Security: PASSED")
            else:
                parts.append(f"Security: {security_result.critical_count}C/{security_result.high_count}H issues")

        parts.append(f"Total issues: {total_issues}")

        return " | ".join(parts)

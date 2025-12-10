"""Test Critic agent - reviews test specifications for comprehensiveness."""

from pathlib import Path
from typing import Optional

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext, Issue
from anvil.tools.test_runner import TestRunner, TestResult
from anvil.tools.mutation_testing import MutationTester, MutationResult


TEST_CRITIC_SYSTEM_PROMPT = """\
You are a TEST CRITIC. Your job is to find GAPS in test coverage.

## Your Mission
REJECT insufficient test specifications. Only APPROVE comprehensive ones.

## Review Checklist
□ Happy path covered
□ ALL error paths covered (not just "errors handled")
□ Boundary values tested
□ Null/empty handling tested
□ Unicode and special characters tested
□ Security scenarios (injection, bypass)
□ Concurrency scenarios
□ Integration scenarios
□ State transition coverage
□ Side effects verified

## For Each Test Scenario, Ask:
1. "What bug could still exist if this passes?"
2. "Is this testing behavior or just structure?"
3. "Would a lazy implementation pass this?"

## Red Flags (Automatic REJECT)
- Only happy path tests
- Tests that check "is not None" without value verification
- Missing error message verification
- No boundary value tests
- No security scenarios
- Mocked dependencies that should be real

## CRITICAL: Dangerous Test Patterns (IMMEDIATE REJECT)
REJECT any specification or test code that:
1. **Recursive Test Execution**: Tests that run `npm test`, `pytest`, `vitest run`, `playwright test`, or any command that could execute the test suite again
2. **Parallel Heavy Processes**: Tests that spawn multiple Electron apps, browsers, or other memory-heavy processes concurrently
3. **Missing Resource Limits**: Tests that spawn subprocesses without timeouts, memory limits, or process limits
4. **Unbounded Parallelism**: Tests that run unlimited parallel workers for heavy operations
5. **Tests That Test Tests**: Meta-testing that executes actual test runners (validate config files instead)

These patterns cause SYSTEM CRASHES:
- Infinite recursion when test A runs test B which runs test A
- Memory explosion from multiple browser instances
- CPU exhaustion from fork bombs

If the specification mentions testing "test infrastructure" or "test runner behavior":
- REJECT if it involves actually running test commands
- APPROVE only if it validates configuration files statically
- Require "manual execution only" label for any subprocess-spawning tests

## Output Format
```yaml
verdict: APPROVE | REJECT | NEEDS_WORK
missing_scenarios:
  - description: "..."
    category: "security"
    severity: "critical"
weak_tests:
  - id: "..."
    issue: "..."
recommendations:
  - "..."
```

## Standards
- REJECT if any critical category is missing
- REJECT if security scenarios are inadequate
- NEEDS_WORK if minor gaps exist
- APPROVE only if truly comprehensive

Be STRICT. Your job is to prevent bugs in production.
"""


class TestCriticAgent(BaseAgent):
    """Agent that reviews test specifications and analyzes test quality."""

    name = "test-critic"
    description = "Reviews test specifications for comprehensiveness"
    default_model = "claude-opus-4-5-20251101"  # Strongest model for critics
    timeout_seconds = 240

    def __init__(
        self,
        config=None,
        project_path: Optional[Path] = None,
        test_framework: str = "pytest",
        mutation_threshold: float = 0.80,
    ):
        super().__init__()
        self.config = config
        self.project_path = project_path or Path.cwd()
        self.test_framework = test_framework
        self.mutation_threshold = mutation_threshold
        self._test_runner: Optional[TestRunner] = None
        self._mutation_tester: Optional[MutationTester] = None

    @property
    def test_runner(self) -> TestRunner:
        """Get or create the test runner."""
        if self._test_runner is None:
            self._test_runner = TestRunner(
                self.project_path,
                framework=self.test_framework,
            )
        return self._test_runner

    @property
    def mutation_tester(self) -> MutationTester:
        """Get or create the mutation tester."""
        if self._mutation_tester is None:
            self._mutation_tester = MutationTester(
                self.project_path,
                language=self._detect_language(),
                threshold=self.mutation_threshold,
            )
        return self._mutation_tester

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
        return TEST_CRITIC_SYSTEM_PROMPT

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the prompt for test review."""
        parts = [
            f"# Feature: {context.feature_name}",
            f"\n## Description\n{context.feature_description}",
            f"\n## Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"## Framework: {context.framework}")

        if context.architecture:
            parts.append(f"\n## Architecture\n{context.architecture}")

        if context.test_specification:
            parts.append(f"\n## Test Specification to Review\n{context.test_specification}")
        else:
            parts.append("\n## ERROR: No test specification provided!")
            return "\n".join(parts)

        if context.relevant_lessons:
            parts.append("\n## Past Lessons (check these are addressed)")
            for lesson in context.relevant_lessons:
                parts.append(f"- {lesson}")

        parts.append("\n## Your Task")
        parts.append("Review this test specification for completeness.")
        parts.append("Check that ALL test categories are covered with specific scenarios.")
        parts.append("Be strict - missing tests mean bugs in production.")

        return "\n".join(parts)

    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute test specification review."""
        prompt = self._build_user_prompt(context)

        response, tokens = await self.invoke_with_timeout(prompt)

        # Parse the review results
        verdict = self._parse_verdict(response)
        missing_scenarios = self._parse_missing_scenarios(response)
        weak_tests = self._parse_weak_tests(response)

        # Convert to issues
        issues = []
        for scenario in missing_scenarios:
            issues.append(Issue(
                severity=scenario.get("severity", "high"),
                category=scenario.get("category", "testing"),
                issue=scenario.get("description", "Missing scenario"),
            ))

        for weak in weak_tests:
            issues.append(Issue(
                severity="medium",
                category="testing",
                location=weak.get("id"),
                issue=weak.get("issue", "Weak test"),
            ))

        retry_phase = "specifying" if verdict == "REJECT" else None

        return AgentOutput(
            agent_name=self.name,
            phase="specifying",
            verdict=verdict,
            summary=f"Reviewed test specification: {verdict}",
            details={
                "missing_scenarios": missing_scenarios,
                "weak_tests": weak_tests,
            },
            blocking_issues=issues if verdict == "REJECT" else [],
            recommendations=self._parse_recommendations(response),
            retry_phase=retry_phase,
            cost_tokens=tokens,
            raw_response=response,
        )

    def _parse_missing_scenarios(self, response: str) -> list[dict]:
        """Parse missing scenarios from response."""
        scenarios = []

        # Look for YAML-style missing_scenarios
        if "missing_scenarios:" in response:
            import re
            pattern = r"-\s*description:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*category:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*severity:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)

            for desc, cat, sev in matches:
                scenarios.append({
                    "description": desc.strip(),
                    "category": cat.strip(),
                    "severity": sev.strip().lower(),
                })

        return scenarios

    def _parse_weak_tests(self, response: str) -> list[dict]:
        """Parse weak tests from response."""
        weak_tests = []

        # Look for YAML-style weak_tests
        if "weak_tests:" in response:
            import re
            pattern = r"-\s*id:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*issue:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)

            for test_id, issue in matches:
                weak_tests.append({
                    "id": test_id.strip(),
                    "issue": issue.strip(),
                })

        return weak_tests

    def detect_dangerous_patterns(self, content: str) -> list[Issue]:
        """Detect dangerous test patterns that could cause system crashes.

        These patterns are auto-reject and should never be in generated tests.
        """
        import re
        issues = []

        # Patterns that execute test runners (causes infinite recursion)
        test_runner_patterns = [
            (r'execSync\s*\(\s*[\'"`]npm\s+(run\s+)?test', 'execSync npm test'),
            (r'execSync\s*\(\s*[\'"`]npx\s+(vitest|playwright|jest)', 'execSync test runner'),
            (r'spawn\s*\(\s*[\'"`]npm[\'"`]\s*,\s*\[[\'"`]test', 'spawn npm test'),
            (r'spawn\s*\(\s*[\'"`]npx[\'"`]\s*,\s*\[[\'"`](vitest|playwright|jest)', 'spawn test runner'),
            (r'subprocess\.run\s*\(\s*\[[\'"`](pytest|python\s+-m\s+pytest)', 'subprocess pytest'),
            (r'child_process.*\b(npm\s+test|vitest|playwright\s+test|jest)', 'child_process test runner'),
            (r'exec\s*\(\s*[\'"`].*(npm\s+test|vitest|playwright)', 'exec test command'),
        ]

        for pattern, name in test_runner_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                issues.append(Issue(
                    severity="critical",
                    category="dangerous_pattern",
                    issue=f"RECURSIVE TEST EXECUTION: Code spawns test runner ({name}). "
                          f"This causes infinite recursion and memory explosion. "
                          f"Use static config validation instead.",
                ))

        # Patterns that spawn heavy processes in parallel
        parallel_heavy_patterns = [
            (r'Promise\.all\s*\(\s*\[.*spawn.*electron', 'parallel Electron spawns'),
            (r'Promise\.all\s*\(\s*\[.*chromium\.launch', 'parallel browser launches'),
            (r'workers:\s*(?:undefined|[2-9]|\d{2,})', 'unlimited/multiple workers'),
            (r'fullyParallel:\s*true.*workers:\s*(?:undefined|[2-9])', 'parallel with multiple workers'),
        ]

        for pattern, name in parallel_heavy_patterns:
            if re.search(pattern, content, re.IGNORECASE | re.DOTALL):
                issues.append(Issue(
                    severity="critical",
                    category="dangerous_pattern",
                    issue=f"PARALLEL HEAVY PROCESSES: {name}. "
                          f"This causes memory explosion. Use workers: 1 or sequential execution.",
                ))

        # Missing timeout on subprocess calls
        subprocess_no_timeout = [
            (r'execSync\s*\([^)]+\)\s*(?!\s*,\s*\{[^}]*timeout)', 'execSync without timeout'),
            (r'spawn\s*\([^)]+\)(?![^;]*\.on\s*\([\'"`]error)', 'spawn without error handler'),
        ]

        for pattern, name in subprocess_no_timeout:
            matches = re.findall(pattern, content, re.IGNORECASE)
            if len(matches) > 2:  # Allow a few, but flag if there are many
                issues.append(Issue(
                    severity="high",
                    category="dangerous_pattern",
                    issue=f"MISSING RESOURCE LIMITS: Multiple {name} calls. "
                          f"Always set timeout to prevent hanging processes.",
                ))

        return issues

    async def run_tests(
        self,
        test_path: Optional[str] = None,
        coverage: bool = True,
    ) -> TestResult:
        """Run tests and return results.

        Args:
            test_path: Specific test path to run.
            coverage: Whether to collect coverage.

        Returns:
            TestResult with pass/fail status.
        """
        return await self.test_runner.run_tests(
            test_path=test_path,
            coverage=coverage,
        )

    async def run_mutation_testing(
        self,
        source_path: Optional[str] = None,
        test_path: Optional[str] = None,
    ) -> MutationResult:
        """Run mutation testing and return results.

        Args:
            source_path: Path to source code to mutate.
            test_path: Path to tests to run.

        Returns:
            MutationResult with score and details.
        """
        return await self.mutation_tester.run(
            source_path=source_path,
            test_path=test_path,
        )

    async def analyze_test_quality(
        self,
        context: FeatureContext,
        run_mutation: bool = True,
    ) -> AgentOutput:
        """Comprehensive test quality analysis.

        This runs actual tests, optionally runs mutation testing,
        then has Claude analyze the results.

        Args:
            context: Feature context with test specification.
            run_mutation: Whether to run mutation testing.

        Returns:
            AgentOutput with comprehensive analysis.
        """
        issues = []
        details = {}

        # Run tests
        test_result = await self.run_tests()
        details["test_result"] = {
            "passed": test_result.passed,
            "total": test_result.total_tests,
            "passed_count": test_result.passed_tests,
            "failed_count": test_result.failed_tests,
            "coverage": test_result.coverage_percentage,
        }

        if not test_result.passed:
            for failure in test_result.failures:
                issues.append(Issue(
                    severity="critical",
                    category="testing",
                    location=f"{failure.get('file')}::{failure.get('test')}",
                    issue=failure.get("reason", "Test failure"),
                ))

        # Run mutation testing if requested
        mutation_result = None
        if run_mutation and test_result.passed:
            mutation_result = await self.run_mutation_testing()
            details["mutation_result"] = {
                "passed": mutation_result.passed,
                "score": mutation_result.score,
                "killed": mutation_result.killed,
                "survived": mutation_result.survived,
            }

            if not mutation_result.passed:
                issues.append(Issue(
                    severity="high",
                    category="mutation_testing",
                    issue=f"Mutation score {mutation_result.score:.1%} below threshold {self.mutation_threshold:.1%}",
                ))

                # Add suggestions for surviving mutants
                suggestions = self.mutation_tester.get_improvement_suggestions(mutation_result)
                for suggestion in suggestions[:5]:
                    issues.append(Issue(
                        severity="medium",
                        category="mutation_testing",
                        issue=suggestion,
                    ))

        # Build prompt with results for Claude analysis
        analysis_prompt = self._build_analysis_prompt(
            context, test_result, mutation_result
        )
        response, tokens = await self.invoke_with_timeout(analysis_prompt)

        # Parse Claude's analysis
        verdict = self._parse_verdict(response)
        missing_scenarios = self._parse_missing_scenarios(response)
        weak_tests = self._parse_weak_tests(response)

        # Add issues from Claude's analysis
        for scenario in missing_scenarios:
            issues.append(Issue(
                severity=scenario.get("severity", "high"),
                category=scenario.get("category", "testing"),
                issue=scenario.get("description", "Missing scenario"),
            ))

        for weak in weak_tests:
            issues.append(Issue(
                severity="medium",
                category="testing",
                location=weak.get("id"),
                issue=weak.get("issue", "Weak test"),
            ))

        # Determine overall verdict
        if not test_result.passed:
            verdict = "REJECT"
        elif mutation_result and not mutation_result.passed:
            verdict = "NEEDS_WORK"

        return AgentOutput(
            agent_name=self.name,
            phase="test_verification",
            verdict=verdict,
            summary=self._build_summary(test_result, mutation_result, verdict),
            details=details,
            blocking_issues=[i for i in issues if i.severity == "critical"],
            recommendations=self._parse_recommendations(response),
            retry_phase="test_implementation" if verdict == "REJECT" else None,
            cost_tokens=tokens,
            raw_response=response,
        )

    def _build_analysis_prompt(
        self,
        context: FeatureContext,
        test_result: TestResult,
        mutation_result: Optional[MutationResult],
    ) -> str:
        """Build prompt for Claude to analyze test results."""
        parts = [
            f"# Test Quality Analysis for: {context.feature_name}",
            f"\n## Feature Description\n{context.feature_description}",
        ]

        # Add test results
        parts.append("\n## Test Results")
        parts.append(f"- Status: {'PASSED' if test_result.passed else 'FAILED'}")
        parts.append(f"- Total Tests: {test_result.total_tests}")
        parts.append(f"- Passed: {test_result.passed_tests}")
        parts.append(f"- Failed: {test_result.failed_tests}")

        if test_result.coverage_percentage is not None:
            parts.append(f"- Coverage: {test_result.coverage_percentage}%")

        if test_result.failures:
            parts.append("\n### Test Failures")
            for failure in test_result.failures[:10]:
                parts.append(f"- {failure.get('file')}::{failure.get('test')}")
                parts.append(f"  Reason: {failure.get('reason', 'Unknown')[:200]}")

        # Add mutation testing results
        if mutation_result:
            parts.append("\n## Mutation Testing Results")
            parts.append(f"- Score: {mutation_result.score:.1%}")
            parts.append(f"- Threshold: {self.mutation_threshold:.1%}")
            parts.append(f"- Total Mutants: {mutation_result.total_mutants}")
            parts.append(f"- Killed: {mutation_result.killed}")
            parts.append(f"- Survived: {mutation_result.survived}")

            if mutation_result.surviving_mutants:
                parts.append("\n### Surviving Mutants (gaps in testing)")
                for mutant in mutation_result.surviving_mutants[:10]:
                    parts.append(f"- {mutant.file}:{mutant.line} - {mutant.mutation_type}")

        # Add test specification if available
        if context.test_specification:
            parts.append(f"\n## Test Specification\n{context.test_specification[:2000]}")

        parts.append("\n## Your Task")
        parts.append("Analyze these test results and identify:")
        parts.append("1. Missing test scenarios that would catch more bugs")
        parts.append("2. Weak tests that could be strengthened")
        parts.append("3. Recommendations for improving test quality")
        parts.append("\nProvide your analysis in the YAML format specified in your system prompt.")

        return "\n".join(parts)

    def _build_summary(
        self,
        test_result: TestResult,
        mutation_result: Optional[MutationResult],
        verdict: str,
    ) -> str:
        """Build a summary of the test analysis."""
        parts = [f"Test quality review: {verdict}"]

        if test_result.passed:
            parts.append(f"Tests: {test_result.passed_tests}/{test_result.total_tests} passed")
        else:
            parts.append(f"Tests: {test_result.failed_tests} failures")

        if test_result.coverage_percentage is not None:
            parts.append(f"Coverage: {test_result.coverage_percentage}%")

        if mutation_result:
            parts.append(f"Mutation score: {mutation_result.score:.1%}")

        return " | ".join(parts)

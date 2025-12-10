"""Tests for ANVIL tools module."""

import pytest
from pathlib import Path
import tempfile
import json

from anvil.tools.test_runner import TestRunner, TestResult
from anvil.tools.mutation_testing import (
    MutationTester,
    MutationResult,
    MutationStatus,
    Mutant,
)
from anvil.tools.security_scan import (
    SecurityScanner,
    SecurityScanResult,
    SecurityFinding,
    DependencyVulnerability,
    Severity,
)
from anvil.tools.browser_testing import (
    BrowserTester,
    E2ETestResult,
    E2ETestCase,
    BrowserType,
)


class TestTestRunner:
    """Tests for TestRunner."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_init(self, temp_project):
        """Test TestRunner initialization."""
        runner = TestRunner(temp_project)
        assert runner.project_path == temp_project
        assert runner.framework == "pytest"

    def test_init_with_framework(self, temp_project):
        """Test TestRunner initialization with different framework."""
        runner = TestRunner(temp_project, framework="jest")
        assert runner.framework == "jest"

    def test_parse_pytest_output_success(self, temp_project):
        """Test parsing successful pytest output."""
        runner = TestRunner(temp_project)
        output = "5 passed, 1 skipped in 2.34s\nTOTAL    100     10    90%"

        result = runner._parse_pytest_output(output, True)

        assert result.passed is True
        assert result.passed_tests == 5
        assert result.skipped_tests == 1
        assert result.failed_tests == 0
        assert result.duration_seconds == 2.34
        assert result.coverage_percentage == 90.0

    def test_parse_pytest_output_failure(self, temp_project):
        """Test parsing failed pytest output."""
        runner = TestRunner(temp_project)
        output = """3 passed, 2 failed, 1 skipped in 1.23s
FAILED tests/test_foo.py::test_bar - AssertionError
FAILED tests/test_baz.py::test_qux - TypeError"""

        result = runner._parse_pytest_output(output, False)

        assert result.passed is False
        assert result.passed_tests == 3
        assert result.failed_tests == 2
        assert result.skipped_tests == 1

    def test_parse_go_output(self, temp_project):
        """Test parsing Go test output."""
        runner = TestRunner(temp_project, framework="go")
        output = """--- PASS: TestFoo (0.01s)
--- PASS: TestBar (0.02s)
--- FAIL: TestBaz (0.01s)
coverage: 75.5%"""

        result = runner._parse_go_output(output, False)

        assert result.passed_tests == 2
        assert result.failed_tests == 1
        assert result.coverage_percentage == 75.5

    @pytest.mark.asyncio
    async def test_check_tests_exist(self, temp_project):
        """Test checking if tests exist."""
        runner = TestRunner(temp_project)

        # No tests initially
        exists = await runner.check_tests_exist()
        assert exists is False

        # Create a test file
        tests_dir = temp_project / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_example.py").write_text("def test_foo(): pass")

        exists = await runner.check_tests_exist()
        assert exists is True


class TestMutationTester:
    """Tests for MutationTester."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_init(self, temp_project):
        """Test MutationTester initialization."""
        tester = MutationTester(temp_project)
        assert tester.project_path == temp_project
        assert tester.language == "python"
        assert tester.threshold == 0.80

    def test_init_with_options(self, temp_project):
        """Test MutationTester initialization with options."""
        tester = MutationTester(
            temp_project,
            language="typescript",
            threshold=0.90,
        )
        assert tester.language == "typescript"
        assert tester.threshold == 0.90

    def test_parse_mutmut_output(self, temp_project):
        """Test parsing mutmut output."""
        tester = MutationTester(temp_project)
        output = """80/100  (80.0%)
killed: 80
survived: 15
timeout: 5"""

        result = tester._parse_mutmut_output(output)

        assert result.killed == 80
        assert result.total_mutants == 100
        assert result.score == 0.80
        assert result.passed is True

    def test_parse_mutmut_output_below_threshold(self, temp_project):
        """Test parsing mutmut output below threshold."""
        tester = MutationTester(temp_project, threshold=0.90)
        output = """80/100  (80.0%)"""

        result = tester._parse_mutmut_output(output)

        assert result.passed is False
        assert result.score == 0.80

    def test_parse_stryker_output(self, temp_project):
        """Test parsing Stryker output."""
        tester = MutationTester(temp_project, language="typescript")
        output = '{"mutationScore": 85, "killed": 85, "survived": 15, "timeout": 0}'

        result = tester._parse_stryker_output(output)

        assert result.score == 0.85
        assert result.killed == 85
        assert result.survived == 15

    def test_get_improvement_suggestions(self, temp_project):
        """Test getting improvement suggestions."""
        tester = MutationTester(temp_project, threshold=0.90)

        result = MutationResult(
            passed=False,
            score=0.75,
            total_mutants=100,
            killed=75,
            survived=25,
            surviving_mutants=[
                Mutant(
                    id="1",
                    file="src/foo.py",
                    line=10,
                    mutation_type="replace",
                    original="==",
                    mutated="!=",
                    status=MutationStatus.SURVIVED,
                ),
                Mutant(
                    id="2",
                    file="src/foo.py",
                    line=20,
                    mutation_type="remove",
                    original="return x",
                    mutated="",
                    status=MutationStatus.SURVIVED,
                ),
            ],
        )

        suggestions = tester.get_improvement_suggestions(result)

        assert len(suggestions) > 0
        assert any("75.0%" in s for s in suggestions)
        assert any("src/foo.py" in s for s in suggestions)


class TestSecurityScanner:
    """Tests for SecurityScanner."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_init(self, temp_project):
        """Test SecurityScanner initialization."""
        scanner = SecurityScanner(temp_project)
        assert scanner.project_path == temp_project
        assert scanner.language == "python"

    def test_parse_bandit_output(self, temp_project):
        """Test parsing Bandit output."""
        scanner = SecurityScanner(temp_project)
        output = json.dumps({
            "results": [
                {
                    "filename": "src/app.py",
                    "line_number": 42,
                    "issue_severity": "HIGH",
                    "issue_text": "Possible SQL injection",
                    "test_id": "B608",
                    "more_info": "https://bandit.example.com",
                }
            ]
        })

        result = scanner._parse_bandit_output(output)

        assert len(result.findings) == 1
        assert result.findings[0].severity == Severity.HIGH
        assert result.findings[0].file == "src/app.py"
        assert result.findings[0].line == 42
        assert "SQL injection" in result.findings[0].title

    def test_parse_safety_output(self, temp_project):
        """Test parsing Safety output."""
        scanner = SecurityScanner(temp_project)
        output = json.dumps({
            "vulnerabilities": [
                {
                    "package_name": "django",
                    "vulnerable_versions": "<3.2.0",
                    "installed_version": "3.1.0",
                    "vulnerability_id": "CVE-2021-1234",
                    "advisory": "Security vulnerability in Django",
                    "more_info_path": "https://example.com",
                }
            ]
        })

        result = scanner._parse_safety_output(output)

        assert len(result.dependency_vulnerabilities) == 1
        assert result.dependency_vulnerabilities[0].package == "django"
        assert result.dependency_vulnerabilities[0].vulnerability_id == "CVE-2021-1234"

    def test_security_result_counts(self, temp_project):
        """Test SecurityScanResult severity counts."""
        result = SecurityScanResult(
            passed=False,
            findings=[
                SecurityFinding(
                    id="B101",
                    severity=Severity.CRITICAL,
                    title="Critical issue",
                    description="Critical issue details",
                    file="src/app.py",
                ),
                SecurityFinding(
                    id="B102",
                    severity=Severity.HIGH,
                    title="High issue 1",
                    description="High issue 1 details",
                    file="src/app.py",
                ),
                SecurityFinding(
                    id="B103",
                    severity=Severity.HIGH,
                    title="High issue 2",
                    description="High issue 2 details",
                    file="src/app.py",
                ),
                SecurityFinding(
                    id="B104",
                    severity=Severity.MEDIUM,
                    title="Medium issue",
                    description="Medium issue details",
                    file="src/app.py",
                ),
            ],
            critical_count=1,
            high_count=2,
            medium_count=1,
            low_count=0,
        )

        assert result.critical_count == 1
        assert result.high_count == 2
        assert result.medium_count == 1
        assert result.low_count == 0


class TestBrowserTester:
    """Tests for BrowserTester."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_init(self, temp_project):
        """Test BrowserTester initialization."""
        tester = BrowserTester(temp_project)
        assert tester.project_path == temp_project
        assert tester.framework == "playwright"
        assert BrowserType.CHROMIUM in tester.browsers

    def test_init_with_options(self, temp_project):
        """Test BrowserTester initialization with options."""
        tester = BrowserTester(
            temp_project,
            framework="cypress",
            browsers=[BrowserType.FIREFOX, BrowserType.WEBKIT],
        )
        assert tester.framework == "cypress"
        assert BrowserType.FIREFOX in tester.browsers

    def test_parse_playwright_text_output(self, temp_project):
        """Test parsing Playwright text output."""
        tester = BrowserTester(temp_project)
        result = E2ETestResult(passed=True)

        output = "10 passed, 2 failed, 1 skipped"
        tester._parse_playwright_text_output(output, result)

        assert result.passed_tests == 10
        assert result.failed_tests == 2
        assert result.skipped_tests == 1
        assert result.total_tests == 13

    def test_parse_cypress_output(self, temp_project):
        """Test parsing Cypress output."""
        tester = BrowserTester(temp_project, framework="cypress")
        output = json.dumps({
            "stats": {
                "tests": 10,
                "passes": 8,
                "failures": 2,
                "pending": 0,
                "duration": 5000,
            },
            "failures": [
                {
                    "title": "should login",
                    "file": "cypress/e2e/login.cy.js",
                    "err": {"message": "Expected true to be false"},
                }
            ],
        })

        result = tester._parse_cypress_output(output, False)

        assert result.total_tests == 10
        assert result.passed_tests == 8
        assert result.failed_tests == 2
        assert len(result.failures) == 1

    def test_e2e_result_pass_rate(self, temp_project):
        """Test E2ETestResult pass rate calculation."""
        result = E2ETestResult(
            passed=True,
            total_tests=10,
            passed_tests=8,
            failed_tests=2,
        )

        assert result.pass_rate == 80.0

    def test_e2e_result_pass_rate_zero_tests(self, temp_project):
        """Test E2ETestResult pass rate with zero tests."""
        result = E2ETestResult(passed=True, total_tests=0)
        assert result.pass_rate == 0.0

    def test_get_failure_analysis(self, temp_project):
        """Test getting failure analysis."""
        tester = BrowserTester(temp_project)
        result = E2ETestResult(
            passed=False,
            failures=[
                E2ETestCase(
                    name="login test",
                    file="tests/login.spec.ts",
                    status="failed",
                    error="timeout waiting for selector",
                ),
                E2ETestCase(
                    name="network test",
                    file="tests/api.spec.ts",
                    status="failed",
                    error="network error: connection refused",
                ),
            ],
            flaky_tests=2,
        )

        suggestions = tester.get_failure_analysis(result)

        assert len(suggestions) > 0
        # Check for timeout suggestions
        assert any("timeout" in s.lower() for s in suggestions)
        # Check for network suggestions
        assert any("network" in s.lower() for s in suggestions)
        # Check for flaky test suggestions
        assert any("flaky" in s.lower() for s in suggestions)


class TestIntegration:
    """Integration tests for tools module."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project with structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)

            # Create pyproject.toml
            (project / "pyproject.toml").write_text("""
[tool.pytest.ini_options]
testpaths = ["tests"]
""")

            # Create source file
            src_dir = project / "src"
            src_dir.mkdir()
            (src_dir / "app.py").write_text("""
def add(a, b):
    return a + b
""")

            # Create test file
            tests_dir = project / "tests"
            tests_dir.mkdir()
            (tests_dir / "test_app.py").write_text("""
from src.app import add

def test_add():
    assert add(1, 2) == 3
""")

            yield project

    @pytest.mark.asyncio
    async def test_test_runner_check_tests(self, temp_project):
        """Test that test runner can find tests."""
        runner = TestRunner(temp_project)
        exists = await runner.check_tests_exist()
        assert exists is True

    def test_mutation_result_effective_mutants(self):
        """Test effective mutants calculation."""
        result = MutationResult(
            passed=True,
            score=0.90,
            total_mutants=100,
            killed=80,
            survived=10,
            skipped=10,
        )

        assert result.effective_mutants == 90

    def test_test_result_failure_rate(self):
        """Test failure rate calculation."""
        result = TestResult(
            passed=False,
            total_tests=10,
            passed_tests=7,
            failed_tests=3,
        )

        assert result.failure_rate == 30.0

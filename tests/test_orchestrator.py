"""Tests for ANVIL Orchestrator."""

import pytest
from pathlib import Path
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

from anvil.core.orchestrator import (
    Orchestrator,
    Feature,
    ParsedPrompt,
    FeatureResult,
    EscalationReason,
    EscalationRequest,
    HumanResponse,
)
from anvil.core.state_machine import Phase
from anvil.memory.state import State, FeatureStatus


class TestFeature:
    """Tests for Feature dataclass."""

    def test_feature_creation(self):
        """Test creating a Feature."""
        feature = Feature(
            name="user-auth",
            description="User authentication",
            acceptance_criteria=["Login works", "Logout works"],
        )

        assert feature.name == "user-auth"
        assert len(feature.acceptance_criteria) == 2

    def test_feature_with_ui(self):
        """Test Feature with UI flag."""
        feature = Feature(
            name="dashboard",
            description="Admin dashboard",
            acceptance_criteria=[],
            has_ui=True,
        )

        assert feature.has_ui is True

    def test_feature_security_sensitive(self):
        """Test security-sensitive Feature."""
        feature = Feature(
            name="password-reset",
            description="Password reset flow",
            acceptance_criteria=[],
            security_sensitive=True,
        )

        assert feature.security_sensitive is True


class TestParsedPrompt:
    """Tests for ParsedPrompt dataclass."""

    def test_parsed_prompt_creation(self):
        """Test creating a ParsedPrompt."""
        prompt = ParsedPrompt(
            project_name="Test App",
            overview="A test application",
            technical_requirements={"backend": "Python"},
            features=[
                Feature(name="feat1", description="Feature 1", acceptance_criteria=[]),
            ],
            non_functional_requirements=["Fast response times"],
            acceptance_criteria=["All tests pass"],
        )

        assert prompt.project_name == "Test App"
        assert len(prompt.features) == 1


class TestFeatureResult:
    """Tests for FeatureResult dataclass."""

    def test_feature_result_success(self):
        """Test successful FeatureResult."""
        result = FeatureResult(
            success=True,
            feature_name="test-feature",
            commit_sha="abc123",
        )

        assert result.success is True
        assert result.error is None

    def test_feature_result_failure(self):
        """Test failed FeatureResult."""
        result = FeatureResult(
            success=False,
            feature_name="test-feature",
            error="Tests failed",
            retry_phase="implementation",
        )

        assert result.success is False
        assert result.error == "Tests failed"
        assert result.retry_phase == "implementation"


class TestEscalation:
    """Tests for escalation dataclasses."""

    def test_escalation_request(self):
        """Test EscalationRequest creation."""
        request = EscalationRequest(
            reason=EscalationReason.BLOCKED,
            feature="auth-feature",
            phase="implementation",
            description="Cannot connect to database",
            context={"error": "Connection refused"},
        )

        assert request.reason == EscalationReason.BLOCKED
        assert request.feature == "auth-feature"
        assert "database" in request.description

    def test_human_response(self):
        """Test HumanResponse creation."""
        response = HumanResponse(
            action="retry",
            guidance="Check database connection string",
        )

        assert response.action == "retry"
        assert response.guidance is not None

    def test_escalation_reasons(self):
        """Test all escalation reasons exist."""
        reasons = [
            EscalationReason.BLOCKED,
            EscalationReason.SECURITY_ISSUE,
            EscalationReason.COST_WARNING,
            EscalationReason.REPEATED_FAILURE,
            EscalationReason.AMBIGUOUS_REQUIREMENT,
            EscalationReason.EXTERNAL_DEPENDENCY,
        ]

        assert len(reasons) == 6


class TestOrchestrator:
    """Tests for Orchestrator class."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)

            # Create .anvil directory structure
            anvil_dir = project / ".anvil"
            anvil_dir.mkdir()
            (anvil_dir / "config").mkdir()
            (anvil_dir / "memory").mkdir()
            (anvil_dir / "memory" / "state").mkdir()

            # Create prompt.md
            prompt = project / "prompt.md"
            prompt.write_text("""# Project: Test App

## Overview

A test application for unit testing.

## Features

### 1. Test Feature

A simple test feature.

**Acceptance Criteria:**
- Works correctly
""")

            yield project

    def test_orchestrator_init(self, temp_project):
        """Test Orchestrator initialization."""
        orchestrator = Orchestrator(temp_project)

        assert orchestrator.project_path == temp_project
        assert orchestrator.config is not None
        assert orchestrator.state_machine is not None

    def test_orchestrator_headless_mode(self, temp_project):
        """Test Orchestrator in headless mode."""
        orchestrator = Orchestrator(temp_project, headless=True)

        assert orchestrator.headless is True

    def test_orchestrator_agents_initialized(self, temp_project):
        """Test that all agents are initialized."""
        orchestrator = Orchestrator(temp_project)

        expected_agents = [
            "architect",
            "specifier",
            "implementer",
            "test_implementer",
            "test_critic",
            "code_critic",
            "devil_advocate",
            "reflector",
        ]

        for agent_name in expected_agents:
            assert agent_name in orchestrator.agents

    def test_orchestrator_get_status(self, temp_project):
        """Test get_status method."""
        orchestrator = Orchestrator(temp_project)
        status = orchestrator.get_status()

        assert "phase" in status
        assert "is_running" in status

    @pytest.mark.asyncio
    async def test_orchestrator_pause(self, temp_project):
        """Test pause method."""
        orchestrator = Orchestrator(temp_project)
        await orchestrator.memory.initialize()

        # Create initial state
        state = State(session_id="test-session")
        await orchestrator.memory.write_state(state)

        checkpoint_id = await orchestrator.pause()

        assert checkpoint_id is not None

    def test_parse_prompt(self, temp_project):
        """Test prompt parsing."""
        orchestrator = Orchestrator(temp_project)
        prompt = orchestrator._parse_prompt(temp_project / "prompt.md")

        assert prompt.project_name == "Test App"
        assert len(prompt.features) >= 1
        assert prompt.features[0].name == "test-feature"

    def test_parse_prompt_extracts_features(self, temp_project):
        """Test that prompt parsing extracts all features."""
        # Create a more complex prompt
        (temp_project / "prompt.md").write_text("""# Project: Complex App

## Overview

A complex application.

## Features

### 1. User Authentication

Login and registration system.

**Acceptance Criteria:**
- Users can register
- Users can login

### 2. Dashboard

Admin dashboard with metrics.

**Acceptance Criteria:**
- Shows user count
""")

        orchestrator = Orchestrator(temp_project)
        prompt = orchestrator._parse_prompt(temp_project / "prompt.md")

        assert len(prompt.features) == 2
        assert prompt.features[0].name == "user-authentication"
        assert prompt.features[1].name == "dashboard"

    def test_detect_test_framework_pytest(self, temp_project):
        """Test detecting pytest framework."""
        (temp_project / "pyproject.toml").write_text("[tool.pytest]")

        orchestrator = Orchestrator(temp_project)
        framework = orchestrator._detect_test_framework()

        assert framework == "pytest"

    def test_detect_test_framework_jest(self, temp_project):
        """Test detecting Jest framework."""
        (temp_project / "jest.config.js").write_text("module.exports = {}")

        orchestrator = Orchestrator(temp_project)
        framework = orchestrator._detect_test_framework()

        assert framework == "jest"

    def test_detect_e2e_framework_playwright(self, temp_project):
        """Test detecting Playwright framework."""
        (temp_project / "playwright.config.ts").write_text("export default {}")

        orchestrator = Orchestrator(temp_project)
        framework = orchestrator._detect_e2e_framework()

        assert framework == "playwright"

    def test_detect_e2e_framework_cypress(self, temp_project):
        """Test detecting Cypress framework."""
        (temp_project / "cypress.config.js").write_text("module.exports = {}")

        orchestrator = Orchestrator(temp_project)
        framework = orchestrator._detect_e2e_framework()

        assert framework == "cypress"


class TestOrchestratorEscalation:
    """Tests for Orchestrator escalation functionality."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            anvil_dir = project / ".anvil"
            anvil_dir.mkdir()
            (anvil_dir / "config").mkdir()
            (anvil_dir / "memory").mkdir()
            yield project

    @pytest.mark.asyncio
    async def test_escalate_headless_skip(self, temp_project):
        """Test escalation in headless mode with skip policy."""
        orchestrator = Orchestrator(temp_project, headless=True)

        # Override escalation config to skip
        orchestrator.config.escalation.on_blocked = "skip"

        request = EscalationRequest(
            reason=EscalationReason.BLOCKED,
            feature="test",
            phase="implementation",
            description="Test blocked",
        )

        response = await orchestrator.escalate(request)

        assert response.action == "skip"

    @pytest.mark.asyncio
    async def test_escalate_headless_fail(self, temp_project):
        """Test escalation in headless mode with fail policy."""
        orchestrator = Orchestrator(temp_project, headless=True)

        # Override escalation config to fail
        orchestrator.config.escalation.on_blocked = "fail"

        request = EscalationRequest(
            reason=EscalationReason.BLOCKED,
            feature="test",
            phase="implementation",
            description="Test blocked",
        )

        with pytest.raises(RuntimeError) as exc_info:
            await orchestrator.escalate(request)

        assert "headless mode" in str(exc_info.value).lower()

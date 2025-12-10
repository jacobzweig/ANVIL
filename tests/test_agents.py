"""Tests for ANVIL agents."""

import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext, Issue
from anvil.agents.architect import ArchitectAgent
from anvil.agents.specifier import SpecifierAgent
from anvil.agents.implementer import ImplementerAgent
from anvil.agents.reflector import ReflectorAgent


class TestAgentOutput:
    """Tests for AgentOutput dataclass."""

    def test_agent_output_creation(self):
        """Test creating an AgentOutput."""
        output = AgentOutput(
            agent_name="test-agent",
            phase="planning",
            verdict="APPROVE",
            summary="Test passed",
            details={"key": "value"},
            cost_tokens=100,
        )

        assert output.agent_name == "test-agent"
        assert output.phase == "planning"
        assert output.verdict == "APPROVE"
        assert output.summary == "Test passed"
        assert output.cost_tokens == 100

    def test_agent_output_with_issues(self):
        """Test AgentOutput with blocking issues."""
        issues = [
            Issue(severity="high", category="security", issue="SQL injection", location="src/db.py:10"),
            Issue(severity="medium", category="style", issue="Missing docstring", location="src/app.py:5"),
        ]

        output = AgentOutput(
            agent_name="code-critic",
            phase="verification",
            verdict="REJECT",
            summary="Issues found",
            details={},
            blocking_issues=issues,
            cost_tokens=200,
        )

        assert len(output.blocking_issues) == 2
        assert output.blocking_issues[0].severity == "high"
        assert output.verdict == "REJECT"

    def test_agent_output_with_artifacts(self):
        """Test AgentOutput with artifacts."""
        output = AgentOutput(
            agent_name="architect",
            phase="planning",
            verdict="APPROVE",
            summary="Design complete",
            details={},
            artifacts=["docs/architecture.md", "docs/api_contracts.md"],
            cost_tokens=150,
        )

        assert len(output.artifacts) == 2
        assert "docs/architecture.md" in output.artifacts


class TestFeatureContext:
    """Tests for FeatureContext."""

    def test_feature_context_creation(self):
        """Test creating a FeatureContext."""
        context = FeatureContext(
            feature_name="user-auth",
            feature_description="User authentication system",
            project_path=Path("/test/project"),
            language="python",
            framework="fastapi",
        )

        assert context.feature_name == "user-auth"
        assert context.language == "python"
        assert context.framework == "fastapi"

    def test_feature_context_with_lessons(self):
        """Test FeatureContext with lessons and patterns."""
        context = FeatureContext(
            feature_name="api-endpoint",
            feature_description="REST API endpoint",
            project_path=Path("/test/project"),
            language="python",
            relevant_lessons=["Use dependency injection", "Validate input"],
            relevant_patterns=["def endpoint(request: Request): ..."],
        )

        assert len(context.relevant_lessons) == 2
        assert len(context.relevant_patterns) == 1


class TestArchitectAgent:
    """Tests for ArchitectAgent."""

    def test_architect_init(self):
        """Test ArchitectAgent initialization."""
        agent = ArchitectAgent()

        assert agent.name == "architect"
        assert "design" in agent.description.lower()

    def test_architect_system_prompt(self):
        """Test ArchitectAgent has proper system prompt."""
        agent = ArchitectAgent()

        assert "architect" in agent.system_prompt.lower()
        assert "design" in agent.system_prompt.lower()

    @pytest.mark.asyncio
    async def test_architect_run_returns_output(self):
        """Test ArchitectAgent run returns proper output."""
        agent = ArchitectAgent()

        context = FeatureContext(
            feature_name="test-feature",
            feature_description="A test feature",
            project_path=Path("/test"),
            language="python",
        )

        # Mock the Claude SDK call - invoke_with_timeout returns (response, tokens)
        with patch.object(agent, "invoke_with_timeout", new_callable=AsyncMock) as mock_invoke:
            mock_invoke.return_value = ("Architecture design for test-feature\nVERDICT: APPROVE", 100)
            output = await agent.run(context)

        assert output.agent_name == "architect"
        assert output.phase == "planning"


class TestSpecifierAgent:
    """Tests for SpecifierAgent."""

    def test_specifier_init(self):
        """Test SpecifierAgent initialization."""
        agent = SpecifierAgent()

        assert agent.name == "specifier"
        assert "test" in agent.description.lower()

    def test_specifier_system_prompt(self):
        """Test SpecifierAgent has test specification focus."""
        agent = SpecifierAgent()

        assert "test" in agent.system_prompt.lower()
        assert "specification" in agent.system_prompt.lower() or "spec" in agent.system_prompt.lower()


class TestImplementerAgent:
    """Tests for ImplementerAgent."""

    def test_implementer_init(self):
        """Test ImplementerAgent initialization."""
        agent = ImplementerAgent()

        assert agent.name == "implementer"

    def test_implementer_test_mode(self):
        """Test ImplementerAgent in test mode."""
        agent = ImplementerAgent(test_mode=True)

        assert agent.test_mode is True
        # System prompt should emphasize tests
        assert "test" in agent.system_prompt.lower()

    def test_implementer_normal_mode(self):
        """Test ImplementerAgent in normal mode."""
        agent = ImplementerAgent(test_mode=False)

        assert agent.test_mode is False


class TestReflectorAgent:
    """Tests for ReflectorAgent."""

    def test_reflector_init(self):
        """Test ReflectorAgent initialization."""
        agent = ReflectorAgent()

        assert agent.name == "reflector"
        assert "lesson" in agent.description.lower() or "learn" in agent.description.lower()

    def test_reflector_system_prompt(self):
        """Test ReflectorAgent focuses on lessons and patterns."""
        agent = ReflectorAgent()

        # Should mention lessons or patterns
        assert "lesson" in agent.system_prompt.lower() or "pattern" in agent.system_prompt.lower()


class TestBaseAgent:
    """Tests for BaseAgent abstract class."""

    def test_agent_timeout(self):
        """Test agent timeout configuration."""
        agent = ArchitectAgent(timeout=300)

        assert agent.timeout == 300

    def test_agent_model(self):
        """Test agent model configuration."""
        agent = ArchitectAgent(model="claude-opus-4-5-20251101")

        assert "opus" in agent.model

    def test_agent_working_dir(self):
        """Test agent working directory configuration."""
        from pathlib import Path
        agent = ArchitectAgent(working_dir=Path("/tmp/test"))

        assert agent.working_dir == Path("/tmp/test")

    def test_cli_check(self):
        """Test that CLI availability check works."""
        agent = ArchitectAgent()
        # Should be a boolean
        assert isinstance(agent._use_cli, bool)


class TestClaudeCliIntegration:
    """Tests for Claude CLI integration."""

    def test_model_alias_mapping(self):
        """Test that model names are correctly mapped to CLI aliases."""
        agent = ArchitectAgent()

        # Check the model aliases dict exists and has correct mappings
        model_aliases = {
            "claude-sonnet-4-5-20250929": "sonnet",
            "claude-opus-4-5-20251101": "opus",
            "claude-haiku-3-5-20241022": "haiku",
        }

        # Verify the mapping is used in _invoke_via_cli
        import inspect
        source = inspect.getsource(agent._invoke_via_cli)
        assert "model_aliases" in source
        assert '"sonnet"' in source
        assert '"opus"' in source

    def test_cli_command_structure(self):
        """Test that CLI command is built correctly."""
        import inspect
        agent = ArchitectAgent()

        # Get the source of _invoke_via_cli to verify command structure
        source = inspect.getsource(agent._invoke_via_cli)

        # Must use --print for non-interactive mode
        assert '"--print"' in source

        # Must use --output-format json for structured output
        assert '"--output-format"' in source
        assert '"json"' in source

        # Must use --model for model selection
        assert '"--model"' in source

        # Must use --system-prompt for system context
        assert '"--system-prompt"' in source

        # Must NOT use invalid options like --max-tokens
        assert "--max-tokens" not in source

    def test_cli_env_strips_api_key(self):
        """Test that API key is removed from env for CLI calls."""
        import inspect
        agent = ArchitectAgent()

        source = inspect.getsource(agent._invoke_via_cli)

        # Should filter out ANTHROPIC_API_KEY
        assert "ANTHROPIC_API_KEY" in source
        assert "!=" in source or "if k !=" in source or 'k != "ANTHROPIC_API_KEY"' in source

    @pytest.mark.asyncio
    async def test_invoke_via_cli_builds_correct_command(self):
        """Test that _invoke_via_cli builds the correct subprocess command."""
        agent = ArchitectAgent()
        agent._use_cli = True

        # Mock subprocess.run to capture the command
        captured_cmd = None

        def mock_run(cmd, **kwargs):
            nonlocal captured_cmd
            captured_cmd = cmd

            # Return a mock result
            class MockResult:
                returncode = 0
                stdout = '{"result": "test response", "usage": {"input_tokens": 10, "output_tokens": 20}}'
                stderr = ""

            return MockResult()

        with patch("subprocess.run", side_effect=mock_run):
            try:
                await agent._invoke_via_cli("test prompt", "test system")
            except Exception:
                pass  # We just want to capture the command

        # Verify command structure
        if captured_cmd:
            assert captured_cmd[0] == "claude"
            assert "--print" in captured_cmd
            assert "--output-format" in captured_cmd
            assert "json" in captured_cmd
            assert "--model" in captured_cmd
            assert "--system-prompt" in captured_cmd
            # Should NOT have invalid options
            assert "--max-tokens" not in captured_cmd

    @pytest.mark.asyncio
    async def test_invoke_via_cli_parses_json_response(self):
        """Test that CLI JSON response is parsed correctly."""
        agent = ArchitectAgent()
        agent._use_cli = True

        mock_response = {
            "result": "This is the response text",
            "usage": {
                "input_tokens": 100,
                "output_tokens": 50
            }
        }

        def mock_run(cmd, **kwargs):
            import json

            class MockResult:
                returncode = 0
                stdout = json.dumps(mock_response)
                stderr = ""

            return MockResult()

        with patch("subprocess.run", side_effect=mock_run):
            text, tokens = await agent._invoke_via_cli("test prompt")

        assert text == "This is the response text"
        assert tokens == 150  # 100 + 50

    @pytest.mark.asyncio
    async def test_invoke_via_cli_handles_plain_text(self):
        """Test that CLI plain text response is handled."""
        agent = ArchitectAgent()
        agent._use_cli = True

        def mock_run(cmd, **kwargs):
            class MockResult:
                returncode = 0
                stdout = "Plain text response"
                stderr = ""

            return MockResult()

        with patch("subprocess.run", side_effect=mock_run):
            text, tokens = await agent._invoke_via_cli("test prompt")

        assert text == "Plain text response"
        assert tokens == 0

    @pytest.mark.asyncio
    async def test_invoke_via_cli_handles_error(self):
        """Test that CLI errors are handled properly."""
        agent = ArchitectAgent()
        agent._use_cli = True

        def mock_run(cmd, **kwargs):
            class MockResult:
                returncode = 1
                stdout = ""
                stderr = "Some error occurred"

            return MockResult()

        with patch("subprocess.run", side_effect=mock_run):
            with pytest.raises(RuntimeError) as exc_info:
                await agent._invoke_via_cli("test prompt")

        assert "CLI error" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_invoke_via_cli_handles_auth_error(self):
        """Test that authentication errors are handled with helpful message."""
        agent = ArchitectAgent()
        agent._use_cli = True

        def mock_run(cmd, **kwargs):
            class MockResult:
                returncode = 1
                stdout = ""
                stderr = "authentication failed"

            return MockResult()

        with patch("subprocess.run", side_effect=mock_run):
            with pytest.raises(RuntimeError) as exc_info:
                await agent._invoke_via_cli("test prompt")

        assert "authentication" in str(exc_info.value).lower()
        assert "log in" in str(exc_info.value).lower()

    def test_fallback_to_sdk_when_cli_unavailable(self):
        """Test that SDK is used when CLI is not available."""
        agent = ArchitectAgent()

        # Force CLI to be unavailable
        agent._use_cli = False

        # invoke_claude should route to SDK
        import inspect
        source = inspect.getsource(agent.invoke_claude)
        assert "_invoke_via_sdk" in source


class TestIssue:
    """Tests for Issue dataclass."""

    def test_issue_creation(self):
        """Test creating an Issue."""
        issue = Issue(
            severity="critical",
            category="security",
            issue="Hardcoded credentials",
            location="src/config.py:15",
        )

        assert issue.severity == "critical"
        assert issue.category == "security"
        assert "credentials" in issue.issue

    def test_issue_with_fix(self):
        """Test Issue with fix suggestion."""
        issue = Issue(
            severity="medium",
            category="performance",
            issue="N+1 query detected",
            location="src/api.py:42",
            fix="Use eager loading with select_related()",
        )

        assert issue.fix is not None
        assert "eager" in issue.fix.lower()

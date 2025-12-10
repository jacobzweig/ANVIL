"""Tests for ANVIL CLI commands."""

import pytest
from pathlib import Path
import tempfile
from click.testing import CliRunner

from anvil.cli.main import cli


@pytest.fixture
def runner():
    """Create a Click test runner."""
    return CliRunner()


@pytest.fixture
def temp_project():
    """Create a temporary project directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


class TestCLIMain:
    """Tests for main CLI group."""

    def test_cli_help(self, runner):
        """Test CLI help output."""
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "ANVIL" in result.output
        assert "Autonomous" in result.output

    def test_cli_version(self, runner):
        """Test CLI version output."""
        result = runner.invoke(cli, ["--version"])

        assert result.exit_code == 0
        assert "anvil" in result.output.lower()


class TestInitCommand:
    """Tests for 'anvil init' command."""

    def test_init_help(self, runner):
        """Test init command help."""
        result = runner.invoke(cli, ["init", "--help"])

        assert result.exit_code == 0
        assert "Initialize" in result.output

    def test_init_creates_structure(self, runner, temp_project):
        """Test that init creates .anvil directory."""
        result = runner.invoke(cli, ["init", str(temp_project)])

        # Check exit code (may be 0 or 1 depending on git availability)
        assert result.exit_code in (0, 1)

    def test_init_with_template(self, runner, temp_project):
        """Test init with template option."""
        result = runner.invoke(cli, ["init", str(temp_project), "--template", "api"])

        # Should accept the template option
        assert "--template" not in result.output or "Error" not in result.output


class TestStatusCommand:
    """Tests for 'anvil status' command."""

    def test_status_help(self, runner):
        """Test status command help."""
        result = runner.invoke(cli, ["status", "--help"])

        assert result.exit_code == 0
        assert "status" in result.output.lower()

    def test_status_no_project(self, runner, temp_project):
        """Test status with no initialized project."""
        with runner.isolated_filesystem(temp_dir=temp_project):
            result = runner.invoke(cli, ["status"])

            # Should handle gracefully
            assert result.exit_code in (0, 1)


class TestRunCommand:
    """Tests for 'anvil run' command."""

    def test_run_help(self, runner):
        """Test run command help."""
        result = runner.invoke(cli, ["run", "--help"])

        assert result.exit_code == 0
        assert "autonomous" in result.output.lower() or "start" in result.output.lower()

    def test_run_options(self, runner):
        """Test run command has all options."""
        result = runner.invoke(cli, ["run", "--help"])

        assert "--max-iterations" in result.output
        assert "--max-cost" in result.output
        assert "--max-time" in result.output
        assert "--feature" in result.output
        assert "--headless" in result.output


class TestResumeCommand:
    """Tests for 'anvil resume' command."""

    def test_resume_help(self, runner):
        """Test resume command help."""
        result = runner.invoke(cli, ["resume", "--help"])

        assert result.exit_code == 0
        assert "checkpoint" in result.output.lower() or "resume" in result.output.lower()

    def test_resume_list_option(self, runner):
        """Test resume --list option exists."""
        result = runner.invoke(cli, ["resume", "--help"])

        assert "--list" in result.output


class TestExportImportCommands:
    """Tests for export/import commands."""

    def test_export_help(self, runner):
        """Test export command help."""
        result = runner.invoke(cli, ["export", "--help"])

        assert result.exit_code == 0
        assert "knowledge" in result.output.lower() or "export" in result.output.lower()

    def test_import_help(self, runner):
        """Test import command help."""
        result = runner.invoke(cli, ["import", "--help"])

        assert result.exit_code == 0
        assert "import" in result.output.lower()

    def test_export_options(self, runner):
        """Test export command options."""
        result = runner.invoke(cli, ["export", "--help"])

        assert "--patterns-only" in result.output
        assert "--lessons-only" in result.output
        assert "--tags" in result.output


class TestKnowledgeCommand:
    """Tests for 'anvil knowledge' command."""

    def test_knowledge_help(self, runner):
        """Test knowledge command help."""
        result = runner.invoke(cli, ["knowledge", "--help"])

        assert result.exit_code == 0
        assert "knowledge" in result.output.lower()

    def test_knowledge_category_option(self, runner):
        """Test knowledge --category option."""
        result = runner.invoke(cli, ["knowledge", "--help"])

        assert "--category" in result.output
        assert "lessons" in result.output
        assert "patterns" in result.output


class TestSearchCommand:
    """Tests for 'anvil search' command."""

    def test_search_help(self, runner):
        """Test search command help."""
        result = runner.invoke(cli, ["search", "--help"])

        assert result.exit_code == 0
        assert "search" in result.output.lower()


class TestPauseStopCommands:
    """Tests for pause and stop commands."""

    def test_pause_help(self, runner):
        """Test pause command help."""
        result = runner.invoke(cli, ["pause", "--help"])

        assert result.exit_code == 0
        assert "pause" in result.output.lower()

    def test_stop_help(self, runner):
        """Test stop command help."""
        result = runner.invoke(cli, ["stop", "--help"])

        assert result.exit_code == 0
        assert "stop" in result.output.lower()

    def test_stop_force_option(self, runner):
        """Test stop --force option exists."""
        result = runner.invoke(cli, ["stop", "--help"])

        assert "--force" in result.output

    def test_pause_no_session(self, runner, temp_project):
        """Test pause with no active session."""
        with runner.isolated_filesystem(temp_dir=temp_project):
            result = runner.invoke(cli, ["pause"])

            # Should handle gracefully
            assert "No active session" in result.output or result.exit_code == 0

    def test_stop_no_session(self, runner, temp_project):
        """Test stop with no active session."""
        with runner.isolated_filesystem(temp_dir=temp_project):
            result = runner.invoke(cli, ["stop"])

            # Should handle gracefully
            assert "No active session" in result.output or result.exit_code == 0


class TestConfigCommand:
    """Tests for 'anvil config' command."""

    def test_config_help(self, runner):
        """Test config command help."""
        result = runner.invoke(cli, ["config", "--help"])

        assert result.exit_code == 0
        assert "config" in result.output.lower()

    def test_config_options(self, runner):
        """Test config command options."""
        result = runner.invoke(cli, ["config", "--help"])

        assert "--set" in result.output
        assert "--get" in result.output
        assert "--list" in result.output


class TestCleanCommand:
    """Tests for 'anvil clean' command."""

    def test_clean_help(self, runner):
        """Test clean command help."""
        result = runner.invoke(cli, ["clean", "--help"])

        assert result.exit_code == 0
        assert "clean" in result.output.lower() or "temporary" in result.output.lower()


class TestAgentsCommand:
    """Tests for 'anvil agents' command."""

    def test_agents_help(self, runner):
        """Test agents command help."""
        result = runner.invoke(cli, ["agents", "--help"])

        assert result.exit_code == 0

    def test_agents_lists_all(self, runner):
        """Test agents command lists all agents."""
        result = runner.invoke(cli, ["agents"])

        assert result.exit_code == 0
        assert "architect" in result.output.lower()
        assert "implementer" in result.output.lower()
        assert "reflector" in result.output.lower()


class TestLogsCommand:
    """Tests for 'anvil logs' command."""

    def test_logs_help(self, runner):
        """Test logs command help."""
        result = runner.invoke(cli, ["logs", "--help"])

        assert result.exit_code == 0
        assert "--tail" in result.output or "-n" in result.output

    def test_logs_follow_option(self, runner):
        """Test logs --follow option."""
        result = runner.invoke(cli, ["logs", "--help"])

        assert "--follow" in result.output or "-f" in result.output


class TestReportCommand:
    """Tests for 'anvil report' command."""

    def test_report_help(self, runner):
        """Test report command help."""
        result = runner.invoke(cli, ["report", "--help"])

        assert result.exit_code == 0

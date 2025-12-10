"""Tests for configuration system."""

import pytest
from pathlib import Path
import tempfile
import yaml

from anvil.config.schema import AnvilConfig, LimitsConfig, QualityConfig
from anvil.config.loader import ConfigLoader, load_config
from anvil.config.defaults import get_defaults


class TestAnvilConfig:
    """Tests for AnvilConfig schema."""

    def test_default_config(self):
        """Test default configuration values."""
        config = AnvilConfig()

        assert config.version == "1.0"
        assert config.limits.max_iterations == 100
        assert config.limits.max_cost_usd == 50.0
        assert config.quality.mutation_score_threshold == 0.80
        assert config.git.auto_commit is True

    def test_get_agent_model(self):
        """Test agent model selection."""
        config = AnvilConfig()

        # Default model for regular agents
        assert "sonnet" in config.get_agent_model("architect")
        assert "sonnet" in config.get_agent_model("implementer")

        # Critic model for critic agents
        assert "opus" in config.get_agent_model("test_critic")
        assert "opus" in config.get_agent_model("code_critic")
        assert "opus" in config.get_agent_model("devil_advocate")

    def test_get_agent_timeout(self):
        """Test agent timeout values."""
        config = AnvilConfig()

        assert config.get_agent_timeout("architect") == 180
        assert config.get_agent_timeout("test_critic") == 240
        assert config.get_agent_timeout("devil_advocate") == 300
        assert config.get_agent_timeout("reflector") == 120


class TestConfigLoader:
    """Tests for ConfigLoader."""

    def test_load_defaults(self):
        """Test loading default configuration."""
        with tempfile.TemporaryDirectory() as tmpdir:
            loader = ConfigLoader(Path(tmpdir))
            config = loader.load()

            assert isinstance(config, AnvilConfig)
            assert config.limits.max_iterations == 100

    def test_load_project_config(self):
        """Test loading project configuration."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project_path = Path(tmpdir)

            # Create a project config
            config_content = {
                "version": "1.0",
                "limits": {
                    "max_iterations": 50,
                    "max_cost_usd": 25.0,
                },
            }

            config_file = project_path / "anvil.yaml"
            with open(config_file, "w") as f:
                yaml.dump(config_content, f)

            loader = ConfigLoader(project_path)
            config = loader.load()

            assert config.limits.max_iterations == 50
            assert config.limits.max_cost_usd == 25.0
            # Other defaults should still apply
            assert config.quality.mutation_score_threshold == 0.80

    def test_deep_merge(self):
        """Test deep merging of configurations."""
        loader = ConfigLoader(Path("."))

        base = {"a": {"b": 1, "c": 2}, "d": 3}
        override = {"a": {"b": 10}, "e": 5}

        result = loader._deep_merge(base, override)

        assert result["a"]["b"] == 10
        assert result["a"]["c"] == 2
        assert result["d"] == 3
        assert result["e"] == 5


class TestGetDefaults:
    """Tests for default configuration."""

    def test_get_defaults(self):
        """Test getting default configuration."""
        defaults = get_defaults()

        assert isinstance(defaults, AnvilConfig)
        assert defaults.version == "1.0"

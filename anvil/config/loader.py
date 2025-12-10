"""Configuration loading and merging."""

from pathlib import Path
from typing import Optional, Any
import yaml

from anvil.config.schema import AnvilConfig


class ConfigLoader:
    """Loads and merges configuration from multiple sources."""

    def __init__(self, project_path: Optional[Path] = None):
        self.project_path = project_path or Path.cwd()
        self._config: Optional[AnvilConfig] = None

    def load(self, config_override: Optional[Path] = None) -> AnvilConfig:
        """Load configuration from all sources and merge.

        Priority (highest to lowest):
        1. CLI arguments (passed as config_override)
        2. Project config (.anvil/config/anvil.yaml or ./anvil.yaml)
        3. User config (~/.config/anvil/anvil.yaml)
        4. Default values
        """
        # Start with defaults
        config_dict: dict[str, Any] = {}

        # Load user-level config
        user_config_path = Path.home() / ".config" / "anvil" / "anvil.yaml"
        if user_config_path.exists():
            user_config = self._load_yaml(user_config_path)
            config_dict = self._deep_merge(config_dict, user_config)

        # Load project-level config
        project_config_paths = [
            self.project_path / ".anvil" / "config" / "anvil.yaml",
            self.project_path / "anvil.yaml",
        ]
        for path in project_config_paths:
            if path.exists():
                project_config = self._load_yaml(path)
                config_dict = self._deep_merge(config_dict, project_config)
                break

        # Load override config if specified
        if config_override and config_override.exists():
            override_config = self._load_yaml(config_override)
            config_dict = self._deep_merge(config_dict, override_config)

        # Create and validate config
        self._config = AnvilConfig(**config_dict)
        return self._config

    def _load_yaml(self, path: Path) -> dict[str, Any]:
        """Load a YAML configuration file."""
        with open(path) as f:
            return yaml.safe_load(f) or {}

    def _deep_merge(
        self, base: dict[str, Any], override: dict[str, Any]
    ) -> dict[str, Any]:
        """Deep merge two dictionaries."""
        result = base.copy()
        for key, value in override.items():
            if (
                key in result
                and isinstance(result[key], dict)
                and isinstance(value, dict)
            ):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    @property
    def config(self) -> AnvilConfig:
        """Get the loaded configuration."""
        if self._config is None:
            return self.load()
        return self._config


def load_config(
    project_path: Optional[Path] = None,
    config_override: Optional[Path] = None,
) -> AnvilConfig:
    """Convenience function to load configuration."""
    loader = ConfigLoader(project_path)
    return loader.load(config_override)

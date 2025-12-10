"""Init command - Initialize ANVIL in a directory."""

from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel

from anvil.config.defaults import DEFAULT_CONFIG_YAML, DEFAULT_PROMPT_MD
from anvil.memory.store import MemoryStore
from anvil.git.manager import GitManager
from anvil.config.schema import GitConfig


console = Console()


async def init_command(
    directory: Path,
    template: Optional[str] = None,
    language: Optional[str] = None,
    no_git: bool = False,
    force: bool = False,
    verbose: bool = False,
) -> None:
    """Initialize ANVIL in a directory.

    Args:
        directory: Target directory.
        template: Project template to use.
        language: Primary programming language.
        no_git: Don't initialize git repository.
        force: Overwrite existing .anvil directory.
        verbose: Verbose output.
    """
    directory = directory.resolve()

    # Check if directory exists
    if not directory.exists():
        directory.mkdir(parents=True)
        console.print(f"[green]Created directory: {directory}[/green]")

    # Check for existing .anvil
    anvil_path = directory / ".anvil"
    if anvil_path.exists() and not force:
        console.print(
            "[red]Error: .anvil directory already exists. Use --force to overwrite.[/red]"
        )
        return

    # Detect language if not specified
    if not language:
        language = _detect_language(directory)
        if verbose:
            console.print(f"[dim]Detected language: {language}[/dim]")

    # Detect framework
    framework = _detect_framework(directory, language)
    if verbose and framework:
        console.print(f"[dim]Detected framework: {framework}[/dim]")

    # Initialize memory store (creates directory structure)
    console.print("[blue]Initializing ANVIL...[/blue]")
    memory = MemoryStore(directory)
    await memory.initialize()

    # Create anvil.yaml
    config_path = directory / "anvil.yaml"
    if not config_path.exists():
        config_content = DEFAULT_CONFIG_YAML
        # Update with detected values
        config_content = config_content.replace(
            'language: "python"',
            f'language: "{language}"',
        )
        if framework:
            config_content = config_content.replace(
                "framework: null",
                f'framework: "{framework}"',
            )

        with open(config_path, "w") as f:
            f.write(config_content)
        console.print("[green]Created anvil.yaml[/green]")

    # Create prompt.md if it doesn't exist
    prompt_path = directory / "prompt.md"
    if not prompt_path.exists():
        project_name = directory.name.replace("-", " ").replace("_", " ").title()
        prompt_content = DEFAULT_PROMPT_MD.format(
            project_name=project_name,
            language=language,
            framework=framework or "(none)",
        )
        with open(prompt_path, "w") as f:
            f.write(prompt_content)
        console.print("[green]Created prompt.md[/green]")

    # Initialize git
    if not no_git:
        git_config = GitConfig()
        git_manager = GitManager(directory, git_config)
        await git_manager.initialize()
        console.print("[green]Initialized git repository[/green]")

    # Show success message
    console.print()
    console.print(Panel(
        f"[green]ANVIL initialized in {directory}[/green]\n\n"
        "Next steps:\n"
        "1. Edit [cyan]prompt.md[/cyan] with your project requirements\n"
        "2. Optionally customize [cyan]anvil.yaml[/cyan]\n"
        "3. Run [cyan]anvil run[/cyan] to start development",
        title="🔨 ANVIL Ready",
    ))


def _detect_language(directory: Path) -> str:
    """Detect the primary programming language."""
    # Check for common language indicators
    indicators = {
        "python": [
            "pyproject.toml",
            "setup.py",
            "requirements.txt",
            "Pipfile",
            "*.py",
        ],
        "typescript": [
            "tsconfig.json",
            "*.ts",
            "*.tsx",
        ],
        "javascript": [
            "package.json",
            "*.js",
            "*.jsx",
        ],
        "go": [
            "go.mod",
            "go.sum",
            "*.go",
        ],
        "rust": [
            "Cargo.toml",
            "*.rs",
        ],
        "java": [
            "pom.xml",
            "build.gradle",
            "*.java",
        ],
    }

    for lang, patterns in indicators.items():
        for pattern in patterns:
            if "*" in pattern:
                if list(directory.glob(pattern)):
                    return lang
            elif (directory / pattern).exists():
                return lang

    return "python"  # Default


def _detect_framework(directory: Path, language: str) -> Optional[str]:
    """Detect the framework being used."""
    if language == "python":
        # Check for Python frameworks
        requirements_files = [
            directory / "requirements.txt",
            directory / "pyproject.toml",
            directory / "setup.py",
        ]

        for req_file in requirements_files:
            if req_file.exists():
                content = req_file.read_text().lower()
                if "fastapi" in content:
                    return "fastapi"
                if "django" in content:
                    return "django"
                if "flask" in content:
                    return "flask"

    elif language in ("typescript", "javascript"):
        package_json = directory / "package.json"
        if package_json.exists():
            content = package_json.read_text().lower()
            if "react" in content:
                return "react"
            if "vue" in content:
                return "vue"
            if "angular" in content:
                return "angular"
            if "next" in content:
                return "next.js"
            if "express" in content:
                return "express"

    elif language == "go":
        go_mod = directory / "go.mod"
        if go_mod.exists():
            content = go_mod.read_text().lower()
            if "gin" in content:
                return "gin"
            if "echo" in content:
                return "echo"
            if "fiber" in content:
                return "fiber"

    return None

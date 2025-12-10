"""ANVIL CLI - Main entry point."""

import asyncio
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from anvil import __version__
from anvil.cli.commands.init import init_command
from anvil.cli.commands.run import run_command
from anvil.cli.commands.resume import resume_command
from anvil.cli.commands.status import status_command
from anvil.cli.commands.export import export_command
from anvil.cli.commands.knowledge import (
    export_knowledge as export_knowledge_cmd,
    import_knowledge as import_knowledge_cmd,
    list_knowledge as list_knowledge_cmd,
    search_knowledge as search_knowledge_cmd,
)


console = Console()


@click.group()
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
@click.option("-q", "--quiet", is_flag=True, help="Minimal output")
@click.option("--debug", is_flag=True, help="Debug mode (very verbose)")
@click.option("--config", type=click.Path(exists=True), help="Use specific config file")
@click.version_option(version=__version__, prog_name="anvil")
@click.pass_context
def cli(ctx: click.Context, verbose: bool, quiet: bool, debug: bool, config: Optional[str]) -> None:
    """ANVIL - Autonomous Networked Verification & Iterative Learning

    A self-improving agentic development system for autonomous software development.
    """
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose
    ctx.obj["quiet"] = quiet
    ctx.obj["debug"] = debug
    ctx.obj["config"] = config


@cli.command()
@click.argument("directory", default=".", type=click.Path())
@click.option("--template", type=click.Choice(["web", "api", "cli", "library"]), help="Project template")
@click.option("--language", help="Primary language (auto-detected if not specified)")
@click.option("--no-git", is_flag=True, help="Don't initialize git repository")
@click.option("--force", is_flag=True, help="Overwrite existing .anvil directory")
@click.pass_context
def init(
    ctx: click.Context,
    directory: str,
    template: Optional[str],
    language: Optional[str],
    no_git: bool,
    force: bool,
) -> None:
    """Initialize ANVIL in a directory."""
    asyncio.run(init_command(
        directory=Path(directory),
        template=template,
        language=language,
        no_git=no_git,
        force=force,
        verbose=ctx.obj.get("verbose", False),
    ))


@cli.command()
@click.argument("prompt-file", default="./prompt.md", type=click.Path(exists=True))
@click.option("--max-iterations", type=int, help="Maximum iterations")
@click.option("--max-cost", type=float, help="Maximum API cost in USD")
@click.option("--max-time", type=int, help="Maximum runtime in minutes")
@click.option("--feature", help="Run single feature only")
@click.option("--phase", help="Start from specific phase")
@click.option("--headless", is_flag=True, help="No interactive prompts")
@click.option("--no-commit", is_flag=True, help="Don't auto-commit to git")
@click.option("--fresh", is_flag=True, help="Clear previous state and start fresh")
@click.pass_context
def run(
    ctx: click.Context,
    prompt_file: str,
    max_iterations: Optional[int],
    max_cost: Optional[float],
    max_time: Optional[int],
    feature: Optional[str],
    phase: Optional[str],
    headless: bool,
    no_commit: bool,
    fresh: bool,
) -> None:
    """Start autonomous development."""
    asyncio.run(run_command(
        prompt_file=Path(prompt_file),
        max_iterations=max_iterations,
        max_cost=max_cost,
        max_time=max_time,
        feature=feature,
        phase=phase,
        headless=headless,
        no_commit=no_commit,
        config_override=Path(ctx.obj["config"]) if ctx.obj.get("config") else None,
        verbose=ctx.obj.get("verbose", False),
        fresh=fresh,
    ))


@cli.command()
@click.argument("session-id", required=False)
@click.option("--list", "list_checkpoints", is_flag=True, help="List available checkpoints")
@click.pass_context
def resume(
    ctx: click.Context,
    session_id: Optional[str],
    list_checkpoints: bool,
) -> None:
    """Resume from a saved checkpoint."""
    asyncio.run(resume_command(
        session_id=session_id,
        list_checkpoints=list_checkpoints,
        verbose=ctx.obj.get("verbose", False),
    ))


@cli.command()
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
@click.option("--features", is_flag=True, help="Show feature breakdown")
@click.option("--agents", is_flag=True, help="Show agent activity")
@click.option("--costs", is_flag=True, help="Show cost breakdown")
@click.pass_context
def status(
    ctx: click.Context,
    as_json: bool,
    features: bool,
    agents: bool,
    costs: bool,
) -> None:
    """Show current project status."""
    asyncio.run(status_command(
        as_json=as_json,
        show_features=features,
        show_agents=agents,
        show_costs=costs,
        verbose=ctx.obj.get("verbose", False),
    ))


@cli.command("export")
@click.argument("output-file", type=click.Path())
@click.option("--include-state", is_flag=True, help="Include current project state")
@click.option("--patterns-only", is_flag=True, help="Export only code patterns")
@click.option("--lessons-only", is_flag=True, help="Export only lessons learned")
@click.option("--failures-only", is_flag=True, help="Export only failure records")
@click.option("--tags", multiple=True, help="Filter by tags")
@click.option("--language", help="Filter by language")
@click.pass_context
def export_knowledge(
    ctx: click.Context,
    output_file: str,
    include_state: bool,
    patterns_only: bool,
    lessons_only: bool,
    failures_only: bool,
    tags: tuple,
    language: Optional[str],
) -> None:
    """Export knowledge base for sharing."""
    asyncio.run(export_knowledge_cmd(
        output_file=Path(output_file),
        include_state=include_state,
        patterns_only=patterns_only,
        lessons_only=lessons_only,
        failures_only=failures_only,
        tags=list(tags) if tags else None,
        language=language,
        verbose=ctx.obj.get("verbose", False),
    ))


@cli.command("import")
@click.argument("input-file", type=click.Path(exists=True))
@click.option("--no-merge", is_flag=True, help="Replace instead of merge")
@click.option("--patterns-only", is_flag=True, help="Import only patterns")
@click.option("--lessons-only", is_flag=True, help="Import only lessons")
@click.option("--dry-run", is_flag=True, help="Preview without importing")
@click.pass_context
def import_knowledge(
    ctx: click.Context,
    input_file: str,
    no_merge: bool,
    patterns_only: bool,
    lessons_only: bool,
    dry_run: bool,
) -> None:
    """Import knowledge from an exported file."""
    asyncio.run(import_knowledge_cmd(
        input_file=Path(input_file),
        merge=not no_merge,
        patterns_only=patterns_only,
        lessons_only=lessons_only,
        dry_run=dry_run,
        verbose=ctx.obj.get("verbose", False),
    ))


@cli.command("knowledge")
@click.option("--category", type=click.Choice(["lessons", "patterns", "failures"]), help="Filter by category")
@click.option("--tags", multiple=True, help="Filter by tags")
@click.option("--language", help="Filter by language")
@click.option("--limit", default=20, help="Maximum items to show")
@click.pass_context
def list_knowledge(
    ctx: click.Context,
    category: Optional[str],
    tags: tuple,
    language: Optional[str],
    limit: int,
) -> None:
    """List knowledge base contents."""
    asyncio.run(list_knowledge_cmd(
        category=category,
        tags=list(tags) if tags else None,
        language=language,
        limit=limit,
        verbose=ctx.obj.get("verbose", False),
    ))


@cli.command("search")
@click.argument("query")
@click.option("--category", type=click.Choice(["lessons", "patterns", "failures"]), help="Filter by category")
@click.option("--limit", default=10, help="Maximum results")
@click.pass_context
def search_knowledge(
    ctx: click.Context,
    query: str,
    category: Optional[str],
    limit: int,
) -> None:
    """Search knowledge base."""
    asyncio.run(search_knowledge_cmd(
        query=query,
        category=category,
        limit=limit,
    ))


@cli.command()
@click.pass_context
def pause(ctx: click.Context) -> None:
    """Gracefully pause execution and save checkpoint."""
    project_path = Path.cwd()
    state_file = project_path / ".anvil" / "memory" / "state" / "current.yaml"

    if not state_file.exists():
        console.print("[yellow]No active session to pause[/yellow]")
        return

    # Set pause flag in state file
    import yaml

    with open(state_file) as f:
        state = yaml.safe_load(f) or {}

    state["stop_requested"] = True
    state["paused"] = True

    with open(state_file, "w") as f:
        yaml.dump(state, f, default_flow_style=False)

    console.print("[green]Pause signal sent. Session will pause at next checkpoint.[/green]")
    console.print("[dim]Use 'anvil resume' to continue.[/dim]")


@cli.command()
@click.option("--force", is_flag=True, help="Force immediate stop without checkpoint")
@click.pass_context
def stop(ctx: click.Context, force: bool) -> None:
    """Stop execution and save checkpoint."""
    project_path = Path.cwd()
    state_file = project_path / ".anvil" / "memory" / "state" / "current.yaml"

    if not state_file.exists():
        console.print("[yellow]No active session to stop[/yellow]")
        return

    import yaml

    with open(state_file) as f:
        state = yaml.safe_load(f) or {}

    state["stop_requested"] = True

    if force:
        state["current_phase"] = "stopped"
        console.print("[yellow]Force stop signal sent. Session marked as stopped.[/yellow]")
    else:
        console.print("[green]Stop signal sent. Session will stop at next safe point.[/green]")

    with open(state_file, "w") as f:
        yaml.dump(state, f, default_flow_style=False)

    console.print("[dim]Use 'anvil resume' to continue from last checkpoint.[/dim]")


@cli.command()
@click.option("--set", "set_value", nargs=2, multiple=True, help="Set config value (key value)")
@click.option("--get", "get_key", help="Get config value")
@click.option("--list", "list_all", is_flag=True, help="List all config values")
@click.pass_context
def config(ctx: click.Context, set_value: tuple, get_key: Optional[str], list_all: bool) -> None:
    """Manage configuration."""
    from anvil.config.loader import load_config
    import yaml

    project_path = Path.cwd()
    config_file = project_path / ".anvil" / "config" / "anvil.yaml"

    if list_all:
        if config_file.exists():
            with open(config_file) as f:
                config_data = yaml.safe_load(f) or {}
            console.print(Panel(yaml.dump(config_data, default_flow_style=False), title="Configuration"))
        else:
            console.print("[yellow]No configuration file found. Using defaults.[/yellow]")
        return

    if get_key:
        try:
            cfg = load_config(project_path)
            # Navigate nested keys (e.g., "limits.max_iterations")
            value = cfg
            for key in get_key.split("."):
                if hasattr(value, key):
                    value = getattr(value, key)
                else:
                    console.print(f"[red]Key not found: {get_key}[/red]")
                    return
            console.print(f"{get_key} = {value}")
        except Exception as e:
            console.print(f"[red]Error loading config: {e}[/red]")
        return

    if set_value:
        if not config_file.exists():
            console.print("[yellow]Creating new configuration file[/yellow]")
            config_file.parent.mkdir(parents=True, exist_ok=True)
            config_data = {}
        else:
            with open(config_file) as f:
                config_data = yaml.safe_load(f) or {}

        for key, value in set_value:
            # Parse value type
            if value.lower() == "true":
                value = True
            elif value.lower() == "false":
                value = False
            elif value.isdigit():
                value = int(value)
            else:
                try:
                    value = float(value)
                except ValueError:
                    pass  # Keep as string

            # Navigate and set nested keys
            keys = key.split(".")
            current = config_data
            for k in keys[:-1]:
                if k not in current:
                    current[k] = {}
                current = current[k]
            current[keys[-1]] = value
            console.print(f"[green]Set {key} = {value}[/green]")

        with open(config_file, "w") as f:
            yaml.dump(config_data, f, default_flow_style=False)
        return

    # No arguments - show help
    console.print("Usage: anvil config [OPTIONS]")
    console.print("  --list        List all configuration values")
    console.print("  --get KEY     Get a specific value (e.g., --get limits.max_iterations)")
    console.print("  --set KEY VAL Set a value (e.g., --set limits.max_iterations 200)")


@cli.command()
@click.pass_context
def clean(ctx: click.Context) -> None:
    """Clean temporary files."""
    project_path = Path.cwd()
    temp_path = project_path / ".anvil" / "temp"

    if temp_path.exists():
        import shutil
        shutil.rmtree(temp_path)
        temp_path.mkdir()
        console.print("[green]Cleaned temporary files[/green]")
    else:
        console.print("[yellow]No temporary files to clean[/yellow]")


@cli.command()
@click.pass_context
def agents(ctx: click.Context) -> None:
    """List available agents."""
    table = Table(title="ANVIL Agents")
    table.add_column("Name", style="cyan")
    table.add_column("Description")
    table.add_column("Model")

    agent_info = [
        ("architect", "Designs system architecture", "claude-sonnet-4-5-20250929"),
        ("specifier", "Creates test specifications", "claude-sonnet-4-5-20250929"),
        ("implementer", "Writes implementation code", "claude-sonnet-4-5-20250929"),
        ("test-critic", "Reviews test specifications", "claude-opus-4-5-20251101"),
        ("code-critic", "Reviews implementation code", "claude-opus-4-5-20251101"),
        ("devil-advocate", "Adversarial testing", "claude-opus-4-5-20251101"),
        ("reflector", "Extracts lessons learned", "claude-sonnet-4-5-20250929"),
    ]

    for name, desc, model in agent_info:
        table.add_row(name, desc, model)

    console.print(table)


@cli.command()
@click.option("--tail", "-n", default=50, help="Number of lines to show")
@click.option("--follow", "-f", is_flag=True, help="Follow log output")
@click.pass_context
def logs(ctx: click.Context, tail: int, follow: bool) -> None:
    """View execution logs."""
    project_path = Path.cwd()
    logs_path = project_path / ".anvil" / "logs"

    if not logs_path.exists():
        console.print("[yellow]No logs found[/yellow]")
        return

    # Find the most recent log file
    log_files = list(logs_path.glob("session_*.log"))
    if not log_files:
        console.print("[yellow]No session logs found[/yellow]")
        return

    latest_log = max(log_files, key=lambda f: f.stat().st_mtime)
    console.print(f"[dim]Showing {latest_log.name}[/dim]\n")

    with open(latest_log) as f:
        lines = f.readlines()
        for line in lines[-tail:]:
            console.print(line.rstrip())


@cli.command()
@click.pass_context
def report(ctx: click.Context) -> None:
    """Generate summary report."""
    project_path = Path.cwd()
    reports_path = project_path / ".anvil" / "reports"

    console.print(Panel(
        "[yellow]Report generation not yet implemented[/yellow]\n\n"
        "Reports will be generated automatically after each session.",
        title="ANVIL Report",
    ))


def main() -> None:
    """Main entry point."""
    cli(obj={})


if __name__ == "__main__":
    main()

"""Run command - Start autonomous development."""

from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.table import Table

from anvil.config.loader import load_config
from anvil.core.orchestrator import Orchestrator


console = Console()


async def run_command(
    prompt_file: Path,
    max_iterations: Optional[int] = None,
    max_cost: Optional[float] = None,
    max_time: Optional[int] = None,
    feature: Optional[str] = None,
    phase: Optional[str] = None,
    headless: bool = False,
    no_commit: bool = False,
    config_override: Optional[Path] = None,
    verbose: bool = False,
    fresh: bool = False,
) -> None:
    """Start autonomous development.

    Args:
        prompt_file: Path to the prompt.md file.
        max_iterations: Maximum iterations override.
        max_cost: Maximum cost override.
        max_time: Maximum time override.
        feature: Single feature to run.
        phase: Start from specific phase.
        headless: No interactive prompts.
        no_commit: Don't auto-commit.
        config_override: Config file override.
        verbose: Verbose output.
        fresh: Clear previous state and start fresh.
    """
    project_path = prompt_file.parent.resolve()

    # Clear previous state if fresh start requested
    if fresh:
        import shutil
        state_dir = project_path / ".anvil" / "memory" / "state"
        if state_dir.exists():
            # Remove all state files (current.yaml, features.yaml, history.yaml, checkpoints/)
            shutil.rmtree(state_dir)
            state_dir.mkdir(parents=True, exist_ok=True)
            console.print("[yellow]Cleared previous state - starting fresh[/yellow]")

    # Load config
    config = load_config(project_path, config_override)

    # Apply overrides
    if max_iterations is not None:
        config.limits.max_iterations = max_iterations
    if max_cost is not None:
        config.limits.max_cost_usd = max_cost
    if max_time is not None:
        config.limits.max_runtime_minutes = max_time
    if no_commit:
        config.git.auto_commit = False

    # Show startup banner
    console.print(Panel(
        f"[bold cyan]🔨 ANVIL - Autonomous Development[/bold cyan]\n\n"
        f"Project: [green]{project_path.name}[/green]\n"
        f"Prompt: [blue]{prompt_file.name}[/blue]\n"
        f"Limits: {config.limits.max_iterations} iterations, "
        f"${config.limits.max_cost_usd}, "
        f"{config.limits.max_runtime_minutes} min",
        title="Starting ANVIL",
    ))

    # Create orchestrator
    orchestrator = Orchestrator(project_path, config)

    try:
        # Run the development loop
        console.print("\n[yellow]Starting development loop...[/yellow]\n")

        state = await orchestrator.start(str(prompt_file))

        # Show completion summary
        _show_summary(state, config)

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted. Saving checkpoint...[/yellow]")
        checkpoint_id = await orchestrator.pause()
        console.print(f"[green]Checkpoint saved: {checkpoint_id}[/green]")
        console.print("Resume with: [cyan]anvil resume[/cyan]")

    except Exception as e:
        console.print(f"\n[red]Error: {e}[/red]")
        if verbose:
            import traceback
            console.print(traceback.format_exc())
        raise


def _show_summary(state, config) -> None:
    """Show completion summary."""
    console.print()

    # Create summary table
    table = Table(title="Development Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Value")

    table.add_row("Session ID", state.session_id)
    table.add_row("Total Iterations", str(state.iteration))
    table.add_row("Runtime", f"{state.runtime_seconds / 60:.1f} minutes")
    table.add_row("Total Cost", f"${state.total_cost_usd:.2f}")
    table.add_row("Tokens Used", f"{state.total_tokens:,}")

    completed = len(state.completed_features)
    total = len(state.features)
    table.add_row("Features Completed", f"{completed}/{total}")

    console.print(table)

    # Show feature breakdown
    if state.features:
        console.print()
        feature_table = Table(title="Features")
        feature_table.add_column("Feature", style="cyan")
        feature_table.add_column("Status")
        feature_table.add_column("Iterations")
        feature_table.add_column("Cost")

        for name, feature in state.features.items():
            status_icon = {
                "completed": "[green]✅[/green]",
                "failed": "[red]❌[/red]",
                "in_progress": "[yellow]🔄[/yellow]",
                "pending": "[dim]⏳[/dim]",
                "blocked": "[red]🚫[/red]",
                "skipped": "[dim]⏭️[/dim]",
            }.get(feature.status.value, "?")

            feature_table.add_row(
                name,
                f"{status_icon} {feature.status.value}",
                str(feature.iterations),
                f"${feature.cost_usd:.2f}",
            )

        console.print(feature_table)

    # Final status - show accurate completion status
    console.print()

    # Count feature statuses
    completed = len(state.completed_features)
    total = len(state.features)
    failed = sum(1 for f in state.features.values() if f.status.value == "failed")
    blocked = sum(1 for f in state.features.values() if f.status.value == "blocked")
    pending = sum(1 for f in state.features.values() if f.status.value in ("pending", "in_progress"))

    if state.current_phase == "stopped":
        if failed > 0 or blocked > 0:
            # Partial success
            console.print(Panel(
                f"[yellow]Development finished with issues[/yellow]\n\n"
                f"Completed: [green]{completed}[/green] | "
                f"Failed: [red]{failed}[/red] | "
                f"Blocked: [red]{blocked}[/red] | "
                f"Pending: [dim]{pending}[/dim]\n\n"
                f"Review failed features and run again with [cyan]anvil run --fresh[/cyan] to retry.",
                title="⚠️ Partial Success",
            ))
        elif completed == total and total > 0:
            console.print(Panel(
                "[green]Development complete![/green]\n\n"
                f"All {total} features have been implemented and verified.",
                title="Success",
            ))
        else:
            console.print(Panel(
                f"[yellow]Development stopped[/yellow]\n\n"
                f"Completed: {completed}/{total} features\n"
                f"Resume with: [cyan]anvil resume[/cyan]",
                title="Stopped",
            ))
    else:
        console.print(Panel(
            f"[yellow]Development paused[/yellow]\n\n"
            f"Current phase: {state.current_phase}\n"
            f"Completed: {completed}/{total} features\n"
            f"Resume with: [cyan]anvil resume[/cyan]",
            title="Paused",
        ))

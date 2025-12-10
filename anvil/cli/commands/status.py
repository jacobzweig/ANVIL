"""Status command - Show current project status."""

from pathlib import Path
import json

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from anvil.memory.store import MemoryStore
from anvil.config.loader import load_config


console = Console()


async def status_command(
    as_json: bool = False,
    show_features: bool = False,
    show_agents: bool = False,
    show_costs: bool = False,
    verbose: bool = False,
) -> None:
    """Show current project status.

    Args:
        as_json: Output as JSON.
        show_features: Show feature breakdown.
        show_agents: Show agent activity.
        show_costs: Show cost breakdown.
        verbose: Verbose output.
    """
    project_path = Path.cwd()
    anvil_path = project_path / ".anvil"

    if not anvil_path.exists():
        console.print("[yellow]ANVIL not initialized in this directory.[/yellow]")
        console.print("Run [cyan]anvil init[/cyan] to get started.")
        return

    # Load state
    memory = MemoryStore(project_path)
    state = await memory.load_or_create_state()

    # Load config
    try:
        config = load_config(project_path)
    except Exception:
        config = None

    if as_json:
        output = {
            "session_id": state.session_id,
            "current_phase": state.current_phase,
            "current_feature": state.current_feature,
            "iteration": state.iteration,
            "total_cost_usd": state.total_cost_usd,
            "runtime_seconds": state.runtime_seconds,
            "features": {
                name: {
                    "status": f.status.value,
                    "iterations": f.iterations,
                    "cost_usd": f.cost_usd,
                }
                for name, f in state.features.items()
            },
        }
        console.print(json.dumps(output, indent=2))
        return

    # Build status display
    completed = len(state.completed_features)
    total = len(state.features)
    pending = len(state.pending_features)

    # Main status panel
    status_lines = [
        f"Session:     [cyan]{state.session_id}[/cyan]",
        f"State:       [yellow]{state.current_phase.upper()}[/yellow]",
        f"Runtime:     {state.runtime_seconds / 60:.0f}m",
        f"Iterations:  {state.iteration}",
        f"API Cost:    ${state.total_cost_usd:.2f}",
        "",
        f"Features:    {completed}/{total} completed, {pending} pending",
    ]

    if state.current_feature:
        status_lines.append(f"\nCurrent:     [blue]{state.current_feature}[/blue]")

    project_name = project_path.name
    console.print(Panel(
        "\n".join(status_lines),
        title=f"🔨 ANVIL Status - {project_name}",
    ))

    # Feature breakdown
    if show_features or (not show_agents and not show_costs):
        if state.features:
            console.print()
            _show_features_table(state)

    # Agent activity (placeholder)
    if show_agents:
        console.print()
        console.print("[dim]Agent activity tracking coming soon[/dim]")

    # Cost breakdown
    if show_costs:
        console.print()
        _show_costs_table(state)


def _show_features_table(state) -> None:
    """Show features table."""
    table = Table(title="Features")
    table.add_column("Feature", style="cyan")
    table.add_column("Status")
    table.add_column("Phase")
    table.add_column("Iterations")

    for name, feature in state.features.items():
        status_icon = {
            "completed": "[green]✅[/green]",
            "failed": "[red]❌[/red]",
            "in_progress": "[yellow]🔄[/yellow]",
            "pending": "[dim]⏳[/dim]",
            "blocked": "[red]🚫[/red]",
            "skipped": "[dim]⏭️[/dim]",
        }.get(feature.status.value, "?")

        table.add_row(
            name,
            f"{status_icon} {feature.status.value}",
            feature.current_phase or "-",
            str(feature.iterations),
        )

    console.print(table)


def _show_costs_table(state) -> None:
    """Show costs breakdown."""
    table = Table(title="Cost Breakdown")
    table.add_column("Feature", style="cyan")
    table.add_column("Cost", justify="right")
    table.add_column("Tokens", justify="right")

    total_cost = 0.0
    total_tokens = 0

    for name, feature in state.features.items():
        table.add_row(
            name,
            f"${feature.cost_usd:.2f}",
            f"{feature.tokens_used:,}",
        )
        total_cost += feature.cost_usd
        total_tokens += feature.tokens_used

    table.add_section()
    table.add_row(
        "[bold]Total[/bold]",
        f"[bold]${total_cost:.2f}[/bold]",
        f"[bold]{total_tokens:,}[/bold]",
    )

    console.print(table)

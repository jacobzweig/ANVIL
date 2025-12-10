"""Resume command - Resume from a saved checkpoint."""

from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.table import Table

from anvil.config.loader import load_config
from anvil.memory.store import MemoryStore
from anvil.core.orchestrator import Orchestrator


console = Console()


async def resume_command(
    session_id: Optional[str] = None,
    list_checkpoints: bool = False,
    verbose: bool = False,
) -> None:
    """Resume from a saved checkpoint.

    Args:
        session_id: Session to resume (default: latest).
        list_checkpoints: List available checkpoints instead of resuming.
        verbose: Verbose output.
    """
    project_path = Path.cwd()
    memory = MemoryStore(project_path)

    if list_checkpoints:
        await _list_checkpoints(memory)
        return

    # Load config
    config = load_config(project_path)

    # Create orchestrator
    orchestrator = Orchestrator(project_path, config)

    try:
        if session_id:
            console.print(f"[blue]Resuming session: {session_id}[/blue]")
        else:
            latest = await memory.get_latest_checkpoint()
            if latest:
                console.print(f"[blue]Resuming latest session: {latest}[/blue]")
            else:
                console.print("[yellow]No checkpoints found. Starting fresh.[/yellow]")

        state = await orchestrator.resume(session_id)

        # Show summary
        console.print("\n[green]Session completed[/green]")
        _show_brief_summary(state)

    except FileNotFoundError:
        console.print("[red]Error: prompt.md not found. Cannot resume.[/red]")

    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted. Saving checkpoint...[/yellow]")
        checkpoint_id = await orchestrator.pause()
        console.print(f"[green]Checkpoint saved: {checkpoint_id}[/green]")


async def _list_checkpoints(memory: MemoryStore) -> None:
    """List available checkpoints."""
    checkpoints = await memory.list_checkpoints()

    if not checkpoints:
        console.print("[yellow]No checkpoints found[/yellow]")
        return

    table = Table(title="Available Checkpoints")
    table.add_column("ID", style="cyan")
    table.add_column("Date")
    table.add_column("Features")

    for checkpoint_id in checkpoints[:10]:  # Show last 10
        state = await memory.load_checkpoint(checkpoint_id)
        if state:
            # Parse date from checkpoint ID
            parts = checkpoint_id.split("_")
            date_str = f"{parts[1]} {parts[2]}" if len(parts) >= 3 else "Unknown"

            completed = len(state.completed_features)
            total = len(state.features)

            table.add_row(
                checkpoint_id,
                date_str,
                f"{completed}/{total}",
            )

    console.print(table)
    console.print("\nResume with: [cyan]anvil resume <checkpoint-id>[/cyan]")


def _show_brief_summary(state) -> None:
    """Show brief summary of state."""
    completed = len(state.completed_features)
    total = len(state.features)

    console.print(f"Session: [cyan]{state.session_id}[/cyan]")
    console.print(f"Features: {completed}/{total} completed")
    console.print(f"Iterations: {state.iteration}")
    console.print(f"Cost: ${state.total_cost_usd:.2f}")

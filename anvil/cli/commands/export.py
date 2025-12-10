"""Export command - Export knowledge base for sharing."""

from pathlib import Path
import yaml

from rich.console import Console

from anvil.memory.store import MemoryStore


console = Console()


async def export_command(
    output_file: Path,
    include_state: bool = False,
    patterns_only: bool = False,
    lessons_only: bool = False,
    verbose: bool = False,
) -> None:
    """Export knowledge base for sharing.

    Args:
        output_file: Output file path.
        include_state: Include current project state.
        patterns_only: Export only code patterns.
        lessons_only: Export only lessons learned.
        verbose: Verbose output.
    """
    project_path = Path.cwd()
    memory = MemoryStore(project_path)

    # Load knowledge
    knowledge = await memory.read_knowledge()

    export_data = {
        "version": "1.0",
        "exported_from": project_path.name,
    }

    if patterns_only:
        export_data["patterns"] = [p.to_dict() for p in knowledge.patterns]
        console.print(f"[green]Exporting {len(knowledge.patterns)} patterns[/green]")

    elif lessons_only:
        export_data["lessons"] = [l.to_dict() for l in knowledge.lessons]
        console.print(f"[green]Exporting {len(knowledge.lessons)} lessons[/green]")

    else:
        # Export everything
        export_data["lessons"] = [l.to_dict() for l in knowledge.lessons]
        export_data["patterns"] = [p.to_dict() for p in knowledge.patterns]
        export_data["failures"] = [f.to_dict() for f in knowledge.failures]
        export_data["security_findings"] = [
            s.to_dict() for s in knowledge.security_findings
        ]

        if knowledge.project_context:
            export_data["project_context"] = knowledge.project_context.to_dict()

        console.print(f"[green]Exporting {len(knowledge.lessons)} lessons, "
                      f"{len(knowledge.patterns)} patterns[/green]")

    if include_state:
        state = await memory.read_state()
        export_data["state"] = state.to_dict()
        console.print("[green]Including project state[/green]")

    # Write to file
    with open(output_file, "w") as f:
        yaml.dump(export_data, f, default_flow_style=False, sort_keys=False)

    console.print(f"\n[green]Exported to: {output_file}[/green]")
    console.print(f"Import with: [cyan]anvil import {output_file}[/cyan]")

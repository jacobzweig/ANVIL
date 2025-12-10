"""Knowledge management commands - Export and import knowledge base."""

from pathlib import Path
from datetime import datetime
from typing import Optional
import yaml

from rich.console import Console
from rich.table import Table

from anvil.memory.store import MemoryStore
from anvil.memory.knowledge import Lesson, Pattern, Failure, Knowledge


console = Console()


async def export_knowledge(
    output_file: Path,
    project_path: Optional[Path] = None,
    include_state: bool = False,
    patterns_only: bool = False,
    lessons_only: bool = False,
    failures_only: bool = False,
    tags: Optional[list[str]] = None,
    language: Optional[str] = None,
    verbose: bool = False,
) -> dict:
    """Export knowledge base for sharing.

    Args:
        output_file: Output file path.
        project_path: Project path (default: cwd).
        include_state: Include current project state.
        patterns_only: Export only code patterns.
        lessons_only: Export only lessons learned.
        failures_only: Export only failure records.
        tags: Filter by tags.
        language: Filter by language.
        verbose: Verbose output.

    Returns:
        Dictionary with export statistics.
    """
    project_path = project_path or Path.cwd()
    memory = MemoryStore(project_path)
    await memory.initialize()

    export_data = {
        "version": "1.0",
        "exported_from": project_path.name,
        "exported_at": datetime.utcnow().isoformat(),
    }

    stats = {"lessons": 0, "patterns": 0, "failures": 0}

    # Load relevant data
    if lessons_only or not (patterns_only or failures_only):
        lessons = await memory.read_relevant_lessons(tags or [])
        export_data["lessons"] = [
            {
                "id": l.id,
                "timestamp": l.timestamp.isoformat(),
                "feature": l.feature,
                "category": l.category,
                "lesson": l.lesson,
                "action_taken": l.action_taken,
                "applies_to": l.applies_to,
            }
            for l in lessons
        ]
        stats["lessons"] = len(lessons)
        if verbose:
            console.print(f"[green]Found {len(lessons)} lessons to export[/green]")

    if patterns_only or not (lessons_only or failures_only):
        patterns = await memory.read_patterns(tags or [], language)
        export_data["patterns"] = [
            {
                "name": p.name,
                "description": p.description,
                "language": p.language,
                "use_when": p.use_when,
                "code": p.code,
                "tags": p.tags,
            }
            for p in patterns
        ]
        stats["patterns"] = len(patterns)
        if verbose:
            console.print(f"[green]Found {len(patterns)} patterns to export[/green]")

    if failures_only or not (lessons_only or patterns_only):
        failures = await memory.read_failures()
        export_data["failures"] = [
            {
                "id": f.id,
                "timestamp": f.timestamp.isoformat(),
                "feature": f.feature,
                "phase": f.phase,
                "failure_type": f.failure_type,
                "description": f.description,
                "cause": f.cause,
            }
            for f in failures
        ]
        stats["failures"] = len(failures)
        if verbose:
            console.print(f"[green]Found {len(failures)} failures to export[/green]")

    if include_state:
        state = await memory.read_state()
        if state:
            export_data["state"] = {
                "session_id": state.session_id,
                "iteration": state.iteration,
                "current_phase": state.current_phase,
                "current_feature": state.current_feature,
                "features": {
                    name: {
                        "name": fs.name,
                        "status": fs.status.value,
                        "description": fs.description,
                    }
                    for name, fs in state.features.items()
                },
            }
            if verbose:
                console.print("[green]Including project state[/green]")

    # Add metadata
    export_data["metadata"] = {
        "total_lessons": stats["lessons"],
        "total_patterns": stats["patterns"],
        "total_failures": stats["failures"],
        "filters": {
            "tags": tags,
            "language": language,
        },
    }

    # Write to file
    with open(output_file, "w") as f:
        yaml.dump(export_data, f, default_flow_style=False, sort_keys=False)

    console.print(f"\n[bold green]Exported knowledge to: {output_file}[/bold green]")
    console.print(f"  Lessons: {stats['lessons']}")
    console.print(f"  Patterns: {stats['patterns']}")
    console.print(f"  Failures: {stats['failures']}")
    console.print(f"\nImport with: [cyan]anvil import {output_file}[/cyan]")

    return stats


async def import_knowledge(
    input_file: Path,
    project_path: Optional[Path] = None,
    merge: bool = True,
    patterns_only: bool = False,
    lessons_only: bool = False,
    dry_run: bool = False,
    verbose: bool = False,
) -> dict:
    """Import knowledge from an exported file.

    Args:
        input_file: Input file path.
        project_path: Project path (default: cwd).
        merge: Merge with existing (vs replace).
        patterns_only: Import only patterns.
        lessons_only: Import only lessons.
        dry_run: Show what would be imported without importing.
        verbose: Verbose output.

    Returns:
        Dictionary with import statistics.
    """
    project_path = project_path or Path.cwd()

    # Load export file
    with open(input_file) as f:
        import_data = yaml.safe_load(f)

    if not import_data:
        console.print("[red]Error: Empty or invalid import file[/red]")
        return {"error": "Invalid file"}

    version = import_data.get("version", "unknown")
    source = import_data.get("exported_from", "unknown")

    console.print(f"[cyan]Importing from: {source} (v{version})[/cyan]")

    stats = {"lessons": 0, "patterns": 0, "failures": 0, "skipped": 0}

    if dry_run:
        console.print("\n[yellow]DRY RUN - No changes will be made[/yellow]")

    memory = MemoryStore(project_path)
    await memory.initialize()

    # Import lessons
    if not patterns_only:
        lessons_data = import_data.get("lessons", [])
        for lesson_dict in lessons_data:
            try:
                lesson = Lesson(
                    id=lesson_dict.get("id", f"imported_{datetime.utcnow().timestamp()}"),
                    timestamp=datetime.fromisoformat(lesson_dict.get("timestamp", datetime.utcnow().isoformat())),
                    feature=lesson_dict.get("feature", "imported"),
                    category=lesson_dict.get("category", "general"),
                    lesson=lesson_dict.get("lesson", ""),
                    action_taken=lesson_dict.get("action_taken", ""),
                    applies_to=lesson_dict.get("applies_to", []),
                )

                if not dry_run:
                    await memory.add_lesson(lesson)
                stats["lessons"] += 1

                if verbose:
                    console.print(f"  [green]+[/green] Lesson: {lesson.lesson[:50]}...")

            except Exception as e:
                stats["skipped"] += 1
                if verbose:
                    console.print(f"  [red]![/red] Skipped lesson: {e}")

    # Import patterns
    if not lessons_only:
        patterns_data = import_data.get("patterns", [])
        for pattern_dict in patterns_data:
            try:
                pattern = Pattern(
                    name=pattern_dict.get("name", ""),
                    description=pattern_dict.get("description", ""),
                    language=pattern_dict.get("language", ""),
                    use_when=pattern_dict.get("use_when", ""),
                    code=pattern_dict.get("code", ""),
                    tags=pattern_dict.get("tags", []),
                )

                if not dry_run:
                    await memory.add_pattern(pattern)
                stats["patterns"] += 1

                if verbose:
                    console.print(f"  [green]+[/green] Pattern: {pattern.name}")

            except Exception as e:
                stats["skipped"] += 1
                if verbose:
                    console.print(f"  [red]![/red] Skipped pattern: {e}")

    # Import failures (if not filtered)
    if not lessons_only and not patterns_only:
        failures_data = import_data.get("failures", [])
        for failure_dict in failures_data:
            try:
                failure = Failure(
                    id=failure_dict.get("id", f"imported_{datetime.utcnow().timestamp()}"),
                    timestamp=datetime.fromisoformat(failure_dict.get("timestamp", datetime.utcnow().isoformat())),
                    feature=failure_dict.get("feature", "imported"),
                    phase=failure_dict.get("phase", ""),
                    failure_type=failure_dict.get("failure_type", ""),
                    description=failure_dict.get("description", ""),
                    cause=failure_dict.get("cause", ""),
                )

                if not dry_run:
                    await memory.add_failure(failure)
                stats["failures"] += 1

                if verbose:
                    console.print(f"  [green]+[/green] Failure: {failure.description[:50]}...")

            except Exception as e:
                stats["skipped"] += 1
                if verbose:
                    console.print(f"  [red]![/red] Skipped failure: {e}")

    # Summary
    console.print(f"\n[bold green]Import {'completed' if not dry_run else 'preview'}:[/bold green]")
    console.print(f"  Lessons: {stats['lessons']}")
    console.print(f"  Patterns: {stats['patterns']}")
    console.print(f"  Failures: {stats['failures']}")
    if stats["skipped"] > 0:
        console.print(f"  [yellow]Skipped: {stats['skipped']}[/yellow]")

    return stats


async def list_knowledge(
    project_path: Optional[Path] = None,
    category: Optional[str] = None,
    tags: Optional[list[str]] = None,
    language: Optional[str] = None,
    limit: int = 20,
    verbose: bool = False,
) -> None:
    """List knowledge base contents.

    Args:
        project_path: Project path (default: cwd).
        category: Filter by category (lessons, patterns, failures).
        tags: Filter by tags.
        language: Filter by language.
        limit: Maximum items to show.
        verbose: Show full details.
    """
    project_path = project_path or Path.cwd()
    memory = MemoryStore(project_path)
    await memory.initialize()

    # Lessons
    if not category or category == "lessons":
        lessons = await memory.read_relevant_lessons(tags or [])
        lessons = lessons[:limit]

        table = Table(title="Lessons Learned")
        table.add_column("ID", style="dim")
        table.add_column("Category")
        table.add_column("Lesson")
        table.add_column("Feature")

        for lesson in lessons:
            table.add_row(
                lesson.id[:12],
                lesson.category,
                lesson.lesson[:50] + "..." if len(lesson.lesson) > 50 else lesson.lesson,
                lesson.feature,
            )

        console.print(table)
        console.print(f"Total lessons: {len(lessons)}\n")

    # Patterns
    if not category or category == "patterns":
        patterns = await memory.read_patterns(tags or [], language)
        patterns = patterns[:limit]

        table = Table(title="Code Patterns")
        table.add_column("Name")
        table.add_column("Language")
        table.add_column("Description")
        table.add_column("Tags")

        for pattern in patterns:
            table.add_row(
                pattern.name,
                pattern.language,
                pattern.description[:40] + "..." if len(pattern.description) > 40 else pattern.description,
                ", ".join(pattern.tags[:3]),
            )

        console.print(table)
        console.print(f"Total patterns: {len(patterns)}\n")

    # Failures
    if not category or category == "failures":
        failures = await memory.read_failures()
        failures = failures[:limit]

        table = Table(title="Recorded Failures")
        table.add_column("ID", style="dim")
        table.add_column("Type")
        table.add_column("Description")
        table.add_column("Phase")

        for failure in failures:
            table.add_row(
                failure.id[:12],
                failure.failure_type,
                failure.description[:40] + "..." if len(failure.description) > 40 else failure.description,
                failure.phase,
            )

        console.print(table)
        console.print(f"Total failures: {len(failures)}\n")


async def search_knowledge(
    query: str,
    project_path: Optional[Path] = None,
    category: Optional[str] = None,
    limit: int = 10,
) -> list[dict]:
    """Search knowledge base.

    Args:
        query: Search query.
        project_path: Project path (default: cwd).
        category: Filter by category.
        limit: Maximum results.

    Returns:
        List of matching knowledge items.
    """
    project_path = project_path or Path.cwd()
    memory = MemoryStore(project_path)
    await memory.initialize()

    results = []
    query_lower = query.lower()

    # Search lessons
    if not category or category == "lessons":
        lessons = await memory.read_relevant_lessons([])
        for lesson in lessons:
            if (query_lower in lesson.lesson.lower() or
                query_lower in lesson.action_taken.lower() or
                query_lower in lesson.feature.lower()):
                results.append({
                    "type": "lesson",
                    "id": lesson.id,
                    "content": lesson.lesson,
                    "feature": lesson.feature,
                    "relevance": 1.0 if query_lower in lesson.lesson.lower() else 0.5,
                })

    # Search patterns
    if not category or category == "patterns":
        patterns = await memory.read_patterns([], None)
        for pattern in patterns:
            if (query_lower in pattern.name.lower() or
                query_lower in pattern.description.lower() or
                query_lower in pattern.code.lower()):
                results.append({
                    "type": "pattern",
                    "id": pattern.name,
                    "content": pattern.description,
                    "language": pattern.language,
                    "relevance": 1.0 if query_lower in pattern.name.lower() else 0.5,
                })

    # Sort by relevance and limit
    results.sort(key=lambda x: x["relevance"], reverse=True)
    results = results[:limit]

    # Display results
    if results:
        console.print(f"\n[bold]Found {len(results)} results for '{query}':[/bold]\n")
        for result in results:
            console.print(f"[cyan]{result['type'].upper()}[/cyan] - {result['id']}")
            console.print(f"  {result['content'][:100]}...")
            console.print()
    else:
        console.print(f"[yellow]No results found for '{query}'[/yellow]")

    return results

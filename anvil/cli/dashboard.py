"""Rich terminal dashboard for ANVIL real-time progress display."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Callable, Any
from enum import Enum

from rich.console import Console, Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich.text import Text
from rich.style import Style
from rich.align import Align

from anvil.core.state_machine import Phase
from anvil.memory.state import State, FeatureStatus


class DashboardMode(Enum):
    """Dashboard display modes."""

    NORMAL = "normal"
    DETAILS = "details"
    LOGS = "logs"
    HELP = "help"


@dataclass
class ActivityLogEntry:
    """A single activity log entry."""

    timestamp: datetime
    agent: str
    message: str
    level: str = "info"  # info, success, warning, error


@dataclass
class DashboardState:
    """Current state for dashboard display."""

    session_id: str = ""
    project_name: str = "ANVIL Project"
    runtime_seconds: float = 0.0
    total_cost: float = 0.0
    iteration: int = 0
    max_iterations: int = 100
    current_phase: Phase = Phase.INIT
    current_feature: str = ""
    current_agent: str = ""
    agent_message: str = ""
    features_completed: int = 0
    features_total: int = 0
    tests_passing: int = 0
    feature_states: dict[str, FeatureStatus] = field(default_factory=dict)
    activity_log: list[ActivityLogEntry] = field(default_factory=list)
    mode: DashboardMode = DashboardMode.NORMAL

    def add_activity(self, agent: str, message: str, level: str = "info") -> None:
        """Add an activity log entry."""
        self.activity_log.append(ActivityLogEntry(
            timestamp=datetime.now(),
            agent=agent,
            message=message,
            level=level,
        ))
        # Keep only last 100 entries
        if len(self.activity_log) > 100:
            self.activity_log = self.activity_log[-100:]


class Dashboard:
    """Rich terminal dashboard for ANVIL."""

    # Phase display order and progress percentages
    PHASE_ORDER = [
        Phase.PLANNING,
        Phase.SPECIFYING,
        Phase.TEST_IMPLEMENTATION,
        Phase.IMPLEMENTATION,
        Phase.VERIFICATION,
        Phase.MUTATION_TESTING,
        Phase.ADVERSARIAL,
        Phase.E2E,
        Phase.REFLECTION,
    ]

    PHASE_LABELS = {
        Phase.INIT: "INIT",
        Phase.PLANNING: "PLAN",
        Phase.SPECIFYING: "SPEC",
        Phase.TEST_IMPLEMENTATION: "TEST",
        Phase.IMPLEMENTATION: "IMPL",
        Phase.VERIFICATION: "VERIFY",
        Phase.MUTATION_TESTING: "MUTATE",
        Phase.ADVERSARIAL: "ATTACK",
        Phase.E2E: "E2E",
        Phase.REFLECTION: "REFLECT",
        Phase.COMPLETE: "DONE",
        Phase.BLOCKED: "BLOCKED",
        Phase.PAUSED: "PAUSED",
        Phase.STOPPED: "STOPPED",
    }

    def __init__(self, console: Optional[Console] = None):
        self.console = console or Console()
        self.state = DashboardState()
        self._live: Optional[Live] = None
        self._running = False
        self._on_pause: Optional[Callable] = None
        self._on_stop: Optional[Callable] = None
        self._start_time: Optional[datetime] = None

    def set_callbacks(
        self,
        on_pause: Optional[Callable] = None,
        on_stop: Optional[Callable] = None,
    ) -> None:
        """Set callback functions for user actions."""
        self._on_pause = on_pause
        self._on_stop = on_stop

    def update_from_state(self, state: State) -> None:
        """Update dashboard from execution state."""
        self.state.session_id = state.session_id[:8] if state.session_id else ""
        self.state.iteration = state.iteration
        self.state.total_cost = state.total_cost_usd
        self.state.current_phase = Phase(state.current_phase) if state.current_phase else Phase.INIT
        self.state.current_feature = state.current_feature or ""

        # Update feature states
        completed = 0
        for name, fs in state.features.items():
            self.state.feature_states[name] = fs.status
            if fs.status == FeatureStatus.COMPLETED:
                completed += 1

        self.state.features_completed = completed
        self.state.features_total = len(state.features)

        # Update runtime
        if self._start_time:
            self.state.runtime_seconds = (datetime.now() - self._start_time).total_seconds()

    def update_agent(self, agent: str, message: str) -> None:
        """Update current agent activity."""
        self.state.current_agent = agent
        self.state.agent_message = message
        self.state.add_activity(agent, message)

    def log_activity(self, agent: str, message: str, level: str = "info") -> None:
        """Log an activity entry."""
        self.state.add_activity(agent, message, level)

    def _make_layout(self) -> Layout:
        """Create the dashboard layout."""
        layout = Layout()

        layout.split(
            Layout(name="header", size=3),
            Layout(name="main", ratio=1),
            Layout(name="footer", size=1),
        )

        layout["main"].split_row(
            Layout(name="left", ratio=2),
            Layout(name="right", ratio=1),
        )

        layout["left"].split(
            Layout(name="status", size=5),
            Layout(name="phase", size=5),
            Layout(name="agent", size=8),
            Layout(name="activity", ratio=1),
        )

        layout["right"].split(
            Layout(name="features", ratio=1),
        )

        return layout

    def _render_header(self) -> Panel:
        """Render the header panel."""
        title = Text()
        title.append("  ANVIL ", style="bold white on blue")
        title.append(" - Autonomous Development", style="dim")
        title.append(f"  Session: {self.state.session_id}", style="cyan")

        return Panel(
            Align.center(title),
            style="blue",
            border_style="blue",
        )

    def _render_status(self) -> Panel:
        """Render the status panel."""
        # Format runtime
        runtime = timedelta(seconds=int(self.state.runtime_seconds))
        hours, remainder = divmod(runtime.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        runtime_str = f"{hours}h {minutes:02d}m" if hours else f"{minutes}m {seconds:02d}s"

        # Create status table
        table = Table.grid(padding=(0, 2))
        table.add_column(justify="right", style="dim")
        table.add_column(style="bold")
        table.add_column(justify="right", style="dim")
        table.add_column(style="bold")
        table.add_column(justify="right", style="dim")
        table.add_column(style="bold")

        table.add_row(
            "PROJECT:", self.state.project_name,
            "RUNTIME:", runtime_str,
            "COST:", f"${self.state.total_cost:.2f}",
        )
        table.add_row(
            "ITERATION:", f"{self.state.iteration}/{self.state.max_iterations}",
            "FEATURES:", f"{self.state.features_completed}/{self.state.features_total}",
            "TESTS:", f"{self.state.tests_passing} passing" if self.state.tests_passing else "-",
        )

        return Panel(table, title="Status", border_style="green")

    def _render_phase(self) -> Panel:
        """Render the phase progress panel."""
        # Build phase progress bar
        current_idx = -1
        try:
            current_idx = self.PHASE_ORDER.index(self.state.current_phase)
        except ValueError:
            pass

        phase_text = Text()
        for i, phase in enumerate(self.PHASE_ORDER):
            label = self.PHASE_LABELS.get(phase, phase.value[:4].upper())

            if i < current_idx:
                # Completed phase
                phase_text.append(f" {label} ", style="white on green")
            elif i == current_idx:
                # Current phase
                phase_text.append(f"[{label}]", style="bold yellow")
            else:
                # Future phase
                phase_text.append(f" {label} ", style="dim")

            if i < len(self.PHASE_ORDER) - 1:
                phase_text.append(" → ", style="dim")

        # Progress percentage
        progress_pct = ((current_idx + 1) / len(self.PHASE_ORDER)) * 100 if current_idx >= 0 else 0

        content = Group(
            Text(f"CURRENT PHASE: {self.state.current_phase.value.upper()}", style="bold"),
            Text(),
            Align.center(phase_text),
        )

        return Panel(content, title=f"Progress ({progress_pct:.0f}%)", border_style="yellow")

    def _render_agent(self) -> Panel:
        """Render the active agent panel."""
        if not self.state.current_agent:
            content = Text("Waiting...", style="dim italic")
        else:
            content = Group(
                Text(f"Active: {self.state.current_agent}", style="bold cyan"),
                Text(),
                Text(self.state.agent_message or "Working...", style="white"),
            )

        return Panel(
            content,
            title="Agent Activity",
            border_style="cyan",
        )

    def _render_activity(self) -> Panel:
        """Render the activity log panel."""
        table = Table.grid(padding=(0, 1))
        table.add_column(width=8, style="dim")  # Time
        table.add_column(width=15, style="cyan")  # Agent
        table.add_column(ratio=1)  # Message

        # Show last 10 entries
        entries = self.state.activity_log[-10:]
        for entry in reversed(entries):
            time_str = entry.timestamp.strftime("%H:%M:%S")

            # Style based on level
            if entry.level == "success":
                style = "green"
            elif entry.level == "warning":
                style = "yellow"
            elif entry.level == "error":
                style = "red"
            else:
                style = "white"

            table.add_row(
                time_str,
                entry.agent,
                Text(entry.message[:60], style=style),
            )

        return Panel(table, title="Recent Activity", border_style="blue")

    def _render_features(self) -> Panel:
        """Render the features panel."""
        table = Table.grid(padding=(0, 1))
        table.add_column(width=3)  # Status icon
        table.add_column(ratio=1)  # Feature name

        for name, status in self.state.feature_states.items():
            if status == FeatureStatus.COMPLETE:
                icon = Text("✓", style="green")
            elif status == FeatureStatus.IN_PROGRESS:
                icon = Text("●", style="yellow")
            elif status == FeatureStatus.FAILED:
                icon = Text("✗", style="red")
            else:
                icon = Text("○", style="dim")

            # Highlight current feature
            name_style = "bold" if name == self.state.current_feature else ""
            table.add_row(icon, Text(name, style=name_style))

        if not self.state.feature_states:
            table.add_row(Text("○", style="dim"), Text("No features loaded", style="dim italic"))

        return Panel(table, title="Features", border_style="magenta")

    def _render_footer(self) -> Text:
        """Render the footer with keyboard shortcuts."""
        footer = Text()
        footer.append(" [P]", style="bold")
        footer.append("ause  ", style="dim")
        footer.append("[S]", style="bold")
        footer.append("top  ", style="dim")
        footer.append("[D]", style="bold")
        footer.append("etails  ", style="dim")
        footer.append("[L]", style="bold")
        footer.append("ogs  ", style="dim")
        footer.append("[H]", style="bold")
        footer.append("elp", style="dim")
        footer.append("  │  ", style="dim")
        footer.append("Ctrl+C: Stop", style="dim")

        return footer

    def _render_help(self) -> Panel:
        """Render help panel."""
        help_text = """
[bold]ANVIL Dashboard Controls[/bold]

[cyan]P[/cyan] - Pause execution (saves checkpoint)
[cyan]S[/cyan] - Stop execution
[cyan]D[/cyan] - Show detailed view
[cyan]L[/cyan] - Show full logs
[cyan]H[/cyan] - Show this help
[cyan]Ctrl+C[/cyan] - Emergency stop

[bold]Status Icons[/bold]
[green]✓[/green] - Feature complete
[yellow]●[/yellow] - In progress
[red]✗[/red] - Failed
○ - Pending

[dim]Press any key to return to dashboard...[/dim]
"""
        return Panel(help_text, title="Help", border_style="blue")

    def render(self) -> Layout:
        """Render the complete dashboard."""
        if self.state.mode == DashboardMode.HELP:
            return self._render_help()

        layout = self._make_layout()

        layout["header"].update(self._render_header())
        layout["status"].update(self._render_status())
        layout["phase"].update(self._render_phase())
        layout["agent"].update(self._render_agent())
        layout["activity"].update(self._render_activity())
        layout["features"].update(self._render_features())
        layout["footer"].update(Align.center(self._render_footer()))

        return layout

    async def start(self) -> None:
        """Start the live dashboard."""
        self._running = True
        self._start_time = datetime.now()

        with Live(
            self.render(),
            console=self.console,
            refresh_per_second=4,
            screen=True,
        ) as live:
            self._live = live

            while self._running:
                live.update(self.render())
                await asyncio.sleep(0.25)

    def stop(self) -> None:
        """Stop the live dashboard."""
        self._running = False

    def refresh(self) -> None:
        """Force a refresh of the dashboard."""
        if self._live:
            self._live.update(self.render())


class SimpleDashboard:
    """Simplified dashboard for non-interactive/headless mode."""

    def __init__(self, console: Optional[Console] = None):
        self.console = console or Console()
        self._last_phase: Optional[Phase] = None
        self._last_feature: Optional[str] = None

    def update_phase(self, phase: Phase, feature: str) -> None:
        """Update phase display."""
        if phase != self._last_phase or feature != self._last_feature:
            self._last_phase = phase
            self._last_feature = feature

            phase_style = "yellow" if phase not in (Phase.COMPLETE, Phase.STOPPED) else "green"
            self.console.print(
                f"[{phase_style}][{phase.value.upper()}][/{phase_style}] "
                f"Feature: [cyan]{feature}[/cyan]"
            )

    def log(self, agent: str, message: str, level: str = "info") -> None:
        """Log a message."""
        timestamp = datetime.now().strftime("%H:%M:%S")

        if level == "success":
            style = "green"
        elif level == "warning":
            style = "yellow"
        elif level == "error":
            style = "red"
        else:
            style = "white"

        self.console.print(
            f"[dim]{timestamp}[/dim] [cyan]{agent:15}[/cyan] [{style}]{message}[/{style}]"
        )

    def show_summary(
        self,
        features_completed: int,
        features_total: int,
        runtime_seconds: float,
        total_cost: float,
    ) -> None:
        """Show final summary."""
        runtime = timedelta(seconds=int(runtime_seconds))

        self.console.print()
        self.console.print(Panel(
            f"[green]Features: {features_completed}/{features_total}[/green]\n"
            f"Runtime: {runtime}\n"
            f"Cost: ${total_cost:.2f}",
            title="Session Complete",
            border_style="green",
        ))

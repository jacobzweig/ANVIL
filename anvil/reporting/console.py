"""Console output and dashboard."""

from typing import Optional
from datetime import datetime

from rich.console import Console as RichConsole
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.layout import Layout
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from anvil.memory.state import State, FeatureStatus
from anvil.core.state_machine import Phase


class Console:
    """ANVIL console output manager."""

    def __init__(self, verbose: bool = False, quiet: bool = False):
        self.console = RichConsole()
        self.verbose = verbose
        self.quiet = quiet

    def print(self, message: str, style: Optional[str] = None) -> None:
        """Print a message."""
        if self.quiet:
            return
        self.console.print(message, style=style)

    def debug(self, message: str) -> None:
        """Print debug message."""
        if self.verbose:
            self.console.print(f"[dim]{message}[/dim]")

    def success(self, message: str) -> None:
        """Print success message."""
        self.console.print(f"[green]✓[/green] {message}")

    def error(self, message: str) -> None:
        """Print error message."""
        self.console.print(f"[red]✗[/red] {message}")

    def warning(self, message: str) -> None:
        """Print warning message."""
        self.console.print(f"[yellow]⚠[/yellow] {message}")

    def info(self, message: str) -> None:
        """Print info message."""
        self.console.print(f"[blue]ℹ[/blue] {message}")

    def phase(self, phase: str, feature: str) -> None:
        """Print phase change."""
        self.console.print(f"[blue]→[/blue] Phase: [cyan]{phase}[/cyan] ({feature})")

    def agent(self, agent_name: str, action: str) -> None:
        """Print agent action."""
        self.console.print(f"  [dim]Agent:[/dim] {agent_name} - {action}")


class Dashboard:
    """Real-time dashboard for ANVIL execution."""

    def __init__(self, project_name: str, session_id: str):
        self.project_name = project_name
        self.session_id = session_id
        self.console = RichConsole()
        self._live: Optional[Live] = None
        self._state: Optional[State] = None
        self._current_agent: Optional[str] = None
        self._current_message: str = ""
        self._activity_log: list[tuple[str, str, str]] = []

    def start(self) -> None:
        """Start the live dashboard."""
        self._live = Live(
            self._build_layout(),
            console=self.console,
            refresh_per_second=2,
        )
        self._live.start()

    def stop(self) -> None:
        """Stop the live dashboard."""
        if self._live:
            self._live.stop()
            self._live = None

    def update(
        self,
        state: State,
        current_agent: Optional[str] = None,
        message: str = "",
    ) -> None:
        """Update the dashboard with new state."""
        self._state = state
        self._current_agent = current_agent
        self._current_message = message

        if self._live:
            self._live.update(self._build_layout())

    def log_activity(self, agent: str, message: str) -> None:
        """Add an activity log entry."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._activity_log.append((timestamp, agent, message))
        # Keep only last 10 entries
        self._activity_log = self._activity_log[-10:]

        if self._live:
            self._live.update(self._build_layout())

    def _build_layout(self) -> Layout:
        """Build the dashboard layout."""
        layout = Layout()

        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="main"),
            Layout(name="footer", size=3),
        )

        layout["main"].split_row(
            Layout(name="left"),
            Layout(name="right", size=40),
        )

        layout["left"].split_column(
            Layout(name="status", size=8),
            Layout(name="agent", size=6),
            Layout(name="activity"),
        )

        layout["right"].split_column(
            Layout(name="features"),
        )

        # Header
        layout["header"].update(self._build_header())

        # Status
        layout["status"].update(self._build_status())

        # Current agent
        layout["agent"].update(self._build_agent())

        # Activity log
        layout["activity"].update(self._build_activity())

        # Features
        layout["features"].update(self._build_features())

        # Footer
        layout["footer"].update(self._build_footer())

        return layout

    def _build_header(self) -> Panel:
        """Build header panel."""
        return Panel(
            Text(f"🔨 ANVIL - Autonomous Development", style="bold cyan", justify="center"),
            style="cyan",
        )

    def _build_status(self) -> Panel:
        """Build status panel."""
        if not self._state:
            return Panel("Loading...", title="Status")

        state = self._state
        runtime_min = state.runtime_seconds / 60

        content = (
            f"Session: [cyan]{state.session_id}[/cyan]\n"
            f"Phase: [yellow]{state.current_phase.upper()}[/yellow]\n"
            f"Runtime: {runtime_min:.0f}m\n"
            f"Iterations: {state.iteration}\n"
            f"Cost: ${state.total_cost_usd:.2f}"
        )

        return Panel(content, title="Status")

    def _build_agent(self) -> Panel:
        """Build agent panel."""
        if not self._current_agent:
            agent_text = "[dim]No active agent[/dim]"
        else:
            agent_text = f"[cyan]{self._current_agent}[/cyan]\n{self._current_message}"

        return Panel(agent_text, title="Active Agent")

    def _build_activity(self) -> Panel:
        """Build activity log panel."""
        if not self._activity_log:
            content = "[dim]No activity yet[/dim]"
        else:
            lines = []
            for timestamp, agent, message in self._activity_log[-8:]:
                lines.append(f"[dim]{timestamp}[/dim] {agent}: {message}")
            content = "\n".join(lines)

        return Panel(content, title="Recent Activity")

    def _build_features(self) -> Panel:
        """Build features panel."""
        if not self._state or not self._state.features:
            return Panel("[dim]No features[/dim]", title="Features")

        table = Table(box=None, show_header=False, padding=(0, 1))
        table.add_column("Status", width=3)
        table.add_column("Name")

        for name, feature in self._state.features.items():
            icon = {
                FeatureStatus.COMPLETED: "[green]✅[/green]",
                FeatureStatus.FAILED: "[red]❌[/red]",
                FeatureStatus.IN_PROGRESS: "[yellow]🔄[/yellow]",
                FeatureStatus.PENDING: "[dim]⏳[/dim]",
                FeatureStatus.BLOCKED: "[red]🚫[/red]",
                FeatureStatus.SKIPPED: "[dim]⏭️[/dim]",
            }.get(feature.status, "?")

            table.add_row(icon, name[:25])

        return Panel(table, title="Features")

    def _build_footer(self) -> Panel:
        """Build footer panel."""
        return Panel(
            "[dim]Press Ctrl+C to pause[/dim]",
            style="dim",
        )

"""Tests for ANVIL Dashboard."""

import pytest
from datetime import datetime

from anvil.cli.dashboard import (
    Dashboard,
    SimpleDashboard,
    DashboardState,
    DashboardMode,
    ActivityLogEntry,
)
from anvil.core.state_machine import Phase
from anvil.memory.state import State, FeatureStatus


class TestActivityLogEntry:
    """Tests for ActivityLogEntry."""

    def test_entry_creation(self):
        """Test creating an activity log entry."""
        entry = ActivityLogEntry(
            timestamp=datetime.now(),
            agent="architect",
            message="Designing system architecture",
        )

        assert entry.agent == "architect"
        assert entry.level == "info"

    def test_entry_with_level(self):
        """Test entry with specific level."""
        entry = ActivityLogEntry(
            timestamp=datetime.now(),
            agent="code-critic",
            message="Security vulnerability found",
            level="error",
        )

        assert entry.level == "error"


class TestDashboardState:
    """Tests for DashboardState."""

    def test_state_defaults(self):
        """Test DashboardState default values."""
        state = DashboardState()

        assert state.session_id == ""
        assert state.project_name == "ANVIL Project"
        assert state.iteration == 0
        assert state.current_phase == Phase.INIT
        assert len(state.activity_log) == 0

    def test_add_activity(self):
        """Test adding activity to state."""
        state = DashboardState()

        state.add_activity("architect", "Starting design")
        state.add_activity("implementer", "Writing code")

        assert len(state.activity_log) == 2
        assert state.activity_log[0].agent == "architect"

    def test_activity_log_limit(self):
        """Test activity log is limited to 100 entries."""
        state = DashboardState()

        # Add more than 100 entries
        for i in range(150):
            state.add_activity("test", f"Message {i}")

        assert len(state.activity_log) == 100
        # Should keep the latest entries
        assert "Message 149" in state.activity_log[-1].message


class TestDashboard:
    """Tests for Dashboard class."""

    def test_dashboard_init(self):
        """Test Dashboard initialization."""
        dashboard = Dashboard()

        assert dashboard.state is not None
        assert dashboard._running is False

    def test_dashboard_phase_labels(self):
        """Test that all phases have labels."""
        dashboard = Dashboard()

        for phase in Phase:
            assert phase in dashboard.PHASE_LABELS

    def test_update_agent(self):
        """Test updating agent activity."""
        dashboard = Dashboard()

        dashboard.update_agent("architect", "Designing components")

        assert dashboard.state.current_agent == "architect"
        assert dashboard.state.agent_message == "Designing components"
        assert len(dashboard.state.activity_log) == 1

    def test_log_activity(self):
        """Test logging activity."""
        dashboard = Dashboard()

        dashboard.log_activity("test-critic", "Running tests", "success")

        assert len(dashboard.state.activity_log) == 1
        assert dashboard.state.activity_log[0].level == "success"

    def test_update_from_state(self):
        """Test updating dashboard from execution state."""
        dashboard = Dashboard()

        state = State(session_id="test-session-12345")
        state.iteration = 5
        state.current_phase = Phase.IMPLEMENTATION.value
        state.current_feature = "auth-feature"
        state.add_feature("auth-feature", "Auth")
        state.features["auth-feature"].status = FeatureStatus.IN_PROGRESS
        state.add_feature("api-feature", "API")
        state.features["api-feature"].status = FeatureStatus.COMPLETED

        dashboard.update_from_state(state)

        assert dashboard.state.session_id == "test-ses"  # Truncated
        assert dashboard.state.iteration == 5
        assert dashboard.state.current_phase == Phase.IMPLEMENTATION
        assert dashboard.state.features_completed == 1
        assert dashboard.state.features_total == 2

    def test_set_callbacks(self):
        """Test setting callbacks."""
        dashboard = Dashboard()

        def on_pause():
            pass

        def on_stop():
            pass

        dashboard.set_callbacks(on_pause=on_pause, on_stop=on_stop)

        assert dashboard._on_pause is not None
        assert dashboard._on_stop is not None

    def test_dashboard_mode_change(self):
        """Test changing dashboard mode."""
        dashboard = Dashboard()

        dashboard.state.mode = DashboardMode.HELP

        assert dashboard.state.mode == DashboardMode.HELP

    def test_stop_dashboard(self):
        """Test stopping dashboard."""
        dashboard = Dashboard()
        dashboard._running = True

        dashboard.stop()

        assert dashboard._running is False


class TestSimpleDashboard:
    """Tests for SimpleDashboard class."""

    def test_simple_dashboard_init(self):
        """Test SimpleDashboard initialization."""
        dashboard = SimpleDashboard()

        assert dashboard._last_phase is None
        assert dashboard._last_feature is None

    def test_update_phase(self, capsys):
        """Test phase update in SimpleDashboard."""
        dashboard = SimpleDashboard()

        dashboard.update_phase(Phase.PLANNING, "test-feature")

        # Should have updated state
        assert dashboard._last_phase == Phase.PLANNING
        assert dashboard._last_feature == "test-feature"

    def test_update_phase_no_repeat(self, capsys):
        """Test that same phase doesn't print twice."""
        dashboard = SimpleDashboard()

        dashboard.update_phase(Phase.PLANNING, "feature")
        dashboard.update_phase(Phase.PLANNING, "feature")

        # _last_phase should still be PLANNING (no change)
        assert dashboard._last_phase == Phase.PLANNING

    def test_log_levels(self, capsys):
        """Test different log levels."""
        dashboard = SimpleDashboard()

        dashboard.log("agent", "Success message", "success")
        dashboard.log("agent", "Warning message", "warning")
        dashboard.log("agent", "Error message", "error")
        dashboard.log("agent", "Info message", "info")

        # All messages should be logged (we can't easily check color output)
        captured = capsys.readouterr()
        assert "Success message" in captured.out
        assert "Warning message" in captured.out


class TestDashboardRendering:
    """Tests for Dashboard rendering methods."""

    def test_render_returns_layout(self):
        """Test that render returns a Layout."""
        from rich.layout import Layout

        dashboard = Dashboard()
        result = dashboard.render()

        assert isinstance(result, Layout)

    def test_render_help_mode(self):
        """Test rendering in help mode."""
        from rich.panel import Panel

        dashboard = Dashboard()
        dashboard.state.mode = DashboardMode.HELP

        result = dashboard.render()

        # In help mode, should return a Panel
        assert isinstance(result, Panel)

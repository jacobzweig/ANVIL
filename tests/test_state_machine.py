"""Tests for state machine."""

import pytest
from datetime import datetime

from anvil.core.state_machine import (
    StateMachine,
    Phase,
    PhaseTransition,
    InvalidTransitionError,
)


class TestStateMachine:
    """Tests for StateMachine."""

    def test_initial_state(self):
        """Test initial state is INIT."""
        machine = StateMachine()
        assert machine.current_phase == Phase.INIT

    def test_custom_initial_state(self):
        """Test custom initial state."""
        machine = StateMachine(Phase.PLANNING)
        assert machine.current_phase == Phase.PLANNING

    def test_valid_transition(self):
        """Test valid state transition."""
        machine = StateMachine()

        transition = machine.transition(Phase.PLANNING, "Starting planning")

        assert machine.current_phase == Phase.PLANNING
        assert transition.from_phase == Phase.INIT
        assert transition.to_phase == Phase.PLANNING
        assert transition.reason == "Starting planning"
        assert len(machine.history) == 1

    def test_invalid_transition(self):
        """Test invalid state transition raises error."""
        machine = StateMachine()

        with pytest.raises(InvalidTransitionError):
            machine.transition(Phase.IMPLEMENTATION, "Skip to implementation")

    def test_can_transition(self):
        """Test checking if transition is valid."""
        machine = StateMachine()

        assert machine.can_transition(Phase.PLANNING) is True
        assert machine.can_transition(Phase.STOPPED) is True
        assert machine.can_transition(Phase.IMPLEMENTATION) is False

    def test_get_valid_transitions(self):
        """Test getting all valid transitions."""
        machine = StateMachine()

        valid = machine.get_valid_transitions()

        assert Phase.PLANNING in valid
        assert Phase.STOPPED in valid
        assert Phase.IMPLEMENTATION not in valid

    def test_terminal_state(self):
        """Test terminal state detection."""
        machine = StateMachine()
        assert machine.is_terminal() is False

        machine.transition(Phase.STOPPED, "Stopping")
        assert machine.is_terminal() is True

    def test_interrupted_state(self):
        """Test interrupted state detection."""
        machine = StateMachine(Phase.PLANNING)
        assert machine.is_interrupted() is False

        machine.transition(Phase.PAUSED, "User paused")
        assert machine.is_interrupted() is True

    def test_phase_before_interruption(self):
        """Test tracking phase before interruption."""
        machine = StateMachine(Phase.IMPLEMENTATION)

        machine.transition(Phase.BLOCKED, "Blocked by issue")

        assert machine.get_phase_before_interruption() == Phase.IMPLEMENTATION

    def test_resume_from_interruption(self):
        """Test resuming from interrupted state."""
        machine = StateMachine(Phase.IMPLEMENTATION)
        machine.transition(Phase.PAUSED, "User paused")

        transition = machine.resume_from_interruption()

        assert machine.current_phase == Phase.IMPLEMENTATION
        assert transition is not None
        assert transition.from_phase == Phase.PAUSED

    def test_resume_from_non_interrupted_state(self):
        """Test resuming from non-interrupted state returns None."""
        machine = StateMachine(Phase.PLANNING)

        result = machine.resume_from_interruption()

        assert result is None

    def test_phase_index(self):
        """Test getting phase index."""
        machine = StateMachine(Phase.PLANNING)
        assert machine.get_phase_index() == 0

        machine = StateMachine(Phase.IMPLEMENTATION)
        assert machine.get_phase_index() == 3

        machine = StateMachine(Phase.INIT)
        assert machine.get_phase_index() == -1

    def test_serialization(self):
        """Test serialization and deserialization."""
        machine = StateMachine()
        machine.transition(Phase.PLANNING, "Start")
        machine.transition(Phase.SPECIFYING, "Next")

        data = machine.to_dict()
        restored = StateMachine.from_dict(data)

        assert restored.current_phase == Phase.SPECIFYING
        assert len(restored.history) == 2
        assert restored.history[0].from_phase == Phase.INIT


class TestPhaseTransition:
    """Tests for PhaseTransition."""

    def test_transition_has_timestamp(self):
        """Test transition has timestamp."""
        transition = PhaseTransition(
            from_phase=Phase.INIT,
            to_phase=Phase.PLANNING,
            reason="Test",
        )

        assert isinstance(transition.timestamp, datetime)

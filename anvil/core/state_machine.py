"""State machine for managing development phases."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Phase(Enum):
    """Development phases in the ANVIL loop."""

    INIT = "init"
    PLANNING = "planning"
    SPECIFYING = "specifying"
    TEST_IMPLEMENTATION = "test_implementation"
    IMPLEMENTATION = "implementation"
    VERIFICATION = "verification"
    MUTATION_TESTING = "mutation_testing"
    ADVERSARIAL = "adversarial"
    E2E = "e2e"
    REFLECTION = "reflection"
    COMPLETE = "complete"
    BLOCKED = "blocked"
    PAUSED = "paused"
    STOPPED = "stopped"


@dataclass
class PhaseTransition:
    """Record of a phase transition."""

    from_phase: Phase
    to_phase: Phase
    reason: str
    timestamp: datetime = field(default_factory=datetime.utcnow)


# Valid phase transitions
VALID_TRANSITIONS: dict[Phase, set[Phase]] = {
    Phase.INIT: {Phase.PLANNING, Phase.STOPPED},
    Phase.PLANNING: {
        Phase.SPECIFYING,
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.SPECIFYING: {
        Phase.TEST_IMPLEMENTATION,
        Phase.PLANNING,  # Rejected by critic
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.TEST_IMPLEMENTATION: {
        Phase.IMPLEMENTATION,
        Phase.SPECIFYING,  # Rejected by critic
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.IMPLEMENTATION: {
        Phase.VERIFICATION,
        Phase.TEST_IMPLEMENTATION,  # Need more tests
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.VERIFICATION: {
        Phase.MUTATION_TESTING,
        Phase.IMPLEMENTATION,  # Rejected by critic
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.MUTATION_TESTING: {
        Phase.ADVERSARIAL,
        Phase.TEST_IMPLEMENTATION,  # Score too low
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.ADVERSARIAL: {
        Phase.E2E,
        Phase.REFLECTION,  # Skip E2E if no UI
        Phase.IMPLEMENTATION,  # Vulnerabilities found
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.E2E: {
        Phase.REFLECTION,
        Phase.IMPLEMENTATION,  # E2E failures
        Phase.BLOCKED,
        Phase.PAUSED,
        Phase.STOPPED,
    },
    Phase.REFLECTION: {
        Phase.COMPLETE,
        Phase.PLANNING,  # Start next feature
        Phase.STOPPED,
    },
    Phase.COMPLETE: {
        Phase.PLANNING,  # Start next feature
        Phase.STOPPED,
    },
    Phase.BLOCKED: {
        Phase.PLANNING,
        Phase.SPECIFYING,
        Phase.TEST_IMPLEMENTATION,
        Phase.IMPLEMENTATION,
        Phase.VERIFICATION,
        Phase.MUTATION_TESTING,
        Phase.ADVERSARIAL,
        Phase.E2E,
        Phase.REFLECTION,
        Phase.STOPPED,
    },
    Phase.PAUSED: {
        Phase.PLANNING,
        Phase.SPECIFYING,
        Phase.TEST_IMPLEMENTATION,
        Phase.IMPLEMENTATION,
        Phase.VERIFICATION,
        Phase.MUTATION_TESTING,
        Phase.ADVERSARIAL,
        Phase.E2E,
        Phase.REFLECTION,
        Phase.STOPPED,
    },
    Phase.STOPPED: set(),  # Terminal state
}


class InvalidTransitionError(Exception):
    """Raised when an invalid phase transition is attempted."""

    pass


class StateMachine:
    """Manages phase transitions and state history."""

    def __init__(self, initial_phase: Phase = Phase.INIT):
        self.current_phase = initial_phase
        self.history: list[PhaseTransition] = []
        self._phase_before_interruption: Optional[Phase] = None

    def can_transition(self, to_phase: Phase) -> bool:
        """Check if a transition to the given phase is valid."""
        return to_phase in VALID_TRANSITIONS.get(self.current_phase, set())

    def transition(self, to_phase: Phase, reason: str = "") -> PhaseTransition:
        """Transition to a new phase.

        Args:
            to_phase: The phase to transition to.
            reason: The reason for the transition.

        Returns:
            The transition record.

        Raises:
            InvalidTransitionError: If the transition is not valid.
        """
        if not self.can_transition(to_phase):
            raise InvalidTransitionError(
                f"Cannot transition from {self.current_phase.value} to {to_phase.value}"
            )

        transition = PhaseTransition(
            from_phase=self.current_phase,
            to_phase=to_phase,
            reason=reason,
        )
        self.history.append(transition)

        # Track phase before interruption for resume
        if to_phase in (Phase.BLOCKED, Phase.PAUSED):
            self._phase_before_interruption = self.current_phase

        self.current_phase = to_phase
        return transition

    def get_valid_transitions(self) -> set[Phase]:
        """Get all valid transitions from the current phase."""
        return VALID_TRANSITIONS.get(self.current_phase, set())

    def get_phase_before_interruption(self) -> Optional[Phase]:
        """Get the phase that was active before an interruption."""
        return self._phase_before_interruption

    def resume_from_interruption(self) -> Optional[PhaseTransition]:
        """Resume from a blocked or paused state.

        Returns:
            The transition record, or None if not in an interrupted state.
        """
        if self.current_phase not in (Phase.BLOCKED, Phase.PAUSED):
            return None

        if self._phase_before_interruption is None:
            return None

        return self.transition(
            self._phase_before_interruption,
            reason=f"Resumed from {self.current_phase.value}",
        )

    def is_terminal(self) -> bool:
        """Check if the current phase is a terminal state."""
        return self.current_phase == Phase.STOPPED

    def reset_for_new_feature(self) -> None:
        """Reset the state machine to INIT for starting a new feature.

        This allows transitioning from any state to INIT -> PLANNING.
        """
        self.current_phase = Phase.INIT
        self._phase_before_interruption = None

    def is_interrupted(self) -> bool:
        """Check if the state machine is in an interrupted state."""
        return self.current_phase in (Phase.BLOCKED, Phase.PAUSED)

    def get_phase_index(self) -> int:
        """Get the index of the current phase in the main loop.

        Returns -1 for non-loop phases (INIT, BLOCKED, PAUSED, STOPPED).
        """
        main_phases = [
            Phase.PLANNING,
            Phase.SPECIFYING,
            Phase.TEST_IMPLEMENTATION,
            Phase.IMPLEMENTATION,
            Phase.VERIFICATION,
            Phase.MUTATION_TESTING,
            Phase.ADVERSARIAL,
            Phase.E2E,
            Phase.REFLECTION,
            Phase.COMPLETE,
        ]
        try:
            return main_phases.index(self.current_phase)
        except ValueError:
            return -1

    def to_dict(self) -> dict:
        """Serialize the state machine to a dictionary."""
        return {
            "current_phase": self.current_phase.value,
            "phase_before_interruption": (
                self._phase_before_interruption.value
                if self._phase_before_interruption
                else None
            ),
            "history": [
                {
                    "from_phase": t.from_phase.value,
                    "to_phase": t.to_phase.value,
                    "reason": t.reason,
                    "timestamp": t.timestamp.isoformat(),
                }
                for t in self.history
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "StateMachine":
        """Deserialize a state machine from a dictionary."""
        machine = cls(Phase(data["current_phase"]))

        if data.get("phase_before_interruption"):
            machine._phase_before_interruption = Phase(data["phase_before_interruption"])

        for t in data.get("history", []):
            machine.history.append(
                PhaseTransition(
                    from_phase=Phase(t["from_phase"]),
                    to_phase=Phase(t["to_phase"]),
                    reason=t["reason"],
                    timestamp=datetime.fromisoformat(t["timestamp"]),
                )
            )

        return machine

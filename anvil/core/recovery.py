"""Error recovery strategies."""

from dataclasses import dataclass
from typing import Optional, Callable, Awaitable
from enum import Enum

from anvil.memory.state import State, FeatureStatus
from anvil.core.state_machine import Phase


class RecoveryAction(Enum):
    """Possible recovery actions."""

    RETRY = "retry"
    SKIP = "skip"
    ROLLBACK = "rollback"
    ESCALATE = "escalate"
    ABORT = "abort"


@dataclass
class RecoveryDecision:
    """Decision about how to recover from an error."""

    action: RecoveryAction
    reason: str
    target_phase: Optional[Phase] = None
    message: Optional[str] = None


class RecoveryManager:
    """Manages error recovery strategies."""

    def __init__(self, max_retries: int = 3):
        self.max_retries = max_retries
        self._retry_counts: dict[str, int] = {}  # feature_name:phase -> retry count
        self._feature_retry_counts: dict[str, int] = {}  # feature_name -> total feature retry count

    def get_retry_count(self, feature_name: str) -> int:
        """Get the number of times a feature has been retried.

        Args:
            feature_name: The feature name.

        Returns:
            Number of retry attempts for this feature.
        """
        return self._feature_retry_counts.get(feature_name, 0)

    def increment_feature_retry(self, feature_name: str) -> int:
        """Increment the retry count for a feature.

        Args:
            feature_name: The feature name.

        Returns:
            New retry count.
        """
        current = self._feature_retry_counts.get(feature_name, 0)
        self._feature_retry_counts[feature_name] = current + 1
        return current + 1

    def get_recovery_action(
        self,
        error: Exception,
        state: State,
        current_phase: Phase,
    ) -> RecoveryDecision:
        """Determine the appropriate recovery action for an error.

        Args:
            error: The exception that occurred.
            state: Current execution state.
            current_phase: The phase where the error occurred.

        Returns:
            RecoveryDecision with the recommended action.
        """
        feature_name = state.current_feature or "unknown"
        error_type = type(error).__name__
        error_msg = str(error)

        # Check retry count
        retry_key = f"{feature_name}:{current_phase.value}"
        current_retries = self._retry_counts.get(retry_key, 0)

        # Timeout errors - retry with backoff
        if "timeout" in error_type.lower() or "timeout" in error_msg.lower():
            if current_retries < self.max_retries:
                self._retry_counts[retry_key] = current_retries + 1
                return RecoveryDecision(
                    action=RecoveryAction.RETRY,
                    reason=f"Timeout error, retry {current_retries + 1}/{self.max_retries}",
                    target_phase=current_phase,
                )
            else:
                return RecoveryDecision(
                    action=RecoveryAction.ESCALATE,
                    reason="Max retries exceeded for timeout",
                    message=f"Phase {current_phase.value} timed out {self.max_retries} times",
                )

        # API errors - check if transient
        if "api" in error_type.lower() or "rate" in error_msg.lower():
            if current_retries < self.max_retries:
                self._retry_counts[retry_key] = current_retries + 1
                return RecoveryDecision(
                    action=RecoveryAction.RETRY,
                    reason=f"API error, retry {current_retries + 1}/{self.max_retries}",
                    target_phase=current_phase,
                )

        # Validation errors - usually need human input
        if "validation" in error_type.lower() or "invalid" in error_msg.lower():
            return RecoveryDecision(
                action=RecoveryAction.ESCALATE,
                reason="Validation error requires clarification",
                message=error_msg,
            )

        # File/permission errors
        if "permission" in error_msg.lower() or "access denied" in error_msg.lower():
            return RecoveryDecision(
                action=RecoveryAction.ABORT,
                reason="Permission error - cannot proceed",
                message=error_msg,
            )

        # Unknown errors - try retry first, then escalate
        if current_retries < self.max_retries:
            self._retry_counts[retry_key] = current_retries + 1
            return RecoveryDecision(
                action=RecoveryAction.RETRY,
                reason=f"Unknown error, retry {current_retries + 1}/{self.max_retries}",
                target_phase=current_phase,
            )
        else:
            return RecoveryDecision(
                action=RecoveryAction.ESCALATE,
                reason="Unknown error after max retries",
                message=error_msg,
            )

    def reset_retries(self, feature_name: str, phase: Optional[Phase] = None) -> None:
        """Reset retry counts for a feature or specific phase.

        Args:
            feature_name: The feature name.
            phase: Optional specific phase to reset. If None, resets all phases.
        """
        keys_to_remove = []
        for key in self._retry_counts:
            if key.startswith(f"{feature_name}:"):
                if phase is None or key.endswith(f":{phase.value}"):
                    keys_to_remove.append(key)

        for key in keys_to_remove:
            del self._retry_counts[key]

        # Also reset feature-level retry count if resetting all phases
        if phase is None and feature_name in self._feature_retry_counts:
            del self._feature_retry_counts[feature_name]

    def should_skip_feature(self, state: State, feature_name: str) -> bool:
        """Check if a feature should be skipped due to too many failures.

        Args:
            state: Current execution state.
            feature_name: The feature to check.

        Returns:
            True if the feature should be skipped.
        """
        feature = state.features.get(feature_name)
        if not feature:
            return False

        # Skip if feature has failed too many times
        total_retries = sum(
            count for key, count in self._retry_counts.items()
            if key.startswith(f"{feature_name}:")
        )

        return total_retries >= self.max_retries * 3  # 3 phases worth of retries

    async def execute_with_recovery(
        self,
        operation: Callable[[], Awaitable],
        state: State,
        current_phase: Phase,
    ) -> tuple[bool, Optional[Exception]]:
        """Execute an operation with automatic recovery.

        Args:
            operation: The async operation to execute.
            state: Current execution state.
            current_phase: The current phase.

        Returns:
            Tuple of (success, exception if failed).
        """
        try:
            await operation()
            return True, None
        except Exception as e:
            decision = self.get_recovery_action(e, state, current_phase)

            if decision.action == RecoveryAction.RETRY:
                # Retry logic would go here
                # For now, just return the error
                return False, e
            elif decision.action == RecoveryAction.SKIP:
                # Mark feature as skipped
                return True, None
            else:
                return False, e

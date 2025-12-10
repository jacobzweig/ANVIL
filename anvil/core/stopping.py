"""Stopping criteria evaluation."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from anvil.config.schema import AnvilConfig
from anvil.memory.state import State, FeatureStatus


@dataclass
class StopDecision:
    """Decision about whether to stop execution."""

    stop: bool
    reason: str = ""
    message: str = ""


class StoppingEvaluator:
    """Evaluates stopping criteria."""

    def __init__(self, config: AnvilConfig):
        self.config = config

    def should_stop(self, state: State) -> StopDecision:
        """Check if execution should stop.

        Args:
            state: Current execution state.

        Returns:
            StopDecision with stop flag and reason.
        """
        # Success - all features complete
        if self._all_features_complete(state):
            return StopDecision(
                stop=True,
                reason="SUCCESS",
                message="All features completed and verified",
            )

        # Iteration limit
        if state.iteration >= self.config.limits.max_iterations:
            return StopDecision(
                stop=True,
                reason="ITERATION_LIMIT",
                message=f"Reached max iterations ({self.config.limits.max_iterations})",
            )

        # Cost limit
        if state.total_cost_usd >= self.config.limits.max_cost_usd:
            return StopDecision(
                stop=True,
                reason="COST_LIMIT",
                message=f"Reached cost limit (${self.config.limits.max_cost_usd})",
            )

        # Time limit
        runtime_minutes = state.runtime_seconds / 60
        if runtime_minutes >= self.config.limits.max_runtime_minutes:
            return StopDecision(
                stop=True,
                reason="TIME_LIMIT",
                message=f"Reached time limit ({self.config.limits.max_runtime_minutes} min)",
            )

        # Consecutive failures
        if state.consecutive_failures >= self.config.limits.max_consecutive_failures:
            return StopDecision(
                stop=True,
                reason="FAILURE_LIMIT",
                message="Too many consecutive failures",
            )

        # Human requested stop
        if state.stop_requested:
            return StopDecision(
                stop=True,
                reason="USER_REQUESTED",
                message="Stop requested by user",
            )

        return StopDecision(stop=False)

    def _all_features_complete(self, state: State) -> bool:
        """Check if all features are complete."""
        if not state.features:
            return False

        for feature in state.features.values():
            if feature.status not in (FeatureStatus.COMPLETED, FeatureStatus.SKIPPED):
                return False

        return True

    def get_progress_summary(self, state: State) -> dict:
        """Get a summary of progress toward completion."""
        total_features = len(state.features)
        completed = len([f for f in state.features.values() if f.status == FeatureStatus.COMPLETED])
        failed = len([f for f in state.features.values() if f.status == FeatureStatus.FAILED])
        in_progress = len([f for f in state.features.values() if f.status == FeatureStatus.IN_PROGRESS])
        pending = len([f for f in state.features.values() if f.status == FeatureStatus.PENDING])

        return {
            "total_features": total_features,
            "completed": completed,
            "failed": failed,
            "in_progress": in_progress,
            "pending": pending,
            "completion_percentage": (completed / total_features * 100) if total_features > 0 else 0,
            "iteration": state.iteration,
            "max_iterations": self.config.limits.max_iterations,
            "cost_usd": state.total_cost_usd,
            "max_cost_usd": self.config.limits.max_cost_usd,
            "runtime_minutes": state.runtime_seconds / 60,
            "max_runtime_minutes": self.config.limits.max_runtime_minutes,
        }

    def should_warn(self, state: State) -> Optional[str]:
        """Check if any warning thresholds are crossed.

        Returns a warning message if applicable, None otherwise.
        """
        warnings = []

        # Cost warning at 80%
        cost_percentage = state.total_cost_usd / self.config.limits.max_cost_usd
        if cost_percentage >= 0.8:
            warnings.append(f"Cost at {cost_percentage:.0%} of limit")

        # Time warning at 80%
        runtime_minutes = state.runtime_seconds / 60
        time_percentage = runtime_minutes / self.config.limits.max_runtime_minutes
        if time_percentage >= 0.8:
            warnings.append(f"Runtime at {time_percentage:.0%} of limit")

        # Iteration warning at 80%
        iter_percentage = state.iteration / self.config.limits.max_iterations
        if iter_percentage >= 0.8:
            warnings.append(f"Iterations at {iter_percentage:.0%} of limit")

        if warnings:
            return "; ".join(warnings)
        return None

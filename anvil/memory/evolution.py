"""Methodology evolution - adaptive process improvement."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from pathlib import Path

from anvil.memory.store import MemoryStore
from anvil.memory.methodology import Methodology, MethodologyChange


@dataclass
class EvolutionMetrics:
    """Metrics used to evaluate methodology effectiveness."""

    bugs_per_feature: float = 0.0
    iterations_per_feature: float = 0.0
    security_issues_found: int = 0
    test_coverage: float = 0.0
    mutation_score: float = 0.0
    gate_failure_rate: float = 0.0


class MethodologyEvolution:
    """Manages methodology evolution based on outcomes."""

    def __init__(self, memory: MemoryStore):
        self.memory = memory
        self._baseline_metrics: Optional[EvolutionMetrics] = None

    async def analyze_and_evolve(
        self,
        current_metrics: EvolutionMetrics,
        feature_name: str,
    ) -> list[MethodologyChange]:
        """Analyze current performance and suggest methodology improvements.

        Returns a list of changes that were applied.
        """
        changes: list[MethodologyChange] = []
        methodology = await self.memory.read_methodology()

        # Compare to baseline if available
        if self._baseline_metrics:
            changes.extend(
                await self._suggest_improvements(
                    methodology,
                    self._baseline_metrics,
                    current_metrics,
                    feature_name,
                )
            )

        # Update baseline
        self._baseline_metrics = current_metrics

        # Apply changes
        for change in changes:
            methodology.record_change(change)

        if changes:
            await self.memory.write_methodology(methodology)

        return changes

    async def _suggest_improvements(
        self,
        methodology: Methodology,
        baseline: EvolutionMetrics,
        current: EvolutionMetrics,
        feature_name: str,
    ) -> list[MethodologyChange]:
        """Suggest improvements based on metric changes."""
        changes = []

        # If bugs per feature increased, tighten quality gates
        if current.bugs_per_feature > baseline.bugs_per_feature * 1.2:
            changes.append(
                MethodologyChange(
                    timestamp=datetime.utcnow(),
                    change="Increased code review strictness",
                    reason=f"Bug rate increased from {baseline.bugs_per_feature:.2f} to {current.bugs_per_feature:.2f}",
                    impact="Code critic will reject on medium severity issues",
                    phase_affected="verification",
                )
            )

        # If too many iterations, review test specification process
        if current.iterations_per_feature > baseline.iterations_per_feature * 1.5:
            changes.append(
                MethodologyChange(
                    timestamp=datetime.utcnow(),
                    change="Enhanced test specification review",
                    reason=f"Iterations per feature increased from {baseline.iterations_per_feature:.1f} to {current.iterations_per_feature:.1f}",
                    impact="Test critic will require more comprehensive scenarios",
                    phase_affected="specifying",
                )
            )

        # If security issues found in adversarial phase, add earlier checks
        if current.security_issues_found > 0 and baseline.security_issues_found == 0:
            changes.append(
                MethodologyChange(
                    timestamp=datetime.utcnow(),
                    change="Added security checklist to implementation",
                    reason=f"Security issues found in feature {feature_name}",
                    impact="Implementer will verify security checklist before completion",
                    phase_affected="implementation",
                )
            )

        # If mutation score dropped, strengthen test requirements
        if current.mutation_score < baseline.mutation_score * 0.9:
            changes.append(
                MethodologyChange(
                    timestamp=datetime.utcnow(),
                    change="Raised mutation score threshold",
                    reason=f"Mutation score dropped from {baseline.mutation_score:.1%} to {current.mutation_score:.1%}",
                    impact="Higher bar for test quality",
                    phase_affected="mutation_testing",
                )
            )

        return changes

    async def add_manual_improvement(
        self,
        change: str,
        reason: str,
        impact: str,
        phase_affected: Optional[str] = None,
    ) -> MethodologyChange:
        """Manually add a methodology improvement."""
        methodology = await self.memory.read_methodology()

        change_record = MethodologyChange(
            timestamp=datetime.utcnow(),
            change=change,
            reason=reason,
            impact=impact,
            phase_affected=phase_affected,
        )

        methodology.record_change(change_record)
        await self.memory.write_methodology(methodology)

        return change_record

    async def get_evolution_history(self) -> list[MethodologyChange]:
        """Get the history of methodology changes."""
        methodology = await self.memory.read_methodology()
        return methodology.evolution_history

    async def reset_baseline(self) -> None:
        """Reset the baseline metrics."""
        self._baseline_metrics = None

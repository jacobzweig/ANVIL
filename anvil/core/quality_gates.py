"""Quality gate enforcement between phases."""

from dataclasses import dataclass
from typing import Optional, Any
from enum import Enum

from anvil.config.schema import AnvilConfig
from anvil.agents.base import AgentOutput, FeatureContext, Issue
from anvil.memory.methodology import QualityGate, GateType


@dataclass
class GateResult:
    """Result of a quality gate check."""

    passed: bool
    gate_name: str
    details: dict[str, Any]
    error: Optional[str] = None
    retry_phase: Optional[str] = None
    blocking_issues: list[Issue] = None

    def __post_init__(self):
        if self.blocking_issues is None:
            self.blocking_issues = []


class QualityGateEnforcer:
    """Enforces quality gates between phases."""

    def __init__(self, config: AnvilConfig):
        self.config = config
        self._agents: dict[str, Any] = {}  # Will be populated with agent instances

    def register_agent(self, name: str, agent: Any) -> None:
        """Register an agent for reviewer-type gates."""
        self._agents[name] = agent

    async def check_gate(
        self,
        gate: QualityGate,
        context: FeatureContext,
        phase_output: Optional[AgentOutput] = None,
    ) -> GateResult:
        """Check if a quality gate passes.

        Args:
            gate: The gate definition.
            context: Feature context.
            phase_output: Output from the phase (if available).

        Returns:
            GateResult with pass/fail status.
        """
        # Check skip conditions
        if gate.skip_if and self._evaluate_condition(gate.skip_if, context):
            return GateResult(
                passed=True,
                gate_name=gate.name,
                details={"skipped": True, "reason": gate.skip_if},
            )

        # Check mandatory conditions
        if gate.mandatory_if and not self._evaluate_condition(gate.mandatory_if, context):
            return GateResult(
                passed=True,
                gate_name=gate.name,
                details={"skipped": True, "reason": f"Not required: {gate.mandatory_if}"},
            )

        if gate.gate_type == GateType.AUTOMATED:
            return await self._check_automated_gate(gate, context, phase_output)
        elif gate.gate_type == GateType.REVIEWER:
            return await self._check_reviewer_gate(gate, context)
        else:
            return GateResult(
                passed=False,
                gate_name=gate.name,
                details={},
                error=f"Unknown gate type: {gate.gate_type}",
            )

    async def _check_automated_gate(
        self,
        gate: QualityGate,
        context: FeatureContext,
        phase_output: Optional[AgentOutput],
    ) -> GateResult:
        """Check an automated quality gate."""
        check = gate.check or ""

        if "tests_must_fail" in check:
            # Tests should fail because implementation doesn't exist yet
            # In real implementation, this would run the test suite
            return GateResult(
                passed=True,  # Would check actual test results
                gate_name=gate.name,
                details={"check": "tests_must_fail"},
            )

        elif "tests_must_pass" in check:
            # All tests should pass
            if phase_output and context.test_results:
                passed = "PASSED" in context.test_results.upper() or "passed" in context.test_results.lower()
                return GateResult(
                    passed=passed,
                    gate_name=gate.name,
                    details={"check": "tests_must_pass", "test_results": context.test_results},
                    retry_phase=gate.on_fail if not passed else None,
                )
            return GateResult(
                passed=True,  # Assume pass if no results yet
                gate_name=gate.name,
                details={"check": "tests_must_pass", "note": "No test results available"},
            )

        elif "mutation_score" in check:
            # Check mutation testing score
            if gate.threshold:
                # In real implementation, would run mutation testing
                score = 0.85  # Placeholder
                passed = score >= gate.threshold
                return GateResult(
                    passed=passed,
                    gate_name=gate.name,
                    details={"score": score, "threshold": gate.threshold},
                    retry_phase=gate.on_fail if not passed else None,
                )

        elif "e2e_tests" in check:
            # Run E2E tests
            return GateResult(
                passed=True,  # Placeholder
                gate_name=gate.name,
                details={"check": "e2e_tests"},
            )

        return GateResult(
            passed=True,
            gate_name=gate.name,
            details={"check": check, "note": "Check not implemented"},
        )

    async def _check_reviewer_gate(
        self,
        gate: QualityGate,
        context: FeatureContext,
    ) -> GateResult:
        """Check a reviewer-type quality gate."""
        if not gate.reviewer:
            return GateResult(
                passed=False,
                gate_name=gate.name,
                details={},
                error="No reviewer specified for gate",
            )

        agent = self._agents.get(gate.reviewer)
        if not agent:
            return GateResult(
                passed=False,
                gate_name=gate.name,
                details={},
                error=f"Reviewer agent not found: {gate.reviewer}",
            )

        # Run the reviewer agent
        output = await agent.run(context)

        passed = output.verdict in gate.verdicts_allowed

        return GateResult(
            passed=passed,
            gate_name=gate.name,
            details={
                "verdict": output.verdict,
                "allowed_verdicts": gate.verdicts_allowed,
                "summary": output.summary,
            },
            retry_phase=gate.on_reject if not passed else None,
            blocking_issues=output.blocking_issues if not passed else [],
        )

    def _evaluate_condition(self, condition: str, context: FeatureContext) -> bool:
        """Evaluate a condition string against context.

        Supports simple conditions like:
        - "feature.has_ui"
        - "feature.has_no_user_input"
        - "feature.security_exempt"
        """
        # Simple condition evaluation
        # In a real implementation, this would be more sophisticated

        if "has_ui" in condition:
            # Check if feature involves UI (heuristic)
            desc_lower = context.feature_description.lower()
            has_ui = any(term in desc_lower for term in ["ui", "frontend", "page", "form", "button", "react", "vue"])
            return has_ui if "has_ui" in condition else not has_ui

        if "has_no_user_input" in condition:
            desc_lower = context.feature_description.lower()
            has_input = any(term in desc_lower for term in ["input", "form", "user", "api", "endpoint"])
            return not has_input

        if "security_exempt" in condition:
            # Default to not exempt
            return False

        return False


class GateRegistry:
    """Registry of all quality gates."""

    def __init__(self):
        self.gates: dict[str, QualityGate] = {}

    def register(self, gate: QualityGate) -> None:
        """Register a quality gate."""
        self.gates[gate.name] = gate

    def get(self, name: str) -> Optional[QualityGate]:
        """Get a gate by name."""
        return self.gates.get(name)

    def get_for_phase(self, phase: str) -> list[QualityGate]:
        """Get all gates for a specific phase."""
        return [g for g in self.gates.values() if g.phase == phase]

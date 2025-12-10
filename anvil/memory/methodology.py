"""Methodology layer - how ANVIL operates (can evolve)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Any
from enum import Enum


class GateType(Enum):
    """Type of quality gate."""

    AUTOMATED = "automated"
    REVIEWER = "reviewer"


@dataclass
class QualityGate:
    """Definition of a quality gate."""

    name: str
    description: str
    phase: str
    gate_type: GateType
    reviewer: Optional[str] = None  # Agent name for reviewer type
    check: Optional[str] = None  # Check expression for automated type
    verdicts_allowed: list[str] = field(default_factory=lambda: ["APPROVE"])
    on_fail: Optional[str] = None  # Phase to return to on failure
    on_reject: Optional[str] = None  # Phase to return to on rejection
    mandatory: bool = True
    mandatory_if: Optional[str] = None  # Condition for mandatory
    skip_if: Optional[str] = None  # Condition to skip
    timeout_seconds: int = 240
    threshold: Optional[float] = None  # For score-based gates


@dataclass
class ProcessPhase:
    """Definition of a development phase."""

    name: str
    required: bool = True
    agent: Optional[str] = None
    tool: Optional[str] = None
    mode: Optional[str] = None  # e.g., "test_only" for implementer
    outputs: list[str] = field(default_factory=list)
    verification: Optional[str] = None  # e.g., "tests_must_fail"
    quality_gate: Optional[QualityGate] = None
    retry_phase: Optional[str] = None
    required_if: Optional[str] = None  # Condition for required
    skip_condition: Optional[str] = None
    always_run: bool = False


@dataclass
class MethodologyChange:
    """Record of a methodology evolution."""

    timestamp: datetime
    change: str
    reason: str
    impact: str
    phase_affected: Optional[str] = None


@dataclass
class Methodology:
    """The development methodology configuration."""

    version: str = "1.0"
    last_updated: datetime = field(default_factory=datetime.utcnow)
    phases: list[ProcessPhase] = field(default_factory=list)
    quality_gates: dict[str, QualityGate] = field(default_factory=dict)
    anti_patterns: list[str] = field(default_factory=list)
    evolution_history: list[MethodologyChange] = field(default_factory=list)

    def get_phase(self, name: str) -> Optional[ProcessPhase]:
        """Get a phase by name."""
        for phase in self.phases:
            if phase.name == name:
                return phase
        return None

    def get_quality_gate(self, name: str) -> Optional[QualityGate]:
        """Get a quality gate by name."""
        return self.quality_gates.get(name)

    def add_anti_pattern(self, pattern: str) -> None:
        """Add an anti-pattern to avoid."""
        if pattern not in self.anti_patterns:
            self.anti_patterns.append(pattern)
            self.last_updated = datetime.utcnow()

    def record_change(self, change: MethodologyChange) -> None:
        """Record a methodology evolution."""
        self.evolution_history.append(change)
        self.last_updated = datetime.utcnow()

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "version": self.version,
            "last_updated": self.last_updated.isoformat(),
            "phases": [
                {
                    "name": p.name,
                    "required": p.required,
                    "agent": p.agent,
                    "tool": p.tool,
                    "mode": p.mode,
                    "outputs": p.outputs,
                    "verification": p.verification,
                    "quality_gate": (
                        {
                            "reviewer": p.quality_gate.reviewer,
                            "must_pass": p.quality_gate.mandatory,
                            "retry_phase": p.quality_gate.on_reject,
                        }
                        if p.quality_gate
                        else None
                    ),
                    "retry_phase": p.retry_phase,
                    "required_if": p.required_if,
                    "skip_condition": p.skip_condition,
                    "always_run": p.always_run,
                }
                for p in self.phases
            ],
            "quality_gates": {
                name: {
                    "description": gate.description,
                    "phase": gate.phase,
                    "type": gate.gate_type.value,
                    "reviewer": gate.reviewer,
                    "check": gate.check,
                    "verdicts_allowed": gate.verdicts_allowed,
                    "on_fail": gate.on_fail,
                    "on_reject": gate.on_reject,
                    "mandatory": gate.mandatory,
                    "mandatory_if": gate.mandatory_if,
                    "skip_if": gate.skip_if,
                    "timeout_seconds": gate.timeout_seconds,
                    "threshold": gate.threshold,
                }
                for name, gate in self.quality_gates.items()
            },
            "anti_patterns": self.anti_patterns,
            "evolution_history": [
                {
                    "timestamp": c.timestamp.isoformat(),
                    "change": c.change,
                    "reason": c.reason,
                    "impact": c.impact,
                    "phase_affected": c.phase_affected,
                }
                for c in self.evolution_history
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Methodology":
        """Deserialize from dictionary."""
        methodology = cls(
            version=data.get("version", "1.0"),
            last_updated=datetime.fromisoformat(data["last_updated"])
            if data.get("last_updated")
            else datetime.utcnow(),
        )

        # Parse phases
        for p in data.get("phases", []):
            quality_gate = None
            if p.get("quality_gate"):
                qg = p["quality_gate"]
                quality_gate = QualityGate(
                    name=f"{p['name']}_gate",
                    description=f"Quality gate for {p['name']}",
                    phase=p["name"],
                    gate_type=GateType.REVIEWER,
                    reviewer=qg.get("reviewer"),
                    mandatory=qg.get("must_pass", True),
                    on_reject=qg.get("retry_phase"),
                )

            methodology.phases.append(
                ProcessPhase(
                    name=p["name"],
                    required=p.get("required", True),
                    agent=p.get("agent"),
                    tool=p.get("tool"),
                    mode=p.get("mode"),
                    outputs=p.get("outputs", []),
                    verification=p.get("verification"),
                    quality_gate=quality_gate,
                    retry_phase=p.get("retry_phase"),
                    required_if=p.get("required_if"),
                    skip_condition=p.get("skip_condition"),
                    always_run=p.get("always_run", False),
                )
            )

        # Parse quality gates
        for name, g in data.get("quality_gates", {}).items():
            methodology.quality_gates[name] = QualityGate(
                name=name,
                description=g.get("description", ""),
                phase=g.get("phase", ""),
                gate_type=GateType(g.get("type", "automated")),
                reviewer=g.get("reviewer"),
                check=g.get("check"),
                verdicts_allowed=g.get("verdicts_allowed", ["APPROVE"]),
                on_fail=g.get("on_fail"),
                on_reject=g.get("on_reject"),
                mandatory=g.get("mandatory", True),
                mandatory_if=g.get("mandatory_if"),
                skip_if=g.get("skip_if"),
                timeout_seconds=g.get("timeout_seconds", 240),
                threshold=g.get("threshold"),
            )

        methodology.anti_patterns = data.get("anti_patterns", [])

        for c in data.get("evolution_history", []):
            methodology.evolution_history.append(
                MethodologyChange(
                    timestamp=datetime.fromisoformat(c["timestamp"]),
                    change=c["change"],
                    reason=c["reason"],
                    impact=c["impact"],
                    phase_affected=c.get("phase_affected"),
                )
            )

        return methodology


def get_default_methodology() -> Methodology:
    """Get the default development methodology."""
    methodology = Methodology()

    # Define phases
    methodology.phases = [
        ProcessPhase(
            name="planning",
            agent="architect",
            outputs=["architecture.md", "api_contracts.md"],
        ),
        ProcessPhase(
            name="specifying",
            agent="specifier",
            outputs=["test_specification.md"],
            quality_gate=QualityGate(
                name="test_specification_review",
                description="Test spec must be approved by test-critic",
                phase="specifying",
                gate_type=GateType.REVIEWER,
                reviewer="test-critic",
                mandatory=True,
            ),
        ),
        ProcessPhase(
            name="test_implementation",
            agent="implementer",
            mode="test_only",
            verification="tests_must_fail",
        ),
        ProcessPhase(
            name="implementation",
            agent="implementer",
            verification="tests_must_pass",
        ),
        ProcessPhase(
            name="verification",
            agent="code-critic",
            quality_gate=QualityGate(
                name="code_review",
                description="Code must pass critic review",
                phase="verification",
                gate_type=GateType.REVIEWER,
                reviewer="code-critic",
                mandatory=True,
                on_reject="implementation",
            ),
        ),
        ProcessPhase(
            name="mutation_testing",
            tool="mutation_tester",
            retry_phase="test_implementation",
        ),
        ProcessPhase(
            name="adversarial",
            agent="devil-advocate",
            skip_condition="feature.has_no_user_input",
            quality_gate=QualityGate(
                name="security_review",
                description="Must pass adversarial testing",
                phase="adversarial",
                gate_type=GateType.REVIEWER,
                reviewer="devil-advocate",
                verdicts_allowed=["HARDENED"],
                mandatory=True,
                on_reject="implementation",
            ),
        ),
        ProcessPhase(
            name="e2e",
            tool="browser_automation",
            required_if="feature.has_ui",
            retry_phase="implementation",
        ),
        ProcessPhase(
            name="reflection",
            agent="reflector",
            always_run=True,
        ),
    ]

    # Define quality gates
    methodology.quality_gates = {
        "test_specification_review": QualityGate(
            name="test_specification_review",
            description="Test spec must be approved by test-critic",
            phase="specifying",
            gate_type=GateType.REVIEWER,
            reviewer="test-critic",
            mandatory=True,
            timeout_seconds=240,
        ),
        "tests_must_fail": QualityGate(
            name="tests_must_fail",
            description="Tests must fail before implementation exists",
            phase="test_implementation",
            gate_type=GateType.AUTOMATED,
            check="run_tests() returns failures",
            mandatory=True,
        ),
        "tests_must_pass": QualityGate(
            name="tests_must_pass",
            description="All tests must pass after implementation",
            phase="implementation",
            gate_type=GateType.AUTOMATED,
            check="run_tests() returns success",
            mandatory=True,
        ),
        "code_review": QualityGate(
            name="code_review",
            description="Code must pass critic review",
            phase="verification",
            gate_type=GateType.REVIEWER,
            reviewer="code-critic",
            mandatory=True,
            on_reject="implementation",
        ),
        "mutation_score": QualityGate(
            name="mutation_score",
            description="Mutation testing score must meet threshold",
            phase="mutation_testing",
            gate_type=GateType.AUTOMATED,
            check="mutation_score >= config.threshold",
            mandatory=True,
            threshold=0.80,
            on_fail="test_implementation",
        ),
        "security_review": QualityGate(
            name="security_review",
            description="Must pass adversarial testing",
            phase="adversarial",
            gate_type=GateType.REVIEWER,
            reviewer="devil-advocate",
            verdicts_allowed=["HARDENED"],
            mandatory=True,
            on_reject="implementation",
        ),
        "e2e_tests": QualityGate(
            name="e2e_tests",
            description="Browser tests must pass",
            phase="e2e",
            gate_type=GateType.AUTOMATED,
            check="run_e2e_tests() returns success",
            mandatory_if="feature.has_ui",
            on_fail="implementation",
        ),
    }

    return methodology

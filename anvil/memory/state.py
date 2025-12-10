"""State layer - current execution state (transient)."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, Any
import uuid


class FeatureStatus(Enum):
    """Status of a feature in the development pipeline."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"


@dataclass
class FeatureState:
    """State tracking for a single feature."""

    name: str
    description: str
    status: FeatureStatus = FeatureStatus.PENDING
    current_phase: Optional[str] = None
    last_completed_phase: Optional[str] = None  # Last phase that completed successfully
    iterations: int = 0
    failures: int = 0
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    cost_usd: float = 0.0
    tokens_used: int = 0
    error_message: Optional[str] = None
    artifacts: list[str] = field(default_factory=list)  # Created files
    commit_sha: Optional[str] = None
    # Persisted outputs from completed phases (architecture, test_spec, etc.)
    phase_outputs: dict[str, Any] = field(default_factory=dict)

    def start(self) -> None:
        """Mark feature as started."""
        self.status = FeatureStatus.IN_PROGRESS
        self.started_at = datetime.utcnow()

    def complete(self, commit_sha: Optional[str] = None) -> None:
        """Mark feature as completed."""
        self.status = FeatureStatus.COMPLETED
        self.completed_at = datetime.utcnow()
        self.commit_sha = commit_sha

    def fail(self, error_message: str) -> None:
        """Mark feature as failed."""
        self.status = FeatureStatus.FAILED
        self.error_message = error_message
        self.failures += 1

    def block(self, reason: str) -> None:
        """Mark feature as blocked."""
        self.status = FeatureStatus.BLOCKED
        self.error_message = reason

    def increment_iteration(self) -> None:
        """Increment the iteration count."""
        self.iterations += 1

    def add_cost(self, cost: float, tokens: int) -> None:
        """Add to the cost and token counts."""
        self.cost_usd += cost
        self.tokens_used += tokens

    def add_artifact(self, path: str) -> None:
        """Add a created file."""
        if path not in self.artifacts:
            self.artifacts.append(path)

    @property
    def duration_seconds(self) -> Optional[float]:
        """Get the duration in seconds."""
        if not self.started_at:
            return None
        end = self.completed_at or datetime.utcnow()
        return (end - self.started_at).total_seconds()

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "current_phase": self.current_phase,
            "last_completed_phase": self.last_completed_phase,
            "iterations": self.iterations,
            "failures": self.failures,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "cost_usd": self.cost_usd,
            "tokens_used": self.tokens_used,
            "error_message": self.error_message,
            "artifacts": self.artifacts,
            "commit_sha": self.commit_sha,
            "phase_outputs": self.phase_outputs,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FeatureState":
        """Deserialize from dictionary."""
        return cls(
            name=data["name"],
            description=data["description"],
            status=FeatureStatus(data["status"]),
            current_phase=data.get("current_phase"),
            last_completed_phase=data.get("last_completed_phase"),
            iterations=data.get("iterations", 0),
            failures=data.get("failures", 0),
            started_at=datetime.fromisoformat(data["started_at"]) if data.get("started_at") else None,
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            cost_usd=data.get("cost_usd", 0.0),
            tokens_used=data.get("tokens_used", 0),
            error_message=data.get("error_message"),
            artifacts=data.get("artifacts", []),
            commit_sha=data.get("commit_sha"),
            phase_outputs=data.get("phase_outputs", {}),
        )


@dataclass
class SessionMetrics:
    """Metrics collected during a session."""

    total_iterations: int = 0
    features_completed: int = 0
    features_failed: int = 0
    quality_gate_passes: int = 0
    quality_gate_failures: int = 0
    bugs_found_by_critics: int = 0
    bugs_found_by_adversary: int = 0
    security_vulnerabilities: int = 0
    lessons_added: int = 0
    patterns_added: int = 0
    methodology_updates: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "total_iterations": self.total_iterations,
            "features_completed": self.features_completed,
            "features_failed": self.features_failed,
            "quality_gate_passes": self.quality_gate_passes,
            "quality_gate_failures": self.quality_gate_failures,
            "bugs_found_by_critics": self.bugs_found_by_critics,
            "bugs_found_by_adversary": self.bugs_found_by_adversary,
            "security_vulnerabilities": self.security_vulnerabilities,
            "lessons_added": self.lessons_added,
            "patterns_added": self.patterns_added,
            "methodology_updates": self.methodology_updates,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SessionMetrics":
        """Deserialize from dictionary."""
        return cls(**data)


@dataclass
class State:
    """Complete execution state."""

    session_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    started_at: datetime = field(default_factory=datetime.utcnow)
    current_phase: str = "init"
    current_feature: Optional[str] = None
    iteration: int = 0
    total_cost_usd: float = 0.0
    total_tokens: int = 0
    consecutive_failures: int = 0
    stop_requested: bool = False
    features: dict[str, FeatureState] = field(default_factory=dict)
    metrics: SessionMetrics = field(default_factory=SessionMetrics)
    last_checkpoint: Optional[str] = None
    last_checkpoint_at: Optional[datetime] = None

    def add_feature(self, name: str, description: str) -> FeatureState:
        """Add a feature to track."""
        feature = FeatureState(name=name, description=description)
        self.features[name] = feature
        return feature

    def get_feature(self, name: str) -> Optional[FeatureState]:
        """Get a feature by name."""
        return self.features.get(name)

    def get_current_feature(self) -> Optional[FeatureState]:
        """Get the current feature being worked on."""
        if self.current_feature:
            return self.features.get(self.current_feature)
        return None

    def get_next_feature(self) -> Optional[FeatureState]:
        """Get the next pending feature."""
        for feature in self.features.values():
            if feature.status == FeatureStatus.PENDING:
                return feature
        return None

    def mark_feature_complete(self, name: str, commit_sha: Optional[str] = None) -> None:
        """Mark a feature as complete."""
        if name in self.features:
            self.features[name].complete(commit_sha)
            self.metrics.features_completed += 1
            self.consecutive_failures = 0

    def mark_feature_failed(self, name: str, error: str, is_retry: bool = False) -> None:
        """Mark a feature as failed.

        Args:
            name: Feature name.
            error: Error message.
            is_retry: If True, this is a retry of the same feature, so don't
                     increment consecutive_failures (which tracks different features failing).
        """
        if name in self.features:
            self.features[name].fail(error)
            self.metrics.features_failed += 1
            # Only increment consecutive failures for new features, not retries of the same feature
            if not is_retry:
                self.consecutive_failures += 1

    def add_cost(self, cost: float, tokens: int) -> None:
        """Add to total cost and tokens."""
        self.total_cost_usd += cost
        self.total_tokens += tokens
        if self.current_feature and self.current_feature in self.features:
            self.features[self.current_feature].add_cost(cost, tokens)

    def increment_iteration(self) -> None:
        """Increment iteration count."""
        self.iteration += 1
        self.metrics.total_iterations += 1
        if self.current_feature and self.current_feature in self.features:
            self.features[self.current_feature].increment_iteration()

    @property
    def runtime_seconds(self) -> float:
        """Get runtime in seconds."""
        return (datetime.utcnow() - self.started_at).total_seconds()

    @property
    def completed_features(self) -> list[FeatureState]:
        """Get completed features."""
        return [f for f in self.features.values() if f.status == FeatureStatus.COMPLETED]

    @property
    def pending_features(self) -> list[FeatureState]:
        """Get pending features."""
        return [f for f in self.features.values() if f.status == FeatureStatus.PENDING]

    @property
    def progress_percentage(self) -> float:
        """Get overall progress percentage."""
        total = len(self.features)
        if total == 0:
            return 0.0
        completed = len(self.completed_features)
        return (completed / total) * 100

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "session_id": self.session_id,
            "started_at": self.started_at.isoformat(),
            "current_phase": self.current_phase,
            "current_feature": self.current_feature,
            "iteration": self.iteration,
            "total_cost_usd": self.total_cost_usd,
            "total_tokens": self.total_tokens,
            "consecutive_failures": self.consecutive_failures,
            "stop_requested": self.stop_requested,
            "features": {name: f.to_dict() for name, f in self.features.items()},
            "metrics": self.metrics.to_dict(),
            "last_checkpoint": self.last_checkpoint,
            "last_checkpoint_at": self.last_checkpoint_at.isoformat() if self.last_checkpoint_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "State":
        """Deserialize from dictionary."""
        state = cls(
            session_id=data["session_id"],
            started_at=datetime.fromisoformat(data["started_at"]),
            current_phase=data.get("current_phase", "init"),
            current_feature=data.get("current_feature"),
            iteration=data.get("iteration", 0),
            total_cost_usd=data.get("total_cost_usd", 0.0),
            total_tokens=data.get("total_tokens", 0),
            consecutive_failures=data.get("consecutive_failures", 0),
            stop_requested=data.get("stop_requested", False),
        )

        for name, f_data in data.get("features", {}).items():
            state.features[name] = FeatureState.from_dict(f_data)

        if data.get("metrics"):
            state.metrics = SessionMetrics.from_dict(data["metrics"])

        state.last_checkpoint = data.get("last_checkpoint")
        if data.get("last_checkpoint_at"):
            state.last_checkpoint_at = datetime.fromisoformat(data["last_checkpoint_at"])

        return state

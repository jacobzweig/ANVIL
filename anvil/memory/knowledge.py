"""Knowledge layer - what ANVIL has learned (accumulates)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Any


@dataclass
class Lesson:
    """A lesson learned from development."""

    id: str
    timestamp: datetime
    feature: str
    category: str  # "security", "testing", "process", "performance", etc.
    lesson: str
    action_taken: str
    applies_to: list[str] = field(default_factory=list)  # Tags for retrieval

    def matches_context(self, tags: list[str]) -> bool:
        """Check if this lesson is relevant to the given context tags."""
        return any(tag in self.applies_to for tag in tags)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "feature": self.feature,
            "category": self.category,
            "lesson": self.lesson,
            "action_taken": self.action_taken,
            "applies_to": self.applies_to,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Lesson":
        """Deserialize from dictionary."""
        return cls(
            id=data["id"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            feature=data["feature"],
            category=data["category"],
            lesson=data["lesson"],
            action_taken=data["action_taken"],
            applies_to=data.get("applies_to", []),
        )


@dataclass
class Pattern:
    """A reusable code pattern."""

    name: str
    description: str
    language: str
    use_when: str
    code: str
    tags: list[str] = field(default_factory=list)
    added: datetime = field(default_factory=datetime.utcnow)
    used_count: int = 0
    last_used: Optional[datetime] = None

    def matches_tags(self, tags: list[str]) -> bool:
        """Check if this pattern matches the given tags."""
        return any(tag in self.tags for tag in tags)

    def record_usage(self) -> None:
        """Record that this pattern was used."""
        self.used_count += 1
        self.last_used = datetime.utcnow()

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "language": self.language,
            "use_when": self.use_when,
            "code": self.code,
            "tags": self.tags,
            "added": self.added.isoformat(),
            "used_count": self.used_count,
            "last_used": self.last_used.isoformat() if self.last_used else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Pattern":
        """Deserialize from dictionary."""
        return cls(
            name=data["name"],
            description=data["description"],
            language=data["language"],
            use_when=data["use_when"],
            code=data["code"],
            tags=data.get("tags", []),
            added=datetime.fromisoformat(data["added"]) if data.get("added") else datetime.utcnow(),
            used_count=data.get("used_count", 0),
            last_used=datetime.fromisoformat(data["last_used"]) if data.get("last_used") else None,
        )


@dataclass
class Failure:
    """A documented failure and its cause."""

    id: str
    timestamp: datetime
    feature: str
    phase: str
    failure_type: str  # "security", "test", "build", "logic", etc.
    description: str
    root_cause: str
    resolution: str
    prevention: str  # How to prevent this in the future
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "feature": self.feature,
            "phase": self.phase,
            "failure_type": self.failure_type,
            "description": self.description,
            "root_cause": self.root_cause,
            "resolution": self.resolution,
            "prevention": self.prevention,
            "tags": self.tags,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Failure":
        """Deserialize from dictionary."""
        return cls(
            id=data["id"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            feature=data["feature"],
            phase=data["phase"],
            failure_type=data["failure_type"],
            description=data["description"],
            root_cause=data["root_cause"],
            resolution=data["resolution"],
            prevention=data["prevention"],
            tags=data.get("tags", []),
        )


@dataclass
class SecurityFinding:
    """A security-related finding."""

    id: str
    timestamp: datetime
    feature: str
    vulnerability_type: str
    severity: str  # "critical", "high", "medium", "low"
    description: str
    attack_vector: str
    fix_applied: str
    prevention: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "feature": self.feature,
            "vulnerability_type": self.vulnerability_type,
            "severity": self.severity,
            "description": self.description,
            "attack_vector": self.attack_vector,
            "fix_applied": self.fix_applied,
            "prevention": self.prevention,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SecurityFinding":
        """Deserialize from dictionary."""
        return cls(
            id=data["id"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            feature=data["feature"],
            vulnerability_type=data["vulnerability_type"],
            severity=data["severity"],
            description=data["description"],
            attack_vector=data["attack_vector"],
            fix_applied=data["fix_applied"],
            prevention=data["prevention"],
        )


@dataclass
class ProjectContext:
    """Project-specific knowledge."""

    project_name: str
    language: str
    framework: Optional[str] = None
    architecture_notes: str = ""
    coding_conventions: list[str] = field(default_factory=list)
    common_patterns: list[str] = field(default_factory=list)  # Pattern names
    known_issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "project_name": self.project_name,
            "language": self.language,
            "framework": self.framework,
            "architecture_notes": self.architecture_notes,
            "coding_conventions": self.coding_conventions,
            "common_patterns": self.common_patterns,
            "known_issues": self.known_issues,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProjectContext":
        """Deserialize from dictionary."""
        return cls(
            project_name=data["project_name"],
            language=data["language"],
            framework=data.get("framework"),
            architecture_notes=data.get("architecture_notes", ""),
            coding_conventions=data.get("coding_conventions", []),
            common_patterns=data.get("common_patterns", []),
            known_issues=data.get("known_issues", []),
        )


@dataclass
class Knowledge:
    """Complete knowledge base."""

    lessons: list[Lesson] = field(default_factory=list)
    patterns: list[Pattern] = field(default_factory=list)
    failures: list[Failure] = field(default_factory=list)
    security_findings: list[SecurityFinding] = field(default_factory=list)
    project_context: Optional[ProjectContext] = None

    def add_lesson(self, lesson: Lesson) -> None:
        """Add a lesson."""
        self.lessons.append(lesson)

    def add_pattern(self, pattern: Pattern) -> None:
        """Add a pattern."""
        self.patterns.append(pattern)

    def add_failure(self, failure: Failure) -> None:
        """Add a failure."""
        self.failures.append(failure)

    def add_security_finding(self, finding: SecurityFinding) -> None:
        """Add a security finding."""
        self.security_findings.append(finding)

    def get_relevant_lessons(self, tags: list[str], limit: int = 10) -> list[Lesson]:
        """Get lessons relevant to the given context tags."""
        relevant = [l for l in self.lessons if l.matches_context(tags)]
        # Sort by timestamp descending (most recent first)
        relevant.sort(key=lambda l: l.timestamp, reverse=True)
        return relevant[:limit]

    def get_relevant_patterns(self, tags: list[str], language: str) -> list[Pattern]:
        """Get patterns matching the given tags and language."""
        return [
            p for p in self.patterns
            if p.language == language and p.matches_tags(tags)
        ]

    def get_pattern_by_name(self, name: str) -> Optional[Pattern]:
        """Get a pattern by name."""
        for p in self.patterns:
            if p.name == name:
                return p
        return None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        return {
            "lessons": [l.to_dict() for l in self.lessons],
            "patterns": [p.to_dict() for p in self.patterns],
            "failures": [f.to_dict() for f in self.failures],
            "security_findings": [s.to_dict() for s in self.security_findings],
            "project_context": self.project_context.to_dict() if self.project_context else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Knowledge":
        """Deserialize from dictionary."""
        knowledge = cls()
        knowledge.lessons = [Lesson.from_dict(l) for l in data.get("lessons", [])]
        knowledge.patterns = [Pattern.from_dict(p) for p in data.get("patterns", [])]
        knowledge.failures = [Failure.from_dict(f) for f in data.get("failures", [])]
        knowledge.security_findings = [
            SecurityFinding.from_dict(s) for s in data.get("security_findings", [])
        ]
        if data.get("project_context"):
            knowledge.project_context = ProjectContext.from_dict(data["project_context"])
        return knowledge

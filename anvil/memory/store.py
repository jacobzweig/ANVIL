"""Memory store - persistent storage operations."""

from pathlib import Path
from typing import Optional, Any
from datetime import datetime
import yaml
import aiofiles
import uuid

from anvil.memory.methodology import Methodology, get_default_methodology
from anvil.memory.knowledge import Knowledge, Lesson, Pattern, Failure, SecurityFinding
from anvil.memory.state import State, FeatureState


class MemoryStore:
    """Persistent storage for ANVIL memory system."""

    def __init__(self, project_path: Path):
        self.project_path = project_path
        self.anvil_path = project_path / ".anvil"
        self.memory_path = self.anvil_path / "memory"

        # Memory layer paths
        self.methodology_path = self.memory_path / "methodology"
        self.knowledge_path = self.memory_path / "knowledge"
        self.state_path = self.memory_path / "state"
        self.checkpoints_path = self.state_path / "checkpoints"

    async def initialize(self) -> None:
        """Initialize the memory directory structure."""
        directories = [
            self.anvil_path,
            self.anvil_path / "config",
            self.memory_path,
            self.methodology_path,
            self.knowledge_path,
            self.state_path,
            self.checkpoints_path,
            self.anvil_path / "agents",
            self.anvil_path / "logs",
            self.anvil_path / "reports",
            self.anvil_path / "temp",
        ]

        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)

        # Initialize default files if they don't exist
        await self._initialize_methodology()
        await self._initialize_knowledge()
        await self._initialize_state()

    async def _initialize_methodology(self) -> None:
        """Initialize default methodology files."""
        process_file = self.methodology_path / "process.yaml"
        if not process_file.exists():
            methodology = get_default_methodology()
            await self._write_yaml(process_file, methodology.to_dict())

        quality_gates_file = self.methodology_path / "quality_gates.yaml"
        if not quality_gates_file.exists():
            methodology = get_default_methodology()
            await self._write_yaml(
                quality_gates_file,
                {"gates": {k: v.__dict__ for k, v in methodology.quality_gates.items()}},
            )

        anti_patterns_file = self.methodology_path / "anti_patterns.yaml"
        if not anti_patterns_file.exists():
            await self._write_yaml(anti_patterns_file, {"anti_patterns": []})

    async def _initialize_knowledge(self) -> None:
        """Initialize default knowledge files."""
        files = [
            ("lessons.yaml", {"lessons": []}),
            ("patterns.yaml", {"patterns": []}),
            ("failures.yaml", {"failures": []}),
            ("project_context.yaml", {}),
            ("security_findings.yaml", {"security_findings": []}),
        ]

        for filename, default_content in files:
            filepath = self.knowledge_path / filename
            if not filepath.exists():
                await self._write_yaml(filepath, default_content)

    async def _initialize_state(self) -> None:
        """Initialize default state files."""
        current_file = self.state_path / "current.yaml"
        if not current_file.exists():
            state = State()
            await self._write_yaml(current_file, state.to_dict())

        features_file = self.state_path / "features.yaml"
        if not features_file.exists():
            await self._write_yaml(features_file, {"features": {}})

        history_file = self.state_path / "history.yaml"
        if not history_file.exists():
            await self._write_yaml(history_file, {"history": []})

    async def _read_yaml(self, path: Path) -> dict[str, Any]:
        """Read a YAML file."""
        if not path.exists():
            return {}
        async with aiofiles.open(path) as f:
            content = await f.read()
            return yaml.safe_load(content) or {}

    async def _write_yaml(self, path: Path, data: dict[str, Any]) -> None:
        """Write a YAML file."""
        async with aiofiles.open(path, "w") as f:
            await f.write(yaml.dump(data, default_flow_style=False, sort_keys=False))

    # Methodology operations
    async def read_methodology(self) -> Methodology:
        """Read the current methodology."""
        data = await self._read_yaml(self.methodology_path / "process.yaml")
        return Methodology.from_dict(data) if data else get_default_methodology()

    async def write_methodology(self, methodology: Methodology) -> None:
        """Write the methodology."""
        await self._write_yaml(
            self.methodology_path / "process.yaml",
            methodology.to_dict(),
        )

    async def read_anti_patterns(self) -> list[str]:
        """Read anti-patterns to avoid."""
        data = await self._read_yaml(self.methodology_path / "anti_patterns.yaml")
        return data.get("anti_patterns", [])

    async def add_anti_pattern(self, pattern: str) -> None:
        """Add an anti-pattern."""
        patterns = await self.read_anti_patterns()
        if pattern not in patterns:
            patterns.append(pattern)
            await self._write_yaml(
                self.methodology_path / "anti_patterns.yaml",
                {"anti_patterns": patterns},
            )

    # Knowledge operations
    async def read_knowledge(self) -> Knowledge:
        """Read the complete knowledge base."""
        knowledge = Knowledge()

        # Read lessons
        lessons_data = await self._read_yaml(self.knowledge_path / "lessons.yaml")
        knowledge.lessons = [
            Lesson.from_dict(l) for l in lessons_data.get("lessons", [])
        ]

        # Read patterns
        patterns_data = await self._read_yaml(self.knowledge_path / "patterns.yaml")
        knowledge.patterns = [
            Pattern.from_dict(p) for p in patterns_data.get("patterns", [])
        ]

        # Read failures
        failures_data = await self._read_yaml(self.knowledge_path / "failures.yaml")
        knowledge.failures = [
            Failure.from_dict(f) for f in failures_data.get("failures", [])
        ]

        # Read security findings
        security_data = await self._read_yaml(
            self.knowledge_path / "security_findings.yaml"
        )
        knowledge.security_findings = [
            SecurityFinding.from_dict(s) for s in security_data.get("security_findings", [])
        ]

        return knowledge

    async def read_relevant_lessons(
        self, tags: list[str], limit: int = 10
    ) -> list[Lesson]:
        """Get lessons relevant to the given context tags."""
        knowledge = await self.read_knowledge()
        return knowledge.get_relevant_lessons(tags, limit)

    async def read_patterns(self, tags: list[str], language: str) -> list[Pattern]:
        """Get patterns matching tags and language."""
        knowledge = await self.read_knowledge()
        return knowledge.get_relevant_patterns(tags, language)

    async def add_lesson(self, lesson: Lesson) -> None:
        """Add a lesson to the knowledge base."""
        lessons_data = await self._read_yaml(self.knowledge_path / "lessons.yaml")
        lessons = lessons_data.get("lessons", [])
        lessons.append(lesson.to_dict())
        await self._write_yaml(
            self.knowledge_path / "lessons.yaml",
            {"lessons": lessons},
        )

    async def add_pattern(self, pattern: Pattern) -> None:
        """Add a pattern to the knowledge base."""
        patterns_data = await self._read_yaml(self.knowledge_path / "patterns.yaml")
        patterns = patterns_data.get("patterns", [])
        patterns.append(pattern.to_dict())
        await self._write_yaml(
            self.knowledge_path / "patterns.yaml",
            {"patterns": patterns},
        )

    async def add_failure(self, failure: Failure) -> None:
        """Add a failure to the knowledge base."""
        failures_data = await self._read_yaml(self.knowledge_path / "failures.yaml")
        failures = failures_data.get("failures", [])
        failures.append(failure.to_dict())
        await self._write_yaml(
            self.knowledge_path / "failures.yaml",
            {"failures": failures},
        )

    async def add_security_finding(self, finding: SecurityFinding) -> None:
        """Add a security finding."""
        data = await self._read_yaml(self.knowledge_path / "security_findings.yaml")
        findings = data.get("security_findings", [])
        findings.append(finding.to_dict())
        await self._write_yaml(
            self.knowledge_path / "security_findings.yaml",
            {"security_findings": findings},
        )

    # State operations
    async def read_state(self) -> State:
        """Read the current execution state."""
        data = await self._read_yaml(self.state_path / "current.yaml")
        return State.from_dict(data) if data else State()

    async def write_state(self, state: State) -> None:
        """Write the current execution state."""
        await self._write_yaml(self.state_path / "current.yaml", state.to_dict())

    async def load_or_create_state(self) -> State:
        """Load existing state or create new one."""
        current_file = self.state_path / "current.yaml"
        if current_file.exists():
            data = await self._read_yaml(current_file)
            if data:
                return State.from_dict(data)
        return State()

    # Checkpoint operations
    async def save_checkpoint(self, state: State) -> str:
        """Save a checkpoint and return the checkpoint ID."""
        checkpoint_id = f"{state.session_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        checkpoint_file = self.checkpoints_path / f"{checkpoint_id}.yaml"

        state.last_checkpoint = checkpoint_id
        state.last_checkpoint_at = datetime.utcnow()

        await self._write_yaml(checkpoint_file, state.to_dict())
        await self.write_state(state)

        return checkpoint_id

    async def load_checkpoint(self, checkpoint_id: str) -> Optional[State]:
        """Load a checkpoint by ID."""
        checkpoint_file = self.checkpoints_path / f"{checkpoint_id}.yaml"
        if not checkpoint_file.exists():
            return None

        data = await self._read_yaml(checkpoint_file)
        return State.from_dict(data) if data else None

    async def list_checkpoints(self) -> list[str]:
        """List available checkpoint IDs."""
        if not self.checkpoints_path.exists():
            return []

        checkpoints = []
        for file in self.checkpoints_path.glob("*.yaml"):
            checkpoints.append(file.stem)

        # Sort by timestamp (most recent first)
        checkpoints.sort(reverse=True)
        return checkpoints

    async def get_latest_checkpoint(self) -> Optional[str]:
        """Get the most recent checkpoint ID."""
        checkpoints = await self.list_checkpoints()
        return checkpoints[0] if checkpoints else None

    # Feature tracking
    async def update_feature(self, feature: FeatureState) -> None:
        """Update a feature's state."""
        state = await self.read_state()
        state.features[feature.name] = feature
        await self.write_state(state)

    async def add_to_history(self, entry: dict[str, Any]) -> None:
        """Add an entry to the execution history."""
        data = await self._read_yaml(self.state_path / "history.yaml")
        history = data.get("history", [])
        history.append({
            "timestamp": datetime.utcnow().isoformat(),
            **entry,
        })
        await self._write_yaml(
            self.state_path / "history.yaml",
            {"history": history},
        )

"""Tests for memory system."""

import pytest
from pathlib import Path
import tempfile
from datetime import datetime

from anvil.memory.store import MemoryStore
from anvil.memory.state import State, FeatureState, FeatureStatus
from anvil.memory.knowledge import Lesson, Pattern, Knowledge
from anvil.memory.methodology import Methodology, get_default_methodology


class TestMemoryStore:
    """Tests for MemoryStore."""

    @pytest.fixture
    def temp_project(self):
        """Create a temporary project directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.mark.asyncio
    async def test_initialize(self, temp_project):
        """Test memory store initialization."""
        store = MemoryStore(temp_project)
        await store.initialize()

        # Check directories were created
        assert (temp_project / ".anvil").exists()
        assert (temp_project / ".anvil" / "memory").exists()
        assert (temp_project / ".anvil" / "memory" / "methodology").exists()
        assert (temp_project / ".anvil" / "memory" / "knowledge").exists()
        assert (temp_project / ".anvil" / "memory" / "state").exists()

    @pytest.mark.asyncio
    async def test_read_write_state(self, temp_project):
        """Test reading and writing state."""
        store = MemoryStore(temp_project)
        await store.initialize()

        # Write state
        state = State()
        state.add_feature("test-feature", "A test feature")
        state.iteration = 5
        await store.write_state(state)

        # Read state
        loaded = await store.read_state()

        assert loaded.session_id == state.session_id
        assert loaded.iteration == 5
        assert "test-feature" in loaded.features

    @pytest.mark.asyncio
    async def test_checkpoint_save_load(self, temp_project):
        """Test checkpoint save and load."""
        store = MemoryStore(temp_project)
        await store.initialize()

        state = State()
        state.add_feature("test-feature", "A test feature")
        state.iteration = 10

        checkpoint_id = await store.save_checkpoint(state)

        assert checkpoint_id is not None
        assert state.last_checkpoint == checkpoint_id

        loaded = await store.load_checkpoint(checkpoint_id)

        assert loaded is not None
        assert loaded.iteration == 10

    @pytest.mark.asyncio
    async def test_list_checkpoints(self, temp_project):
        """Test listing checkpoints."""
        store = MemoryStore(temp_project)
        await store.initialize()

        # Create multiple checkpoints
        for i in range(3):
            state = State()
            state.iteration = i
            await store.save_checkpoint(state)

        checkpoints = await store.list_checkpoints()

        assert len(checkpoints) == 3

    @pytest.mark.asyncio
    async def test_add_lesson(self, temp_project):
        """Test adding a lesson."""
        store = MemoryStore(temp_project)
        await store.initialize()

        lesson = Lesson(
            id="lesson_001",
            timestamp=datetime.utcnow(),
            feature="test-feature",
            category="testing",
            lesson="Always test edge cases",
            action_taken="Added edge case tests",
            applies_to=["testing", "python"],
        )

        await store.add_lesson(lesson)

        lessons = await store.read_relevant_lessons(["testing"])

        assert len(lessons) == 1
        assert lessons[0].lesson == "Always test edge cases"

    @pytest.mark.asyncio
    async def test_add_pattern(self, temp_project):
        """Test adding a pattern."""
        store = MemoryStore(temp_project)
        await store.initialize()

        pattern = Pattern(
            name="test_pattern",
            description="A test pattern",
            language="python",
            use_when="Testing",
            code="def test(): pass",
            tags=["testing"],
        )

        await store.add_pattern(pattern)

        patterns = await store.read_patterns(["testing"], "python")

        assert len(patterns) == 1
        assert patterns[0].name == "test_pattern"


class TestState:
    """Tests for State."""

    def test_add_feature(self):
        """Test adding a feature."""
        state = State()
        feature = state.add_feature("test-feature", "A test feature")

        assert feature.name == "test-feature"
        assert feature.status == FeatureStatus.PENDING
        assert "test-feature" in state.features

    def test_mark_feature_complete(self):
        """Test marking feature complete."""
        state = State()
        state.add_feature("test-feature", "A test feature")
        state.mark_feature_complete("test-feature", "abc123")

        feature = state.features["test-feature"]
        assert feature.status == FeatureStatus.COMPLETED
        assert feature.commit_sha == "abc123"

    def test_get_next_feature(self):
        """Test getting next pending feature."""
        state = State()
        state.add_feature("feature-1", "First feature")
        state.add_feature("feature-2", "Second feature")

        state.features["feature-1"].status = FeatureStatus.COMPLETED

        next_feature = state.get_next_feature()

        assert next_feature is not None
        assert next_feature.name == "feature-2"

    def test_progress_percentage(self):
        """Test progress percentage calculation."""
        state = State()
        state.add_feature("feature-1", "First feature")
        state.add_feature("feature-2", "Second feature")

        assert state.progress_percentage == 0.0

        state.features["feature-1"].status = FeatureStatus.COMPLETED

        assert state.progress_percentage == 50.0


class TestMethodology:
    """Tests for Methodology."""

    def test_get_default_methodology(self):
        """Test getting default methodology."""
        methodology = get_default_methodology()

        assert methodology.version == "1.0"
        assert len(methodology.phases) > 0
        assert len(methodology.quality_gates) > 0

    def test_get_phase(self):
        """Test getting a phase by name."""
        methodology = get_default_methodology()

        planning = methodology.get_phase("planning")

        assert planning is not None
        assert planning.agent == "architect"

    def test_add_anti_pattern(self):
        """Test adding an anti-pattern."""
        methodology = Methodology()
        methodology.add_anti_pattern("Don't use global variables")

        assert "Don't use global variables" in methodology.anti_patterns

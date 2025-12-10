"""Reflector agent - extracts lessons and updates knowledge base."""

from datetime import datetime
from pathlib import Path
from typing import Optional

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext
from anvil.memory.knowledge import Lesson, Pattern, Knowledge
from anvil.memory.methodology import MethodologyChange
from anvil.memory.evolution import MethodologyEvolution


REFLECTOR_SYSTEM_PROMPT = """\
You are the REFLECTOR. Your role is to capture learnings.

## Your Responsibilities
1. Analyze what happened during feature development
2. Extract reusable patterns from successes
3. Document failure modes to avoid
4. Update methodology if improvements identified

## After Each Feature, Answer:

### What Worked Well?
- Patterns that should be reused
- Approaches that were efficient
- Tests that caught real bugs

### What Failed or Was Difficult?
- Mistakes made
- Time wasted on wrong approaches
- Tests that missed bugs
- Security issues found late

### What Should Change?
- Process improvements
- New quality gates needed
- Patterns to add to templates
- Anti-patterns to document

## Output Format
Provide learnings in this structure:

### Lessons Learned
```yaml
lessons:
  - category: "success" | "failure" | "improvement"
    lesson: "What was learned"
    action: "What should be done differently"
    applies_to: ["tag1", "tag2"]
```

### New Patterns (if any)
```yaml
patterns:
  - name: "pattern_name"
    description: "When to use this"
    code: |
      # Reusable code snippet
    tags: ["tag1", "tag2"]
```

### Process Improvements (if any)
```yaml
methodology_updates:
  - change: "What should change"
    reason: "Why it should change"
    impact: "Expected improvement"
```

### Anti-Patterns Discovered
```yaml
anti_patterns:
  - pattern: "What to avoid"
    reason: "Why it's bad"
```

## Quality
- Be specific, not generic
- Include code examples when relevant
- Tag appropriately for retrieval
- Focus on actionable insights

VERDICT: APPROVE (always, this phase just records learnings)
"""


class ReflectorAgent(BaseAgent):
    """Agent that extracts lessons and updates knowledge base."""

    name = "reflector"
    description = "Extracts lessons and updates knowledge base"
    default_model = "claude-sonnet-4-5-20250929"
    timeout_seconds = 120

    def __init__(
        self,
        config=None,
        project_path: Optional[Path] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        super().__init__(model=model, timeout=timeout)
        self.config = config
        self.project_path = project_path or Path.cwd()
        self._knowledge: Optional[Knowledge] = None

    @property
    def knowledge(self) -> Knowledge:
        """Get or create the knowledge store."""
        if self._knowledge is None:
            self._knowledge = Knowledge()
        return self._knowledge

    @property
    def system_prompt(self) -> str:
        return REFLECTOR_SYSTEM_PROMPT

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the prompt for reflection."""
        parts = [
            f"# Feature Completed: {context.feature_name}",
            f"\n## Description\n{context.feature_description}",
            f"\n## Development Journey",
            f"- Total iterations: {context.iteration}",
            f"- Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"- Framework: {context.framework}")

        if context.architecture:
            parts.append(f"\n## Final Architecture\n{context.architecture}")

        if context.files_created:
            parts.append("\n## Files Created")
            for filepath in context.files_created:
                parts.append(f"- {filepath}")

        if context.test_results:
            parts.append(f"\n## Final Test Results\n{context.test_results}")

        if context.previous_feedback:
            parts.append(f"\n## Feedback Received During Development\n{context.previous_feedback}")

        if context.security_findings:
            parts.append("\n## Security Issues Found and Fixed")
            for finding in context.security_findings:
                parts.append(f"- {finding}")

        parts.append("\n## Your Task")
        parts.append("Reflect on this feature's development:")
        parts.append("1. What patterns worked well and should be reused?")
        parts.append("2. What mistakes were made and how to avoid them?")
        parts.append("3. What process improvements would help?")
        parts.append("4. What anti-patterns emerged?")

        return "\n".join(parts)

    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute reflection."""
        prompt = self._build_user_prompt(context)

        response, tokens = await self.invoke_with_timeout(prompt)

        # Parse the reflection output
        lessons = self._parse_lessons(response)
        patterns = self._parse_patterns(response)
        methodology_updates = self._parse_methodology_updates(response)
        anti_patterns = self._parse_anti_patterns(response)

        return AgentOutput(
            agent_name=self.name,
            phase="reflection",
            verdict="APPROVE",  # Reflection always succeeds
            summary=f"Extracted {len(lessons)} lessons, {len(patterns)} patterns",
            details={
                "lessons": lessons,
                "patterns": patterns,
                "methodology_updates": methodology_updates,
                "anti_patterns": anti_patterns,
            },
            recommendations=self._parse_recommendations(response),
            cost_tokens=tokens,
            raw_response=response,
        )

    def _parse_lessons(self, response: str) -> list[dict]:
        """Parse lessons from response."""
        lessons = []

        import re

        if "lessons:" in response.lower():
            pattern = r"-\s*category:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*lesson:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*action:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)

            for category, lesson, action in matches:
                lessons.append({
                    "category": category.strip().strip('"\''),
                    "lesson": lesson.strip(),
                    "action": action.strip(),
                })

        return lessons

    def _parse_patterns(self, response: str) -> list[dict]:
        """Parse patterns from response."""
        patterns = []

        import re

        if "patterns:" in response.lower():
            pattern = r"-\s*name:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*description:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)

            for name, description in matches:
                patterns.append({
                    "name": name.strip().strip('"\''),
                    "description": description.strip(),
                })

        return patterns

    def _parse_methodology_updates(self, response: str) -> list[dict]:
        """Parse methodology updates from response."""
        updates = []

        import re

        if "methodology_updates:" in response.lower():
            pattern = r"-\s*change:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*reason:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*impact:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)

            for change, reason, impact in matches:
                updates.append({
                    "change": change.strip(),
                    "reason": reason.strip(),
                    "impact": impact.strip(),
                })

        return updates

    def _parse_anti_patterns(self, response: str) -> list[dict]:
        """Parse anti-patterns from response."""
        anti_patterns = []

        import re

        if "anti_patterns:" in response.lower():
            pattern = r"-\s*pattern:\s*[\"']?([^\"'\n]+)[\"']?\s*\n\s*reason:\s*[\"']?([^\"'\n]+)[\"']?"
            matches = re.findall(pattern, response, re.IGNORECASE)

            for pat, reason in matches:
                anti_patterns.append({
                    "pattern": pat.strip(),
                    "reason": reason.strip(),
                })

        return anti_patterns

    async def store_lessons(
        self,
        lessons: list[dict],
        context: FeatureContext,
    ) -> list[Lesson]:
        """Store extracted lessons in the knowledge base.

        Args:
            lessons: List of lesson dictionaries from parsing.
            context: Feature context.

        Returns:
            List of stored Lesson objects.
        """
        stored = []

        for idx, lesson_data in enumerate(lessons):
            lesson = Lesson(
                id=f"lesson_{context.feature_name}_{context.iteration}_{idx}",
                timestamp=datetime.utcnow(),
                feature=context.feature_name,
                category=lesson_data.get("category", "general"),
                lesson=lesson_data.get("lesson", ""),
                action_taken=lesson_data.get("action", ""),
                applies_to=lesson_data.get("applies_to", [context.language]),
            )

            self.knowledge.add_lesson(lesson)
            stored.append(lesson)

        return stored

    async def store_patterns(
        self,
        patterns: list[dict],
        context: FeatureContext,
    ) -> list[Pattern]:
        """Store extracted patterns in the knowledge base.

        Args:
            patterns: List of pattern dictionaries from parsing.
            context: Feature context.

        Returns:
            List of stored Pattern objects.
        """
        stored = []

        for pattern_data in patterns:
            pattern = Pattern(
                name=pattern_data.get("name", ""),
                description=pattern_data.get("description", ""),
                language=context.language,
                use_when=pattern_data.get("use_when", ""),
                code=pattern_data.get("code", ""),
                tags=pattern_data.get("tags", [context.feature_name]),
            )

            self.knowledge.add_pattern(pattern)
            stored.append(pattern)

        return stored

    async def track_methodology_changes(
        self,
        updates: list[dict],
        context: FeatureContext,
    ) -> list[MethodologyChange]:
        """Track methodology evolution based on learnings.

        Args:
            updates: List of methodology update dictionaries.
            context: Feature context.

        Returns:
            List of tracked MethodologyChange objects.
        """
        changes = []

        for update_data in updates:
            change = MethodologyChange(
                change_type=update_data.get("type", "process_improvement"),
                description=update_data.get("change", ""),
                reason=update_data.get("reason", ""),
                impact=update_data.get("impact", ""),
                feature=context.feature_name,
                timestamp=datetime.utcnow(),
            )

            self.evolution_tracker.track_change(change)
            changes.append(change)

        return changes

    async def reflect_and_store(
        self,
        context: FeatureContext,
    ) -> AgentOutput:
        """Complete reflection with knowledge storage.

        This method runs reflection, then stores all extracted
        lessons, patterns, and methodology updates.

        Args:
            context: Feature context.

        Returns:
            AgentOutput with stored knowledge summary.
        """
        # Run standard reflection
        output = await self.execute(context)

        # Store lessons
        lessons_data = output.details.get("lessons", [])
        stored_lessons = await self.store_lessons(lessons_data, context)

        # Store patterns
        patterns_data = output.details.get("patterns", [])
        stored_patterns = await self.store_patterns(patterns_data, context)

        # Track methodology changes
        updates_data = output.details.get("methodology_updates", [])
        tracked_changes = await self.track_methodology_changes(updates_data, context)

        # Store anti-patterns
        anti_patterns_data = output.details.get("anti_patterns", [])
        for anti in anti_patterns_data:
            self.knowledge.add_failure(
                failure_type="anti_pattern",
                description=anti.get("pattern", ""),
                cause=anti.get("reason", ""),
            )

        # Update output with storage info
        output.details["stored"] = {
            "lessons_count": len(stored_lessons),
            "patterns_count": len(stored_patterns),
            "methodology_changes_count": len(tracked_changes),
            "anti_patterns_count": len(anti_patterns_data),
        }

        output.summary = (
            f"Stored {len(stored_lessons)} lessons, "
            f"{len(stored_patterns)} patterns, "
            f"{len(tracked_changes)} methodology updates"
        )

        return output

    def get_relevant_history(
        self,
        context: FeatureContext,
        limit: int = 10,
    ) -> dict:
        """Get relevant historical knowledge for a feature.

        Args:
            context: Feature context.
            limit: Maximum items per category.

        Returns:
            Dictionary with relevant lessons, patterns, failures.
        """
        tags = [context.feature_name, context.language]
        if context.framework:
            tags.append(context.framework)

        return {
            "lessons": self.knowledge.get_lessons(
                tags=tags,
                limit=limit,
            ),
            "patterns": self.knowledge.get_patterns(
                tags=tags,
                language=context.language,
            ),
            "recent_failures": self.knowledge.get_recent_failures(limit=5),
        }

    def analyze_feature_journey(
        self,
        context: FeatureContext,
    ) -> dict:
        """Analyze the full journey of a feature's development.

        Args:
            context: Feature context with development history.

        Returns:
            Analysis dictionary with metrics and insights.
        """
        analysis = {
            "feature": context.feature_name,
            "iterations": context.iteration,
            "files_created": len(context.files_created) if context.files_created else 0,
        }

        # Calculate efficiency metrics
        if context.iteration > 0:
            if context.files_created:
                analysis["files_per_iteration"] = len(context.files_created) / context.iteration

        # Analyze feedback patterns
        if context.previous_feedback:
            feedback_lines = context.previous_feedback.split("\n")
            analysis["feedback_items"] = len([l for l in feedback_lines if l.strip().startswith("-")])

        # Analyze security findings
        if context.security_findings:
            analysis["security_issues_found"] = len(context.security_findings)
            analysis["security_addressed"] = True

        return analysis

"""Base agent class and common types."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal, Optional
from pathlib import Path
import asyncio
import json
import os
import subprocess
import threading
import time


@dataclass
class Issue:
    """An issue found during review."""

    severity: Literal["critical", "high", "medium", "low"]
    category: str  # "security", "correctness", "performance", "maintainability"
    location: Optional[str] = None  # "file:line"
    issue: str = ""
    fix: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "category": self.category,
            "location": self.location,
            "issue": self.issue,
            "fix": self.fix,
        }


@dataclass
class AgentOutput:
    """Standard agent output structure."""

    agent_name: str
    phase: str
    verdict: Literal["APPROVE", "REJECT", "NEEDS_WORK", "ERROR", "HARDENED", "COMPROMISED", "VULNERABLE"]
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    artifacts: list[str] = field(default_factory=list)  # Files created/modified
    next_action: Optional[str] = None
    retry_phase: Optional[str] = None
    blocking_issues: list[Issue] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    cost_tokens: int = 0
    duration_seconds: float = 0.0
    raw_response: Optional[str] = None

    def has_critical_issues(self) -> bool:
        """Check if there are any critical issues."""
        return any(i.severity == "critical" for i in self.blocking_issues)

    def has_blocking_issues(self) -> bool:
        """Check if there are any blocking issues (critical or high)."""
        return any(i.severity in ("critical", "high") for i in self.blocking_issues)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "phase": self.phase,
            "verdict": self.verdict,
            "summary": self.summary,
            "details": self.details,
            "artifacts": self.artifacts,
            "next_action": self.next_action,
            "retry_phase": self.retry_phase,
            "blocking_issues": [i.to_dict() for i in self.blocking_issues],
            "recommendations": self.recommendations,
            "cost_tokens": self.cost_tokens,
            "duration_seconds": self.duration_seconds,
        }


@dataclass
class FeatureContext:
    """Context passed to agents for a feature."""

    feature_name: str
    feature_description: str
    project_path: Path
    language: str
    framework: Optional[str] = None
    current_phase: str = ""
    iteration: int = 0
    architecture: Optional[str] = None  # architecture.md content
    test_specification: Optional[str] = None  # test_specification.md content
    relevant_lessons: list[str] = field(default_factory=list)
    relevant_patterns: list[str] = field(default_factory=list)
    anti_patterns: list[str] = field(default_factory=list)
    previous_feedback: Optional[str] = None  # Feedback from previous phase
    files_created: list[str] = field(default_factory=list)
    test_results: Optional[str] = None
    security_findings: list[str] = field(default_factory=list)


class BaseAgent(ABC):
    """Base class for all ANVIL agents.

    Uses Claude Code CLI for execution, leveraging existing authentication.
    Falls back to Anthropic SDK if CLI is not available.
    """

    name: str = "base"
    description: str = "Base agent"
    default_model: str = "claude-sonnet-4-5-20250929"
    tools: list[str] = []
    timeout_seconds: int = 1800  # 30 minutes default - let agents work

    def __init__(
        self,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
        working_dir: Optional[Path] = None,
    ):
        self.model = model or self.default_model
        self.timeout = timeout or self.timeout_seconds
        self.working_dir = working_dir or Path.cwd()
        self._use_cli = self._check_claude_cli()

    def _check_claude_cli(self) -> bool:
        """Check if Claude CLI is available."""
        try:
            result = subprocess.run(
                ["claude", "--version"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Get the system prompt for this agent."""
        pass

    @abstractmethod
    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute the agent's task.

        Args:
            context: The feature context containing all relevant information.

        Returns:
            AgentOutput with the result of the agent's work.
        """
        pass

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the user prompt from context. Override in subclasses."""
        parts = [
            f"# Feature: {context.feature_name}",
            f"\n## Description\n{context.feature_description}",
            f"\n## Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"## Framework: {context.framework}")

        if context.architecture:
            parts.append(f"\n## Architecture\n{context.architecture}")

        if context.test_specification:
            parts.append(f"\n## Test Specification\n{context.test_specification}")

        if context.relevant_lessons:
            parts.append("\n## Relevant Lessons\n" + "\n".join(f"- {l}" for l in context.relevant_lessons))

        if context.relevant_patterns:
            parts.append("\n## Relevant Patterns\n" + "\n".join(f"- {p}" for p in context.relevant_patterns))

        if context.anti_patterns:
            parts.append("\n## Anti-Patterns to Avoid\n" + "\n".join(f"- {a}" for a in context.anti_patterns))

        if context.previous_feedback:
            parts.append(f"\n## Previous Feedback\n{context.previous_feedback}")

        if context.test_results:
            parts.append(f"\n## Test Results\n{context.test_results}")

        return "\n".join(parts)

    async def invoke_claude(
        self,
        prompt: str,
        system: Optional[str] = None,
    ) -> tuple[str, int]:
        """Invoke Claude with the given prompt.

        Uses Claude CLI if available (uses existing subscription auth),
        otherwise falls back to Anthropic SDK (requires API key).

        Args:
            prompt: The user prompt.
            system: Optional system prompt override.

        Returns:
            Tuple of (response text, tokens used).
        """
        if self._use_cli:
            return await self._invoke_via_cli(prompt, system)
        else:
            return await self._invoke_via_sdk(prompt, system)

    async def _invoke_via_cli(
        self,
        prompt: str,
        system: Optional[str] = None,
    ) -> tuple[str, int]:
        """Invoke Claude via the CLI with beautiful streaming output display using Rich Live."""
        from rich.live import Live
        from rich.table import Table
        from rich.text import Text
        from rich.panel import Panel
        from rich.console import Console

        system_prompt = system or self.system_prompt

        # Prepare environment - remove API key to use subscription auth
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}

        # Build command with streaming JSON
        model_aliases = {
            "claude-sonnet-4-5-20250929": "sonnet",
            "claude-opus-4-5-20251101": "opus",
            "claude-haiku-3-5-20241022": "haiku",
        }
        model_arg = model_aliases.get(self.model, self.model)

        cmd = [
            "claude",
            "--print",
            "--verbose",
            "--output-format", "stream-json",
            "--model", model_arg,
            "--dangerously-skip-permissions",
            "--system-prompt", system_prompt,
            prompt,
        ]

        loop = asyncio.get_event_loop()

        def run_cli_with_streaming():
            """Run CLI with beautiful streaming output using Rich Live."""
            start_time = time.time()
            console = Console()

            # Activity log - stores recent activities
            activities: list[tuple[str, str]] = []  # (icon, text)
            max_activities = 6
            lock = threading.Lock()

            collected_text = []
            final_result = None
            tokens = 0

            def add_activity(icon: str, text: str):
                """Add an activity to the log."""
                with lock:
                    activities.append((icon, text))
                    if len(activities) > max_activities:
                        activities.pop(0)

            def build_display() -> Panel:
                """Build the Rich display panel."""
                elapsed = time.time() - start_time
                mins, secs = divmod(int(elapsed), 60)

                with lock:
                    current_activities = activities.copy()

                # Build content
                lines = []
                if current_activities:
                    for icon, text in current_activities:
                        # Truncate long text
                        if len(text) > 70:
                            text = text[:67] + "..."
                        lines.append(f"{icon}  {text}")
                else:
                    lines.append("[dim]Waiting for Claude...[/dim]")

                content = "\n".join(lines)

                return Panel(
                    content,
                    title=f"[cyan]{self.name}[/cyan]",
                    subtitle=f"[dim]{mins}:{secs:02d}[/dim]",
                    border_style="dim",
                    padding=(0, 1),
                )

            process = subprocess.Popen(
                cmd,
                text=True,
                cwd=str(self.working_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                bufsize=1,
            )

            try:
                with Live(build_display(), console=console, refresh_per_second=8, transient=True) as live:
                    for line in process.stdout:
                        line = line.strip()
                        if not line:
                            continue

                        try:
                            data = json.loads(line)
                            msg_type = data.get("type", "")

                            if msg_type == "assistant":
                                message = data.get("message", {})
                                content = message.get("content", [])
                                for block in content:
                                    if block.get("type") == "text":
                                        text_chunk = block.get("text", "")
                                        collected_text.append(text_chunk)
                                        # Show first meaningful line
                                        first_line = text_chunk.strip().split('\n')[0]
                                        if first_line and len(first_line) > 10:
                                            add_activity("💭", first_line[:80])

                                    elif block.get("type") == "tool_use":
                                        tool_name = block.get("name", "unknown")
                                        tool_input = block.get("input", {})

                                        if tool_name == "Read":
                                            path = tool_input.get('file_path', '?')
                                            filename = path.split('/')[-1]
                                            add_activity("📄", f"Reading {filename}")
                                        elif tool_name == "Write":
                                            path = tool_input.get('file_path', '?')
                                            filename = path.split('/')[-1]
                                            add_activity("✏️ ", f"Writing {filename}")
                                        elif tool_name == "Edit":
                                            path = tool_input.get('file_path', '?')
                                            filename = path.split('/')[-1]
                                            add_activity("📝", f"Editing {filename}")
                                        elif tool_name == "Bash":
                                            cmd_text = tool_input.get('command', '?')
                                            add_activity("💻", f"$ {cmd_text[:60]}")
                                        elif tool_name == "Glob":
                                            pattern = tool_input.get('pattern', '?')
                                            add_activity("🔍", f"Finding {pattern}")
                                        elif tool_name == "Grep":
                                            pattern = tool_input.get('pattern', '?')
                                            add_activity("🔎", f"Searching: {pattern[:40]}")
                                        elif tool_name == "TodoWrite":
                                            add_activity("📋", "Updating tasks")
                                        elif tool_name == "Task":
                                            desc = tool_input.get('description', 'sub-task')
                                            add_activity("🤖", f"Agent: {desc}")
                                        else:
                                            add_activity("🔧", f"{tool_name}")

                            elif msg_type == "result":
                                final_result = data.get("result", "")
                                cost = data.get("total_cost_usd", data.get("cost_usd", 0))
                                if cost:
                                    add_activity("✅", f"Done (${cost:.4f})")
                                else:
                                    add_activity("✅", "Done")

                        except json.JSONDecodeError:
                            collected_text.append(line)

                        # Update the live display
                        live.update(build_display())

                    process.wait(timeout=self.timeout)

            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise subprocess.TimeoutExpired(cmd, self.timeout)

            # Get stderr
            try:
                stderr_content = process.stderr.read() if process.stderr else ""
            except:
                stderr_content = ""

            class Result:
                pass
            result = Result()
            result.returncode = process.returncode
            result.stdout = final_result if final_result else "".join(collected_text)
            result.stderr = stderr_content
            result.tokens = tokens
            return result

        result = await loop.run_in_executor(None, run_cli_with_streaming)

        if result.returncode != 0:
            if "authentication" in result.stderr.lower() or "api_key" in result.stderr.lower():
                raise RuntimeError(
                    "Claude CLI authentication failed. Please run 'claude' to log in, "
                    "or set ANTHROPIC_API_KEY environment variable."
                )
            raise RuntimeError(f"Claude CLI error: {result.stderr}")

        return result.stdout, getattr(result, 'tokens', 0)

    async def _invoke_via_sdk(
        self,
        prompt: str,
        system: Optional[str] = None,
    ) -> tuple[str, int]:
        """Invoke Claude via the Anthropic SDK (requires API key)."""
        # Lazy import to avoid requiring the SDK if using CLI
        try:
            from anthropic import Anthropic
        except ImportError:
            raise RuntimeError(
                "Claude CLI not available and anthropic package not installed. "
                "Either install Claude Code CLI or run: pip install anthropic"
            )

        client = Anthropic()
        system_prompt = system or self.system_prompt

        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: client.messages.create(
                model=self.model,
                max_tokens=8192,
                system=system_prompt,
                messages=[{"role": "user", "content": prompt}],
            ),
        )

        # Extract text from response
        text = ""
        for block in response.content:
            if hasattr(block, "text"):
                text += block.text

        # Calculate total tokens
        tokens = response.usage.input_tokens + response.usage.output_tokens

        return text, tokens

    async def invoke_with_timeout(
        self,
        prompt: str,
        system: Optional[str] = None,
    ) -> tuple[str, int]:
        """Invoke Claude with a timeout.

        Args:
            prompt: The user prompt.
            system: Optional system prompt override.

        Returns:
            Tuple of (response text, tokens used).

        Raises:
            asyncio.TimeoutError: If the request times out.
        """
        return await asyncio.wait_for(
            self.invoke_claude(prompt, system),
            timeout=self.timeout,
        )

    def _parse_verdict(self, response: str) -> str:
        """Extract verdict from response. Override in subclasses."""
        response_upper = response.upper()

        # Check for various verdicts
        verdicts = [
            "APPROVE", "REJECT", "NEEDS_WORK", "ERROR",
            "HARDENED", "COMPROMISED", "VULNERABLE",
        ]

        for verdict in verdicts:
            if f"VERDICT: {verdict}" in response_upper or f"VERDICT:{verdict}" in response_upper:
                return verdict

        # Default fallbacks based on content
        if "APPROVE" in response_upper:
            return "APPROVE"
        if "REJECT" in response_upper:
            return "REJECT"
        if "NEEDS_WORK" in response_upper or "NEEDS WORK" in response_upper:
            return "NEEDS_WORK"
        if "HARDENED" in response_upper:
            return "HARDENED"
        if "COMPROMISED" in response_upper:
            return "COMPROMISED"
        if "VULNERABLE" in response_upper:
            return "VULNERABLE"

        return "NEEDS_WORK"  # Default

    def _parse_issues(self, response: str) -> list[Issue]:
        """Extract issues from response. Override in subclasses for specific parsing."""
        issues = []
        # Basic parsing - subclasses should implement more sophisticated parsing
        return issues

    def _parse_recommendations(self, response: str) -> list[str]:
        """Extract recommendations from response."""
        recommendations = []
        # Look for recommendation sections
        if "## Recommendations" in response:
            section = response.split("## Recommendations")[1]
            section = section.split("##")[0] if "##" in section else section
            for line in section.strip().split("\n"):
                line = line.strip()
                if line.startswith("- ") or line.startswith("* "):
                    recommendations.append(line[2:])
                elif line.startswith("1.") or line.startswith("2."):
                    recommendations.append(line[3:].strip())
        return recommendations

    async def run(self, context: FeatureContext) -> AgentOutput:
        """Run the agent with timing and error handling.

        This is the main entry point for running an agent.
        """
        start_time = time.time()

        try:
            output = await self.execute(context)
            output.duration_seconds = time.time() - start_time
            return output
        except asyncio.TimeoutError:
            return AgentOutput(
                agent_name=self.name,
                phase=context.current_phase,
                verdict="ERROR",
                summary=f"Agent timed out after {self.timeout} seconds",
                duration_seconds=time.time() - start_time,
            )
        except Exception as e:
            return AgentOutput(
                agent_name=self.name,
                phase=context.current_phase,
                verdict="ERROR",
                summary=f"Agent error: {str(e)}",
                details={"error": str(e), "error_type": type(e).__name__},
                duration_seconds=time.time() - start_time,
            )

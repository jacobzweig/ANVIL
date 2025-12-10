"""Orchestrator - the brain of ANVIL that manages the development loop."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Any, Literal
from enum import Enum
import asyncio
import re

from rich.console import Console
from rich.prompt import Prompt, Confirm

from anvil.config.schema import AnvilConfig
from anvil.config.loader import load_config
from anvil.core.state_machine import StateMachine, Phase
from anvil.core.stopping import StoppingEvaluator, StopDecision
from anvil.core.quality_gates import QualityGateEnforcer, GateResult
from anvil.core.recovery import RecoveryManager
from anvil.memory.store import MemoryStore
from anvil.memory.state import State, FeatureState, FeatureStatus
from anvil.memory.knowledge import Lesson, Pattern
from anvil.agents.base import AgentOutput, FeatureContext
from anvil.agents.architect import ArchitectAgent
from anvil.agents.specifier import SpecifierAgent
from anvil.agents.implementer import ImplementerAgent
from anvil.agents.test_critic import TestCriticAgent
from anvil.agents.code_critic import CodeCriticAgent
from anvil.agents.devil_advocate import DevilAdvocateAgent
from anvil.agents.reflector import ReflectorAgent


@dataclass
class Feature:
    """A feature parsed from the prompt."""

    name: str
    description: str
    acceptance_criteria: list[str]
    has_ui: bool = False
    security_sensitive: bool = False


@dataclass
class ParsedPrompt:
    """A parsed prompt.md file."""

    project_name: str
    overview: str
    technical_requirements: dict[str, str]
    features: list[Feature]
    non_functional_requirements: list[str]
    acceptance_criteria: list[str]


@dataclass
class FeatureResult:
    """Result of developing a feature."""

    success: bool
    feature_name: str
    error: Optional[str] = None
    retry_phase: Optional[str] = None
    commit_sha: Optional[str] = None


class EscalationReason(Enum):
    """Reasons for escalating to human."""

    BLOCKED = "blocked"
    SECURITY_ISSUE = "security_issue"
    COST_WARNING = "cost_warning"
    REPEATED_FAILURE = "repeated_failure"
    AMBIGUOUS_REQUIREMENT = "ambiguous_requirement"
    EXTERNAL_DEPENDENCY = "external_dependency"


@dataclass
class EscalationRequest:
    """Request for human intervention."""

    reason: EscalationReason
    feature: str
    phase: str
    description: str
    context: dict[str, Any] = field(default_factory=dict)
    options: list[str] = field(default_factory=list)


@dataclass
class HumanResponse:
    """Response from human intervention."""

    action: Literal["continue", "skip", "retry", "abort", "custom"]
    custom_input: Optional[str] = None
    guidance: Optional[str] = None


class Orchestrator:
    """The brain of ANVIL - manages the overall development loop."""

    def __init__(
        self,
        project_path: Path,
        config: Optional[AnvilConfig] = None,
        headless: bool = False,
    ):
        self.project_path = project_path
        self.config = config or load_config(project_path)
        self.headless = headless
        self.console = Console()
        self.memory = MemoryStore(project_path)
        self.state_machine = StateMachine()
        self.stopping = StoppingEvaluator(self.config)
        self.quality_gates = QualityGateEnforcer(self.config)
        self.recovery = RecoveryManager(
            max_retries=self.config.limits.max_feature_attempts
        )

        # Initialize agents
        self._init_agents()

        # Register agents with quality gate enforcer
        self.quality_gates.register_agent("test-critic", self.agents["test_critic"])
        self.quality_gates.register_agent("code-critic", self.agents["code_critic"])
        self.quality_gates.register_agent("devil-advocate", self.agents["devil_advocate"])

        # Callbacks for progress updates
        self._on_phase_change: Optional[callable] = None
        self._on_progress: Optional[callable] = None

    def _init_agents(self) -> None:
        """Initialize all agents with tool integrations."""
        self.agents = {
            "architect": ArchitectAgent(
                model=self.config.get_agent_model("architect"),
                timeout=self.config.get_agent_timeout("architect"),
            ),
            "specifier": SpecifierAgent(
                model=self.config.get_agent_model("specifier"),
                timeout=self.config.get_agent_timeout("specifier"),
            ),
            "implementer": ImplementerAgent(
                model=self.config.get_agent_model("implementer"),
                timeout=self.config.get_agent_timeout("implementer"),
            ),
            "test_implementer": ImplementerAgent(
                model=self.config.get_agent_model("implementer"),
                timeout=self.config.get_agent_timeout("implementer"),
                test_mode=True,
            ),
            "test_critic": TestCriticAgent(
                config=self.config,
                project_path=self.project_path,
                test_framework=self._detect_test_framework(),
                mutation_threshold=self.config.quality.mutation_score_threshold,
            ),
            "code_critic": CodeCriticAgent(
                config=self.config,
                project_path=self.project_path,
            ),
            "devil_advocate": DevilAdvocateAgent(
                config=self.config,
                project_path=self.project_path,
                e2e_framework=self._detect_e2e_framework(),
            ),
            "reflector": ReflectorAgent(
                model=self.config.get_agent_model("reflector"),
                timeout=self.config.get_agent_timeout("reflector"),
            ),
        }

    def _detect_test_framework(self) -> str:
        """Detect the test framework used in the project."""
        if (self.project_path / "pytest.ini").exists():
            return "pytest"
        elif (self.project_path / "pyproject.toml").exists():
            return "pytest"
        elif (self.project_path / "jest.config.js").exists():
            return "jest"
        elif (self.project_path / "jest.config.ts").exists():
            return "jest"
        elif (self.project_path / "go.mod").exists():
            return "go"
        return "pytest"

    def _detect_e2e_framework(self) -> str:
        """Detect the E2E testing framework."""
        if (self.project_path / "playwright.config.ts").exists():
            return "playwright"
        elif (self.project_path / "playwright.config.js").exists():
            return "playwright"
        elif (self.project_path / "cypress.config.js").exists():
            return "cypress"
        elif (self.project_path / "cypress.config.ts").exists():
            return "cypress"
        return "playwright"

    async def start(self, prompt_path: str) -> State:
        """Begin autonomous development from prompt file.

        Args:
            prompt_path: Path to the prompt.md file.

        Returns:
            Final execution state.
        """
        # Initialize memory
        await self.memory.initialize()

        # Parse prompt (may have structured features or just freeform text)
        prompt = self._parse_prompt(Path(prompt_path))

        # Load or create state
        state = await self.memory.load_or_create_state()

        # Check if we already have features in state (from a previous run)
        if state.features:
            self.console.print(f"[cyan]Resuming with {len(state.features)} existing features from previous session[/cyan]")

            # Reset consecutive failures counter when resuming - this shouldn't block retrying
            if state.consecutive_failures > 0:
                self.console.print(f"[dim]Resetting consecutive failure counter (was {state.consecutive_failures})[/dim]")
                state.consecutive_failures = 0

            # Rebuild prompt.features from state so development loop works
            prompt = ParsedPrompt(
                project_name=prompt.project_name,
                overview=prompt.overview,
                technical_requirements=prompt.technical_requirements,
                features=[
                    Feature(
                        name=name,
                        description=fs.description or "",
                        acceptance_criteria=[],
                        has_ui=False,
                        security_sensitive=False,
                    )
                    for name, fs in state.features.items()
                ],
                non_functional_requirements=prompt.non_functional_requirements,
                acceptance_criteria=prompt.acceptance_criteria,
            )
        elif not prompt.features:
            # No features in state and no features in prompt - discover them
            self.console.print("[yellow]No explicit features found in prompt. Analyzing requirements...[/yellow]")
            prompt = await self._discover_features(prompt)

            if not prompt.features:
                self.console.print("[red]Could not identify any features from the prompt.[/red]")
                self.console.print("[dim]Please describe what you want to build in prompt.md[/dim]")
                return state

            # Show discovered features
            self.console.print(f"\n[cyan]Features to implement ({len(prompt.features)}):[/cyan]")
            for i, feature in enumerate(prompt.features, 1):
                self.console.print(f"  {i}. [bold]{feature.name}[/bold]")
                if feature.acceptance_criteria:
                    for criterion in feature.acceptance_criteria[:3]:
                        self.console.print(f"     - {criterion}")
            self.console.print()

            # Add features to state
            for feature in prompt.features:
                if feature.name not in state.features:
                    state.add_feature(feature.name, feature.description)

            await self.memory.write_state(state)
        else:
            # Features defined in prompt, add to state
            self.console.print(f"\n[cyan]Features to implement ({len(prompt.features)}):[/cyan]")
            for i, feature in enumerate(prompt.features, 1):
                self.console.print(f"  {i}. [bold]{feature.name}[/bold]")
            self.console.print()

            for feature in prompt.features:
                if feature.name not in state.features:
                    state.add_feature(feature.name, feature.description)

            await self.memory.write_state(state)

        # Start the development loop
        state = await self._development_loop(prompt, state)

        return state

    async def _discover_features(self, prompt: ParsedPrompt) -> ParsedPrompt:
        """Use AI to discover features/tasks from prompt, analyzing codebase if needed.

        This handles two modes:
        1. Greenfield: "Build X" - features derived from description
        2. Improvement: "Fix/refactor/improve" - features derived from codebase analysis

        Args:
            prompt: ParsedPrompt with overview but no features.

        Returns:
            ParsedPrompt with discovered features.
        """
        # Detect if this is an improvement/refactor prompt vs greenfield
        improvement_keywords = [
            "review", "refactor", "fix", "improve", "clean", "debt", "unused",
            "remove", "simplify", "redesign", "audit", "analyze", "bugs",
            "tests", "testing", "existing", "current", "codebase"
        ]
        prompt_lower = prompt.overview.lower()
        is_improvement_mode = sum(1 for kw in improvement_keywords if kw in prompt_lower) >= 3

        if is_improvement_mode:
            self.console.print("[cyan]Detected improvement/refactor mode. Analyzing codebase...[/cyan]")
            return await self._discover_features_from_codebase(prompt)
        else:
            return await self._discover_features_greenfield(prompt)

    async def _discover_features_greenfield(self, prompt: ParsedPrompt) -> ParsedPrompt:
        """Discover features for a new project from the description."""
        discovery_prompt = f"""Analyze this project description and identify the distinct features that need to be implemented.

# Project: {prompt.project_name}

## Description
{prompt.overview}

## Non-Functional Requirements
{chr(10).join('- ' + nfr for nfr in prompt.non_functional_requirements) if prompt.non_functional_requirements else 'None specified'}

## Your Task
Break this down into discrete, implementable features. For each feature:
1. Give it a clear, short name (lowercase with hyphens)
2. Write a description of what it does
3. List 2-4 specific acceptance criteria

Output your analysis in this YAML format:
```yaml
features:
  - name: "feature-name"
    description: "What this feature does"
    acceptance_criteria:
      - "Criterion 1"
      - "Criterion 2"
    has_ui: true/false
    security_sensitive: true/false
```

Be thorough and comprehensive. Identify ALL the features needed to fully implement what's described.
Order them logically (foundational features first, then features that build on them).
"""

        try:
            architect = self.agents["architect"]
            response, tokens = await architect.invoke_with_timeout(discovery_prompt)
            features = self._parse_feature_discovery(response)

            if features:
                self.console.print(f"[green]Discovered {len(features)} features from prompt[/green]")
                return ParsedPrompt(
                    project_name=prompt.project_name,
                    overview=prompt.overview,
                    technical_requirements=prompt.technical_requirements,
                    features=features,
                    non_functional_requirements=prompt.non_functional_requirements,
                    acceptance_criteria=prompt.acceptance_criteria,
                )
        except Exception as e:
            self.console.print(f"[yellow]Feature discovery failed: {e}[/yellow]")

        return prompt

    async def _discover_features_from_codebase(self, prompt: ParsedPrompt) -> ParsedPrompt:
        """Discover improvement tasks by analyzing the existing codebase."""
        # First, gather codebase information
        self.console.print("[dim]  Scanning project structure...[/dim]")
        codebase_summary = await self._analyze_codebase_structure()
        self.console.print("[dim]  Analyzing codebase with AI...[/dim]")

        discovery_prompt = f"""You are analyzing an existing codebase to identify improvement tasks.

# Project: {prompt.project_name}

## User's Request
{prompt.overview}

## Codebase Structure
{codebase_summary}

## Your Task
Based on the user's request and the codebase structure, identify specific, actionable tasks.
Group related work into logical features/epics.

Consider these categories based on what the user requested:
- **Technical Debt**: Code cleanup, refactoring, removing dead code
- **Bug Fixes**: Issues that need to be addressed
- **Testing**: Adding/fixing tests for critical paths
- **UI/UX Improvements**: Design and usability enhancements
- **Architecture**: Structural improvements
- **New Features**: Additional functionality requested
- **Performance**: Speed and efficiency improvements
- **Documentation**: Code comments, README, API docs

Output your analysis in this YAML format:
```yaml
features:
  - name: "task-name"
    description: "Detailed description of what needs to be done"
    category: "technical-debt|bug-fix|testing|ui-ux|architecture|new-feature|performance|docs"
    priority: "critical|high|medium|low"
    acceptance_criteria:
      - "Specific criterion 1"
      - "Specific criterion 2"
      - "Specific criterion 3"
    files_involved:
      - "path/to/relevant/file.ts"
    has_ui: true/false
    security_sensitive: true/false
```

Be comprehensive! This is an improvement project, so identify ALL the work that needs to be done.
Order by priority (critical first). There is no limit on the number of tasks - identify everything relevant.
"""

        try:
            architect = self.agents["architect"]
            self.console.print("[dim]  Waiting for AI response (this may take a minute)...[/dim]")
            response, tokens = await architect.invoke_with_timeout(discovery_prompt)
            features = self._parse_feature_discovery(response)

            if features:
                # Sort by priority
                priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
                features.sort(key=lambda f: priority_order.get(
                    getattr(f, 'priority', 'medium'), 2
                ))

                self.console.print(f"[green]Identified {len(features)} improvement tasks from codebase analysis[/green]")
                return ParsedPrompt(
                    project_name=prompt.project_name,
                    overview=prompt.overview,
                    technical_requirements=prompt.technical_requirements,
                    features=features,
                    non_functional_requirements=prompt.non_functional_requirements,
                    acceptance_criteria=prompt.acceptance_criteria,
                )
            else:
                self.console.print("[yellow]AI returned response but no features could be parsed[/yellow]")
                if response:
                    self.console.print(f"[dim]Response preview: {response[:500]}...[/dim]")
        except Exception as e:
            self.console.print(f"[red]Codebase analysis failed: {e}[/red]")
            import traceback
            self.console.print(f"[dim]{traceback.format_exc()[-500:]}[/dim]")

        return prompt

    async def _analyze_codebase_structure(self) -> str:
        """Analyze the codebase and return a summary for feature discovery."""
        import subprocess

        parts = []

        # Get directory structure (excluding common non-essential dirs)
        try:
            result = subprocess.run(
                ["find", ".", "-type", "f", "-name", "*.py", "-o", "-name", "*.ts",
                 "-o", "-name", "*.tsx", "-o", "-name", "*.js", "-o", "-name", "*.jsx",
                 "-o", "-name", "*.go", "-o", "-name", "*.rs", "-o", "-name", "*.java"],
                capture_output=True, text=True, cwd=self.project_path, timeout=30
            )
            files = [f for f in result.stdout.strip().split('\n') if f and
                     not any(skip in f for skip in ['node_modules', '.git', '__pycache__',
                                                     'venv', '.venv', 'dist', 'build', '.next'])]
            if files:
                parts.append("### Source Files")
                # Group by directory
                by_dir: dict[str, list[str]] = {}
                for f in files[:200]:  # Limit to prevent huge output
                    dir_name = str(Path(f).parent)
                    by_dir.setdefault(dir_name, []).append(Path(f).name)

                for dir_name, dir_files in sorted(by_dir.items())[:30]:
                    parts.append(f"\n**{dir_name}/**")
                    for fname in dir_files[:10]:
                        parts.append(f"  - {fname}")
                    if len(dir_files) > 10:
                        parts.append(f"  - ... and {len(dir_files) - 10} more")

        except Exception:
            pass

        # Check for package files to understand dependencies
        pkg_files = [
            ("package.json", "Node.js"),
            ("pyproject.toml", "Python"),
            ("Cargo.toml", "Rust"),
            ("go.mod", "Go"),
            ("pom.xml", "Java/Maven"),
            ("build.gradle", "Java/Gradle"),
        ]

        for pkg_file, lang in pkg_files:
            pkg_path = self.project_path / pkg_file
            if pkg_path.exists():
                parts.append(f"\n### {lang} Project ({pkg_file})")
                try:
                    content = pkg_path.read_text()[:2000]
                    parts.append(f"```\n{content}\n```")
                except Exception:
                    pass

        # Check for existing tests
        test_dirs = ["tests", "test", "__tests__", "spec", "cypress", "e2e"]
        for test_dir in test_dirs:
            test_path = self.project_path / test_dir
            if test_path.exists() and test_path.is_dir():
                try:
                    test_files = list(test_path.rglob("*test*"))[:20]
                    if test_files:
                        parts.append(f"\n### Existing Tests ({test_dir}/)")
                        for tf in test_files:
                            parts.append(f"  - {tf.relative_to(self.project_path)}")
                except Exception:
                    pass

        # Look for config files that indicate architecture
        config_files = [
            "tsconfig.json", "next.config.js", "vite.config.ts", "webpack.config.js",
            "tailwind.config.js", ".eslintrc", "jest.config.js", "vitest.config.ts",
            "docker-compose.yml", "Dockerfile", ".env.example"
        ]
        found_configs = []
        for cfg in config_files:
            if (self.project_path / cfg).exists():
                found_configs.append(cfg)

        if found_configs:
            parts.append("\n### Configuration Files")
            for cfg in found_configs:
                parts.append(f"  - {cfg}")

        # Check for README
        readme_path = self.project_path / "README.md"
        if readme_path.exists():
            try:
                readme_content = readme_path.read_text()[:1500]
                parts.append(f"\n### README.md (excerpt)")
                parts.append(f"```markdown\n{readme_content}\n```")
            except Exception:
                pass

        if not parts:
            parts.append("(Could not analyze codebase structure)")

        return "\n".join(parts)

    def _parse_feature_discovery(self, response: str) -> list[Feature]:
        """Parse features from AI discovery response."""
        features = []

        # Try to extract YAML block
        import yaml

        yaml_match = re.search(r"```ya?ml\s*(.*?)```", response, re.DOTALL | re.IGNORECASE)
        if yaml_match:
            try:
                data = yaml.safe_load(yaml_match.group(1))
                if data and "features" in data:
                    for f in data["features"]:
                        features.append(Feature(
                            name=f.get("name", "unnamed").lower().replace(" ", "-"),
                            description=f.get("description", ""),
                            acceptance_criteria=f.get("acceptance_criteria", []),
                            has_ui=f.get("has_ui", False),
                            security_sensitive=f.get("security_sensitive", False),
                        ))
                    return features
            except yaml.YAMLError:
                pass

        # Fallback: try to parse structured text
        feature_pattern = r"(?:^|\n)[-*]\s*\*?\*?([^:*\n]+)\*?\*?:\s*([^\n]+)"
        for match in re.finditer(feature_pattern, response):
            name = match.group(1).strip().lower().replace(" ", "-")
            description = match.group(2).strip()
            if name and len(name) > 2:
                features.append(Feature(
                    name=name,
                    description=description,
                    acceptance_criteria=[],
                    has_ui=False,
                    security_sensitive=False,
                ))

        return features

    async def resume(self, session_id: Optional[str] = None) -> State:
        """Resume from a saved checkpoint.

        Args:
            session_id: Optional session ID. If not provided, uses latest checkpoint.

        Returns:
            Final execution state.
        """
        # Get checkpoint
        if session_id:
            state = await self.memory.load_checkpoint(session_id)
        else:
            latest = await self.memory.get_latest_checkpoint()
            if latest:
                state = await self.memory.load_checkpoint(latest)
            else:
                state = await self.memory.load_or_create_state()

        if not state:
            raise ValueError(f"Could not load checkpoint: {session_id}")

        # Resume state machine
        if state.current_phase:
            self.state_machine = StateMachine(Phase(state.current_phase))

        # Load prompt (assumes prompt.md exists)
        prompt_path = self.project_path / "prompt.md"
        if not prompt_path.exists():
            raise FileNotFoundError("prompt.md not found")

        prompt = self._parse_prompt(prompt_path)

        # Continue development loop
        return await self._development_loop(prompt, state)

    async def pause(self) -> str:
        """Save state and return session ID for resumption.

        Returns:
            Checkpoint ID.
        """
        state = await self.memory.read_state()
        state.stop_requested = True
        checkpoint_id = await self.memory.save_checkpoint(state)
        return checkpoint_id

    def get_status(self) -> dict[str, Any]:
        """Return current project status."""
        # This would be called synchronously, so we need to handle it differently
        # In practice, you might cache the state or use a sync read
        return {
            "phase": self.state_machine.current_phase.value,
            "is_running": not self.state_machine.is_terminal(),
        }

    async def escalate(self, request: EscalationRequest) -> HumanResponse:
        """Request human intervention.

        Args:
            request: The escalation request with context.

        Returns:
            HumanResponse with the user's decision.

        Raises:
            RuntimeError: If in headless mode and escalation is required.
        """
        # In headless mode, check escalation config for default action
        if self.headless:
            escalation_config = self.config.escalation

            if request.reason == EscalationReason.BLOCKED:
                action = escalation_config.on_blocked
            elif request.reason == EscalationReason.SECURITY_ISSUE:
                action = escalation_config.on_security_issue
            elif request.reason == EscalationReason.COST_WARNING:
                action = escalation_config.on_cost_warning
            else:
                action = "fail"

            if action == "skip":
                return HumanResponse(action="skip")
            elif action == "fail":
                raise RuntimeError(
                    f"Escalation required in headless mode: {request.reason.value}\n"
                    f"Description: {request.description}"
                )
            else:
                # "prompt" in headless mode defaults to fail
                raise RuntimeError(
                    f"Human intervention required but running in headless mode.\n"
                    f"Reason: {request.reason.value}\n"
                    f"Feature: {request.feature}\n"
                    f"Phase: {request.phase}\n"
                    f"Description: {request.description}"
                )

        # Interactive mode - prompt user
        self.console.print()
        self.console.print(f"[bold yellow]ESCALATION REQUIRED[/bold yellow]")
        self.console.print(f"[cyan]Reason:[/cyan] {request.reason.value}")
        self.console.print(f"[cyan]Feature:[/cyan] {request.feature}")
        self.console.print(f"[cyan]Phase:[/cyan] {request.phase}")
        self.console.print()
        self.console.print(f"[white]{request.description}[/white]")
        self.console.print()

        # Show context if available
        if request.context:
            self.console.print("[dim]Context:[/dim]")
            for key, value in request.context.items():
                self.console.print(f"  {key}: {value}")
            self.console.print()

        # Show options
        options = request.options or ["continue", "skip", "retry", "abort"]
        self.console.print("[dim]Available actions:[/dim]")
        for i, opt in enumerate(options, 1):
            self.console.print(f"  {i}. {opt}")
        self.console.print()

        # Get user choice
        choice = Prompt.ask(
            "Select action",
            choices=[str(i) for i in range(1, len(options) + 1)] + ["c"],
            default="1",
        )

        if choice == "c":
            # Custom input
            custom_input = Prompt.ask("Enter custom instruction")
            guidance = Prompt.ask("Additional guidance (optional)", default="")
            return HumanResponse(
                action="custom",
                custom_input=custom_input,
                guidance=guidance or None,
            )

        selected_action = options[int(choice) - 1]

        # Get optional guidance for certain actions
        guidance = None
        if selected_action in ("continue", "retry"):
            if Confirm.ask("Would you like to provide guidance?", default=False):
                guidance = Prompt.ask("Enter guidance")

        return HumanResponse(
            action=selected_action,
            guidance=guidance,
        )

    async def _escalate_if_needed(
        self,
        reason: EscalationReason,
        feature: str,
        phase: str,
        description: str,
        context: Optional[dict] = None,
    ) -> Optional[HumanResponse]:
        """Check if escalation is needed and escalate if so.

        Returns:
            HumanResponse if escalated, None if not needed.
        """
        # Check escalation policy
        escalation_config = self.config.escalation

        should_escalate = False
        if reason == EscalationReason.BLOCKED and escalation_config.on_blocked == "prompt":
            should_escalate = True
        elif reason == EscalationReason.SECURITY_ISSUE and escalation_config.on_security_issue == "prompt":
            should_escalate = True
        elif reason == EscalationReason.COST_WARNING and escalation_config.on_cost_warning == "prompt":
            should_escalate = True
        elif reason in (EscalationReason.REPEATED_FAILURE, EscalationReason.AMBIGUOUS_REQUIREMENT):
            should_escalate = True

        if not should_escalate:
            return None

        request = EscalationRequest(
            reason=reason,
            feature=feature,
            phase=phase,
            description=description,
            context=context or {},
        )

        return await self.escalate(request)

    async def _development_loop(
        self,
        prompt: ParsedPrompt,
        state: State,
    ) -> State:
        """Main development loop.

        Args:
            prompt: Parsed prompt file.
            state: Current execution state.

        Returns:
            Final state.
        """
        total_features = len(prompt.features)
        self.console.print(f"\n[bold]Starting development loop[/bold] ({total_features} features)")

        for iteration in range(state.iteration, self.config.limits.max_iterations):
            state.iteration = iteration

            # Check stopping criteria
            stop_decision = self.stopping.should_stop(state)
            if stop_decision.stop:
                await self._handle_stop(state, stop_decision)
                break

            # Get next feature to work on
            feature = self._get_next_feature(prompt, state)
            if not feature:
                # No more features to process - check actual status
                counts = self._count_feature_status(state)
                if counts["failed"] > 0 or counts["blocked"] > 0:
                    stop_decision = StopDecision(
                        stop=True,
                        reason="PARTIAL_SUCCESS",
                        message=f"Finished: {counts['completed']} completed, {counts['failed']} failed, {counts['blocked']} blocked",
                    )
                else:
                    stop_decision = StopDecision(
                        stop=True,
                        reason="SUCCESS",
                        message=f"All {counts['completed']} features completed successfully",
                    )
                await self._handle_stop(state, stop_decision)
                break

            # Show feature progress
            completed = sum(1 for f in state.features.values() if f.status == FeatureStatus.COMPLETED)
            feature_state_check = state.get_feature(feature.name)
            retry_count = self.recovery.get_retry_count(feature.name)

            if retry_count > 0 and feature_state_check and feature_state_check.last_completed_phase:
                # This is a refinement iteration
                self.console.print(f"\n[bold yellow]═══ Refining: {feature.name} (iteration {retry_count + 1}) ═══[/bold yellow]")
                self.console.print(f"[dim]Continuing from {feature_state_check.last_completed_phase} with critic feedback[/dim]")
            else:
                self.console.print(f"\n[bold cyan]═══ Feature {completed + 1}/{total_features}: {feature.name} ═══[/bold cyan]")
                if feature.description:
                    self.console.print(f"[dim]{feature.description[:150]}{'...' if len(feature.description) > 150 else ''}[/dim]")

            # Develop the feature
            state.current_feature = feature.name
            feature_state = state.get_feature(feature.name)
            if feature_state:
                feature_state.start()
            await self.memory.write_state(state)

            result = await self._develop_feature(feature, state)

            if result.success:
                state.mark_feature_complete(feature.name, result.commit_sha)
                self.recovery.reset_retries(feature.name)
                self.console.print(f"[green]✓ Feature completed: {feature.name}[/green]")
            else:
                error_msg = result.error or "Unknown error"
                # Get current retry count (before incrementing)
                previous_retry_count = self.recovery.get_retry_count(feature.name)
                # Increment retry count for this feature
                retry_count = self.recovery.increment_feature_retry(feature.name)

                if result.retry_phase:
                    # Will retry in next iteration - this is normal critic feedback loop
                    pass  # Already printed detailed feedback above
                else:
                    # Pass is_retry=True if this is not the first attempt at this feature
                    is_retry = previous_retry_count > 0
                    state.mark_feature_failed(feature.name, error_msg, is_retry=is_retry)
                    self.console.print(f"[red]✗ Feature failed: {feature.name} (attempt {retry_count}/{self.config.limits.max_feature_attempts})[/red]")
                    self.console.print(f"[red]  Error: {error_msg[:200]}[/red]")

            # Save checkpoint periodically
            if iteration % 10 == 0:
                await self.memory.save_checkpoint(state)

            await self.memory.write_state(state)

        return state

    async def _develop_feature(
        self,
        feature: Feature,
        state: State,
    ) -> FeatureResult:
        """Develop a single feature through all phases.

        Args:
            feature: The feature to develop.
            state: Current execution state.

        Returns:
            FeatureResult with success/failure status.
        """
        # Build context
        context = await self._build_context(feature, state)

        # Get feature state to check for previously completed phases
        feature_state = state.get_feature(feature.name)
        last_completed_phase = feature_state.last_completed_phase if feature_state else None

        # Restore context from previously saved phase outputs
        if feature_state and feature_state.phase_outputs:
            self._restore_context_from_saved(context, feature_state.phase_outputs)
            if last_completed_phase:
                self.console.print(f"[cyan]Resuming from after {last_completed_phase}[/cyan]")

        # Phase sequence
        phases = [
            (Phase.PLANNING, self._run_planning),
            (Phase.SPECIFYING, self._run_specifying),
            (Phase.TEST_IMPLEMENTATION, self._run_test_implementation),
            (Phase.IMPLEMENTATION, self._run_implementation),
            (Phase.VERIFICATION, self._run_verification),
            (Phase.MUTATION_TESTING, self._run_mutation_testing),
            (Phase.ADVERSARIAL, self._run_adversarial),
            (Phase.E2E, self._run_e2e),
            (Phase.REFLECTION, self._run_reflection),
        ]

        # Find where to start (skip already completed phases)
        phase_order = [p.value for p, _ in phases]
        start_index = 0
        if last_completed_phase and last_completed_phase in phase_order:
            start_index = phase_order.index(last_completed_phase) + 1

        # Reset state machine and fast-forward to the correct phase
        self.state_machine.reset_for_new_feature()
        # Walk through phases to get state machine to correct state
        for i in range(start_index):
            phase, _ = phases[i]
            # Skip E2E in the walk-through if no UI
            if phase == Phase.E2E and not feature.has_ui:
                continue
            try:
                self.state_machine.transition(phase, f"Resuming - skipping {phase.value}")
            except Exception:
                pass  # Ignore transition errors during fast-forward

        for i, (phase, phase_fn) in enumerate(phases):
            # Skip phases that were already completed
            if i < start_index:
                continue

            # Skip E2E if no UI
            if phase == Phase.E2E and not feature.has_ui:
                continue

            # Transition to phase
            try:
                self.state_machine.transition(phase, f"Starting {phase.value}")
            except Exception as e:
                self.console.print(f"[red]State transition error: {e}[/red]")
                return FeatureResult(
                    success=False,
                    feature_name=feature.name,
                    error=f"State transition error: {e}",
                )

            state.current_phase = phase.value
            context.current_phase = phase.value

            # Show phase progress
            self.console.print(f"\n[cyan]Phase: {phase.value}[/cyan] ({feature.name})")

            if self._on_phase_change:
                self._on_phase_change(phase, feature.name)

            # Run the phase with progress feedback
            try:
                self.console.print(f"  [dim]Running {phase.value}...[/dim]", end="")
                import time
                start_time = time.time()

                output = await phase_fn(context)

                elapsed = time.time() - start_time
                state.add_cost(output.cost_tokens * 0.00001, output.cost_tokens)

                # Show result
                if output.verdict in ("APPROVE", "HARDENED"):
                    self.console.print(f" [green]✓ {output.verdict}[/green] ({elapsed:.1f}s)")
                elif output.verdict == "NEEDS_WORK":
                    self.console.print(f" [yellow]⚠ {output.verdict}[/yellow] ({elapsed:.1f}s)")
                else:
                    self.console.print(f" [red]✗ {output.verdict}[/red] ({elapsed:.1f}s)")

                if output.summary:
                    self.console.print(f"  [dim]{output.summary[:100]}{'...' if len(output.summary) > 100 else ''}[/dim]")

            except Exception as e:
                self.console.print(f" [red]✗ ERROR[/red]")
                self.console.print(f"  [red]Error: {str(e)[:200]}[/red]")
                recovery = self.recovery.get_recovery_action(e, state, phase)
                return FeatureResult(
                    success=False,
                    feature_name=feature.name,
                    error=str(e),
                    retry_phase=recovery.target_phase.value if recovery.target_phase else None,
                )

            # Check verdict
            if output.verdict in ("REJECT", "ERROR", "COMPROMISED", "VULNERABLE"):
                # Show clear feedback about what happened
                if output.verdict == "REJECT":
                    self.console.print(f" [yellow]← REVISION NEEDED[/yellow]")
                    self.console.print(f"  [yellow]Critic found issues that need to be addressed:[/yellow]")
                else:
                    self.console.print(f" [red]✗ {output.verdict}[/red]")
                    self.console.print(f"  [red]{output.summary}[/red]")

                if output.blocking_issues:
                    for issue in output.blocking_issues[:5]:
                        self.console.print(f"    [dim]•[/dim] {issue.issue}")

                # Save feedback for retry - this persists even when phase fails
                if feature_state and context.previous_feedback:
                    feature_state.phase_outputs["previous_feedback"] = context.previous_feedback

                # Save state before returning so phase progress is preserved
                await self.memory.write_state(state)

                if output.retry_phase:
                    self.console.print(f"\n  [cyan]→ Will retry {output.retry_phase} phase with this feedback[/cyan]")

                    # Roll back last_completed_phase to before the retry target
                    # so the next iteration starts from the right place
                    if feature_state:
                        retry_phase_index = phase_order.index(output.retry_phase) if output.retry_phase in phase_order else 0
                        if retry_phase_index > 0:
                            feature_state.last_completed_phase = phase_order[retry_phase_index - 1]
                        else:
                            feature_state.last_completed_phase = None
                        await self.memory.write_state(state)

                    return FeatureResult(
                        success=False,
                        feature_name=feature.name,
                        error=output.summary,
                        retry_phase=output.retry_phase,
                    )
                else:
                    return FeatureResult(
                        success=False,
                        feature_name=feature.name,
                        error=output.summary,
                    )

            # Update context with phase output
            self._update_context(context, phase, output)

            # Save the phase output for resumption
            if feature_state:
                self._save_phase_output(feature_state, phase, output, context)
                feature_state.last_completed_phase = phase.value

            state.increment_iteration()
            await self.memory.write_state(state)

        # Feature complete
        return FeatureResult(
            success=True,
            feature_name=feature.name,
        )

    def _save_phase_output(
        self,
        feature_state: FeatureState,
        phase: Phase,
        output: AgentOutput,
        context: FeatureContext,
    ) -> None:
        """Save phase output for later resumption."""
        # Store relevant context that was updated by this phase
        if phase == Phase.PLANNING:
            feature_state.phase_outputs["architecture"] = context.architecture
        elif phase == Phase.SPECIFYING:
            feature_state.phase_outputs["test_specification"] = context.test_specification
        elif phase in (Phase.TEST_IMPLEMENTATION, Phase.IMPLEMENTATION):
            feature_state.phase_outputs["files_created"] = context.files_created
        elif phase == Phase.VERIFICATION:
            feature_state.phase_outputs["previous_feedback"] = context.previous_feedback
        elif phase == Phase.ADVERSARIAL:
            feature_state.phase_outputs["security_findings"] = context.security_findings

        # Always save previous_feedback if it exists (for retry scenarios)
        if context.previous_feedback:
            feature_state.phase_outputs["previous_feedback"] = context.previous_feedback

        # Also save raw response for reference
        if output.raw_response:
            feature_state.phase_outputs[f"{phase.value}_raw"] = output.raw_response[:5000]

    def _restore_context_from_saved(
        self,
        context: FeatureContext,
        phase_outputs: dict[str, Any],
    ) -> None:
        """Restore context from saved phase outputs."""
        if "architecture" in phase_outputs:
            context.architecture = phase_outputs["architecture"]
        if "test_specification" in phase_outputs:
            context.test_specification = phase_outputs["test_specification"]
        if "files_created" in phase_outputs:
            context.files_created = phase_outputs["files_created"]
        if "previous_feedback" in phase_outputs:
            context.previous_feedback = phase_outputs["previous_feedback"]
        if "security_findings" in phase_outputs:
            context.security_findings = phase_outputs["security_findings"]

    async def _build_context(
        self,
        feature: Feature,
        state: State,
    ) -> FeatureContext:
        """Build the context for a feature."""
        # Get relevant lessons
        tags = [feature.name, self.config.project.language]
        if self.config.project.framework:
            tags.append(self.config.project.framework)

        lessons = await self.memory.read_relevant_lessons(tags)
        patterns = await self.memory.read_patterns(tags, self.config.project.language)
        anti_patterns = await self.memory.read_anti_patterns()

        return FeatureContext(
            feature_name=feature.name,
            feature_description=feature.description,
            project_path=self.project_path,
            language=self.config.project.language,
            framework=self.config.project.framework,
            iteration=state.iteration,
            relevant_lessons=[l.lesson for l in lessons],
            relevant_patterns=[p.code for p in patterns],
            anti_patterns=anti_patterns,
        )

    def _update_context(
        self,
        context: FeatureContext,
        phase: Phase,
        output: AgentOutput,
    ) -> None:
        """Update context with output from a phase."""
        if phase == Phase.PLANNING:
            context.architecture = output.details.get("architecture", "")

        elif phase == Phase.SPECIFYING:
            context.test_specification = output.details.get("test_specification", "")

        elif phase in (Phase.TEST_IMPLEMENTATION, Phase.IMPLEMENTATION):
            files = output.details.get("files", {})
            context.files_created.extend(files.keys())

        elif phase == Phase.VERIFICATION:
            if output.blocking_issues:
                context.previous_feedback = "\n".join(
                    f"- {i.issue}" for i in output.blocking_issues
                )

        elif phase == Phase.ADVERSARIAL:
            vulns = output.details.get("vulnerabilities", [])
            context.security_findings = [v.get("name", "") for v in vulns]

    # Phase implementations

    async def _run_planning(self, context: FeatureContext) -> AgentOutput:
        """Run the planning phase."""
        return await self.agents["architect"].run(context)

    async def _run_specifying(self, context: FeatureContext) -> AgentOutput:
        """Run the test specification phase."""
        # First, generate the specification
        output = await self.agents["specifier"].run(context)

        if output.verdict == "ERROR":
            return output

        # Then have the test critic review it
        context.test_specification = output.details.get("test_specification", output.raw_response)
        critic_output = await self.agents["test_critic"].run(context)

        # If critic rejects, pass the feedback back for retry
        if critic_output.verdict == "REJECT":
            # Store the feedback so specifier can use it on retry
            issues_text = "\n".join(f"- {issue.issue}" for issue in critic_output.blocking_issues)
            context.previous_feedback = f"Test specification was rejected. Issues found:\n{issues_text}\n\nPlease address these issues in the revised specification."
            critic_output.retry_phase = "specifying"  # Retry this phase, not go back to planning
            return critic_output

        return output

    async def _run_test_implementation(self, context: FeatureContext) -> AgentOutput:
        """Run the test implementation phase with dangerous pattern detection."""
        output = await self.agents["test_implementer"].run(context)

        # Scan generated test files for dangerous patterns
        if output.artifacts and output.verdict != "ERROR":
            code_critic = self.agents["code_critic"]
            dangerous_issues = await code_critic.scan_files_for_dangerous_patterns(output.artifacts)

            if dangerous_issues:
                # Critical dangerous patterns found - auto-reject
                critical_issues = [i for i in dangerous_issues if i.severity == "critical"]
                if critical_issues:
                    self.console.print(f"[red]DANGEROUS PATTERNS DETECTED in generated tests:[/red]")
                    for issue in critical_issues[:3]:
                        self.console.print(f"  [red]• {issue.issue}[/red]")

                    return AgentOutput(
                        agent_name=output.agent_name,
                        phase=output.phase,
                        verdict="REJECT",
                        summary=f"REJECTED: Dangerous test patterns detected ({len(critical_issues)} critical issues)",
                        details=output.details,
                        artifacts=output.artifacts,
                        blocking_issues=dangerous_issues,
                        recommendations=[
                            "Do NOT spawn test runners inside tests (causes infinite recursion)",
                            "Use static config validation instead of executing test commands",
                            "Limit parallelism for heavy processes (Electron, browsers)",
                        ],
                        retry_phase="specifying",  # Go back to specifying safer tests
                        cost_tokens=output.cost_tokens,
                        raw_response=output.raw_response,
                    )

        return output

    async def _run_implementation(self, context: FeatureContext) -> AgentOutput:
        """Run the implementation phase."""
        return await self.agents["implementer"].run(context)

    async def _run_verification(self, context: FeatureContext) -> AgentOutput:
        """Run the code verification phase with security scanning."""
        code_critic = self.agents["code_critic"]
        return await code_critic.analyze_code_quality(
            context,
            run_security_scan=True,
        )

    async def _run_mutation_testing(self, context: FeatureContext) -> AgentOutput:
        """Run mutation testing phase using test critic's mutation tester."""
        test_critic = self.agents["test_critic"]
        return await test_critic.analyze_test_quality(
            context,
            run_mutation=True,
        )

    async def _run_adversarial(self, context: FeatureContext) -> AgentOutput:
        """Run adversarial testing phase with security scanning."""
        devil_advocate = self.agents["devil_advocate"]
        return await devil_advocate.perform_adversarial_testing(
            context,
            run_e2e=False,  # E2E will run in its own phase
            run_security=True,
        )

    async def _run_e2e(self, context: FeatureContext) -> AgentOutput:
        """Run E2E testing phase using Playwright/Cypress."""
        devil_advocate = self.agents["devil_advocate"]
        e2e_result = await devil_advocate.run_e2e_tests()

        # Convert to AgentOutput
        if e2e_result.passed:
            verdict = "APPROVE"
            summary = f"E2E tests passed: {e2e_result.passed_tests}/{e2e_result.total_tests}"
        else:
            verdict = "REJECT"
            summary = f"E2E tests failed: {e2e_result.failed_tests} failures"

        issues = []
        for failure in e2e_result.failures:
            from anvil.agents.base import Issue
            issues.append(Issue(
                severity="high",
                category="e2e",
                location=failure.file,
                issue=f"E2E test failed: {failure.name}",
            ))

        return AgentOutput(
            agent_name="e2e_tester",
            phase="e2e",
            verdict=verdict,
            summary=summary,
            details={
                "total_tests": e2e_result.total_tests,
                "passed": e2e_result.passed_tests,
                "failed": e2e_result.failed_tests,
                "pass_rate": e2e_result.pass_rate,
            },
            blocking_issues=issues,
            retry_phase="implementation" if verdict == "REJECT" else None,
            cost_tokens=0,
        )

    async def _run_reflection(self, context: FeatureContext) -> AgentOutput:
        """Run the reflection phase."""
        output = await self.agents["reflector"].run(context)

        # Store lessons learned
        for lesson_data in output.details.get("lessons", []):
            lesson = Lesson(
                id=f"lesson_{context.feature_name}_{context.iteration}",
                timestamp=__import__("datetime").datetime.utcnow(),
                feature=context.feature_name,
                category=lesson_data.get("category", "general"),
                lesson=lesson_data.get("lesson", ""),
                action_taken=lesson_data.get("action", ""),
                applies_to=[context.language],
            )
            await self.memory.add_lesson(lesson)

        # Store patterns
        for pattern_data in output.details.get("patterns", []):
            pattern = Pattern(
                name=pattern_data.get("name", ""),
                description=pattern_data.get("description", ""),
                language=context.language,
                use_when=pattern_data.get("use_when", ""),
                code=pattern_data.get("code", ""),
                tags=[context.feature_name],
            )
            await self.memory.add_pattern(pattern)

        # Store anti-patterns
        for anti in output.details.get("anti_patterns", []):
            await self.memory.add_anti_pattern(anti.get("pattern", ""))

        return output

    async def _handle_stop(self, state: State, decision: StopDecision) -> None:
        """Handle stopping execution."""
        self.state_machine.transition(Phase.STOPPED, decision.message)
        state.current_phase = Phase.STOPPED.value
        await self.memory.save_checkpoint(state)

    def _get_next_feature(
        self,
        prompt: ParsedPrompt,
        state: State,
    ) -> Optional[Feature]:
        """Get the next feature to work on.

        Returns the next actionable feature:
        - PENDING: Not started yet
        - IN_PROGRESS: Was interrupted mid-execution
        - FAILED: Failed previously, should be retried (up to max_retries)

        Skips COMPLETED, SKIPPED, and BLOCKED features.
        """
        for feature in prompt.features:
            feature_state = state.features.get(feature.name)

            if not feature_state:
                # New feature, not in state yet
                return feature

            # Process pending and in-progress features
            if feature_state.status in (FeatureStatus.PENDING, FeatureStatus.IN_PROGRESS):
                return feature

            # Retry failed features if under retry limit
            if feature_state.status == FeatureStatus.FAILED:
                retry_count = self.recovery.get_retry_count(feature.name)
                max_attempts = self.config.limits.max_feature_attempts
                if retry_count < max_attempts:
                    # Reset to pending so it can be retried
                    feature_state.status = FeatureStatus.PENDING
                    feature_state.error = None
                    self.console.print(f"[yellow]Retrying failed feature: {feature.name} (attempt {retry_count + 1}/{max_attempts})[/yellow]")
                    return feature
                # else: exceeded max retries, skip this feature and continue to next

            # Skip COMPLETED, SKIPPED, BLOCKED (and FAILED that exceeded retries)

        return None

    def _count_feature_status(self, state: State) -> dict[str, int]:
        """Count features by status."""
        counts = {
            "pending": 0,
            "in_progress": 0,
            "completed": 0,
            "failed": 0,
            "blocked": 0,
            "skipped": 0,
        }
        for fs in state.features.values():
            counts[fs.status.value] = counts.get(fs.status.value, 0) + 1
        return counts

    def _parse_prompt(self, prompt_path: Path) -> ParsedPrompt:
        """Parse a prompt.md file.

        This is flexible - it can handle:
        1. Structured prompts with explicit ### Features sections
        2. Freeform text that describes what to build
        3. Any mix of the above
        """
        with open(prompt_path) as f:
            content = f.read()

        # Extract project name from "# Project: Name" or first heading or filename
        project_match = re.search(r"#\s*Project:\s*(.+)", content)
        if project_match:
            project_name = project_match.group(1).strip()
        else:
            # Try first heading
            heading_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
            if heading_match:
                project_name = heading_match.group(1).strip()
            else:
                # Use directory name
                project_name = prompt_path.parent.name or "Unnamed"

        # Extract overview - either explicit section or the whole content
        overview = ""
        if "## Overview" in content:
            section = content.split("## Overview")[1]
            section = section.split("##")[0] if "##" in section else section
            overview = section.strip()
        elif "## Description" in content:
            section = content.split("## Description")[1]
            section = section.split("##")[0] if "##" in section else section
            overview = section.strip()
        else:
            # Use entire content as overview (minus any structured sections we'll parse)
            overview = content

        # Try to extract explicitly defined features (### N. Feature Name format)
        features = []
        feature_pattern = r"###\s+\d+\.\s+(.+?)\n(.*?)(?=###\s+\d+\.|## [A-Z]|$)"
        for match in re.finditer(feature_pattern, content, re.DOTALL):
            name = match.group(1).strip()
            description = match.group(2).strip()

            # Check for acceptance criteria
            criteria = []
            for line in description.split("\n"):
                line = line.strip()
                if line.startswith("- ") and not line.startswith("- **"):
                    criteria.append(line[2:])

            # Detect if feature has UI
            has_ui = any(term in description.lower() for term in [
                "ui", "frontend", "page", "form", "button", "dashboard", "screen", "view"
            ])

            # Detect if security sensitive
            security_sensitive = any(term in description.lower() for term in [
                "auth", "password", "token", "security", "login", "credential", "encrypt", "secret"
            ])

            features.append(Feature(
                name=name.lower().replace(" ", "-"),
                description=description,
                acceptance_criteria=criteria,
                has_ui=has_ui,
                security_sensitive=security_sensitive,
            ))

        # Also try simpler feature format: ## Feature Name (without numbers)
        if not features:
            simple_pattern = r"##\s+([A-Z][^#\n]+)\n(.*?)(?=##\s+[A-Z]|$)"
            for match in re.finditer(simple_pattern, content, re.DOTALL):
                name = match.group(1).strip()
                # Skip known section headers
                if name.lower() in ["overview", "description", "features", "requirements",
                                    "non-functional requirements", "acceptance criteria",
                                    "technical requirements", "getting started", "installation"]:
                    continue

                description = match.group(2).strip()
                if len(description) > 20:  # Has meaningful content
                    criteria = []
                    for line in description.split("\n"):
                        line = line.strip()
                        if line.startswith("- "):
                            criteria.append(line[2:])

                    features.append(Feature(
                        name=name.lower().replace(" ", "-"),
                        description=description,
                        acceptance_criteria=criteria,
                        has_ui="ui" in description.lower() or "page" in description.lower(),
                        security_sensitive="auth" in description.lower() or "password" in description.lower(),
                    ))

        # Extract non-functional requirements
        nfr = []
        if "## Non-Functional" in content:
            section = content.split("## Non-Functional")[1]
            section = section.split("##")[0] if "##" in section else section
            for line in section.split("\n"):
                if line.strip().startswith("- "):
                    nfr.append(line.strip()[2:])

        # Extract acceptance criteria
        global_criteria = []
        if "## Acceptance Criteria" in content:
            section = content.split("## Acceptance Criteria")[-1]
            section = section.split("##")[0] if "##" in section else section
            for line in section.split("\n"):
                if line.strip().startswith("- "):
                    global_criteria.append(line.strip()[2:])

        return ParsedPrompt(
            project_name=project_name,
            overview=overview,
            technical_requirements={},
            features=features,
            non_functional_requirements=nfr,
            acceptance_criteria=global_criteria,
        )

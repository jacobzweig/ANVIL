"""Configuration schema definitions using Pydantic."""

from typing import Optional, Literal
from pydantic import BaseModel, Field


class ProjectConfig(BaseModel):
    """Project-level configuration."""

    name: str = Field(default="", description="Project name")
    language: str = Field(default="python", description="Primary programming language")
    framework: Optional[str] = Field(default=None, description="Framework if applicable")
    test_framework: str = Field(default="pytest", description="Test framework to use")


class LimitsConfig(BaseModel):
    """Execution limits configuration."""

    max_iterations: int = Field(default=100, description="Maximum development iterations")
    max_cost_usd: float = Field(default=50.0, description="Maximum API cost in USD")
    max_runtime_minutes: int = Field(default=480, description="Maximum runtime in minutes")
    max_feature_attempts: int = Field(
        default=5, description="Retries per feature before escalation"
    )
    max_consecutive_failures: int = Field(
        default=3, description="Failures before pausing"
    )


class QualityConfig(BaseModel):
    """Quality gates configuration."""

    mutation_score_threshold: float = Field(
        default=0.80, description="Minimum mutation testing score"
    )
    test_coverage_threshold: float = Field(
        default=0.80, description="Minimum test coverage"
    )
    security_scan_required: bool = Field(
        default=True, description="Require security scanning"
    )
    e2e_tests_required: bool = Field(
        default=True, description="Require browser tests for UI"
    )
    code_review_required: bool = Field(
        default=True, description="Require code critic review"
    )
    adversarial_testing: bool = Field(
        default=True, description="Enable devil's advocate"
    )


class AgentModelConfig(BaseModel):
    """Configuration for a specific agent."""

    model: Optional[str] = Field(default=None, description="Model to use")
    timeout_seconds: int = Field(default=1800, description="Timeout in seconds (30 mins)")


class AgentsConfig(BaseModel):
    """Agent configuration."""

    default_model: str = Field(
        default="claude-sonnet-4-5-20250929",
        description="Default model for agents",
    )
    critic_model: str = Field(
        default="claude-opus-4-5-20251101",
        description="Model for critic agents",
    )
    architect: AgentModelConfig = Field(
        default_factory=lambda: AgentModelConfig(timeout_seconds=1800)  # 30 mins
    )
    specifier: AgentModelConfig = Field(
        default_factory=lambda: AgentModelConfig(timeout_seconds=1800)  # 30 mins
    )
    implementer: AgentModelConfig = Field(
        default_factory=lambda: AgentModelConfig(timeout_seconds=2700)  # 45 mins
    )
    test_critic: AgentModelConfig = Field(
        default_factory=lambda: AgentModelConfig(timeout_seconds=1800)  # 30 mins
    )
    code_critic: AgentModelConfig = Field(
        default_factory=lambda: AgentModelConfig(timeout_seconds=1800)  # 30 mins
    )
    devil_advocate: AgentModelConfig = Field(
        default_factory=lambda: AgentModelConfig(timeout_seconds=1800)  # 30 mins
    )
    reflector: AgentModelConfig = Field(
        default_factory=lambda: AgentModelConfig(timeout_seconds=900)  # 15 mins
    )


class GitConfig(BaseModel):
    """Git integration configuration."""

    auto_commit: bool = Field(default=True, description="Enable automatic commits")
    commit_on_feature: bool = Field(
        default=True, description="Commit after each verified feature"
    )
    commit_on_checkpoint: bool = Field(
        default=True, description="Commit on pause/checkpoint"
    )
    branch_per_feature: bool = Field(
        default=False, description="Create branch per feature"
    )
    commit_message_template: str = Field(
        default="[ANVIL] {feature}: {summary}",
        description="Commit message template",
    )


class TestingConfig(BaseModel):
    """Test runner configuration."""

    unit_test_command: str = Field(
        default="pytest tests/unit", description="Command to run unit tests"
    )
    integration_test_command: str = Field(
        default="pytest tests/integration",
        description="Command to run integration tests",
    )
    e2e_test_command: str = Field(
        default="playwright test", description="Command to run E2E tests"
    )
    mutation_test_command: str = Field(
        default="mutmut run", description="Command to run mutation tests"
    )


class SecurityConfig(BaseModel):
    """Security scanning configuration."""

    sast_enabled: bool = Field(default=True, description="Enable static analysis")
    sast_command: str = Field(
        default="bandit -r src/", description="SAST command"
    )
    dependency_scan: bool = Field(default=True, description="Scan dependencies")
    dependency_command: str = Field(
        default="safety check", description="Dependency scan command"
    )


class StoppingConfig(BaseModel):
    """Stopping criteria configuration."""

    all_features_complete: bool = Field(
        default=True, description="Stop when all features complete"
    )
    max_iterations_reached: bool = Field(
        default=True, description="Stop on max iterations"
    )
    max_cost_reached: bool = Field(default=True, description="Stop on max cost")
    max_time_reached: bool = Field(default=True, description="Stop on max time")
    critical_failure: bool = Field(
        default=True, description="Stop on critical failure"
    )
    human_stop_requested: bool = Field(
        default=True, description="Stop on user request"
    )


class EscalationConfig(BaseModel):
    """Escalation behavior configuration."""

    on_blocked: Literal["prompt", "skip", "fail"] = Field(
        default="prompt", description="Action when blocked"
    )
    on_security_issue: Literal["prompt", "skip", "fail"] = Field(
        default="prompt", description="Action on security issue"
    )
    on_cost_warning: Literal["prompt", "skip", "fail"] = Field(
        default="prompt", description="Action at 80% cost limit"
    )


class OutputConfig(BaseModel):
    """Output and logging configuration."""

    verbosity: Literal["quiet", "normal", "verbose", "debug"] = Field(
        default="normal", description="Output verbosity level"
    )
    log_level: str = Field(default="INFO", description="Log level")
    save_agent_transcripts: bool = Field(
        default=True, description="Save agent conversation transcripts"
    )
    generate_reports: bool = Field(
        default=True, description="Generate summary reports"
    )


class KnowledgeConfig(BaseModel):
    """Knowledge base configuration."""

    inherit_global: bool = Field(
        default=True, description="Use global knowledge from ~/.anvil"
    )
    export_learnings: bool = Field(
        default=True, description="Export lessons to global"
    )
    share_patterns: bool = Field(
        default=True, description="Share successful patterns"
    )


class AnvilConfig(BaseModel):
    """Root ANVIL configuration."""

    version: str = Field(default="1.0", description="Config version")
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    quality: QualityConfig = Field(default_factory=QualityConfig)
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    git: GitConfig = Field(default_factory=GitConfig)
    testing: TestingConfig = Field(default_factory=TestingConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    stopping: StoppingConfig = Field(default_factory=StoppingConfig)
    escalation: EscalationConfig = Field(default_factory=EscalationConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    knowledge: KnowledgeConfig = Field(default_factory=KnowledgeConfig)

    def get_agent_model(self, agent_name: str) -> str:
        """Get the model to use for a specific agent."""
        agent_config = getattr(self.agents, agent_name, None)
        if agent_config and agent_config.model:
            return agent_config.model

        # Use critic model for critic agents
        if agent_name in ("test_critic", "code_critic", "devil_advocate"):
            return self.agents.critic_model

        return self.agents.default_model

    def get_agent_timeout(self, agent_name: str) -> int:
        """Get the timeout for a specific agent."""
        agent_config = getattr(self.agents, agent_name, None)
        if agent_config:
            return agent_config.timeout_seconds
        return 180  # Default timeout

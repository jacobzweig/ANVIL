"""Default configuration values."""

from anvil.config.schema import AnvilConfig


def get_defaults() -> AnvilConfig:
    """Get the default configuration."""
    return AnvilConfig()


# Default anvil.yaml template content
DEFAULT_CONFIG_YAML = """\
# anvil.yaml - ANVIL Configuration
# Place in project root or ~/.config/anvil/

version: "1.0"

# Project settings
project:
  name: ""           # Will be auto-detected from directory name
  language: "python" # python, typescript, go, rust, etc.
  framework: null    # Framework if applicable
  test_framework: "pytest"  # pytest, jest, go test, etc.

# Execution limits
limits:
  max_iterations: 100          # Maximum development iterations
  max_cost_usd: 50.00          # Maximum API cost in USD
  max_runtime_minutes: 480     # Maximum runtime (8 hours)
  max_feature_attempts: 5      # Retries per feature before escalation
  max_consecutive_failures: 3  # Failures before pausing

# Quality gates
quality:
  mutation_score_threshold: 0.80    # Minimum mutation testing score
  test_coverage_threshold: 0.80     # Minimum test coverage
  security_scan_required: true      # Require security scanning
  e2e_tests_required: true          # Require browser tests for UI
  code_review_required: true        # Require code critic review
  adversarial_testing: true         # Enable devil's advocate

# Agent configuration
agents:
  default_model: "claude-sonnet-4-5-20250929"
  critic_model: "claude-opus-4-5-20251101"    # Stronger model for critics

# Git integration
git:
  auto_commit: true
  commit_on_feature: true      # Commit after each verified feature
  commit_on_checkpoint: true   # Commit on pause/checkpoint
  branch_per_feature: false    # Create branch per feature
  commit_message_template: "[ANVIL] {feature}: {summary}"

# Test runners
testing:
  unit_test_command: "pytest tests/unit"
  integration_test_command: "pytest tests/integration"
  e2e_test_command: "playwright test"
  mutation_test_command: "mutmut run"

# Security scanning
security:
  sast_enabled: true
  sast_command: "bandit -r src/"
  dependency_scan: true
  dependency_command: "safety check"

# Stopping criteria (all must be false to continue)
stopping:
  all_features_complete: true
  max_iterations_reached: true
  max_cost_reached: true
  max_time_reached: true
  critical_failure: true
  human_stop_requested: true

# Escalation settings
escalation:
  on_blocked: "prompt"         # prompt, skip, fail
  on_security_issue: "prompt"  # Always prompt for security
  on_cost_warning: "prompt"    # When 80% of cost limit reached

# Output settings
output:
  verbosity: "normal"          # quiet, normal, verbose, debug
  log_level: "INFO"
  save_agent_transcripts: true
  generate_reports: true

# Knowledge base
knowledge:
  inherit_global: true         # Use ~/.anvil/knowledge
  export_learnings: true       # Export lessons to global
  share_patterns: true         # Share successful patterns
"""

# Default prompt.md template
DEFAULT_PROMPT_MD = """\
# Project: {project_name}

## Overview

Describe your project here. What are you building? What problem does it solve?

## Technical Requirements

- Language: {language}
- Framework: {framework}
- Database: (if applicable)
- Key dependencies: (list any specific libraries)

## Features

### 1. Feature Name

Description of the feature.

**Acceptance Criteria:**
- Criterion 1
- Criterion 2

### 2. Another Feature

Description...

## Non-Functional Requirements

- Performance requirements
- Security requirements
- Scalability considerations

## Acceptance Criteria

Overall project acceptance criteria that apply to all features.
"""

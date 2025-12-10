# ANVIL

**Autonomous Networked Verification & Iterative Learning**

A self-improving agentic development system that autonomously implements software features through a multi-agent architecture with verification gates, mutation testing, and continuous learning.

> ANVIL uses [Claude Code](https://claude.ai/code) CLI under the hood, leveraging your existing Claude subscription for authentication.

## Features

- **Multi-Agent Architecture**: 7 specialized AI agents working together
- **Test-Driven Development**: Tests written before implementation
- **Quality Gates**: Automated verification at each development phase
- **Mutation Testing**: Ensures test quality through mutation analysis
- **Security Scanning**: Integrated SAST and dependency scanning
- **Browser Testing**: E2E testing with Playwright
- **Knowledge Learning**: Extracts lessons and patterns for future use
- **Checkpoint/Resume**: Save and resume long-running sessions

## Requirements

- Python 3.11+
- [Claude Code CLI](https://claude.ai/code) installed and authenticated

## Installation

```bash
# Install from source
git clone https://github.com/jacobzweig/ANVIL.git
cd ANVIL
pip install -e .
```

With optional dependencies:

```bash
pip install -e ".[all]"      # All optional features
pip install -e ".[browser]"  # Playwright support
pip install -e ".[security]" # Bandit + Safety
pip install -e ".[mutation]" # mutmut
```

## Quick Start

### 1. Initialize ANVIL in your project

```bash
cd your-project
anvil init
```

### 2. Create a prompt.md file

```markdown
# Project: My App

## Overview

A web application for task management.

## Features

### 1. User Authentication

Login and registration system with JWT tokens.

**Acceptance Criteria:**
- Users can register with email/password
- Users can login and receive JWT token
- Passwords are securely hashed

### 2. Task Management

CRUD operations for tasks.

**Acceptance Criteria:**
- Users can create tasks
- Users can list their tasks
- Users can update task status
```

### 3. Run ANVIL

```bash
anvil run prompt.md
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `anvil init` | Initialize ANVIL in a directory |
| `anvil run <prompt>` | Start autonomous development |
| `anvil resume [session]` | Resume from checkpoint |
| `anvil status` | Show current project status |
| `anvil pause` | Pause execution (saves checkpoint) |
| `anvil stop` | Stop execution |
| `anvil export <file>` | Export knowledge base |
| `anvil import <file>` | Import knowledge |
| `anvil knowledge` | List knowledge base contents |
| `anvil search <query>` | Search knowledge base |
| `anvil config` | Manage configuration |
| `anvil agents` | List available agents |
| `anvil logs` | View execution logs |
| `anvil clean` | Clean temporary files |

## Configuration

ANVIL is configured via `.anvil/config/anvil.yaml`:

```yaml
version: "1.0"

project:
  name: "my-project"
  language: "python"
  framework: "fastapi"

limits:
  max_iterations: 100
  max_cost_usd: 50.00
  max_runtime_minutes: 480

quality:
  mutation_threshold: 0.80
  coverage_threshold: 0.80
  security_scan_required: true

agents:
  default_model: "claude-sonnet-4-5-20250929"
  critic_model: "claude-opus-4-5-20251101"

git:
  auto_commit: true
  commit_on_feature: true
```

## Development Phases

ANVIL follows a structured development cycle:

1. **PLANNING** - Architect designs system components
2. **SPECIFYING** - Test specifications are created
3. **TEST_IMPLEMENTATION** - Tests are written (TDD)
4. **IMPLEMENTATION** - Code is implemented to pass tests
5. **VERIFICATION** - Code critic reviews implementation
6. **MUTATION_TESTING** - Test quality verified through mutations
7. **ADVERSARIAL** - Devil's advocate attempts to break the system
8. **E2E** - Browser-based end-to-end testing (if UI)
9. **REFLECTION** - Lessons and patterns extracted

## Agents

| Agent | Role | Model |
|-------|------|-------|
| Architect | System design, API contracts | Sonnet |
| Specifier | Test specification | Sonnet |
| Implementer | Code implementation | Sonnet |
| Test Critic | Test review, mutation testing | Opus |
| Code Critic | Code review, security scanning | Opus |
| Devil's Advocate | Adversarial testing | Opus |
| Reflector | Lesson extraction | Sonnet |

## Knowledge System

ANVIL learns from each development session:

- **Lessons**: What worked and what didn't
- **Patterns**: Reusable code patterns
- **Anti-patterns**: Patterns to avoid
- **Failures**: Documented failure cases

Export and share knowledge between projects:

```bash
# Export knowledge
anvil export knowledge.yaml --patterns-only

# Import into another project
anvil import knowledge.yaml
```

## Contributing

```bash
# Clone the repository
git clone https://github.com/jacobzweig/ANVIL.git
cd ANVIL

# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run linting
ruff check anvil tests
mypy anvil
```

## License

MIT License - see [LICENSE](LICENSE) for details.

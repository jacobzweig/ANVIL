# Changelog

All notable changes to ANVIL will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2024-01-XX

### Added

#### Core System
- Multi-agent orchestration system with 7 specialized agents
- State machine with 14 phases for development lifecycle
- Memory system with three layers: Methodology, Knowledge, State
- Quality gates with configurable thresholds
- Checkpoint/resume functionality for long-running sessions
- Human escalation system for blocked states

#### Agents
- **Architect Agent**: System design and API contracts
- **Specifier Agent**: Test specification generation
- **Implementer Agent**: Code implementation (with test mode)
- **Test Critic Agent**: Test review with mutation testing integration
- **Code Critic Agent**: Code review with security scanning
- **Devil's Advocate Agent**: Adversarial testing with E2E support
- **Reflector Agent**: Lesson extraction and pattern identification

#### CLI Commands
- `anvil init` - Initialize ANVIL in a project
- `anvil run` - Start autonomous development
- `anvil resume` - Resume from checkpoint
- `anvil status` - Show project status
- `anvil pause` - Pause execution
- `anvil stop` - Stop execution
- `anvil export` - Export knowledge base
- `anvil import` - Import knowledge
- `anvil knowledge` - List knowledge base
- `anvil search` - Search knowledge
- `anvil config` - Manage configuration
- `anvil agents` - List available agents
- `anvil logs` - View execution logs
- `anvil clean` - Clean temporary files

#### Tools Integration
- Test runners: pytest, Jest, Go test
- Mutation testing: mutmut, Stryker, go-mutesting
- Security scanning: bandit, safety, semgrep, gosec, npm audit
- Browser testing: Playwright, Cypress, Selenium

#### Dashboard
- Rich terminal dashboard for real-time progress
- Simple dashboard for headless mode
- Keyboard shortcuts for control

#### Knowledge System
- Lessons learned extraction
- Code pattern identification
- Anti-pattern tracking
- Methodology evolution
- Knowledge export/import for sharing

### Changed
- N/A (initial release)

### Deprecated
- N/A (initial release)

### Removed
- N/A (initial release)

### Fixed
- N/A (initial release)

### Security
- Input validation on all user inputs
- Secure YAML loading (safe_load)
- Security scanning integration for vulnerability detection

---

## Version History

- **0.1.0** - Initial release with full Phase 1-4 implementation

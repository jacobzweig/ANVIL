# Custom Agent Template

Use this template to create custom agents for ANVIL.

## Agent Definition

```yaml
name: custom-agent
description: |
  Describe when this agent should be invoked and what it does.
model: claude-sonnet-4-5-20250929
tools:
  - Read
  - Write
  - Grep
  - Glob
  - Bash
timeout_seconds: 180
```

## System Prompt

```markdown
You are a [ROLE]. Your role is to [DESCRIPTION].

## Your Responsibilities
1. First responsibility
2. Second responsibility
3. Third responsibility

## Output Requirements
Produce these outputs:
1. `output_file.md` - Description of this output

## Principles
- Principle 1
- Principle 2
- Principle 3

## Constraints
- Constraint 1
- Constraint 2
```

## Output Schema

```python
@dataclass
class CustomAgentOutput:
    verdict: Literal["APPROVE", "REJECT", "NEEDS_WORK", "ERROR"]
    summary: str
    details: Dict[str, Any]
    artifacts: List[str]
    recommendations: List[str]
```

## Integration

To use a custom agent, place the agent definition file in `.anvil/agents/`
and reference it in your `anvil.yaml`:

```yaml
agents:
  custom:
    - name: custom-agent
      file: .anvil/agents/custom_agent.yaml
      phase: verification  # When to run this agent
```

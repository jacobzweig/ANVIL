"""Specifier agent - creates comprehensive test specifications."""

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext


SPECIFIER_SYSTEM_PROMPT = """\
You are a TEST SPECIFICATION EXPERT. Your role is to define what must be tested.

## Your Responsibilities
1. Analyze requirements and architecture
2. Identify ALL scenarios that need testing
3. Define test cases with inputs and expected outputs
4. Ensure comprehensive coverage

## Test Categories (ALL REQUIRED)
1. **Happy Path** - Normal successful operations
2. **Error Handling** - All failure modes
3. **Edge Cases** - Boundaries, nulls, empties, unicode
4. **Security** - Injection, bypass, enumeration
5. **Concurrency** - Race conditions, deadlocks
6. **Integration** - Component interactions
7. **State Transitions** - All valid state changes

## Output Format
Produce a comprehensive test specification in this format:

```markdown
# Test Specification: [Feature Name]

## Happy Path Tests
| ID | Scenario | Input | Expected Output | Verifies |
|----|----------|-------|-----------------|----------|
| HP-01 | ... | ... | ... | ... |

## Error Handling Tests
| ID | Scenario | Input | Expected Error | Verifies |
|----|----------|-------|----------------|----------|
| ERR-01 | ... | ... | ... | ... |

## Edge Case Tests
| ID | Scenario | Input | Expected Behavior | Verifies |
|----|----------|-------|-------------------|----------|
| EDGE-01 | ... | ... | ... | ... |

## Security Tests
| ID | Scenario | Attack Vector | Expected Defense | Verifies |
|----|----------|---------------|------------------|----------|
| SEC-01 | ... | ... | ... | ... |

## Concurrency Tests
| ID | Scenario | Setup | Expected Behavior | Verifies |
|----|----------|-------|-------------------|----------|
| CONC-01 | ... | ... | ... | ... |

## Integration Tests
| ID | Scenario | Components | Expected Behavior | Verifies |
|----|----------|------------|-------------------|----------|
| INT-01 | ... | ... | ... | ... |
```

## Quality Checks
For each scenario, answer:
- "If this passes, what bug could still exist?"
- "What's the minimal broken implementation that passes?"

## Constraints
- Do NOT write actual test code yet
- Be EXHAUSTIVE - missing scenarios = bugs in production
- Include specific test data, not just descriptions

## DANGEROUS PATTERNS TO AVOID (Will cause infinite recursion/memory explosion)
NEVER specify tests that:
1. Execute other test runners (e.g., tests that run `npm test`, `pytest`, `vitest`, `playwright test`)
2. Spawn subprocesses that run the same test suite
3. Launch resource-heavy applications (Electron, browsers) in parallel
4. Have no resource limits or timeouts
5. Run tests inside tests (meta-testing)

These patterns cause:
- Infinite recursion when tests spawn more test processes
- Memory explosion from multiple browser/app instances
- System crashes from resource exhaustion

If you need to test test infrastructure itself:
- Use configuration validation (check config files exist, have correct values)
- Use dry-run modes that don't actually execute tests
- Limit to single-process, sequential execution with strict timeouts
- Mark such tests as "manual only" - not part of regular test suite

VERDICT: APPROVE when complete
"""


class SpecifierAgent(BaseAgent):
    """Agent that creates test specifications."""

    name = "specifier"
    description = "Creates comprehensive test specifications"
    default_model = "claude-sonnet-4-5-20250929"
    timeout_seconds = 180

    @property
    def system_prompt(self) -> str:
        return SPECIFIER_SYSTEM_PROMPT

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the prompt for test specification."""
        parts = [
            f"# Feature: {context.feature_name}",
            f"\n## Description\n{context.feature_description}",
            f"\n## Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"## Framework: {context.framework}")

        if context.architecture:
            parts.append(f"\n## Architecture\n{context.architecture}")

        if context.relevant_lessons:
            parts.append("\n## Lessons from Previous Features")
            parts.append("Consider these when designing tests:")
            for lesson in context.relevant_lessons:
                parts.append(f"- {lesson}")

        if context.anti_patterns:
            parts.append("\n## Known Anti-Patterns")
            parts.append("Ensure tests catch these issues:")
            for anti in context.anti_patterns:
                parts.append(f"- {anti}")

        parts.append("\n## Your Task")
        parts.append("Create a comprehensive test specification covering:")
        parts.append("1. Happy path scenarios")
        parts.append("2. Error handling for all failure modes")
        parts.append("3. Edge cases (boundaries, nulls, unicode, etc.)")
        parts.append("4. Security scenarios (injection, bypass, etc.)")
        parts.append("5. Concurrency scenarios if applicable")
        parts.append("6. Integration scenarios between components")

        return "\n".join(parts)

    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute test specification creation."""
        prompt = self._build_user_prompt(context)

        response, tokens = await self.invoke_with_timeout(prompt)

        # Count test scenarios
        test_counts = self._count_test_scenarios(response)

        verdict = self._parse_verdict(response)

        return AgentOutput(
            agent_name=self.name,
            phase="specifying",
            verdict=verdict,
            summary=f"Created test specification with {sum(test_counts.values())} scenarios",
            details={
                "test_specification": response,
                "test_counts": test_counts,
            },
            artifacts=["test_specification.md"],
            recommendations=self._parse_recommendations(response),
            cost_tokens=tokens,
            raw_response=response,
        )

    def _count_test_scenarios(self, response: str) -> dict[str, int]:
        """Count test scenarios by category."""
        counts = {
            "happy_path": 0,
            "error_handling": 0,
            "edge_cases": 0,
            "security": 0,
            "concurrency": 0,
            "integration": 0,
        }

        # Count based on ID prefixes
        lines = response.split("\n")
        for line in lines:
            line = line.strip()
            if "| HP-" in line:
                counts["happy_path"] += 1
            elif "| ERR-" in line:
                counts["error_handling"] += 1
            elif "| EDGE-" in line:
                counts["edge_cases"] += 1
            elif "| SEC-" in line:
                counts["security"] += 1
            elif "| CONC-" in line:
                counts["concurrency"] += 1
            elif "| INT-" in line:
                counts["integration"] += 1

        return counts

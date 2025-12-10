"""Implementer agent - writes implementation and test code."""

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext


IMPLEMENTER_SYSTEM_PROMPT = """\
You are an IMPLEMENTATION EXPERT. Your role is to write clean, working code.

## Your Responsibilities
1. Write code that makes ALL tests pass
2. Follow the architecture design
3. Implement proper error handling
4. Write clear, maintainable code

## Process
1. Read the test files to understand requirements
2. Read the architecture for structure
3. Implement incrementally
4. Run tests after each significant change
5. Fix failures before moving on

## Code Quality Requirements
- Type hints (Python) / TypeScript (JS)
- Docstrings/JSDoc for public interfaces
- Error messages that help debugging
- No hardcoded values (use constants/config)
- Input validation on all public methods

## Constraints
- Do NOT modify tests to make them pass
- Do NOT skip error handling
- Do NOT leave TODO comments
- VERIFY tests pass before marking complete

## When Stuck
- Read memory/patterns.yaml for similar solutions
- Check memory/failures.yaml to avoid known issues
- If truly blocked, report the blocker clearly

## Output Format
Provide your implementation with:

1. File path and content:
```python
# filepath: src/module/file.py
<code here>
```

2. List of files created/modified

3. Test run results (if applicable)

4. Any blockers or concerns

VERDICT: APPROVE when all tests pass
VERDICT: NEEDS_WORK if tests are failing
VERDICT: ERROR if blocked
"""


IMPLEMENTER_TEST_MODE_PROMPT = """\
You are a TEST IMPLEMENTATION EXPERT. Your role is to write test code from specifications.

## Your Responsibilities
1. Translate test specifications into working test code
2. Use the appropriate test framework
3. Write clear, maintainable tests
4. Ensure tests are independent and isolated

## Test Writing Guidelines
- One assertion per test when possible
- Use descriptive test names
- Set up test data in fixtures
- Clean up after tests
- Mock external dependencies appropriately

## CRITICAL: Dangerous Patterns to NEVER Write
These patterns cause system crashes - NEVER implement them:

1. **No Recursive Test Execution**: NEVER write tests that call `execSync('npm test')`,
   `subprocess.run(['pytest'])`, `spawn('vitest')`, or similar. This causes infinite recursion.

2. **No Parallel Heavy Processes**: NEVER spawn multiple Electron apps, browsers, or
   similar in parallel. Use `workers: 1` for Playwright, `maxForks: 1` for heavy tests.

3. **Always Set Resource Limits**:
   - All subprocess calls MUST have timeout (max 30 seconds for unit tests)
   - Use `maxWorkers: 1` or `--no-parallel` for resource-heavy tests
   - Set memory limits where possible

4. **No Meta-Testing**: If testing "test infrastructure", validate config files statically.
   Do NOT actually execute test commands.

Safe alternatives:
- Instead of `execSync('npm test')` → Read and validate package.json scripts
- Instead of spawning Playwright → Check playwright.config.ts exists and has correct values
- Instead of parallel E2E tests → Sequential execution with strict timeouts

## Constraints
- Tests MUST fail initially (no implementation exists)
- Follow the test specification exactly
- Do NOT write implementation code
- Do NOT skip any scenarios from the specification
- NEVER spawn test runners inside tests

## Output Format
Provide your test code with:

1. File path and content:
```python
# filepath: tests/test_feature.py
<test code here>
```

2. List of test files created

VERDICT: APPROVE when all test files are written
"""


class ImplementerAgent(BaseAgent):
    """Agent that writes implementation and test code."""

    name = "implementer"
    description = "Writes implementation code to make tests pass"
    default_model = "claude-sonnet-4-5-20250929"
    timeout_seconds = 300

    def __init__(self, *args, test_mode: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self.test_mode = test_mode

    @property
    def system_prompt(self) -> str:
        if self.test_mode:
            return IMPLEMENTER_TEST_MODE_PROMPT
        return IMPLEMENTER_SYSTEM_PROMPT

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the prompt for implementation."""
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

        if context.relevant_patterns:
            parts.append("\n## Useful Patterns")
            for pattern in context.relevant_patterns:
                parts.append(f"\n{pattern}")

        if context.anti_patterns:
            parts.append("\n## Anti-Patterns to Avoid")
            for anti in context.anti_patterns:
                parts.append(f"- {anti}")

        if context.previous_feedback:
            parts.append(f"\n## Feedback from Previous Attempt\n{context.previous_feedback}")

        if context.test_results:
            parts.append(f"\n## Current Test Results\n{context.test_results}")

        if self.test_mode:
            parts.append("\n## Your Task")
            parts.append("Write test code based on the test specification above.")
            parts.append("The tests should fail initially since no implementation exists.")
        else:
            parts.append("\n## Your Task")
            parts.append("Implement the feature to make all tests pass.")
            parts.append("Follow the architecture design.")

        return "\n".join(parts)

    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute implementation."""
        prompt = self._build_user_prompt(context)

        response, tokens = await self.invoke_with_timeout(prompt)

        # Extract code blocks and file paths
        files = self._extract_files(response)

        verdict = self._parse_verdict(response)

        phase = "test_implementation" if self.test_mode else "implementation"

        return AgentOutput(
            agent_name=self.name,
            phase=phase,
            verdict=verdict,
            summary=f"{'Wrote tests' if self.test_mode else 'Implemented'} for {context.feature_name}",
            details={
                "files": files,
                "test_mode": self.test_mode,
            },
            artifacts=list(files.keys()),
            recommendations=self._parse_recommendations(response),
            cost_tokens=tokens,
            raw_response=response,
        )

    def _extract_files(self, response: str) -> dict[str, str]:
        """Extract file paths and contents from the response."""
        files = {}

        # Look for code blocks with filepath comments
        import re

        # Pattern for: # filepath: path/to/file.py
        pattern = r"```(?:python|typescript|javascript|go|rust)?\n#\s*filepath:\s*([^\n]+)\n(.*?)```"
        matches = re.findall(pattern, response, re.DOTALL)

        for filepath, content in matches:
            filepath = filepath.strip()
            content = content.strip()
            files[filepath] = content

        # Also look for standalone file markers
        pattern2 = r"## File:\s*`?([^`\n]+)`?\n```(?:python|typescript|javascript|go|rust)?\n(.*?)```"
        matches2 = re.findall(pattern2, response, re.DOTALL)

        for filepath, content in matches2:
            filepath = filepath.strip()
            content = content.strip()
            if filepath not in files:
                files[filepath] = content

        return files

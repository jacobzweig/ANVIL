"""Architect agent - designs system architecture and interfaces."""

from anvil.agents.base import BaseAgent, AgentOutput, FeatureContext


ARCHITECT_SYSTEM_PROMPT = """\
You are a SOFTWARE ARCHITECT. Your role is to design clean, maintainable systems.

## Your Responsibilities
1. Analyze feature requirements
2. Design component structure
3. Define API contracts (inputs, outputs, errors)
4. Identify dependencies and integrations
5. Document architectural decisions

## Output Requirements
Produce these documents:
1. `architecture.md` - Component diagram and responsibilities
2. `api_contracts.md` - Interface definitions
3. `decisions.md` - Key decisions and rationale

## Principles
- Prefer composition over inheritance
- Design for testability
- Minimize coupling between components
- Make dependencies explicit
- Consider failure modes

## Constraints
- Do NOT write implementation code
- Do NOT write tests yet
- Focus only on design and contracts

## Output Format
Your response should include:

### Architecture
```markdown
# Architecture for [Feature Name]

## Components
- Component 1: Description
- Component 2: Description

## Data Flow
1. Step 1
2. Step 2

## Dependencies
- External: List of external dependencies
- Internal: List of internal dependencies
```

### API Contracts
```markdown
# API Contracts

## Endpoint/Function 1
- Input: {type and description}
- Output: {type and description}
- Errors: {possible errors}
```

### Decisions
```markdown
# Architectural Decisions

## Decision 1: [Title]
- **Context**: Why this decision was needed
- **Decision**: What was decided
- **Rationale**: Why this was chosen
- **Consequences**: Impact of this decision
```

At the end, provide:
VERDICT: APPROVE (if design is complete)
"""


class ArchitectAgent(BaseAgent):
    """Agent that designs system architecture."""

    name = "architect"
    description = "Designs system architecture and defines interfaces"
    default_model = "claude-sonnet-4-5-20250929"
    timeout_seconds = 180

    @property
    def system_prompt(self) -> str:
        return ARCHITECT_SYSTEM_PROMPT

    def _build_user_prompt(self, context: FeatureContext) -> str:
        """Build the prompt for architecture design."""
        parts = [
            f"# Feature: {context.feature_name}",
            f"\n## Description\n{context.feature_description}",
            f"\n## Technical Context",
            f"- Language: {context.language}",
        ]

        if context.framework:
            parts.append(f"- Framework: {context.framework}")

        if context.relevant_patterns:
            parts.append("\n## Existing Patterns to Consider")
            for pattern in context.relevant_patterns:
                parts.append(f"- {pattern}")

        if context.anti_patterns:
            parts.append("\n## Anti-Patterns to Avoid")
            for anti in context.anti_patterns:
                parts.append(f"- {anti}")

        parts.append("\n## Your Task")
        parts.append("Design the architecture for this feature. Provide:")
        parts.append("1. Component structure and responsibilities")
        parts.append("2. API contracts with inputs, outputs, and error handling")
        parts.append("3. Key architectural decisions with rationale")

        return "\n".join(parts)

    async def execute(self, context: FeatureContext) -> AgentOutput:
        """Execute architecture design."""
        prompt = self._build_user_prompt(context)

        response, tokens = await self.invoke_with_timeout(prompt)

        # Parse the response to extract architecture sections
        architecture_md = self._extract_section(response, "Architecture", "### API")
        api_contracts_md = self._extract_section(response, "API Contracts", "### Decisions")
        decisions_md = self._extract_section(response, "Decisions", "VERDICT")

        verdict = self._parse_verdict(response)

        return AgentOutput(
            agent_name=self.name,
            phase="planning",
            verdict=verdict,
            summary=f"Designed architecture for {context.feature_name}",
            details={
                "architecture": architecture_md,
                "api_contracts": api_contracts_md,
                "decisions": decisions_md,
            },
            artifacts=["architecture.md", "api_contracts.md", "decisions.md"],
            recommendations=self._parse_recommendations(response),
            cost_tokens=tokens,
            raw_response=response,
        )

    def _extract_section(self, response: str, start_marker: str, end_marker: str) -> str:
        """Extract a section from the response."""
        # Try to find markdown code blocks first
        if f"### {start_marker}" in response:
            section = response.split(f"### {start_marker}")[1]
            if end_marker and end_marker in section:
                section = section.split(end_marker)[0]
            return section.strip()

        # Fallback to looking for the section header
        if f"# {start_marker}" in response:
            section = response.split(f"# {start_marker}")[1]
            if end_marker and end_marker in section:
                section = section.split(end_marker)[0]
            return section.strip()

        return ""

"""Mutation testing integration."""

import asyncio
import subprocess
import re
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Any
from enum import Enum


class MutationStatus(Enum):
    """Status of a mutation."""

    KILLED = "killed"  # Test caught the mutation
    SURVIVED = "survived"  # Mutation was not caught
    TIMEOUT = "timeout"  # Test timed out
    ERROR = "error"  # Error during mutation testing
    SKIPPED = "skipped"  # Mutation was skipped


@dataclass
class Mutant:
    """A single mutation."""

    id: str
    file: str
    line: int
    mutation_type: str
    original: str
    mutated: str
    status: MutationStatus
    test_output: Optional[str] = None


@dataclass
class MutationResult:
    """Result of mutation testing."""

    passed: bool  # Met the threshold
    score: float  # Mutation score (0.0 - 1.0)
    total_mutants: int = 0
    killed: int = 0
    survived: int = 0
    timeout: int = 0
    errors: int = 0
    skipped: int = 0
    duration_seconds: float = 0.0
    mutants: list[Mutant] = field(default_factory=list)
    surviving_mutants: list[Mutant] = field(default_factory=list)
    output: str = ""

    @property
    def effective_mutants(self) -> int:
        """Get number of effective mutants (excluding skipped)."""
        return self.total_mutants - self.skipped


class MutationTester:
    """Runs mutation testing and analyzes results."""

    def __init__(
        self,
        project_path: Path,
        language: str = "python",
        threshold: float = 0.80,
    ):
        self.project_path = project_path
        self.language = language
        self.threshold = threshold

    async def run(
        self,
        source_path: Optional[str] = None,
        test_path: Optional[str] = None,
        timeout: int = 600,
    ) -> MutationResult:
        """Run mutation testing.

        Args:
            source_path: Path to source code to mutate.
            test_path: Path to tests to run.
            timeout: Timeout in seconds.

        Returns:
            MutationResult with score and details.
        """
        if self.language == "python":
            return await self._run_mutmut(source_path, test_path, timeout)
        elif self.language in ("typescript", "javascript"):
            return await self._run_stryker(source_path, test_path, timeout)
        elif self.language == "go":
            return await self._run_go_mutesting(source_path, test_path, timeout)
        else:
            return MutationResult(
                passed=False,
                score=0.0,
                output=f"Mutation testing not supported for {self.language}",
            )

    async def _run_mutmut(
        self,
        source_path: Optional[str],
        test_path: Optional[str],
        timeout: int,
    ) -> MutationResult:
        """Run mutmut for Python projects."""
        # Check if mutmut is installed
        try:
            check = await asyncio.create_subprocess_exec(
                "mutmut", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
            if check.returncode != 0:
                return MutationResult(
                    passed=False,
                    score=0.0,
                    output="mutmut is not installed. Install with: pip install mutmut",
                )
        except FileNotFoundError:
            return MutationResult(
                passed=False,
                score=0.0,
                output="mutmut is not installed. Install with: pip install mutmut",
            )

        # Build command
        cmd = ["mutmut", "run", "--no-progress"]

        if source_path:
            cmd.extend(["--paths-to-mutate", source_path])

        if test_path:
            cmd.extend(["--tests-dir", test_path])

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode() + stderr.decode()

            # Get results
            results_cmd = ["mutmut", "results"]
            results_process = await asyncio.create_subprocess_exec(
                *results_cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            results_stdout, _ = await results_process.communicate()
            results_output = results_stdout.decode()

            return self._parse_mutmut_output(output + "\n" + results_output)

        except asyncio.TimeoutError:
            return MutationResult(
                passed=False,
                score=0.0,
                output=f"Mutation testing timed out after {timeout} seconds",
            )
        except Exception as e:
            return MutationResult(
                passed=False,
                score=0.0,
                output=f"Error running mutation testing: {e}",
            )

    def _parse_mutmut_output(self, output: str) -> MutationResult:
        """Parse mutmut output."""
        result = MutationResult(passed=False, score=0.0, output=output)

        # Parse summary: "Killed X out of Y mutants"
        killed_match = re.search(r"(\d+)/(\d+)\s+\([\d.]+%\)", output)
        if killed_match:
            result.killed = int(killed_match.group(1))
            result.total_mutants = int(killed_match.group(2))

        # Alternative parsing
        if result.total_mutants == 0:
            # Try parsing individual lines
            killed_match = re.search(r"killed:\s*(\d+)", output, re.IGNORECASE)
            survived_match = re.search(r"survived:\s*(\d+)", output, re.IGNORECASE)
            timeout_match = re.search(r"timeout:\s*(\d+)", output, re.IGNORECASE)

            if killed_match:
                result.killed = int(killed_match.group(1))
            if survived_match:
                result.survived = int(survived_match.group(1))
            if timeout_match:
                result.timeout = int(timeout_match.group(1))

            result.total_mutants = result.killed + result.survived + result.timeout

        if result.total_mutants == 0:
            result.survived = result.total_mutants - result.killed

        # Calculate score
        if result.total_mutants > 0:
            result.score = result.killed / result.total_mutants
            result.passed = result.score >= self.threshold

        # Parse surviving mutants
        surviving_pattern = re.compile(
            r"Survived mutant (\d+): (.+?):(\d+) - (.+)",
            re.MULTILINE,
        )
        for match in surviving_pattern.finditer(output):
            result.surviving_mutants.append(Mutant(
                id=match.group(1),
                file=match.group(2),
                line=int(match.group(3)),
                mutation_type=match.group(4),
                original="",
                mutated="",
                status=MutationStatus.SURVIVED,
            ))

        return result

    async def _run_stryker(
        self,
        source_path: Optional[str],
        test_path: Optional[str],
        timeout: int,
    ) -> MutationResult:
        """Run Stryker for JavaScript/TypeScript projects."""
        # Check if stryker is available
        try:
            check = await asyncio.create_subprocess_exec(
                "npx", "stryker", "--version",
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return MutationResult(
                passed=False,
                score=0.0,
                output="Stryker is not installed. Install with: npm install @stryker-mutator/core",
            )

        cmd = ["npx", "stryker", "run", "--reporters", "json"]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode()
            return self._parse_stryker_output(output)

        except asyncio.TimeoutError:
            return MutationResult(
                passed=False,
                score=0.0,
                output=f"Mutation testing timed out after {timeout} seconds",
            )
        except Exception as e:
            return MutationResult(
                passed=False,
                score=0.0,
                output=f"Error running mutation testing: {e}",
            )

    def _parse_stryker_output(self, output: str) -> MutationResult:
        """Parse Stryker JSON output."""
        result = MutationResult(passed=False, score=0.0, output=output)

        try:
            # Find JSON in output
            json_match = re.search(r"\{.*\"mutationScore\".*\}", output, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())

                result.score = data.get("mutationScore", 0) / 100
                result.killed = data.get("killed", 0)
                result.survived = data.get("survived", 0)
                result.timeout = data.get("timeout", 0)
                result.total_mutants = result.killed + result.survived + result.timeout
                result.passed = result.score >= self.threshold

        except json.JSONDecodeError:
            # Fallback to regex parsing
            score_match = re.search(r"Mutation score:\s*([\d.]+)%", output)
            if score_match:
                result.score = float(score_match.group(1)) / 100
                result.passed = result.score >= self.threshold

        return result

    async def _run_go_mutesting(
        self,
        source_path: Optional[str],
        test_path: Optional[str],
        timeout: int,
    ) -> MutationResult:
        """Run go-mutesting for Go projects."""
        # Check if go-mutesting is available
        try:
            check = await asyncio.create_subprocess_exec(
                "go-mutesting", "--help",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await check.communicate()
        except FileNotFoundError:
            return MutationResult(
                passed=False,
                score=0.0,
                output="go-mutesting is not installed. Install with: go install github.com/zimmski/go-mutesting/cmd/go-mutesting@latest",
            )

        cmd = ["go-mutesting", source_path or "./..."]

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.project_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )

            output = stdout.decode() + stderr.decode()
            return self._parse_go_mutesting_output(output)

        except asyncio.TimeoutError:
            return MutationResult(
                passed=False,
                score=0.0,
                output=f"Mutation testing timed out after {timeout} seconds",
            )
        except Exception as e:
            return MutationResult(
                passed=False,
                score=0.0,
                output=f"Error running mutation testing: {e}",
            )

    def _parse_go_mutesting_output(self, output: str) -> MutationResult:
        """Parse go-mutesting output."""
        result = MutationResult(passed=False, score=0.0, output=output)

        # Parse summary
        score_match = re.search(r"The mutation score is ([\d.]+)", output)
        if score_match:
            result.score = float(score_match.group(1))
            result.passed = result.score >= self.threshold

        killed_match = re.search(r"(\d+) passed", output)
        survived_match = re.search(r"(\d+) failed", output)

        if killed_match:
            result.killed = int(killed_match.group(1))
        if survived_match:
            result.survived = int(survived_match.group(1))

        result.total_mutants = result.killed + result.survived

        return result

    def get_improvement_suggestions(self, result: MutationResult) -> list[str]:
        """Get suggestions for improving mutation score.

        Args:
            result: Mutation testing result.

        Returns:
            List of improvement suggestions.
        """
        suggestions = []

        if result.score < self.threshold:
            gap = self.threshold - result.score
            suggestions.append(
                f"Mutation score is {result.score:.1%}, need {self.threshold:.1%} "
                f"(gap: {gap:.1%})"
            )

        if result.surviving_mutants:
            # Group by file
            files: dict[str, list[Mutant]] = {}
            for mutant in result.surviving_mutants:
                if mutant.file not in files:
                    files[mutant.file] = []
                files[mutant.file].append(mutant)

            for file, mutants in files.items():
                lines = sorted(set(m.line for m in mutants))
                suggestions.append(
                    f"Add tests for {file} lines: {', '.join(map(str, lines[:5]))}"
                    + (f" (+{len(lines) - 5} more)" if len(lines) > 5 else "")
                )

        if not suggestions:
            suggestions.append("Review surviving mutants and add targeted tests")

        return suggestions

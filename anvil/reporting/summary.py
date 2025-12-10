"""Report generation for ANVIL sessions."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional, Any

from anvil.memory.state import State, FeatureStatus
from anvil.memory.knowledge import Knowledge


@dataclass
class SessionReport:
    """A session summary report."""

    session_id: str
    project_name: str
    started_at: datetime
    ended_at: datetime
    status: str  # SUCCESS, PARTIAL, FAILED, INTERRUPTED

    # Metrics
    total_iterations: int
    runtime_seconds: float
    total_cost_usd: float
    total_tokens: int

    # Features
    features_completed: int
    features_failed: int
    features_pending: int
    feature_details: list[dict]

    # Quality
    mutation_scores: list[float]
    security_issues_found: int
    code_review_issues: int

    # Learning
    lessons_added: int
    patterns_added: int
    methodology_updates: int

    # Git
    commits_made: int
    last_commit_sha: Optional[str]


class ReportGenerator:
    """Generates session reports."""

    def __init__(self, project_path: Path):
        self.project_path = project_path
        self.reports_path = project_path / ".anvil" / "reports"
        self.reports_path.mkdir(parents=True, exist_ok=True)

    def generate(
        self,
        state: State,
        knowledge: Knowledge,
        stop_reason: str,
    ) -> SessionReport:
        """Generate a session report.

        Args:
            state: Final execution state.
            knowledge: Knowledge base.
            stop_reason: Reason for stopping.

        Returns:
            SessionReport instance.
        """
        # Calculate feature stats
        completed = [f for f in state.features.values() if f.status == FeatureStatus.COMPLETED]
        failed = [f for f in state.features.values() if f.status == FeatureStatus.FAILED]
        pending = [f for f in state.features.values() if f.status == FeatureStatus.PENDING]

        # Determine status
        if len(completed) == len(state.features):
            status = "SUCCESS"
        elif len(completed) > 0:
            status = "PARTIAL"
        elif len(failed) > 0:
            status = "FAILED"
        else:
            status = "INTERRUPTED"

        # Build feature details
        feature_details = []
        for name, feature in state.features.items():
            feature_details.append({
                "name": name,
                "status": feature.status.value,
                "iterations": feature.iterations,
                "cost_usd": feature.cost_usd,
                "duration_seconds": feature.duration_seconds,
                "commit_sha": feature.commit_sha,
            })

        return SessionReport(
            session_id=state.session_id,
            project_name=self.project_path.name,
            started_at=state.started_at,
            ended_at=datetime.utcnow(),
            status=status,
            total_iterations=state.iteration,
            runtime_seconds=state.runtime_seconds,
            total_cost_usd=state.total_cost_usd,
            total_tokens=state.total_tokens,
            features_completed=len(completed),
            features_failed=len(failed),
            features_pending=len(pending),
            feature_details=feature_details,
            mutation_scores=[],  # Would be populated from metrics
            security_issues_found=state.metrics.security_vulnerabilities,
            code_review_issues=state.metrics.bugs_found_by_critics,
            lessons_added=state.metrics.lessons_added,
            patterns_added=state.metrics.patterns_added,
            methodology_updates=state.metrics.methodology_updates,
            commits_made=len(completed),  # Approximate
            last_commit_sha=None,
        )

    def save_report(self, report: SessionReport) -> Path:
        """Save report to file.

        Args:
            report: The report to save.

        Returns:
            Path to the saved report.
        """
        report_file = self.reports_path / f"session_{report.session_id}.md"

        content = self._render_markdown(report)

        with open(report_file, "w") as f:
            f.write(content)

        return report_file

    def _render_markdown(self, report: SessionReport) -> str:
        """Render report as Markdown."""
        lines = [
            "# ANVIL Session Report",
            "",
            "## Summary",
            f"- **Project**: {report.project_name}",
            f"- **Session ID**: {report.session_id}",
            f"- **Duration**: {report.runtime_seconds / 60:.0f}m",
            f"- **Status**: {report.status}",
            "",
            "## Metrics",
            "",
            "| Metric | Value |",
            "|--------|-------|",
            f"| Total Iterations | {report.total_iterations} |",
            f"| API Cost | ${report.total_cost_usd:.2f} |",
            f"| Tokens Used | {report.total_tokens:,} |",
            f"| Features Completed | {report.features_completed} |",
            f"| Features Failed | {report.features_failed} |",
            "",
            "## Features",
            "",
            "| Feature | Status | Iterations | Cost |",
            "|---------|--------|------------|------|",
        ]

        for feature in report.feature_details:
            status_emoji = {
                "completed": "✅",
                "failed": "❌",
                "in_progress": "🔄",
                "pending": "⏳",
                "blocked": "🚫",
                "skipped": "⏭️",
            }.get(feature["status"], "?")

            lines.append(
                f"| {feature['name']} | {status_emoji} {feature['status']} | "
                f"{feature['iterations']} | ${feature['cost_usd']:.2f} |"
            )

        lines.extend([
            "",
            "## Quality Metrics",
            "",
            f"- Security Issues Found: {report.security_issues_found}",
            f"- Code Review Issues: {report.code_review_issues}",
            "",
            "## Learning",
            "",
            f"- Lessons Added: {report.lessons_added}",
            f"- Patterns Added: {report.patterns_added}",
            f"- Methodology Updates: {report.methodology_updates}",
            "",
            "---",
            "",
            f"*Generated by ANVIL at {datetime.utcnow().isoformat()}*",
        ])

        return "\n".join(lines)

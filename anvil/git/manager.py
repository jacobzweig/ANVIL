"""Git integration for automatic commits and checkpoints."""

from pathlib import Path
from typing import Optional
import git
from git.exc import InvalidGitRepositoryError, GitCommandError

from anvil.config.schema import GitConfig


class GitManager:
    """Manages git operations for ANVIL."""

    def __init__(self, repo_path: Path, config: GitConfig):
        self.repo_path = repo_path
        self.config = config
        self.repo: Optional[git.Repo] = None

    async def initialize(self) -> bool:
        """Initialize git repo if needed.

        Returns:
            True if repo is ready, False otherwise.
        """
        try:
            if (self.repo_path / ".git").exists():
                self.repo = git.Repo(self.repo_path)
            else:
                self.repo = git.Repo.init(self.repo_path)
                await self._create_gitignore()
                await self._initial_commit()
            return True
        except Exception as e:
            print(f"Git initialization failed: {e}")
            return False

    async def _create_gitignore(self) -> None:
        """Create .gitignore with ANVIL entries."""
        gitignore_path = self.repo_path / ".gitignore"
        anvil_ignores = [
            "# ANVIL",
            ".anvil/logs/",
            ".anvil/temp/",
            ".anvil/reports/",
            ".anvil/memory/state/checkpoints/",
            "*.anvil.lock",
            "",
            "# Python",
            "__pycache__/",
            "*.py[cod]",
            ".venv/",
            "venv/",
            ".env",
            "",
            "# IDE",
            ".idea/",
            ".vscode/",
            "*.swp",
        ]

        existing = ""
        if gitignore_path.exists():
            with open(gitignore_path) as f:
                existing = f.read()

        with open(gitignore_path, "w") as f:
            if existing:
                f.write(existing)
                if not existing.endswith("\n"):
                    f.write("\n")
                f.write("\n")
            f.write("\n".join(anvil_ignores))

    async def _initial_commit(self) -> None:
        """Create initial commit."""
        if self.repo is None:
            return

        gitignore_path = self.repo_path / ".gitignore"
        if gitignore_path.exists():
            self.repo.index.add([".gitignore"])

        if self.repo.index.diff("HEAD", staged=True) or self.repo.untracked_files:
            self.repo.index.commit("[ANVIL] Initial commit")

    async def commit_feature(
        self,
        feature_name: str,
        files: list[Path],
        summary: str,
    ) -> Optional[str]:
        """Commit completed feature.

        Args:
            feature_name: Name of the feature.
            files: List of files to commit.
            summary: Summary of changes.

        Returns:
            Commit SHA, or None if commit failed.
        """
        if not self.config.auto_commit or self.repo is None:
            return None

        try:
            # Stage files
            for file in files:
                rel_path = file.relative_to(self.repo_path) if file.is_absolute() else file
                self.repo.index.add([str(rel_path)])

            # Check if there are changes to commit
            if not self.repo.index.diff("HEAD", staged=True):
                return None

            # Create commit message
            message = self.config.commit_message_template.format(
                feature=feature_name,
                summary=summary,
            )

            # Add ANVIL signature
            message += "\n\n🔨 Generated with ANVIL"

            # Commit
            commit = self.repo.index.commit(message)

            # Tag if configured
            tag_name = f"feature/{feature_name}"
            try:
                self.repo.create_tag(
                    tag_name,
                    ref=commit,
                    message=f"Completed feature: {feature_name}",
                )
            except GitCommandError:
                # Tag might already exist
                pass

            return commit.hexsha

        except Exception as e:
            print(f"Commit failed: {e}")
            return None

    async def commit_checkpoint(self, checkpoint_id: str) -> Optional[str]:
        """Commit checkpoint state.

        Args:
            checkpoint_id: The checkpoint ID.

        Returns:
            Commit SHA, or None if commit failed.
        """
        if not self.config.commit_on_checkpoint or self.repo is None:
            return None

        try:
            # Stage .anvil state files
            state_path = self.repo_path / ".anvil" / "memory" / "state"
            if state_path.exists():
                for file in state_path.glob("*.yaml"):
                    rel_path = file.relative_to(self.repo_path)
                    self.repo.index.add([str(rel_path)])

            # Check if there are changes
            if not self.repo.index.diff("HEAD", staged=True):
                return None

            message = f"[ANVIL] Checkpoint: {checkpoint_id}"
            commit = self.repo.index.commit(message)

            return commit.hexsha

        except Exception as e:
            print(f"Checkpoint commit failed: {e}")
            return None

    async def create_feature_branch(self, feature_name: str) -> Optional[str]:
        """Create branch for feature (if configured).

        Args:
            feature_name: Name of the feature.

        Returns:
            Branch name, or None if not created.
        """
        if not self.config.branch_per_feature or self.repo is None:
            return self.repo.active_branch.name if self.repo else None

        try:
            branch_name = f"anvil/{feature_name}"

            # Check if branch exists
            if branch_name in [b.name for b in self.repo.branches]:
                # Checkout existing branch
                self.repo.heads[branch_name].checkout()
            else:
                # Create and checkout new branch
                branch = self.repo.create_head(branch_name)
                branch.checkout()

            return branch_name

        except Exception as e:
            print(f"Branch creation failed: {e}")
            return None

    async def get_changed_files(self) -> list[Path]:
        """Get list of changed files since last commit.

        Returns:
            List of changed file paths.
        """
        if self.repo is None:
            return []

        changed = []

        # Staged changes
        for item in self.repo.index.diff("HEAD"):
            changed.append(self.repo_path / item.a_path)

        # Unstaged changes
        for item in self.repo.index.diff(None):
            path = self.repo_path / item.a_path
            if path not in changed:
                changed.append(path)

        # Untracked files
        for item in self.repo.untracked_files:
            path = self.repo_path / item
            if path not in changed:
                changed.append(path)

        return changed

    async def get_current_branch(self) -> Optional[str]:
        """Get the current branch name.

        Returns:
            Branch name, or None.
        """
        if self.repo is None:
            return None
        try:
            return self.repo.active_branch.name
        except TypeError:
            # Detached HEAD
            return None

    async def get_commit_history(self, limit: int = 10) -> list[dict]:
        """Get recent commit history.

        Args:
            limit: Maximum number of commits to return.

        Returns:
            List of commit info dicts.
        """
        if self.repo is None:
            return []

        commits = []
        for commit in self.repo.iter_commits(max_count=limit):
            commits.append({
                "sha": commit.hexsha[:8],
                "message": commit.message.split("\n")[0],
                "author": commit.author.name,
                "date": commit.committed_datetime.isoformat(),
            })

        return commits

    def is_repo(self) -> bool:
        """Check if the path is a git repository.

        Returns:
            True if it's a git repo.
        """
        return self.repo is not None

    def has_uncommitted_changes(self) -> bool:
        """Check if there are uncommitted changes.

        Returns:
            True if there are changes.
        """
        if self.repo is None:
            return False

        return bool(
            self.repo.index.diff("HEAD") or
            self.repo.index.diff(None) or
            self.repo.untracked_files
        )

"""Log management for ANVIL."""

import logging
from pathlib import Path
from datetime import datetime
from typing import Optional


class LogManager:
    """Manages logging for ANVIL sessions."""

    def __init__(self, project_path: Path, session_id: str):
        self.project_path = project_path
        self.session_id = session_id
        self.logs_path = project_path / ".anvil" / "logs"
        self.logs_path.mkdir(parents=True, exist_ok=True)

        self._session_logger: Optional[logging.Logger] = None
        self._agent_loggers: dict[str, logging.Logger] = {}

    def setup(self, log_level: str = "INFO") -> None:
        """Set up logging configuration."""
        level = getattr(logging, log_level.upper(), logging.INFO)

        # Session logger
        session_log_file = self.logs_path / f"session_{self.session_id}.log"
        self._session_logger = logging.getLogger(f"anvil.session.{self.session_id}")
        self._session_logger.setLevel(level)

        # File handler
        file_handler = logging.FileHandler(session_log_file)
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        ))
        self._session_logger.addHandler(file_handler)

        # Console handler for errors
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.ERROR)
        console_handler.setFormatter(logging.Formatter(
            "[%(levelname)s] %(message)s"
        ))
        self._session_logger.addHandler(console_handler)

    def get_agent_logger(self, agent_name: str) -> logging.Logger:
        """Get or create a logger for an agent."""
        if agent_name not in self._agent_loggers:
            agent_log_file = self.logs_path / f"agent_{agent_name}.log"
            logger = logging.getLogger(f"anvil.agent.{agent_name}")
            logger.setLevel(logging.DEBUG)

            handler = logging.FileHandler(agent_log_file)
            handler.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] %(message)s"
            ))
            logger.addHandler(handler)

            self._agent_loggers[agent_name] = logger

        return self._agent_loggers[agent_name]

    def log_phase_start(self, phase: str, feature: str) -> None:
        """Log phase start."""
        if self._session_logger:
            self._session_logger.info(f"Phase started: {phase} for feature: {feature}")

    def log_phase_complete(self, phase: str, feature: str, verdict: str) -> None:
        """Log phase completion."""
        if self._session_logger:
            self._session_logger.info(
                f"Phase completed: {phase} for feature: {feature} - Verdict: {verdict}"
            )

    def log_agent_invocation(
        self,
        agent_name: str,
        context: dict,
        response: str,
        tokens: int,
        duration: float,
    ) -> None:
        """Log an agent invocation."""
        logger = self.get_agent_logger(agent_name)
        logger.info(f"Invocation: tokens={tokens}, duration={duration:.2f}s")
        logger.debug(f"Context: {context}")
        logger.debug(f"Response: {response[:500]}...")

    def log_error(self, error: Exception, context: str = "") -> None:
        """Log an error."""
        if self._session_logger:
            self._session_logger.error(f"{context}: {error}", exc_info=True)

    def log_checkpoint(self, checkpoint_id: str) -> None:
        """Log checkpoint creation."""
        if self._session_logger:
            self._session_logger.info(f"Checkpoint created: {checkpoint_id}")

    def log_feature_complete(self, feature: str, commit_sha: Optional[str]) -> None:
        """Log feature completion."""
        if self._session_logger:
            self._session_logger.info(
                f"Feature completed: {feature}"
                + (f" (commit: {commit_sha})" if commit_sha else "")
            )

    def log_session_end(self, reason: str) -> None:
        """Log session end."""
        if self._session_logger:
            self._session_logger.info(f"Session ended: {reason}")

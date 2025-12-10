"""ANVIL - Autonomous Networked Verification & Iterative Learning.

A self-improving agentic development system that enables fully autonomous
software development through iterative cycles of planning, implementation,
testing, adversarial verification, and learning.
"""

__version__ = "0.1.0"
__author__ = "ANVIL Team"

from anvil.core.orchestrator import Orchestrator
from anvil.config.loader import load_config
from anvil.config.schema import AnvilConfig

__all__ = [
    "Orchestrator",
    "load_config",
    "AnvilConfig",
    "__version__",
]

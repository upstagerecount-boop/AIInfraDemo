"""
Base Agent class.

All agents inherit from this base class which provides
common functionality like logging and state management.
"""

import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from ai_ops.models.state import IncidentState
from ai_ops.core.use_case_loader import UseCaseConfig
from ai_ops.llm.client import LLMClient
from ai_ops.connectors.mongodb import MongoDBConnector


class BaseAgent(ABC):
    """
    Base class for all AIOS agents.

    Provides:
    - Access to LLM client
    - Access to MongoDB connector
    - Logging utilities
    - State update helpers
    """

    def __init__(
        self,
        llm_client: LLMClient,
        mongo_connector: MongoDBConnector,
        use_case: UseCaseConfig,
    ):
        """
        Initialize agent.

        Args:
            llm_client: LLM client for AI operations
            mongo_connector: MongoDB connector for data access
            use_case: Use case configuration
        """
        self.llm = llm_client
        self.mongo = mongo_connector
        self.use_case = use_case
        self.logger = logging.getLogger(self.__class__.__name__)

    @property
    @abstractmethod
    def name(self) -> str:
        """Agent name for logging and messages."""
        pass

    @abstractmethod
    async def run(self, state: IncidentState) -> IncidentState:
        """
        Execute the agent's task.

        Args:
            state: Current incident state

        Returns:
            Updated incident state
        """
        pass

    def add_message(self, state: IncidentState, content: str) -> None:
        """
        Add a message to the incident's message log.

        Args:
            state: Incident state
            content: Message content
        """
        message = {
            "agent": self.name,
            "content": content,
            "timestamp": datetime.utcnow().isoformat(),
        }
        if "messages" not in state:
            state["messages"] = []
        state["messages"].append(message)

    def add_investigation_note(self, state: IncidentState, note: str) -> None:
        """
        Add a note to investigation notes.

        Args:
            state: Incident state
            note: Investigation note
        """
        if "investigation_notes" not in state:
            state["investigation_notes"] = []
        state["investigation_notes"].append(f"[{self.name}] {note}")

    def log_info(self, message: str, state: IncidentState) -> None:
        """Log info with incident context."""
        self.logger.info(f"[{state.get('incident_id', 'unknown')}] {message}")

    def log_error(self, message: str, state: IncidentState, exc: Exception = None) -> None:
        """Log error with incident context."""
        self.logger.error(
            f"[{state.get('incident_id', 'unknown')}] {message}",
            exc_info=exc,
        )

    def get_context_summary(self, state: IncidentState) -> str:
        """
        Build a context summary for LLM prompts.

        Args:
            state: Incident state

        Returns:
            Formatted context string
        """
        lines = [
            f"Use Case: {self.use_case.name}",
            f"Description: {self.use_case.description}",
            f"Incident ID: {state.get('incident_id', 'unknown')}",
            f"Entity ID: {state.get('entity_id', 'unknown')}",
            f"Status: {state.get('status', 'unknown')}",
            "",
            "Extracted Fields:",
        ]

        for alias, value in state.get("extracted_fields", {}).items():
            lines.append(f"  - {alias}: {value}")

        return "\n".join(lines)

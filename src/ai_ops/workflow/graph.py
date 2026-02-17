"""
LangGraph Workflow Definition.

Defines the incident processing workflow using LangGraph's StateGraph.
Each node is an agent, edges define the flow based on state.
"""

from typing import Literal

from langgraph.graph import StateGraph, END

from ai_ops.models.state import IncidentState, IncidentStatus
from ai_ops.core.use_case_loader import UseCaseConfig
from ai_ops.llm.client import LLMClient
from ai_ops.connectors.mongodb import MongoDBConnector
from ai_ops.agents.detector import DetectorAgent
from ai_ops.agents.investigator import InvestigatorAgent
from ai_ops.agents.diagnoser import DiagnoserAgent
from ai_ops.agents.executor import ExecutorAgent
from ai_ops.agents.verifier import VerifierAgent
from ai_ops.agents.learner import LearnerAgent


class IncidentWorkflow:
    """
    Manages the incident processing workflow.

    Workflow:
    detect → investigate → diagnose → [approve?] → execute → verify → [learn]
                                          ↓
                                       escalate
    """

    def __init__(
        self,
        use_case: UseCaseConfig,
        llm_client: LLMClient,
        mongo_connector: MongoDBConnector,
    ):
        """
        Initialize workflow.

        Args:
            use_case: Use case configuration
            llm_client: LLM client for AI operations
            mongo_connector: MongoDB connector for data access
        """
        self.use_case = use_case
        self.llm = llm_client
        self.mongo = mongo_connector

        # Initialize agents
        self.detector = DetectorAgent(llm_client, mongo_connector, use_case)
        self.investigator = InvestigatorAgent(llm_client, mongo_connector, use_case)
        self.diagnoser = DiagnoserAgent(llm_client, mongo_connector, use_case)
        self.executor = ExecutorAgent(llm_client, mongo_connector, use_case)
        self.verifier = VerifierAgent(llm_client, mongo_connector, use_case)
        self.learner = LearnerAgent(llm_client, mongo_connector, use_case)

        # Build the graph
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow."""
        # Create graph with IncidentState schema
        graph = StateGraph(IncidentState)

        # Add nodes (agents)
        graph.add_node("investigate", self._investigate_node)
        graph.add_node("diagnose", self._diagnose_node)
        graph.add_node("execute", self._execute_node)
        graph.add_node("verify", self._verify_node)
        graph.add_node("learn", self._learn_node)
        graph.add_node("escalate", self._escalate_node)
        graph.add_node("complete", self._complete_node)

        # Set entry point
        graph.set_entry_point("investigate")

        # Add conditional edges
        graph.add_conditional_edges(
            "investigate",
            self._after_investigate,
            {
                "diagnose": "diagnose",
                "escalate": "escalate",
            }
        )

        graph.add_conditional_edges(
            "diagnose",
            self._after_diagnose,
            {
                "execute": "execute",
                "await_approval": "complete",  # Pause for approval
                "escalate": "escalate",
            }
        )

        graph.add_conditional_edges(
            "execute",
            self._after_execute,
            {
                "verify": "verify",
                "escalate": "escalate",
            }
        )

        graph.add_conditional_edges(
            "verify",
            self._after_verify,
            {
                "learn": "learn",
                "escalate": "escalate",
            }
        )

        # Learning leads to completion
        graph.add_edge("learn", "complete")

        # Terminal nodes
        graph.add_edge("escalate", END)
        graph.add_edge("complete", END)

        return graph.compile()

    async def _investigate_node(self, state: IncidentState) -> IncidentState:
        """Investigation node - gather evidence."""
        return await self.investigator.run(state)

    async def _diagnose_node(self, state: IncidentState) -> IncidentState:
        """Diagnosis node - determine root cause."""
        return await self.diagnoser.run(state)

    async def _execute_node(self, state: IncidentState) -> IncidentState:
        """Execution node - perform remediation."""
        return await self.executor.run(state)

    async def _verify_node(self, state: IncidentState) -> IncidentState:
        """Verification node - check if remediation worked."""
        return await self.verifier.run(state)

    async def _learn_node(self, state: IncidentState) -> IncidentState:
        """Learning node - extract patterns from outcome."""
        return await self.learner.run(state)

    async def _escalate_node(self, state: IncidentState) -> IncidentState:
        """Escalation node - mark for human review."""
        state["status"] = IncidentStatus.ESCALATED
        state["outcome"] = "ESCALATED"
        return state

    async def _complete_node(self, state: IncidentState) -> IncidentState:
        """Completion node - finalize incident."""
        if state.get("status") == IncidentStatus.AWAITING_APPROVAL:
            # Paused for approval
            pass
        elif state.get("status") not in [IncidentStatus.RESOLVED, IncidentStatus.FAILED]:
            state["status"] = IncidentStatus.RESOLVED
            state["outcome"] = "SUCCESS"
        return state

    def _after_investigate(self, state: IncidentState) -> Literal["diagnose", "escalate"]:
        """Decide what to do after investigation."""
        # Check if we have any hypotheses
        hypotheses = state.get("hypotheses", [])
        if not hypotheses:
            return "escalate"

        # Check if any hypothesis has reasonable probability
        max_prob = max(h["posterior_probability"] for h in hypotheses)
        if max_prob < 0.1:
            return "escalate"

        return "diagnose"

    def _after_diagnose(
        self, state: IncidentState
    ) -> Literal["execute", "await_approval", "escalate"]:
        """Decide what to do after diagnosis."""
        status = state.get("status")

        if status == IncidentStatus.ESCALATED:
            return "escalate"

        if status == IncidentStatus.AWAITING_APPROVAL:
            return "await_approval"

        if state.get("action_approved"):
            return "execute"

        return "await_approval"

    def _after_execute(self, state: IncidentState) -> Literal["verify", "escalate"]:
        """Decide what to do after execution."""
        action_result = state.get("action_result")

        if not action_result:
            return "escalate"

        if action_result.get("success"):
            return "verify"

        return "escalate"

    def _after_verify(self, state: IncidentState) -> Literal["learn", "escalate"]:
        """Decide what to do after verification."""
        verification = state.get("verification_result")

        if verification and verification.get("verified"):
            return "learn"  # Learn from success

        return "escalate"

    async def process(self, state: IncidentState) -> IncidentState:
        """
        Process an incident through the workflow.

        Args:
            state: Initial incident state

        Returns:
            Final incident state
        """
        result = await self.graph.ainvoke(state)
        return result

    async def detect_and_process(self):
        """
        Run detection and process all found incidents.

        Yields:
            Final state for each processed incident
        """
        async for initial_state in self.detector.detect():
            try:
                final_state = await self.process(initial_state)
                yield final_state
            except Exception as e:
                initial_state["status"] = IncidentStatus.FAILED
                initial_state["error"] = str(e)
                yield initial_state


def build_workflow(
    use_case: UseCaseConfig,
    llm_client: LLMClient,
    mongo_connector: MongoDBConnector,
) -> IncidentWorkflow:
    """
    Build an incident workflow for a use case.

    Args:
        use_case: Use case configuration
        llm_client: LLM client
        mongo_connector: MongoDB connector

    Returns:
        Configured IncidentWorkflow
    """
    return IncidentWorkflow(use_case, llm_client, mongo_connector)

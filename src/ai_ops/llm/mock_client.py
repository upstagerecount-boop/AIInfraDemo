"""
Mock LLM Client for Testing.

Simulates LLM responses for testing without calling a real API.
"""

import json
import random
from typing import Any, Optional, Type, TypeVar

from pydantic import BaseModel


T = TypeVar("T", bound=BaseModel)


class MockLLMClient:
    """
    Mock LLM client that returns simulated AI responses.

    Useful for testing the full workflow without needing
    a real LLM endpoint.
    """

    def __init__(self):
        pass

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: int = 4096,
    ) -> str:
        """Return simulated chat response."""
        last_message = messages[-1]["content"] if messages else ""

        if "diagnos" in last_message.lower():
            return "Based on the evidence, the most likely cause is a Kafka consumer issue."
        elif "investigat" in last_message.lower():
            return "I recommend checking the Kafka consumer status and Splunk logs."
        else:
            return "I have analyzed the situation and found potential issues."

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Return simulated JSON response."""
        last_message = messages[-1]["content"] if messages else ""

        if "hypothes" in last_message.lower():
            return await self.generate_hypotheses("", [], None, 3)
        elif "evidence" in last_message.lower() or "interpret" in last_message.lower():
            return await self.interpret_evidence({}, [], "")
        elif "reflect" in last_message.lower():
            return {
                "critique": "The initial diagnosis seems reasonable given the evidence.",
                "issues_found": [],
                "should_revise": False,
                "confidence": 0.85,
            }
        else:
            return {
                "thinking": "Analyzing the situation step by step...",
                "answer": "The root cause appears to be a downstream service issue.",
            }

    async def chat_structured(
        self,
        messages: list[dict[str, str]],
        response_model: Type[T],
        temperature: Optional[float] = None,
        max_tokens: int = 4096,
    ) -> T:
        """Return simulated structured response."""
        json_response = await self.chat_json(messages, temperature, max_tokens)
        return response_model.model_validate(json_response)

    async def chain_of_thought(
        self,
        task: str,
        context: str,
        examples: Optional[list[dict[str, str]]] = None,
        max_tokens: int = 4096,
    ) -> dict[str, str]:
        """Return simulated Chain-of-Thought response."""
        return {
            "thinking": """Step 1: Analyzing the incident context.
The entity has been in pending status for over 30 minutes without an access group.

Step 2: Reviewing the evidence.
- Splunk logs show consumer lag warnings
- Kafka consumer status shows rebalancing
- The downstream service appears to be responsive

Step 3: Forming a hypothesis.
The most likely cause is that the Kafka consumer processing this entity's
messages has fallen behind or is experiencing issues.

Step 4: Confidence assessment.
Given the consumer lag and rebalancing evidence, I am fairly confident
this is a Kafka consumer issue.""",
            "answer": "KAFKA_CONSUMER_DOWN - The Kafka consumer appears to be experiencing issues, causing message processing delays.",
        }

    async def reflect(
        self,
        initial_answer: str,
        task: str,
        context: str,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Return simulated reflection response."""

        # Simulate occasional revision
        should_revise = random.random() < 0.2  # 20% chance of revision

        if should_revise:
            return {
                "critique": "Upon reflection, I notice that the evidence could also point to a different cause.",
                "issues_found": ["Alternative explanation not fully considered"],
                "should_revise": True,
                "revised_answer": "After reconsideration, this could also be a SERVICE_TIMEOUT issue.",
                "confidence": 0.75,
            }
        else:
            return {
                "critique": "The initial diagnosis aligns well with the evidence. The Kafka consumer symptoms are consistent with the observed behavior.",
                "issues_found": [],
                "should_revise": False,
                "confidence": 0.85,
            }

    async def reason_and_reflect(
        self,
        task: str,
        context: str,
        examples: Optional[list[dict[str, str]]] = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Return simulated CoT + Reflection response."""
        cot = await self.chain_of_thought(task, context, examples, max_tokens)
        reflection = await self.reflect(cot["answer"], task, context, max_tokens)

        should_revise = reflection.get("should_revise", False)
        final_answer = reflection.get("revised_answer", cot["answer"]) if should_revise else cot["answer"]

        return {
            "thinking": cot["thinking"],
            "initial_answer": cot["answer"],
            "reflection": reflection.get("critique", ""),
            "issues_found": reflection.get("issues_found", []),
            "reflection_changed": should_revise,
            "final_answer": final_answer,
            "confidence": reflection.get("confidence", 0.8),
        }

    async def generate_hypotheses(
        self,
        context: str,
        categories: list[dict[str, Any]],
        evidence_so_far: Optional[list[str]] = None,
        max_hypotheses: int = 5,
    ) -> list[dict[str, Any]]:
        """Return simulated hypotheses."""
        # Default categories if none provided
        if not categories:
            categories = [
                {"id": "KAFKA_CONSUMER_DOWN", "description": "Kafka consumer is down"},
                {"id": "SERVICE_TIMEOUT", "description": "Downstream service timeout"},
                {"id": "DATA_VALIDATION_ERROR", "description": "Data validation failed"},
            ]

        hypotheses = []
        remaining_prob = 1.0

        for i, cat in enumerate(categories[:max_hypotheses]):
            # Assign decreasing probabilities
            if i == 0:
                prob = random.uniform(0.35, 0.5)
            elif i == 1:
                prob = random.uniform(0.2, 0.35)
            else:
                prob = remaining_prob / (len(categories) - i)

            remaining_prob -= prob

            hypotheses.append({
                "category": cat["id"],
                "description": f"Possible issue: {cat['description']}",
                "prior_probability": round(prob, 2),
                "rationale": f"Based on typical patterns, {cat['description'].lower()} could explain the symptoms.",
            })

        return hypotheses

    async def interpret_evidence(
        self,
        evidence: dict[str, Any],
        hypotheses: list[dict[str, Any]],
        context: str,
    ) -> dict[str, Any]:
        """Return simulated evidence interpretation."""
        source = evidence.get("source", "unknown")
        source_name = evidence.get("source_name", "unknown")

        # Generate interpretation based on source type
        if source == "splunk" or "log" in source_name.lower():
            interpretation = "Log analysis shows warning-level messages related to connectivity issues."
            supports = ["H1"]  # Usually supports first hypothesis
            contradicts = []
        elif source == "kafka" or "consumer" in source_name.lower():
            interpretation = "Consumer metrics indicate processing delays and potential rebalancing."
            supports = ["H1"]
            contradicts = ["H3"]
        elif source == "kubernetes" or "pod" in source_name.lower():
            interpretation = "Pod status appears healthy with no recent restarts."
            supports = []
            contradicts = ["H2"]
        else:
            interpretation = "Evidence collected but requires further analysis."
            supports = []
            contradicts = []

        # Generate likelihood ratios
        likelihood_ratios = {}
        for h in hypotheses:
            h_id = h.get("id", h.get("category", "H1"))
            if h_id in supports or h.get("category") in ["KAFKA_CONSUMER_DOWN"]:
                likelihood_ratios[h_id] = random.uniform(1.5, 3.0)
            elif h_id in contradicts:
                likelihood_ratios[h_id] = random.uniform(0.3, 0.7)
            else:
                likelihood_ratios[h_id] = random.uniform(0.8, 1.2)

        return {
            "interpretation": interpretation,
            "supports": supports,
            "contradicts": contradicts,
            "likelihood_ratios": likelihood_ratios,
        }

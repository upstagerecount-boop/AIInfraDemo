"""
LLM Client.

Supports both OpenAI-compatible APIs and Anthropic Claude API.
Includes structured output, chain-of-thought prompting, and reflection.
"""

import json
from typing import Any, Optional, TypeVar, Type

from pydantic import BaseModel

from ai_ops.core.config import get_settings


T = TypeVar("T", bound=BaseModel)


class LLMClient:
    """
    Async LLM client supporting OpenAI and Anthropic APIs.

    Supports:
    - Standard chat completions
    - Structured output (JSON mode with Pydantic validation)
    - Chain-of-Thought prompting
    - Reflection (self-critique and revision)
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ):
        """
        Initialize LLM client.

        Args:
            base_url: API base URL. If not provided, uses settings.
            api_key: API key. If not provided, uses settings.
            model: Model name. If not provided, uses settings.
            temperature: Generation temperature (default: 0.1 for consistency)
        """
        settings = get_settings()
        self._base_url = base_url or settings.llm_base_url
        self._api_key = api_key or settings.llm_api_key
        self._model = model or settings.llm_model
        self._temperature = temperature

        # Detect if using Anthropic
        self._is_anthropic = "anthropic" in self._base_url.lower() or self._model.startswith("claude")

        if self._is_anthropic:
            from anthropic import AsyncAnthropic
            self._client = AsyncAnthropic(api_key=self._api_key)
        else:
            from openai import AsyncOpenAI
            self._client = AsyncOpenAI(
                base_url=self._base_url,
                api_key=self._api_key,
            )

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: int = 4096,
    ) -> str:
        """
        Simple chat completion.

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Override default temperature
            max_tokens: Maximum tokens to generate

        Returns:
            Assistant's response text
        """
        if self._is_anthropic:
            # Extract system message for Anthropic
            system_msg = ""
            user_messages = []
            for msg in messages:
                if msg["role"] == "system":
                    system_msg = msg["content"]
                else:
                    user_messages.append(msg)

            # Ensure we have at least one user message
            if not user_messages:
                user_messages = [{"role": "user", "content": "Please respond."}]

            # Build kwargs - only add system if it exists
            kwargs = {
                "model": self._model,
                "max_tokens": max_tokens,
                "messages": user_messages,
                "temperature": temperature or self._temperature,
            }
            if system_msg:
                kwargs["system"] = system_msg

            response = await self._client.messages.create(**kwargs)
            return response.content[0].text
        else:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                temperature=temperature or self._temperature,
                max_tokens=max_tokens,
            )
            return response.choices[0].message.content or ""

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """
        Chat completion with JSON response.

        Args:
            messages: List of message dicts
            temperature: Override default temperature
            max_tokens: Maximum tokens

        Returns:
            Parsed JSON response
        """
        # Add JSON instruction to system message if not present
        if messages and messages[0]["role"] == "system":
            if "JSON" not in messages[0]["content"]:
                messages[0]["content"] += "\n\nRespond with valid JSON only. No markdown, no code blocks, just raw JSON."
        else:
            messages.insert(0, {
                "role": "system",
                "content": "Respond with valid JSON only. No markdown, no code blocks, just raw JSON."
            })

        content = await self.chat(messages, temperature, max_tokens)

        # Clean up response - remove markdown code blocks if present
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # Try to extract JSON from the response
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            return {"error": "Failed to parse JSON", "raw": content}

    async def chat_structured(
        self,
        messages: list[dict[str, str]],
        response_model: Type[T],
        temperature: Optional[float] = None,
        max_tokens: int = 4096,
    ) -> T:
        """
        Chat completion with structured Pydantic output.

        Args:
            messages: List of message dicts
            response_model: Pydantic model class for response
            temperature: Override default temperature
            max_tokens: Maximum tokens

        Returns:
            Validated Pydantic model instance
        """
        # Add schema to system message
        schema = response_model.model_json_schema()
        schema_str = json.dumps(schema, indent=2)

        if messages and messages[0]["role"] == "system":
            messages[0]["content"] += f"\n\nRespond with JSON matching this schema:\n{schema_str}"
        else:
            messages.insert(0, {
                "role": "system",
                "content": f"Respond with JSON matching this schema:\n{schema_str}"
            })

        json_response = await self.chat_json(messages, temperature, max_tokens)
        return response_model.model_validate(json_response)

    async def chain_of_thought(
        self,
        task: str,
        context: str,
        examples: Optional[list[dict[str, str]]] = None,
        max_tokens: int = 4096,
    ) -> dict[str, str]:
        """
        Chain-of-Thought prompting for step-by-step reasoning.

        Forces the LLM to think through the problem step-by-step
        before providing a final answer.

        Args:
            task: The task or question to reason about
            context: Relevant context information
            examples: Optional few-shot examples

        Returns:
            Dict with 'thinking' (step-by-step reasoning) and 'answer' (final answer)
        """
        system_prompt = """You are an expert analyst. When given a task, you MUST:
1. Think through the problem step-by-step
2. Consider all relevant evidence
3. Identify any assumptions you're making
4. Reach a well-reasoned conclusion

Format your response as JSON with these fields:
- "thinking": Your step-by-step reasoning process (detailed)
- "answer": Your final conclusion (concise)

Be thorough in your thinking but concise in your answer.
Respond with valid JSON only."""

        messages = [{"role": "system", "content": system_prompt}]

        # Add few-shot examples if provided
        if examples:
            for ex in examples:
                messages.append({"role": "user", "content": ex["input"]})
                messages.append({"role": "assistant", "content": json.dumps({
                    "thinking": ex["thinking"],
                    "answer": ex["answer"]
                })})

        # Add the actual task
        user_content = f"""Context:
{context}

Task:
{task}

Think through this step-by-step, then provide your answer."""

        messages.append({"role": "user", "content": user_content})

        return await self.chat_json(messages, max_tokens=max_tokens)

    async def reflect(
        self,
        initial_answer: str,
        task: str,
        context: str,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """
        Reflection: Self-critique and potentially revise an answer.

        The LLM reviews its initial answer, identifies potential issues,
        and decides whether to revise.

        Args:
            initial_answer: The initial answer to reflect on
            task: The original task/question
            context: The context that was provided

        Returns:
            Dict with:
            - 'critique': What might be wrong with the initial answer
            - 'issues_found': List of specific issues identified
            - 'should_revise': Boolean indicating if revision is needed
            - 'revised_answer': New answer if revision was needed
            - 'confidence': Confidence in the final answer (0-1)
        """
        system_prompt = """You are a critical reviewer. Your job is to:
1. Carefully examine the given answer
2. Identify any potential flaws, gaps, or errors
3. Consider alternative interpretations
4. Decide if the answer should be revised

Be honest and thorough in your critique. It's better to catch errors than to let them pass.

Format your response as JSON with these fields:
- "critique": Your critical analysis of the answer
- "issues_found": List of specific issues (can be empty if none)
- "should_revise": true/false
- "revised_answer": The improved answer (only if should_revise is true)
- "confidence": Your confidence in the final answer (0.0 to 1.0)

Respond with valid JSON only."""

        user_content = f"""Original Task:
{task}

Context:
{context}

Initial Answer:
{initial_answer}

Please critically review this answer. Are there any issues? Should it be revised?"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        return await self.chat_json(messages, max_tokens=max_tokens)

    async def reason_and_reflect(
        self,
        task: str,
        context: str,
        examples: Optional[list[dict[str, str]]] = None,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """
        Combined Chain-of-Thought + Reflection for deep reasoning.

        First does step-by-step reasoning, then reflects on the answer
        and potentially revises it.

        Args:
            task: The task to reason about
            context: Relevant context
            examples: Optional few-shot examples

        Returns:
            Dict with full reasoning trace:
            - 'thinking': Initial step-by-step reasoning
            - 'initial_answer': First conclusion
            - 'reflection': Self-critique
            - 'issues_found': Problems identified
            - 'reflection_changed': Whether reflection led to revision
            - 'final_answer': The final answer
            - 'confidence': Confidence in final answer
        """
        # Step 1: Chain-of-Thought reasoning
        cot_result = await self.chain_of_thought(task, context, examples, max_tokens)

        initial_thinking = cot_result.get("thinking", "")
        initial_answer = cot_result.get("answer", "")

        # Step 2: Reflection
        reflection_result = await self.reflect(
            initial_answer=initial_answer,
            task=task,
            context=context,
            max_tokens=max_tokens,
        )

        # Determine final answer
        should_revise = reflection_result.get("should_revise", False)
        if should_revise and reflection_result.get("revised_answer"):
            final_answer = reflection_result["revised_answer"]
        else:
            final_answer = initial_answer

        return {
            "thinking": initial_thinking,
            "initial_answer": initial_answer,
            "reflection": reflection_result.get("critique", ""),
            "issues_found": reflection_result.get("issues_found", []),
            "reflection_changed": should_revise,
            "final_answer": final_answer,
            "confidence": reflection_result.get("confidence", 0.5),
        }

    async def generate_hypotheses(
        self,
        context: str,
        categories: list[dict[str, Any]],
        evidence_so_far: Optional[list[str]] = None,
        max_hypotheses: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Generate hypotheses about what might be wrong.

        Args:
            context: Use case context and entity information
            categories: Possible issue categories with descriptions
            evidence_so_far: Any evidence already collected
            max_hypotheses: Maximum number of hypotheses to generate

        Returns:
            List of hypothesis dicts with:
            - 'category': Issue category ID
            - 'description': Human-readable description
            - 'prior_probability': Initial belief (0-1)
            - 'rationale': Why this hypothesis makes sense
        """
        categories_str = "\n".join([
            f"- {cat['id']}: {cat['description']} (Indicators: {', '.join(cat.get('indicators', []))})"
            for cat in categories
        ])

        evidence_str = ""
        if evidence_so_far:
            evidence_str = "\n\nEvidence collected so far:\n" + "\n".join(f"- {e}" for e in evidence_so_far)

        system_prompt = """You are a diagnostic expert. Generate hypotheses about what might be wrong.

For each hypothesis:
1. Choose from the provided categories
2. Explain why this hypothesis fits the situation
3. Assign a prior probability (your initial belief before gathering more evidence)

Be calibrated: probabilities should reflect genuine uncertainty.
Higher probability = more likely given the initial information.

Respond with valid JSON only: {"hypotheses": [...]}"""

        user_content = f"""Context:
{context}

Possible Issue Categories:
{categories_str}
{evidence_str}

Generate up to {max_hypotheses} hypotheses about what might be causing this issue.
Rank them by prior probability (most likely first)."""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        result = await self.chat_json(messages)
        return result.get("hypotheses", [])

    async def interpret_evidence(
        self,
        evidence: dict[str, Any],
        hypotheses: list[dict[str, Any]],
        context: str,
    ) -> dict[str, Any]:
        """
        Interpret a piece of evidence in light of hypotheses.

        Args:
            evidence: The evidence to interpret
            hypotheses: Current hypotheses
            context: Use case context

        Returns:
            Dict with:
            - 'interpretation': What this evidence means
            - 'supports': List of hypothesis IDs this supports
            - 'contradicts': List of hypothesis IDs this contradicts
            - 'likelihood_ratios': Dict of hypothesis_id -> likelihood ratio
        """
        hypotheses_str = "\n".join([
            f"- {h['id']}: {h['description']} (current probability: {h.get('posterior_probability', h['prior_probability']):.2f})"
            for h in hypotheses
        ])

        system_prompt = """You are analyzing evidence for diagnostic hypotheses.

For each piece of evidence, determine:
1. What it means in context
2. Which hypotheses it supports (makes more likely)
3. Which hypotheses it contradicts (makes less likely)
4. Likelihood ratios for Bayesian update

Likelihood ratio > 1 means evidence supports the hypothesis.
Likelihood ratio < 1 means evidence contradicts the hypothesis.
Likelihood ratio = 1 means evidence is neutral.

Respond with valid JSON only."""

        user_content = f"""Context:
{context}

Current Hypotheses:
{hypotheses_str}

Evidence to interpret:
Source: {evidence.get('source', 'unknown')}
Query: {evidence.get('query', 'N/A')}
Result: {json.dumps(evidence.get('raw_result', {}), default=str)}

Interpret this evidence. What does it tell us about each hypothesis?"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        return await self.chat_json(messages)

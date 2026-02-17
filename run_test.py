#!/usr/bin/env python3
"""
Test Runner for AI Operations Monitor.

Runs the full workflow using mock connectors and LLM.
No real external services needed!

Usage:
    python run_test.py
"""

import asyncio
import logging
import os
from pathlib import Path

# Load .env file
from dotenv import load_dotenv
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("test_runner")


async def run_test():
    """Run the full workflow with mocks."""
    logger.info("=" * 60)
    logger.info("AI Operations Monitor - Test Run")
    logger.info("=" * 60)

    # Import after setting up logging
    from ai_ops.core.use_case_loader import load_use_case
    from ai_ops.connectors.mock import MockMongoDBConnector
    from ai_ops.llm.mock_client import MockLLMClient
    from ai_ops.llm.client import LLMClient
    from ai_ops.workflow.graph import IncidentWorkflow

    # Check if we should use real LLM
    use_mock_llm = os.getenv("USE_MOCK_LLM", "true").lower() == "true"

    # Load the User Group use case
    use_case_path = Path(__file__).parent / "config" / "use_cases" / "uc001_usergroup.yaml"

    if not use_case_path.exists():
        logger.error(f"Use case file not found: {use_case_path}")
        logger.info("Creating a test use case...")
        use_case_path.parent.mkdir(parents=True, exist_ok=True)

        # Create minimal test use case
        test_yaml = """
id: UC001_TEST
name: Test Access Group Use Case
description: Tests detection of missing access groups

schedule:
  type: interval
  every: 5m

detection:
  collection: entitlements
  query:
    - field: userProductInfo.productGroupId
      operator: is_empty
      value: true
    - field: created_at
      operator: older_than_minutes
      value: 30
  sla_minutes: 30
  extract:
    order_id: orderInfo.orderId
    product_group_id: userProductInfo.productGroupId
    status: status

investigation:
  parallel: true
  sources:
    - name: service_logs
      type: splunk
      query: "index=orders order_id={order_id} level=ERROR"
      time_range: "-1h"
      look_for:
        - pattern: "consumer"
          severity: high
        - pattern: "timeout"
          severity: medium
    - name: kafka_consumer
      type: kafka
      action: check_consumer_lag
      topic: order-events
      consumer_group: order-processor-group

diagnosis:
  context: "Order processing system where entitlements need access groups assigned"
  categories:
    - id: KAFKA_CONSUMER_DOWN
      description: Kafka consumer is down or lagging
      indicators:
        - consumer lag > 1000
        - consumer group empty
        - rebalancing
      auto_remediable: true
    - id: SERVICE_TIMEOUT
      description: Downstream service timeout
      indicators:
        - timeout in logs
        - connection refused
      auto_remediable: true
    - id: DATA_VALIDATION_ERROR
      description: Data validation failed
      indicators:
        - validation error in logs
        - missing required field
      auto_remediable: false

remediation:
  KAFKA_CONSUMER_DOWN:
    action: restart_pod
    params:
      deployment: order-processor
      namespace: default
    verify_after: 60
  SERVICE_TIMEOUT:
    action: restart_pod
    params:
      deployment: order-processor
      namespace: default
    verify_after: 60

verification:
  collection: entitlements
  find_by:
    orderInfo.orderId: order_id
  success_condition:
    - field: userProductInfo.productGroupId
      operator: ne
      value: null
  timeout: 300
  retry_interval: 30
"""
        with open(use_case_path, "w") as f:
            f.write(test_yaml)

    logger.info(f"Loading use case from: {use_case_path}")
    use_case = load_use_case(use_case_path)
    logger.info(f"Use case loaded: {use_case.name}")

    # Create mock connectors
    logger.info("Initializing mock connectors...")
    mongo = MockMongoDBConnector()
    await mongo.connect()

    # Use real or mock LLM based on environment
    if use_mock_llm:
        logger.info("Using Mock LLM Client")
        llm = MockLLMClient()
    else:
        logger.info(f"Using Real LLM Client: {os.getenv('LLM_MODEL', 'unknown')}")
        llm = LLMClient()

    # Create workflow
    logger.info("Building workflow...")
    workflow = IncidentWorkflow(use_case, llm, mongo)

    # Run detection
    logger.info("")
    logger.info("=" * 60)
    logger.info("Starting Detection...")
    logger.info("=" * 60)

    incident_count = 0

    async for final_state in workflow.detect_and_process():
        incident_count += 1

        logger.info("")
        logger.info("-" * 40)
        logger.info(f"INCIDENT: {final_state.get('incident_id')}")
        logger.info("-" * 40)
        logger.info(f"  Entity ID: {final_state.get('entity_id')}")
        logger.info(f"  Status: {final_state.get('status')}")
        logger.info(f"  Outcome: {final_state.get('outcome', 'N/A')}")

        # Show diagnosis
        diagnosis = final_state.get("diagnosis")
        if diagnosis:
            logger.info("")
            logger.info("  DIAGNOSIS:")
            logger.info(f"    Category: {diagnosis.get('category')}")
            logger.info(f"    Confidence: {diagnosis.get('confidence', 0):.0%}")
            logger.info(f"    Auto-remediable: {diagnosis.get('is_auto_remediable')}")

            if diagnosis.get("reflection_changed_diagnosis"):
                logger.info("    * Reflection changed the diagnosis!")

        # Show hypotheses
        hypotheses = final_state.get("hypotheses", [])
        if hypotheses:
            logger.info("")
            logger.info("  HYPOTHESES:")
            for h in sorted(hypotheses, key=lambda x: x["posterior_probability"], reverse=True):
                logger.info(f"    - {h['category']}: {h['posterior_probability']:.0%}")

        # Show evidence
        evidence = final_state.get("evidence", [])
        if evidence:
            logger.info("")
            logger.info(f"  EVIDENCE COLLECTED: {len(evidence)} pieces")
            for e in evidence:
                status = "OK" if e["success"] else "FAIL"
                logger.info(f"    [{status}] {e['source_name']} ({e['source']})")

        # Show action result
        action_result = final_state.get("action_result")
        if action_result:
            logger.info("")
            logger.info("  ACTION:")
            logger.info(f"    Type: {action_result.get('action_type')}")
            logger.info(f"    Success: {action_result.get('success')}")
            logger.info(f"    Target: {action_result.get('target')}")

        # Show verification
        verification = final_state.get("verification_result")
        if verification:
            logger.info("")
            logger.info("  VERIFICATION:")
            logger.info(f"    Verified: {verification.get('verified')}")
            logger.info(f"    Attempts: {verification.get('attempts')}")

        # Show lessons learned
        lessons = final_state.get("lessons_learned", [])
        if lessons:
            logger.info("")
            logger.info("  LESSONS LEARNED:")
            for lesson in lessons:
                logger.info(f"    - {lesson}")

        # Show messages
        messages = final_state.get("messages", [])
        if messages:
            logger.info("")
            logger.info("  WORKFLOW LOG:")
            for msg in messages[-5:]:  # Last 5 messages
                logger.info(f"    [{msg.get('agent')}] {msg.get('content')}")

    logger.info("")
    logger.info("=" * 60)
    logger.info(f"Test complete. Processed {incident_count} incident(s).")
    logger.info("=" * 60)

    await mongo.disconnect()


if __name__ == "__main__":
    asyncio.run(run_test())

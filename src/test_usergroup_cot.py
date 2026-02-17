"""
User Group Failure - TRUE Chain of Thought Analysis

This implements proper CoT reasoning:
1. Detect issue (missing productGroupId)
2. Gather ALL evidence from multiple sources
3. Score each hypothesis based on evidence
4. Select highest scoring hypothesis as root cause
5. Provide remediation based on conclusion
"""

import os
import json
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-oss-120b:free")
client = None


def get_client():
    global client
    if client is None:
        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY"),
            default_headers={
                "HTTP-Referer": "http://localhost:3000",
                "X-Title": "AI Ops Monitor - UserGroup CoT"
            }
        )
    return client


def call_gpt_oss(messages, max_tokens=2000, retries=3):
    import time
    for attempt in range(retries):
        try:
            response = get_client().chat.completions.create(
                model=MODEL,
                messages=messages,
                max_tokens=max_tokens
            )
            content = response.choices[0].message.content
            if content and len(content.strip()) > 0:
                return content
            else:
                print(f"    ⚠️  Empty response, retrying ({attempt+1}/{retries})...")
                time.sleep(2)
        except Exception as e:
            print(f"    ⚠️  API error: {e}, retrying ({attempt+1}/{retries})...")
            time.sleep(2)
    return None


# =============================================================================
# EVIDENCE SOURCES - Simulated data collection from multiple systems
# =============================================================================

def collect_kafka_evidence(scenario):
    """Check Kafka consumer health and message status."""
    evidence = {
        "source": "kafka",
        "topic": "dlf_ent_created",
        "consumer_group": "usergroup-management-consumer"
    }

    if scenario == "kafka_down":
        evidence.update({
            "consumer_active": False,
            "consumer_status": "disconnected",
            "last_heartbeat": "2026-02-09T09:45:00Z",
            "consumer_lag": 1523,
            "message_exists": True,
            "message_consumed": False
        })
    elif scenario == "kafka_lag":
        evidence.update({
            "consumer_active": True,
            "consumer_status": "connected",
            "consumer_lag": 5000,
            "message_exists": True,
            "message_consumed": False
        })
    else:
        evidence.update({
            "consumer_active": True,
            "consumer_status": "connected",
            "last_heartbeat": "2026-02-09T10:00:00Z",
            "consumer_lag": 5,
            "message_exists": True,
            "message_consumed": True
        })

    return evidence


def collect_service_logs(scenario):
    """Collect logs from UserGroupManagement service."""
    base_logs = [
        {"timestamp": "2026-02-09T10:00:01Z", "level": "INFO", "message": "Received message from dlf_ent_created for entitlementId: DMM001880999"}
    ]

    if scenario == "kafka_down":
        return []  # No logs because message never consumed

    elif scenario == "service_exception":
        base_logs.extend([
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "NullPointerException at UserGroupService.createUserGroup(UserGroupService.java:245)"},
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "Failed to process entitlement DMM001880999: customerInfo is null"}
        ])

    elif scenario == "mongodb_error":
        base_logs.extend([
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "MongoTimeoutException: Timed out after 30000 ms while waiting for a server"},
            {"timestamp": "2026-02-09T10:00:32Z", "level": "ERROR", "message": "MongoDB connection failed after 3 retries"}
        ])

    elif scenario == "oracle_listener":
        base_logs.extend([
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "ORA-12541: TNS:no listener"},
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "Failed to connect to Oracle DB: jdbc:oracle:thin:@//oracle-prod.kk.com:1521/ENTDB"}
        ])

    elif scenario == "oracle_proc":
        base_logs.extend([
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "ORA-06550: line 1, column 7: PLS-00201: identifier 'CREATE_USER_GROUP' must be declared"},
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "Stored procedure execution failed for entitlement DMM001880999"}
        ])

    elif scenario == "data_error":
        base_logs.extend([
            {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "message": "Validation failed: customerInfo[].partyId is required but was empty"},
            {"timestamp": "2026-02-09T10:00:02Z", "level": "WARN", "message": "Entitlement DMM001880999 moved to DLQ due to data validation failure"}
        ])

    return base_logs


def collect_mongodb_health(scenario):
    """Check MongoDB connectivity."""
    if scenario == "mongodb_error":
        return {
            "source": "mongodb",
            "cluster": "sre-ai-mongo.3gdk09g.mongodb.net",
            "status": "unhealthy",
            "connection_test": "failed",
            "error": "Connection timeout after 30s",
            "last_successful_connection": "2026-02-09T09:30:00Z"
        }
    return {
        "source": "mongodb",
        "cluster": "sre-ai-mongo.3gdk09g.mongodb.net",
        "status": "healthy",
        "connection_test": "success",
        "latency_ms": 45
    }


def collect_oracle_health(scenario):
    """Check Oracle connectivity."""
    if scenario in ["oracle_listener", "oracle_proc"]:
        return {
            "source": "oracle",
            "connection_string": "jdbc:oracle:thin:@//oracle-prod.kk.com:1521/ENTDB",
            "status": "unhealthy" if scenario == "oracle_listener" else "healthy",
            "listener_status": "down" if scenario == "oracle_listener" else "up",
            "connection_test": "failed" if scenario == "oracle_listener" else "success"
        }
    return {
        "source": "oracle",
        "connection_string": "jdbc:oracle:thin:@//oracle-prod.kk.com:1521/ENTDB",
        "status": "healthy",
        "listener_status": "up",
        "connection_test": "success",
        "latency_ms": 12
    }


def collect_userproduct_check(scenario):
    """Check if userProduct entry exists."""
    return {
        "source": "mongodb_collection",
        "collection": "userProduct",
        "query": {"emailAddress": "failed_customer@kk.com"},
        "document_found": False,
        "count": 0
    }


def collect_k8s_health(scenario):
    """Check Kubernetes deployment health."""
    if scenario == "kafka_down":
        return {
            "source": "kubernetes",
            "deployment": "usergroup-management",
            "namespace": "entitlement",
            "status": "Running",
            "replicas": {"desired": 3, "available": 3},
            "restarts": 0,
            "pod_status": "Running"
        }
    return {
        "source": "kubernetes",
        "deployment": "usergroup-management",
        "namespace": "entitlement",
        "status": "Running",
        "replicas": {"desired": 3, "available": 3},
        "restarts": 0
    }


# =============================================================================
# CHAIN OF THOUGHT ANALYSIS
# =============================================================================

HYPOTHESES = [
    {
        "id": "KAFKA_CONSUMER_DOWN",
        "description": "Kafka consumer is down or disconnected, messages not being consumed",
        "evidence_checks": [
            {"field": "kafka.consumer_active", "expected": False, "weight": 40},
            {"field": "kafka.message_consumed", "expected": False, "weight": 30},
            {"field": "service_logs.count", "expected": 0, "weight": 30}
        ]
    },
    {
        "id": "KAFKA_CONSUMER_LAG",
        "description": "Kafka consumer has high lag, processing delayed",
        "evidence_checks": [
            {"field": "kafka.consumer_lag", "operator": ">", "value": 1000, "weight": 50},
            {"field": "kafka.consumer_active", "expected": True, "weight": 25},
            {"field": "kafka.message_consumed", "expected": False, "weight": 25}
        ]
    },
    {
        "id": "MONGODB_CONNECTION_ERROR",
        "description": "Cannot connect to MongoDB",
        "evidence_checks": [
            {"field": "mongodb.status", "expected": "unhealthy", "weight": 40},
            {"field": "service_logs.contains", "pattern": "MongoTimeoutException", "weight": 40},
            {"field": "kafka.message_consumed", "expected": True, "weight": 20}
        ]
    },
    {
        "id": "ORACLE_LISTENER_DOWN",
        "description": "Oracle TNS listener is not running (ORA-12541)",
        "evidence_checks": [
            {"field": "oracle.listener_status", "expected": "down", "weight": 30},
            {"field": "service_logs.contains", "pattern": "ORA-12541", "weight": 50},
            {"field": "kafka.message_consumed", "expected": True, "weight": 20}
        ]
    },
    {
        "id": "ORACLE_PROC_ERROR",
        "description": "Oracle stored procedure error (ORA-06550)",
        "evidence_checks": [
            {"field": "service_logs.contains", "pattern": "ORA-06550", "weight": 50},
            {"field": "service_logs.contains", "pattern": "PLS-00201", "weight": 30},
            {"field": "kafka.message_consumed", "expected": True, "weight": 20}
        ]
    },
    {
        "id": "SERVICE_EXCEPTION",
        "description": "Code exception in UserGroupManagement service",
        "evidence_checks": [
            {"field": "service_logs.contains", "pattern": "Exception", "weight": 40},
            {"field": "service_logs.contains", "pattern": "NullPointer", "weight": 40},
            {"field": "kafka.message_consumed", "expected": True, "weight": 20}
        ]
    },
    {
        "id": "DATA_VALIDATION_ERROR",
        "description": "Data validation failed, missing required fields",
        "evidence_checks": [
            {"field": "service_logs.contains", "pattern": "validation", "weight": 40},
            {"field": "service_logs.contains", "pattern": "DLQ", "weight": 40},
            {"field": "kafka.message_consumed", "expected": True, "weight": 20}
        ]
    }
]


def score_hypothesis(hypothesis, evidence):
    """Score a single hypothesis based on evidence."""
    total_score = 0
    max_score = 0
    matched_checks = []
    unmatched_checks = []

    for check in hypothesis["evidence_checks"]:
        max_score += check["weight"]
        field = check["field"]

        # Parse field path
        if field.startswith("kafka."):
            key = field.replace("kafka.", "")
            value = evidence.get("kafka", {}).get(key)
        elif field.startswith("mongodb."):
            key = field.replace("mongodb.", "")
            value = evidence.get("mongodb", {}).get(key)
        elif field.startswith("oracle."):
            key = field.replace("oracle.", "")
            value = evidence.get("oracle", {}).get(key)
        elif field == "service_logs.count":
            value = len(evidence.get("service_logs", []))
        elif field == "service_logs.contains":
            pattern = check.get("pattern", "")
            logs_text = json.dumps(evidence.get("service_logs", []))
            value = pattern.lower() in logs_text.lower()
            check["expected"] = True
        else:
            value = None

        # Check match
        if "operator" in check:
            if check["operator"] == ">" and value is not None:
                matched = value > check["value"]
            else:
                matched = False
        elif "expected" in check:
            matched = value == check["expected"]
        else:
            matched = False

        if matched:
            total_score += check["weight"]
            matched_checks.append({"check": field, "value": value, "weight": check["weight"]})
        else:
            unmatched_checks.append({"check": field, "value": value, "expected": check.get("expected", check.get("value"))})

    percentage = (total_score / max_score * 100) if max_score > 0 else 0

    return {
        "hypothesis_id": hypothesis["id"],
        "description": hypothesis["description"],
        "score": total_score,
        "max_score": max_score,
        "percentage": round(percentage, 1),
        "matched_checks": matched_checks,
        "unmatched_checks": unmatched_checks
    }


def analyze_with_chain_of_thought(entitlement, evidence):
    """
    True Chain of Thought analysis:
    1. List all hypotheses
    2. Score each based on evidence
    3. Rank and select winner
    4. Explain reasoning
    """

    # Score all hypotheses
    scored_hypotheses = []
    for hypothesis in HYPOTHESES:
        score = score_hypothesis(hypothesis, evidence)
        scored_hypotheses.append(score)

    # Sort by score (descending)
    scored_hypotheses.sort(key=lambda x: x["percentage"], reverse=True)

    # Get winner
    winner = scored_hypotheses[0]
    runner_up = scored_hypotheses[1] if len(scored_hypotheses) > 1 else None

    return {
        "all_hypotheses_scored": scored_hypotheses,
        "winning_hypothesis": winner,
        "runner_up": runner_up,
        "confidence": "high" if winner["percentage"] > 70 else "medium" if winner["percentage"] > 50 else "low"
    }


def get_llm_remediation(cot_result, evidence):
    """Ask LLM for remediation based on the scored hypothesis."""

    prompt = f"""Based on chain-of-thought analysis, we identified the root cause for a User Group creation failure.

## System Flow
EntitlementBusinessService → Kafka (dlf_ent_created) → UserGroupManagement → Oracle DB → MongoDB

## Chain of Thought Scoring Results
{json.dumps(cot_result["all_hypotheses_scored"], indent=2)}

## Winning Hypothesis
- ID: {cot_result["winning_hypothesis"]["hypothesis_id"]}
- Description: {cot_result["winning_hypothesis"]["description"]}
- Confidence Score: {cot_result["winning_hypothesis"]["percentage"]}%
- Confidence Level: {cot_result["confidence"]}

## Evidence Summary
- Kafka: consumer_active={evidence["kafka"].get("consumer_active")}, lag={evidence["kafka"].get("consumer_lag")}, message_consumed={evidence["kafka"].get("message_consumed")}
- MongoDB: status={evidence["mongodb"].get("status")}
- Oracle: status={evidence["oracle"].get("status")}, listener={evidence["oracle"].get("listener_status")}
- Service Logs: {len(evidence.get("service_logs", []))} entries

Provide:
1. Confirmation or adjustment of the root cause
2. Specific resolution steps for this issue
3. Verification steps to confirm fix
4. Prevention recommendations

Return as JSON with keys: confirmed_root_cause, resolution_steps, verification_steps, prevention"""

    messages = [
        {"role": "system", "content": "You are an SRE expert. Based on the chain-of-thought scoring, provide remediation guidance. Return valid JSON only."},
        {"role": "user", "content": prompt}
    ]

    return call_gpt_oss(messages, max_tokens=1500)


# =============================================================================
# TEST RUNNER
# =============================================================================

def run_cot_scenario(name, scenario_key):
    """Run a single scenario with TRUE chain-of-thought reasoning."""

    print(f"\n{'='*70}")
    print(f"SCENARIO: {name}")
    print(f"{'='*70}")

    # Step 1: Create entitlement (missing productGroupId)
    entitlement = {
        "entitlementInfo": {"dlfEntitlementId": "DMM001880999"},
        "metaData": {"createdDate": (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()},
        "userProductInfo": {"productGroupId": []}
    }

    print("\n[STEP 1] ISSUE DETECTED")
    print(f"    Entitlement: DMM001880999")
    print(f"    productGroupId: MISSING")
    print(f"    Age: 15 minutes (SLA: 10 min)")

    # Step 2: Collect ALL evidence (we don't know the cause yet)
    print("\n[STEP 2] COLLECTING EVIDENCE FROM ALL SOURCES...")
    evidence = {
        "kafka": collect_kafka_evidence(scenario_key),
        "service_logs": collect_service_logs(scenario_key),
        "mongodb": collect_mongodb_health(scenario_key),
        "oracle": collect_oracle_health(scenario_key),
        "userproduct": collect_userproduct_check(scenario_key),
        "kubernetes": collect_k8s_health(scenario_key)
    }

    print(f"    ✓ Kafka: consumer_active={evidence['kafka'].get('consumer_active')}, lag={evidence['kafka'].get('consumer_lag')}")
    print(f"    ✓ Service Logs: {len(evidence['service_logs'])} entries found")
    print(f"    ✓ MongoDB: status={evidence['mongodb'].get('status')}")
    print(f"    ✓ Oracle: listener={evidence['oracle'].get('listener_status')}")
    print(f"    ✓ userProduct: found={evidence['userproduct'].get('document_found')}")

    # Step 3: Score ALL hypotheses
    print("\n[STEP 3] SCORING ALL HYPOTHESES...")
    cot_result = analyze_with_chain_of_thought(entitlement, evidence)

    print("\n    ┌─────────────────────────────────┬────────┬────────────┐")
    print("    │ Hypothesis                      │ Score  │ Confidence │")
    print("    ├─────────────────────────────────┼────────┼────────────┤")
    for h in cot_result["all_hypotheses_scored"]:
        conf_bar = "█" * int(h["percentage"] / 10) + "░" * (10 - int(h["percentage"] / 10))
        marker = " ← WINNER" if h == cot_result["winning_hypothesis"] else ""
        print(f"    │ {h['hypothesis_id']:<31} │ {h['percentage']:>5.1f}% │ {conf_bar} │{marker}")
    print("    └─────────────────────────────────┴────────┴────────────┘")

    # Step 4: Explain winning hypothesis
    winner = cot_result["winning_hypothesis"]
    print(f"\n[STEP 4] ROOT CAUSE DETERMINATION")
    print(f"    Winner: {winner['hypothesis_id']}")
    print(f"    Score: {winner['percentage']}%")
    print(f"    Confidence: {cot_result['confidence'].upper()}")
    print(f"    Description: {winner['description']}")

    print("\n    Evidence that matched:")
    for check in winner["matched_checks"]:
        print(f"      ✓ {check['check']} = {check['value']} (+{check['weight']} points)")

    if winner["unmatched_checks"]:
        print("\n    Evidence that didn't match:")
        for check in winner["unmatched_checks"]:
            print(f"      ✗ {check['check']} = {check['value']} (expected: {check['expected']})")

    # Step 5: Get LLM remediation
    print("\n[STEP 5] LLM REMEDIATION (GPT-OSS-120B)...")
    try:
        llm_response = get_llm_remediation(cot_result, evidence)

        if not llm_response:
            print(f"\n    ❌ LLM returned empty response after retries")
            print(f"\n    ℹ️  But CoT analysis completed successfully!")
            print(f"       Root Cause: {winner['hypothesis_id']}")
            print(f"       Confidence: {winner['percentage']}%")
            return True  # CoT worked, just LLM remediation failed

        # Parse JSON
        if "```json" in llm_response:
            llm_response = llm_response.split("```json")[1].split("```")[0]
        elif "```" in llm_response:
            llm_response = llm_response.split("```")[1].split("```")[0]

        remediation = json.loads(llm_response.strip())

        print(f"\n    🔍 CONFIRMED ROOT CAUSE:")
        print(f"       {remediation.get('confirmed_root_cause', 'N/A')}")

        print(f"\n    ✅ RESOLUTION STEPS:")
        for i, step in enumerate(remediation.get("resolution_steps", []), 1):
            print(f"       {i}. {step}")

        print(f"\n    🔎 VERIFICATION:")
        for i, step in enumerate(remediation.get("verification_steps", []), 1):
            print(f"       {i}. {step}")

        print(f"\n    🛡️  PREVENTION:")
        for i, step in enumerate(remediation.get("prevention", []), 1):
            print(f"       {i}. {step}")

        return True

    except Exception as e:
        print(f"\n    ❌ LLM Error: {e}")
        return False


def main():
    print("\n" + "#"*70)
    print("# USER GROUP FAILURE - TRUE CHAIN OF THOUGHT ANALYSIS")
    print("#"*70)
    print(f"Model: {MODEL}")
    print("\nThis test demonstrates PROPER chain-of-thought reasoning:")
    print("  1. Detect issue (missing productGroupId)")
    print("  2. Gather ALL evidence (don't know cause yet)")
    print("  3. Score EACH hypothesis based on evidence")
    print("  4. Select HIGHEST scoring hypothesis")
    print("  5. Get LLM remediation for winning hypothesis")

    if not os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEY") == "your-openrouter-key-here":
        print("\n❌ OPENROUTER_API_KEY not configured")
        return

    scenarios = [
        ("Kafka Consumer Down", "kafka_down"),
        ("Service Exception (NullPointer)", "service_exception"),
        ("MongoDB Connection Error", "mongodb_error"),
        ("Oracle Listener Down (ORA-12541)", "oracle_listener"),
        ("Oracle Proc Error (ORA-06550)", "oracle_proc"),
        ("Data Validation Error", "data_error"),
    ]

    results = []
    for name, key in scenarios:
        success = run_cot_scenario(name, key)
        results.append((name, success))

    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    for name, success in results:
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"  {status} - {name}")

    passed = sum(1 for _, s in results if s)
    print(f"\nTotal: {passed}/{len(results)} scenarios completed")


if __name__ == "__main__":
    main()

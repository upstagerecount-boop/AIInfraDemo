"""
User Group Failure Scenario Test for AI Ops Monitor

Flow: Entitlement Business Service → Kafka (dlf_ent_created) → UserGroupManagement Service
      → Updates entitlement collection (userProductInfo.productGroupId)
      → Creates entry in userProduct collection

Success Criteria:
- productGroupId present in entitlement.userProductInfo within 10 minutes
- Entry exists in userProduct collection

Failure Scenarios:
1. Kafka Consumer Down - No messages being consumed
2. Service Exception - UserGroupManagement service error
3. MongoDB Connection Issue - Can't write to collections
4. Oracle Connection Error (ORA-*) - Backend DB issue
5. Data Error - Invalid/missing data in payload
6. Proc Issue - Stored procedure failure
"""

import os
import json
from datetime import datetime, timedelta
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# OpenRouter API for GPT-OSS-120B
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
                "X-Title": "AI Ops Monitor - UserGroup"
            }
        )
    return client


def call_gpt_oss(messages, max_tokens=1500):
    response = get_client().chat.completions.create(
        model=MODEL,
        messages=messages,
        max_tokens=max_tokens
    )
    return response.choices[0].message.content


# =============================================================================
# DUMMY DATA - Entitlement Collection Documents
# =============================================================================

# Scenario 1: SUCCESS - User Group Created (has productGroupId)
ENTITLEMENT_SUCCESS = {
    "_id": {"$oid": "697a22337bba62e2468d1f86"},
    "metaData": {
        "createdDate": "2026-02-09T08:50:26.938685",
        "createdBy": "Sales",
        "lastUpdatedDate": "2026-02-09T08:55:30.123456"
    },
    "entitlementInfo": {
        "dlfEntitlementId": "DMM001880682",
        "email": "customer@kk.com",
        "entType": "CSG",
        "cirrusEntitlementId": "1880682",
        "isNewCo": "Y"
    },
    "orderInfo": {
        "fulfillmentId": "202628018",
        "orderDate": "2026-02-09T01:45:16",
        "dpID": "202628018",
        "orderProfile": "CSG"
    },
    "productInfo": {
        "itemNumber": "J4TNWP",
        "productName": "McAfee Business Protection 30-day Trial",
        "keyFulfillmentType": "CIRRUS_CLIENT"
    },
    "downloadInfo": {
        "externalPkgId": "206364",
        "statusCode": "0",
        "statusDesc": "PendingDownload"
    },
    "userProductInfo": {
        "userProductRefId": ["UP-12345"],
        "productGroupId": ["306380"]  # SUCCESS: productGroupId present
    }
}

# Scenario 2: FAILURE - User Group NOT Created (missing productGroupId after 10+ min)
ENTITLEMENT_USERGROUP_MISSING = {
    "_id": {"$oid": "697b33448cca73f3579e2g97"},
    "metaData": {
        "createdDate": (datetime.utcnow() - timedelta(minutes=15)).isoformat(),
        "createdBy": "Sales",
        "lastUpdatedDate": (datetime.utcnow() - timedelta(minutes=15)).isoformat()
    },
    "entitlementInfo": {
        "dlfEntitlementId": "DMM001880999",
        "email": "failed_customer@kk.com",
        "entType": "CSG",
        "cirrusEntitlementId": "1880999",
        "isNewCo": "Y"
    },
    "orderInfo": {
        "fulfillmentId": "202628099",
        "orderDate": "2026-02-09T01:45:16",
        "dpID": "202628099",
        "orderProfile": "CSG"
    },
    "productInfo": {
        "itemNumber": "J4TNWP",
        "productName": "McAfee Business Protection 30-day Trial",
        "keyFulfillmentType": "CIRRUS_CLIENT"
    },
    "downloadInfo": {
        "externalPkgId": "206365",
        "statusCode": "0",
        "statusDesc": "PendingDownload"
    },
    "userProductInfo": {
        "userProductRefId": [],
        "productGroupId": []  # FAILURE: Empty - User Group not created
    }
}

# =============================================================================
# DUMMY DATA - UserProduct Collection Documents
# =============================================================================

USERPRODUCT_SUCCESS = {
    "_id": {"$oid": "62cbeb008203ee28905086b4"},
    "emailAddress": "customer@kk.com",
    "userGroupId": "264901",
    "roleId": "1",
    "roleName": "SuperAdmin",
    "userGroupName": "DefaultUserGroup-520000259933-11-C",
    "productGroupId": "306380",
    "productGroupName": "DefaultProductGroup-520000259933-11-C",
    "entAccountId": "348197",
    "isDefault": "Y",
    "accountGroupId": "318390",
    "insertedDate": "2026-02-09T09:18:56.164+00:00",
    "isDeleted": "N"
}

# =============================================================================
# DUMMY DATA - Error Logs for Different Failure Scenarios
# =============================================================================

ERROR_LOGS = {
    "kafka_consumer_down": [
        {"timestamp": "2026-02-09T10:00:01Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Kafka consumer disconnected from broker ckfnlpc1svcb01.amer.kk.com:9093"},
        {"timestamp": "2026-02-09T10:00:05Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Failed to poll messages from topic dlf_ent_created: org.apache.kafka.common.errors.DisconnectException"},
        {"timestamp": "2026-02-09T10:00:10Z", "level": "WARN", "service": "UserGroupManagement", "message": "Attempting to reconnect to Kafka broker..."},
        {"timestamp": "2026-02-09T10:00:15Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Kafka consumer reconnection failed after 3 attempts"},
        {"timestamp": "2026-02-09T10:05:00Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Consumer lag increasing on topic dlf_ent_created, partition 0: lag=1523"}
    ],

    "service_exception": [
        {"timestamp": "2026-02-09T10:00:01Z", "level": "INFO", "service": "UserGroupManagement", "message": "Received message from dlf_ent_created for entitlementId: DMM001880999"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "NullPointerException at UserGroupService.createUserGroup(UserGroupService.java:245)"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Stack trace: java.lang.NullPointerException: Cannot invoke method getEmail() on null object"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Failed to process entitlement DMM001880999: customerInfo is null"}
    ],

    "mongodb_connection": [
        {"timestamp": "2026-02-09T10:00:01Z", "level": "INFO", "service": "UserGroupManagement", "message": "Processing entitlement DMM001880999 for user group creation"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "MongoTimeoutException: Timed out after 30000 ms while waiting for a server"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Failed to connect to MongoDB cluster: sre-ai-mongo.3gdk09g.mongodb.net"},
        {"timestamp": "2026-02-09T10:00:05Z", "level": "WARN", "service": "UserGroupManagement", "message": "Retrying MongoDB connection (attempt 1/3)"},
        {"timestamp": "2026-02-09T10:00:35Z", "level": "ERROR", "service": "UserGroupManagement", "message": "MongoDB connection failed after 3 retries. Entitlement DMM001880999 not processed."}
    ],

    "oracle_connection": [
        {"timestamp": "2026-02-09T10:00:01Z", "level": "INFO", "service": "UserGroupManagement", "message": "Creating user group for entitlement DMM001880999"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "ORA-12541: TNS:no listener"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Failed to connect to Oracle DB: jdbc:oracle:thin:@//oracle-prod.kk.com:1521/ENTDB"},
        {"timestamp": "2026-02-09T10:00:05Z", "level": "ERROR", "service": "UserGroupManagement", "message": "ORA-03114: not connected to ORACLE"},
        {"timestamp": "2026-02-09T10:00:10Z", "level": "ERROR", "service": "UserGroupManagement", "message": "User group creation failed for DMM001880999: Oracle connection unavailable"}
    ],

    "oracle_proc_error": [
        {"timestamp": "2026-02-09T10:00:01Z", "level": "INFO", "service": "UserGroupManagement", "message": "Calling stored procedure CREATE_USER_GROUP for entitlement DMM001880999"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "ORA-06550: line 1, column 7: PLS-00201: identifier 'CREATE_USER_GROUP' must be declared"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "ORA-06512: at line 1"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Stored procedure execution failed for entitlement DMM001880999"}
    ],

    "data_error": [
        {"timestamp": "2026-02-09T10:00:01Z", "level": "INFO", "service": "UserGroupManagement", "message": "Received message from dlf_ent_created for entitlementId: DMM001880999"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Validation failed: customerInfo[].partyId is required but was empty"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "ERROR", "service": "UserGroupManagement", "message": "Data validation error: Missing required field 'soldTo.partySiteId' for entitlement DMM001880999"},
        {"timestamp": "2026-02-09T10:00:02Z", "level": "WARN", "service": "UserGroupManagement", "message": "Entitlement DMM001880999 moved to DLQ due to data validation failure"}
    ]
}

# =============================================================================
# KAFKA MESSAGE SAMPLES
# =============================================================================

KAFKA_MESSAGE_SUCCESS = {
    "topic": "dlf_ent_created",
    "partition": 0,
    "offset": 123456,
    "timestamp": "2026-02-09T10:00:00Z",
    "key": "DMM001880682",
    "value": {
        "entitlementId": "DMM001880682",
        "cirrusEntitlementId": "1880682",
        "fulfillmentId": "202628018",
        "email": "customer@kk.com",
        "partyId": "P117754207148",
        "partySiteId": "S10841373234",
        "buId": "103721"
    }
}

# =============================================================================
# AI ANALYSIS FUNCTIONS
# =============================================================================

def analyze_usergroup_failure(entitlement_doc, logs, kafka_status=None):
    """
    Use GPT-OSS to analyze user group failure with chain of thought reasoning.
    """

    # Build evidence
    evidence = {
        "entitlement": {
            "id": entitlement_doc.get("entitlementInfo", {}).get("dlfEntitlementId"),
            "created_at": entitlement_doc.get("metaData", {}).get("createdDate"),
            "userProductInfo": entitlement_doc.get("userProductInfo", {}),
            "has_productGroupId": bool(entitlement_doc.get("userProductInfo", {}).get("productGroupId", []))
        },
        "logs": logs,
        "kafka_status": kafka_status
    }

    prompt = f"""You are an SRE expert analyzing a User Group creation failure in kk's entitlement system.

## System Flow
1. Entitlement Business Service creates entitlement
2. Kafka message sent to topic 'dlf_ent_created'
3. UserGroupManagement Service consumes message
4. User Group created in Oracle DB
5. Updates MongoDB: entitlement.userProductInfo.productGroupId
6. Creates entry in userProduct collection

## Success Criteria
- productGroupId should be present within 10 minutes of entitlement creation
- Entry should exist in userProduct collection

## Evidence Collected
{json.dumps(evidence, indent=2, default=str)}

## Task
Perform chain-of-thought analysis:

1. **Evidence Analysis**: What does each piece of evidence tell us?
2. **Timeline Reconstruction**: What happened and when?
3. **Root Cause Identification**: What is the most likely root cause?
4. **Impact Assessment**: What is affected?
5. **Resolution Steps**: Specific steps to fix this issue

Return as JSON with keys:
- chain_of_thought (array of reasoning steps)
- root_cause
- severity (low/medium/high/critical)
- impact
- resolution_steps (array)
- prevention_recommendations (array)
"""

    messages = [
        {"role": "system", "content": "You are an expert SRE analyzing production incidents. Use chain-of-thought reasoning to identify root cause and resolution. Return valid JSON only."},
        {"role": "user", "content": prompt}
    ]

    return call_gpt_oss(messages, max_tokens=2000)


def detect_usergroup_issue(entitlement_doc):
    """Check if entitlement has user group issue (missing productGroupId after 10 min)."""

    created_date_str = entitlement_doc.get("metaData", {}).get("createdDate", "")
    user_product_info = entitlement_doc.get("userProductInfo", {})
    product_group_ids = user_product_info.get("productGroupId", [])

    # Check if productGroupId is missing/empty
    has_product_group = bool(product_group_ids and len(product_group_ids) > 0)

    if not has_product_group:
        # Parse creation date
        try:
            if "." in created_date_str:
                created_date = datetime.fromisoformat(created_date_str.split(".")[0])
            else:
                created_date = datetime.fromisoformat(created_date_str.replace("Z", ""))
        except:
            created_date = datetime.utcnow() - timedelta(minutes=20)

        age_minutes = (datetime.utcnow() - created_date).total_seconds() / 60

        if age_minutes > 10:
            return {
                "has_issue": True,
                "issue_type": "USERGROUP_NOT_CREATED",
                "entitlement_id": entitlement_doc.get("entitlementInfo", {}).get("dlfEntitlementId"),
                "age_minutes": round(age_minutes, 2),
                "threshold_minutes": 10
            }

    return {"has_issue": False}


# =============================================================================
# TEST SCENARIOS
# =============================================================================

def run_scenario(name, entitlement, logs, kafka_status=None):
    """Run a single test scenario."""
    print(f"\n{'='*70}")
    print(f"SCENARIO: {name}")
    print(f"{'='*70}")

    # Step 1: Detect issue
    print("\n[1] DETECTING ISSUE...")
    issue = detect_usergroup_issue(entitlement)
    print(f"    Issue Detected: {issue['has_issue']}")
    if issue['has_issue']:
        print(f"    Entitlement ID: {issue['entitlement_id']}")
        print(f"    Age: {issue['age_minutes']} minutes (threshold: {issue['threshold_minutes']})")

    # Step 2: Collect evidence
    print("\n[2] COLLECTING EVIDENCE...")
    print(f"    Logs collected: {len(logs)} entries")
    print(f"    Kafka status: {kafka_status or 'Not checked'}")

    # Step 3: AI Analysis
    print("\n[3] AI ANALYSIS (GPT-OSS-120B)...")
    try:
        result = analyze_usergroup_failure(entitlement, logs, kafka_status)

        # Parse JSON
        if "```json" in result:
            result = result.split("```json")[1].split("```")[0]
        elif "```" in result:
            result = result.split("```")[1].split("```")[0]

        parsed = json.loads(result.strip())

        print("\n[4] ANALYSIS RESULT:")
        print("-" * 50)

        # Chain of thought
        print("\n📋 CHAIN OF THOUGHT:")
        for i, step in enumerate(parsed.get("chain_of_thought", []), 1):
            print(f"   {i}. {step}")

        # Root cause
        print(f"\n🔍 ROOT CAUSE: {parsed.get('root_cause', 'Unknown')}")
        print(f"⚠️  SEVERITY: {parsed.get('severity', 'Unknown').upper()}")
        print(f"💥 IMPACT: {parsed.get('impact', 'Unknown')}")

        # Resolution
        print("\n✅ RESOLUTION STEPS:")
        for i, step in enumerate(parsed.get("resolution_steps", []), 1):
            print(f"   {i}. {step}")

        # Prevention
        print("\n🛡️  PREVENTION:")
        for i, rec in enumerate(parsed.get("prevention_recommendations", []), 1):
            print(f"   {i}. {rec}")

        return True

    except Exception as e:
        print(f"\n❌ Analysis Error: {e}")
        return False


def main():
    print("\n" + "#"*70)
    print("# AI OPS MONITOR - USER GROUP FAILURE SCENARIO TEST")
    print("#"*70)
    print(f"Model: {MODEL}")
    print(f"Kafka Topic: dlf_ent_created")
    print(f"Collections: entitlement, userProduct")

    # Check API key
    if not os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEY") == "your-openrouter-key-here":
        print("\n❌ OPENROUTER_API_KEY not configured in .env")
        return

    results = []

    # Run all scenarios
    scenarios = [
        ("Kafka Consumer Down", ENTITLEMENT_USERGROUP_MISSING, ERROR_LOGS["kafka_consumer_down"], "Consumer disconnected"),
        ("Service Exception (NullPointer)", ENTITLEMENT_USERGROUP_MISSING, ERROR_LOGS["service_exception"], "Consumer active"),
        ("MongoDB Connection Failure", ENTITLEMENT_USERGROUP_MISSING, ERROR_LOGS["mongodb_connection"], "Consumer active"),
        ("Oracle Connection Error (ORA-12541)", ENTITLEMENT_USERGROUP_MISSING, ERROR_LOGS["oracle_connection"], "Consumer active"),
        ("Oracle Proc Error (ORA-06550)", ENTITLEMENT_USERGROUP_MISSING, ERROR_LOGS["oracle_proc_error"], "Consumer active"),
        ("Data Validation Error", ENTITLEMENT_USERGROUP_MISSING, ERROR_LOGS["data_error"], "Consumer active"),
    ]

    for name, entitlement, logs, kafka_status in scenarios:
        success = run_scenario(name, entitlement, logs, kafka_status)
        results.append((name, success))

    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    for name, success in results:
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"  {status} - {name}")

    passed = sum(1 for _, s in results if s)
    print(f"\nTotal: {passed}/{len(results)} scenarios analyzed successfully")


if __name__ == "__main__":
    main()

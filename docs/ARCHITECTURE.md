# AI Operations Monitor (AIOS) - Architecture Overview

## Executive Summary

AIOS is an **autonomous incident detection and remediation system** that uses LLM-powered reasoning to:
- Detect production issues before customers notice
- Investigate root causes automatically
- Remediate known issues without human intervention
- Learn from outcomes to improve future responses

**Key Value Proposition**: Reduce MTTR (Mean Time To Resolution) from hours to minutes by automating the entire incident lifecycle.

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                            AI OPERATIONS MONITOR (AIOS)                         │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                 │
│  ┌──────────────┐    ┌──────────────────────────────────────────────────────┐  │
│  │              │    │              LANGGRAPH WORKFLOW ENGINE               │  │
│  │   SCHEDULER  │───▶│                                                      │  │
│  │              │    │   ┌────────┐   ┌─────────────┐   ┌───────────┐      │  │
│  │  • APScheduler    │   │DETECTOR│──▶│INVESTIGATOR │──▶│ DIAGNOSER │      │  │
│  │  • Cron/Interval  │   └────────┘   └─────────────┘   └─────┬─────┘      │  │
│  │  • Per Use Case   │                                        │            │  │
│  │              │    │                    ┌───────────────────┘            │  │
│  └──────────────┘    │                    ▼                                │  │
│                      │   ┌────────┐   ┌────────┐   ┌────────┐             │  │
│                      │   │LEARNER │◀──│VERIFIER│◀──│EXECUTOR│             │  │
│                      │   └────────┘   └────────┘   └────────┘             │  │
│                      │                                                      │  │
│                      └──────────────────────────────────────────────────────┘  │
│                                           │                                    │
│                                           ▼                                    │
│  ┌──────────────────────────────────────────────────────────────────────────┐  │
│  │                           LLM CLIENT (OpenAI Compatible)                 │  │
│  │                                                                          │  │
│  │   • Chain-of-Thought Reasoning    • Bayesian Hypothesis Updates         │  │
│  │   • Reflection & Self-Critique    • Confidence Scoring                  │  │
│  │   • Evidence Interpretation       • Pattern Recognition                 │  │
│  │                                                                          │  │
│  └──────────────────────────────────────────────────────────────────────────┘  │
│                                           │                                    │
└───────────────────────────────────────────┼────────────────────────────────────┘
                                            │
        ┌───────────────────────────────────┼───────────────────────────────────┐
        │                                   │                                   │
        ▼                                   ▼                                   ▼
┌───────────────┐                  ┌───────────────┐                  ┌───────────────┐
│   MongoDB     │                  │    Splunk     │                  │  Kubernetes   │
│               │                  │               │                  │               │
│ • Source Data │                  │ • App Logs    │                  │ • Deployments │
│ • Incidents   │                  │ • Metrics     │                  │ • Pod Health  │
│ • Patterns    │                  │ • Traces      │                  │ • Scaling     │
│ • Outcomes    │                  │               │                  │               │
└───────────────┘                  └───────────────┘                  └───────────────┘
        │                                   │                                   │
        └───────────────────────────────────┼───────────────────────────────────┘
                                            │
                                            ▼
                                   ┌───────────────┐
                                   │    Kafka      │
                                   │               │
                                   │ • Messages    │
                                   │ • Consumer    │
                                   │   Health      │
                                   └───────────────┘
```

---

## Workflow Pipeline

```
                                INCIDENT LIFECYCLE
═══════════════════════════════════════════════════════════════════════════════

  ┌─────────────────────────────────────────────────────────────────────────┐
  │                           PHASE 1: DETECT                               │
  │                                                                         │
  │   Scheduler Triggers ──▶ MongoDB Query ──▶ Find SLA Violations         │
  │                                                                         │
  │   Example: Find orders > 30 min old with missing access groups          │
  └───────────────────────────────────┬─────────────────────────────────────┘
                                      │
                                      ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                         PHASE 2: INVESTIGATE                            │
  │                                                                         │
  │   ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐       │
  │   │   Splunk   │  │   Kafka    │  │    K8s     │  │  MongoDB   │       │
  │   │   Logs     │  │  Messages  │  │   Pods     │  │  Failures  │       │
  │   └─────┬──────┘  └─────┬──────┘  └─────┬──────┘  └─────┬──────┘       │
  │         │               │               │               │              │
  │         └───────────────┴───────────────┴───────────────┘              │
  │                                 │                                       │
  │                                 ▼                                       │
  │                    ┌───────────────────────┐                           │
  │                    │   EVIDENCE COLLECTED  │                           │
  │                    │   + LLM Interprets    │                           │
  │                    │   + Bayesian Updates  │                           │
  │                    └───────────────────────┘                           │
  └───────────────────────────────────┬─────────────────────────────────────┘
                                      │
                                      ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                          PHASE 3: DIAGNOSE                              │
  │                                                                         │
  │              ┌─────────────────────────────────────┐                    │
  │              │     LLM CHAIN-OF-THOUGHT + REFLECT │                    │
  │              │                                     │                    │
  │              │   1. Analyze all hypotheses         │                    │
  │              │   2. Reason through evidence        │                    │
  │              │   3. Self-critique conclusion       │                    │
  │              │   4. Calculate confidence score     │                    │
  │              └─────────────────────────────────────┘                    │
  │                                                                         │
  │   ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐        │
  │   │ Confidence ≥85% │  │ Confidence 60%+ │  │ Confidence <60% │        │
  │   │ + Auto-Remediable  │ Suggest Action  │  │    ESCALATE     │        │
  │   │   AUTO-EXECUTE  │  │ AWAIT APPROVAL  │  │   to Human      │        │
  │   └────────┬────────┘  └────────┬────────┘  └────────┬────────┘        │
  │            │                    │                    │                 │
  └────────────┼────────────────────┼────────────────────┼─────────────────┘
               │                    │                    │
               ▼                    ▼                    ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                          PHASE 4: EXECUTE                               │
  │                                                                         │
  │   ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐     │
  │   │ Restart Service  │  │  Trigger API     │  │  Scale Resources │     │
  │   │                  │  │                  │  │                  │     │
  │   │ kubectl rollout  │  │ POST /api/retry  │  │ kubectl scale    │     │
  │   │ restart deploy   │  │ {order_id: ...}  │  │ --replicas=N     │     │
  │   └──────────────────┘  └──────────────────┘  └──────────────────┘     │
  └───────────────────────────────────┬─────────────────────────────────────┘
                                      │
                                      ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                          PHASE 5: VERIFY                                │
  │                                                                         │
  │   Poll MongoDB ──▶ Check if productGroupId now populated               │
  │                                                                         │
  │   Retry every 30s for up to 5 minutes                                  │
  │                                                                         │
  │   ┌─────────────┐                        ┌─────────────┐               │
  │   │   SUCCESS   │                        │   FAILED    │               │
  │   │  Continue   │                        │  Escalate   │               │
  │   └──────┬──────┘                        └──────┬──────┘               │
  │          │                                      │                      │
  └──────────┼──────────────────────────────────────┼──────────────────────┘
             │                                      │
             ▼                                      ▼
  ┌─────────────────────────────────────────────────────────────────────────┐
  │                           PHASE 6: LEARN                                │
  │                                                                         │
  │   ┌────────────────────────────────────────────────────────────────┐   │
  │   │                     Pattern Database                            │   │
  │   │                                                                 │   │
  │   │  • Store incident embedding (for similarity search)            │   │
  │   │  • Record: symptoms → diagnosis → action → outcome             │   │
  │   │  • Update success rates per category                           │   │
  │   │  • Feed into future confidence calculations                    │   │
  │   └────────────────────────────────────────────────────────────────┘   │
  │                                                                         │
  └─────────────────────────────────────────────────────────────────────────┘
```

---

## Agent Responsibilities

| Agent | Purpose | Inputs | Outputs |
|-------|---------|--------|---------|
| **Detector** | Find production anomalies | MongoDB query (configured per use case) | List of entities with issues |
| **Investigator** | Gather evidence from multiple sources | Entity data, investigation config | Evidence array, hypotheses with probabilities |
| **Diagnoser** | Determine root cause | Hypotheses, evidence | Diagnosis with confidence score |
| **Executor** | Perform remediation | Diagnosis, action config | Action result (success/failure) |
| **Verifier** | Confirm fix worked | Expected state, timeout config | Verification result |
| **Learner** | Extract patterns for future | Full incident record | Stored pattern, updated model |

---

## Confidence Calculation

```
                    CONFIDENCE SCORING MODEL
    ═══════════════════════════════════════════════════════

    ┌──────────────────────────────────────────────────────┐
    │                                                      │
    │   Final Confidence = Weighted Average of:            │
    │                                                      │
    │   ┌────────────────────┬────────────┬────────────┐  │
    │   │      Factor        │   Weight   │   Source   │  │
    │   ├────────────────────┼────────────┼────────────┤  │
    │   │ LLM Confidence     │    30%     │ GPT output │  │
    │   │ Historical Success │    40%     │ DB records │  │
    │   │ Evidence Strength  │    20%     │ Bayesian   │  │
    │   │ Pattern Frequency  │    10%     │ Embeddings │  │
    │   └────────────────────┴────────────┴────────────┘  │
    │                                                      │
    └──────────────────────────────────────────────────────┘

    Decision Thresholds:
    ─────────────────────
    ≥ 85%  →  Auto-remediate (if category allows)
    60-84% →  Suggest action, await human approval
    < 60%  →  Escalate immediately to human
```

---

## Use Case Configuration (YAML)

Each monitored scenario is defined in a YAML file:

```yaml
# config/use_cases/uc001_access_group.yaml

id: UC001_ACCESS_GROUP
name: "Access Group Creation Monitor"

schedule:
  type: interval
  every: 5m                    # Run every 5 minutes

detection:
  collection: "entitlements"   # MongoDB collection to scan
  query:
    - field: "metaData.createdDate"
      operator: "lt"
      value: "${now - 30m}"    # Older than 30 min
    - field: "userProductInfo.productGroupId"
      operator: "is_empty"     # Missing expected field

investigation:
  sources:                     # Where to look for evidence
    - name: "service_logs"
      type: "splunk"
    - name: "kafka_consumer"
      type: "kafka"
    - name: "service_health"
      type: "kubernetes"

diagnosis:
  categories:                  # Known issue types
    - id: "KAFKA_CONSUMER_DOWN"
      indicators: [...]
      auto_remediable: true
    - id: "SERVICE_EXCEPTION"
      indicators: [...]
      auto_remediable: false   # Requires dev attention

remediation:
  KAFKA_CONSUMER_DOWN:
    action: "restart_deployment"
    verify_after: 120

verification:
  success_condition:
    - field: "productGroupId"
      operator: "is_not_empty"
```

---

## Data Flow Diagram

```
                              DATA FLOW
═══════════════════════════════════════════════════════════════════

    External Systems                    AIOS                    Storage
    ────────────────                    ────                    ───────

    ┌─────────────┐                                        ┌─────────────┐
    │   MongoDB   │─────── Query for anomalies ──────────▶│  Incidents  │
    │  (Source)   │                                        │  Collection │
    └─────────────┘                                        └─────────────┘
           │                                                      │
           │                    ┌─────────────┐                   │
           └──── Entity Data ──▶│  DETECTOR   │◀── Existing? ────┘
                                └──────┬──────┘
                                       │
                                       ▼ Creates incident
                                ┌─────────────┐
    ┌─────────────┐             │             │
    │   Splunk    │──── Logs ──▶│ INVESTIGATOR│
    └─────────────┘             │             │
    ┌─────────────┐             │             │            ┌─────────────┐
    │   Kafka     │── Status ──▶│             │── Save ───▶│  Evidence   │
    └─────────────┘             │             │            │  Records    │
    ┌─────────────┐             │             │            └─────────────┘
    │ Kubernetes  │── Health ──▶│             │
    └─────────────┘             └──────┬──────┘
                                       │
                                       ▼ Evidence + Hypotheses
                                ┌─────────────┐
                                │  DIAGNOSER  │──────────────────────────┐
                                └──────┬──────┘                          │
                                       │                                 │
                     ┌─────────────────┼─────────────────┐               │
                     │                 │                 │               │
                     ▼                 ▼                 ▼               │
              [Auto-Execute]    [Await Approval]   [Escalate]           │
                     │                 │                 │               │
                     ▼                 │                 ▼               │
    ┌─────────────┐  │                 │          ┌─────────────┐       │
    │ Kubernetes  │◀─┤ Restart         │          │   Slack     │       │
    └─────────────┘  │                 │          │  Notify     │       │
    ┌─────────────┐  │                 │          └─────────────┘       │
    │  REST API   │◀─┤ Retry           │                                │
    └─────────────┘  │                 │                                │
                     ▼                 │                                │
                ┌─────────────┐        │                                │
                │  VERIFIER   │◀───────┘ (after approval)               │
                └──────┬──────┘                                         │
                       │                                                │
                       ▼ Success?                                       │
                ┌─────────────┐                                         │
                │   LEARNER   │                                         │
                └──────┬──────┘                                         │
                       │                                                │
                       ▼                                                │
                ┌─────────────┐         ┌─────────────┐                 │
                │  Patterns   │◀────────│  Embeddings │◀────────────────┘
                │  Database   │         │   (Vector)  │  Store for similarity
                └─────────────┘         └─────────────┘
```

---

## Technology Stack

| Component | Technology | Purpose |
|-----------|------------|---------|
| **Workflow Engine** | LangGraph | State machine for agent orchestration |
| **LLM Integration** | OpenAI-compatible API | Chain-of-thought reasoning |
| **Primary Database** | MongoDB (Motor async) | Source data + incident storage |
| **Log Analysis** | Splunk SDK | Search application logs |
| **Message Queue** | Kafka (aiokafka) | Check message status |
| **Container Orchestration** | Kubernetes API | Health checks, deployments |
| **Scheduler** | APScheduler | Trigger detection cycles |
| **Configuration** | Pydantic + YAML | Type-safe settings |

---

## Deployment Architecture

```
                         PRODUCTION DEPLOYMENT
    ═══════════════════════════════════════════════════════════

    ┌────────────────────────────────────────────────────────┐
    │                    Kubernetes Cluster                  │
    │                                                        │
    │   ┌─────────────────────────────────────────────────┐ │
    │   │              AIOS Namespace                      │ │
    │   │                                                  │ │
    │   │   ┌────────────┐       ┌────────────┐          │ │
    │   │   │   AIOS     │       │   Redis    │          │ │
    │   │   │  Scheduler │◀─────▶│  (Queue)   │          │ │
    │   │   │  Pod (x1)  │       │   Pod      │          │ │
    │   │   └────────────┘       └────────────┘          │ │
    │   │          │                                      │ │
    │   │          │ Env Vars / Secrets                   │ │
    │   │          ▼                                      │ │
    │   │   ┌────────────────────────────────────────┐   │ │
    │   │   │           ConfigMap                     │   │ │
    │   │   │  • settings.yaml                        │   │ │
    │   │   │  • use_cases/*.yaml                     │   │ │
    │   │   └────────────────────────────────────────┘   │ │
    │   │                                                  │ │
    │   └─────────────────────────────────────────────────┘ │
    │                          │                            │
    └──────────────────────────┼────────────────────────────┘
                               │
           ┌───────────────────┼───────────────────┐
           │                   │                   │
           ▼                   ▼                   ▼
    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
    │   MongoDB   │    │    LLM      │    │   Splunk    │
    │   Atlas     │    │   (GPT-OSS) │    │   Cloud     │
    └─────────────┘    └─────────────┘    └─────────────┘
```

---

## Key Metrics & Monitoring

| Metric | Description | Target |
|--------|-------------|--------|
| **MTTR** | Mean Time To Resolution | < 5 minutes (auto) |
| **Auto-Resolution Rate** | % of incidents resolved without human | > 70% |
| **False Positive Rate** | Incorrect escalations | < 5% |
| **Detection Latency** | Time from issue to detection | < 5 minutes |
| **Learning Accuracy** | Pattern match success rate | > 85% |

---

## Security Considerations

1. **Credentials**: All secrets via environment variables, never in YAML
2. **Least Privilege**: Service account with minimal K8s permissions
3. **Audit Trail**: Full incident history stored in MongoDB
4. **Approval Workflow**: High-risk actions require human approval
5. **Rate Limiting**: Configurable thresholds to prevent runaway automation

---

## Roadmap

| Phase | Features |
|-------|----------|
| **v0.1** (Current) | Core workflow, single use case, basic learning |
| **v0.2** | Web dashboard, approval UI, Slack integration |
| **v0.3** | Multi-cluster support, custom action plugins |
| **v1.0** | Self-improving confidence thresholds, anomaly prediction |

---

*Generated for manager demo - AI Operations Monitor v0.1.0*

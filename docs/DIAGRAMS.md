# AIOS Flow Diagrams

These diagrams can be rendered in GitHub, GitLab, Notion, or any Mermaid-compatible viewer.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph AIOS["AI Operations Monitor"]
        SCH[Scheduler<br/>APScheduler]

        subgraph Workflow["LangGraph Workflow Engine"]
            DET[Detector Agent]
            INV[Investigator Agent]
            DGN[Diagnoser Agent]
            EXE[Executor Agent]
            VER[Verifier Agent]
            LRN[Learner Agent]
        end

        LLM[LLM Client<br/>OpenAI Compatible]
    end

    subgraph External["External Systems"]
        MDB[(MongoDB)]
        SPL[(Splunk)]
        KFK[(Kafka)]
        K8S[(Kubernetes)]
    end

    subgraph Storage["AIOS Storage"]
        INC[(Incidents)]
        PAT[(Patterns)]
        EMB[(Embeddings)]
    end

    SCH --> DET
    DET --> INV --> DGN --> EXE --> VER --> LRN

    Workflow <--> LLM

    DET <--> MDB
    INV <--> SPL
    INV <--> KFK
    INV <--> K8S
    EXE --> K8S

    DET --> INC
    LRN --> PAT
    LRN --> EMB
```

---

## 2. Incident Lifecycle Flow

```mermaid
flowchart TD
    START((Start)) --> DETECT

    subgraph Phase1["Phase 1: Detection"]
        DETECT[Run MongoDB Query<br/>Find SLA Violations]
    end

    DETECT --> |Found Issues| INVESTIGATE
    DETECT --> |No Issues| END1((End))

    subgraph Phase2["Phase 2: Investigation"]
        INVESTIGATE[Gather Evidence<br/>from Multiple Sources]

        SRC1[Splunk Logs]
        SRC2[Kafka Status]
        SRC3[K8s Health]
        SRC4[MongoDB Failures]

        INVESTIGATE --> SRC1 & SRC2 & SRC3 & SRC4
        SRC1 & SRC2 & SRC3 & SRC4 --> HYPOTHESIS[Generate Hypotheses<br/>Bayesian Updates]
    end

    HYPOTHESIS --> DIAGNOSE

    subgraph Phase3["Phase 3: Diagnosis"]
        DIAGNOSE[LLM Analysis<br/>Chain-of-Thought + Reflection]
        CONF{Confidence<br/>Level?}
        DIAGNOSE --> CONF
    end

    CONF --> |≥85% + Auto| EXECUTE
    CONF --> |60-84%| AWAIT[Await Human<br/>Approval]
    CONF --> |<60%| ESCALATE1[Escalate to<br/>Human]

    AWAIT --> |Approved| EXECUTE
    AWAIT --> |Rejected| ESCALATE1

    subgraph Phase4["Phase 4: Execution"]
        EXECUTE[Perform Remediation<br/>Restart / API Call / Scale]
    end

    EXECUTE --> |Success| VERIFY
    EXECUTE --> |Failed| ESCALATE2[Escalate]

    subgraph Phase5["Phase 5: Verification"]
        VERIFY[Poll for Expected State<br/>Retry every 30s]
        VCHECK{Fixed?}
        VERIFY --> VCHECK
    end

    VCHECK --> |Yes| LEARN
    VCHECK --> |No / Timeout| ESCALATE3[Escalate]

    subgraph Phase6["Phase 6: Learning"]
        LEARN[Store Pattern<br/>Update Success Rates<br/>Generate Embedding]
    end

    LEARN --> END2((Resolved))
    ESCALATE1 & ESCALATE2 & ESCALATE3 --> NOTIFY[Slack Notification]
    NOTIFY --> END3((Escalated))
```

---

## 3. Agent Interaction Sequence

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant D as Detector
    participant I as Investigator
    participant G as Diagnoser
    participant E as Executor
    participant V as Verifier
    participant L as Learner
    participant LLM as LLM
    participant DB as MongoDB
    participant K8S as Kubernetes

    S->>D: Trigger detection
    D->>DB: Query for anomalies
    DB-->>D: Matching entities
    D->>DB: Create incident record
    D->>I: Pass incident state

    par Parallel Investigation
        I->>DB: Check failure records
        I->>K8S: Check pod health
    end

    I->>LLM: Interpret evidence
    LLM-->>I: Evidence interpretation
    I->>I: Bayesian hypothesis update
    I->>G: Pass hypotheses + evidence

    G->>LLM: Chain-of-thought reasoning
    LLM-->>G: Initial diagnosis
    G->>LLM: Reflection / self-critique
    LLM-->>G: Final diagnosis
    G->>G: Calculate confidence

    alt High Confidence + Auto-remediable
        G->>E: Execute remediation
        E->>K8S: Restart deployment
        K8S-->>E: Deployment restarted
        E->>V: Verify fix

        loop Every 30 seconds
            V->>DB: Check if fixed
            DB-->>V: Status
        end

        V->>L: Record outcome
        L->>DB: Store pattern + embedding
    else Low Confidence
        G->>S: Escalate to human
    end
```

---

## 4. Confidence Scoring Model

```mermaid
flowchart LR
    subgraph Inputs["Input Factors"]
        LLM_CONF[LLM Confidence<br/>30%]
        HIST[Historical Success<br/>40%]
        EVID[Evidence Strength<br/>20%]
        FREQ[Pattern Frequency<br/>10%]
    end

    subgraph Calculation["Weighted Average"]
        CALC[Final Confidence<br/>Score]
    end

    subgraph Decisions["Decision Thresholds"]
        AUTO[≥85%<br/>Auto-Execute]
        SUGGEST[60-84%<br/>Suggest Action]
        ESC[<60%<br/>Escalate]
    end

    LLM_CONF --> CALC
    HIST --> CALC
    EVID --> CALC
    FREQ --> CALC

    CALC --> AUTO
    CALC --> SUGGEST
    CALC --> ESC
```

---

## 5. Use Case Configuration Flow

```mermaid
flowchart TD
    subgraph Config["YAML Configuration"]
        UC[use_case.yaml]

        DET_CFG[Detection Config<br/>collection, query, SLA]
        INV_CFG[Investigation Config<br/>sources: splunk, kafka, k8s]
        DGN_CFG[Diagnosis Config<br/>categories, indicators]
        REM_CFG[Remediation Config<br/>actions per category]
        VER_CFG[Verification Config<br/>success conditions]
    end

    UC --> DET_CFG
    UC --> INV_CFG
    UC --> DGN_CFG
    UC --> REM_CFG
    UC --> VER_CFG

    subgraph Runtime["Runtime Execution"]
        DET_CFG --> |Drives| DETECTOR[Detector Agent]
        INV_CFG --> |Drives| INVESTIGATOR[Investigator Agent]
        DGN_CFG --> |Drives| DIAGNOSER[Diagnoser Agent]
        REM_CFG --> |Drives| EXECUTOR[Executor Agent]
        VER_CFG --> |Drives| VERIFIER[Verifier Agent]
    end
```

---

## 6. Example: Access Group Use Case

```mermaid
flowchart TD
    subgraph Detection["Detection Phase"]
        Q1[Query: orders > 30 min old]
        Q2[Filter: productGroupId is empty]
        Q1 --> Q2
        Q2 --> |Found 3 orders| INCIDENT[Create Incidents]
    end

    subgraph Investigation["Investigation Phase"]
        INCIDENT --> CHECK

        subgraph CHECK["Parallel Checks"]
            C1[Splunk: service logs]
            C2[Kafka: message exists?]
            C3[Kafka: consumer health]
            C4[K8s: deployment status]
            C5[MongoDB: failure records]
        end
    end

    CHECK --> ANALYZE

    subgraph Diagnosis["Diagnosis Phase"]
        ANALYZE[LLM Analyzes Evidence]

        H1[Hypothesis: Consumer Down<br/>P=0.75]
        H2[Hypothesis: Message Lost<br/>P=0.15]
        H3[Hypothesis: Service Error<br/>P=0.10]

        ANALYZE --> H1 & H2 & H3
        H1 --> |Highest| SELECTED[Selected: KAFKA_CONSUMER_DOWN<br/>Confidence: 87%]
    end

    SELECTED --> |Auto-remediable + High Confidence| EXEC

    subgraph Execution["Execution Phase"]
        EXEC[kubectl rollout restart<br/>deployment/access-group-consumer]
    end

    EXEC --> POLL

    subgraph Verification["Verification Phase"]
        POLL[Poll every 30s for 5 min<br/>Check: productGroupId populated?]
        POLL --> |Success| DONE[Incident Resolved]
    end

    DONE --> STORE

    subgraph Learning["Learning Phase"]
        STORE[Store Pattern:<br/>symptoms → KAFKA_CONSUMER_DOWN → restart → success]
    end
```

---

## 7. State Machine (LangGraph)

```mermaid
stateDiagram-v2
    [*] --> Investigate

    Investigate --> Diagnose: Has hypotheses
    Investigate --> Escalate: No hypotheses

    Diagnose --> Execute: High confidence + Auto
    Diagnose --> AwaitApproval: Medium confidence
    Diagnose --> Escalate: Low confidence

    AwaitApproval --> Execute: Approved
    AwaitApproval --> Escalate: Rejected

    Execute --> Verify: Action succeeded
    Execute --> Escalate: Action failed

    Verify --> Learn: Fix verified
    Verify --> Escalate: Verification failed

    Learn --> Complete

    Escalate --> [*]
    Complete --> [*]
```

---

## How to View These Diagrams

1. **GitHub/GitLab**: Directly in the markdown preview
2. **VS Code**: Install "Markdown Preview Mermaid Support" extension
3. **Online**: Paste into [mermaid.live](https://mermaid.live)
4. **Export**: Use Mermaid CLI to generate PNG/SVG

```bash
# Install Mermaid CLI
npm install -g @mermaid-js/mermaid-cli

# Generate PNG
mmdc -i DIAGRAMS.md -o diagrams.png
```

---

*AIOS v0.1.0 - Flow Diagrams for Manager Demo*

# Modern User & Entitlement Management Architecture
## OPAP-Centric Model

---

# Executive Summary

This document proposes adopting **OPAP (Organization Product Access Profile)** as the core model to replace the legacy User Group based access management system.

OPAP provides a clean, self-contained structure that eliminates the need for multiple User Groups and Product Groups per order.

---

# Current State: User Groups

```
┌─────────────────────────────────────────────────────────────────────┐
│                     CURRENT: USER GROUP MODEL                       │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│   Partner Order Arrives                                             │
│        │                                                            │
│        ├── Create Customer User Group                               │
│        ├── Create Order User Group                                  │
│        ├── Create Product Group                                     │
│        └── Link them together                                       │
│                                                                     │
│   Problems:                                                         │
│   • Group explosion (millions of groups)                            │
│   • Complex relationships                                           │
│   • Multiple queries to check access                                │
│   • No built-in license tracking                                    │
│   • No self-service delegation                                      │
│   • Registration bottleneck for end users                           │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

# Proposed State: OPAP Model

```
┌─────────────────────────────────────────────────────────────────────┐
│                      PROPOSED: OPAP MODEL                           │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│   Partner Order Arrives                                             │
│        │                                                            │
│        ├── Find or Create OPAP (by customerNumber)                  │
│        └── Add entitlement to buckets[]                             │
│                                                                     │
│   Benefits:                                                         │
│   • One document per customer (not per order)                       │
│   • Self-contained (access + entitlements + licenses)               │
│   • Single query gets everything                                    │
│   • Built-in license tracking                                       │
│   • Built-in delegation support                                     │
│   • Instant access (no registration wait)                           │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

# OPAP Structure (High Level)

```
┌─────────────────────────────────────────────────────────────────────┐
│                          OPAP DOCUMENT                              │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│   {                                                                 │
│     "opapId": "uuid",                                               │
│     "productGroupId": 123,                                          │
│                                                                     │
│     "organization": {                                               │
│       "customerNumber": "34567",                                    │
│       "type": "partner | end_user",                                 │
│       "primaryContact": "admin@acme.com"                            │
│     },                                                              │
│                                                                     │
│     "access": {                                                     │
│       "owners": [...],        ← Who owns this OPAP                 │
│       "members": [...],       ← Who can access                     │
│       "delegations": [...]    ← Partner → End Customer             │
│     },                                                              │
│                                                                     │
│     "buckets": [                                                    │
│       {                                                             │
│         "entitlementId": "DLF123",                                  │
│         "skuDescription": "Product Name",                           │
│         "quantity": { "entitled": 10, "assigned": 3 },              │
│         "licenses": [...]     ← Who has each seat                  │
│       }                                                             │
│     ]                                                               │
│   }                                                                 │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

# What OPAP Replaces

```
┌─────────────────────────────────────────────────────────────────────┐
│                                                                     │
│   OLD (User Groups)                  NEW (OPAP)                     │
│   ─────────────────                  ──────────                     │
│                                                                     │
│   Customer User Group      ────►     organization {}                │
│                                                                     │
│   Order User Group         ────►     access.delegations []          │
│                                                                     │
│   Product Group            ────►     buckets []                     │
│                                                                     │
│   Group Membership         ────►     access.owners []               │
│                                      access.members []              │
│                                                                     │
│   (No equivalent)          ────►     buckets[].licenses []          │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

# Key Flows

## Partner Order

```
Order Arrives (Partner)
       │
       ▼
Find OPAP by customerNumber
       │
       ├── Exists? Add entitlement to buckets[]
       │
       └── New? Create OPAP with organization + first bucket

NO USER GROUPS CREATED
```

## End User Order

```
Order Arrives (End User)
       │
       ▼
Find/Create OPAP by customerNumber
       │
       ▼
Add entitlement to buckets[]
       │
       ▼
Auto-assign license to soldTo email

INSTANT ACCESS - NO REGISTRATION WAIT
```

## Partner Delegation

```
Partner delegates to End Customer
       │
       ▼
Add entry to access.delegations[]
       │
       ▼
End customer gets immediate access

SELF-SERVICE - NO SUPPORT TICKETS
```

---

# Access Check (Simplified)

```
Portal asks: "What can john@acme.com access?"
       │
       ▼
Query: Find OPAPs where
       access.owners[].email = "john@acme.com" OR
       access.members[].email = "john@acme.com" OR
       access.delegations[].toEmail = "john@acme.com"
       │
       ▼
Return: All buckets from matched OPAPs

ONE QUERY - EVERYTHING RETURNED
```

---

# License Management

```
┌─────────────────────────────────────────────────────────────────────┐
│                                                                     │
│   BUILT INTO OPAP:                                                  │
│                                                                     │
│   buckets[].licenses[] tracks:                                      │
│   • Who has each license                                            │
│   • When assigned                                                   │
│   • Activation status                                               │
│   • Activation key                                                  │
│                                                                     │
│   Actions:                                                          │
│   • Assign    → Add to licenses[], update quantity                  │
│   • Revoke    → Remove from licenses[], update quantity             │
│   • Transfer  → Change assignedTo                                   │
│                                                                     │
│   ALL IN ONE DOCUMENT - ATOMIC UPDATES                              │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

# Comparison Summary

| Aspect | User Groups | OPAP |
|--------|-------------|------|
| Per Order | 2-3 groups created | 1 bucket added |
| Total Records | Millions of groups | Thousands of OPAPs |
| Access Check | Multiple queries + joins | Single query |
| License Tracking | Not supported | Built-in |
| Delegation | Complex, manual | Built-in, self-service |
| End User Access | Wait for registration | Instant |

---

# Portal Integration

Portal makes minimal changes - just call new APIs:

| Portal Action | API Call |
|---------------|----------|
| Get user access | `GET /api/v1/opap/access/{email}` |
| Assign license | `POST /api/v1/opap/{id}/assign` |
| Delegate | `POST /api/v1/opap/{id}/delegate` |
| Revoke | `POST /api/v1/opap/{id}/revoke` |

**All complex logic handled by our service. Portal just displays results.**

---

# Migration Approach

```
Phase 1: New orders use OPAP model
Phase 2: Sync existing User Groups to OPAP (read)
Phase 3: Migrate historical data
Phase 4: Deprecate User Group creation
```

---

# Summary

OPAP provides a **single, self-contained document** that replaces:
- Customer User Groups
- Order User Groups
- Product Groups
- Group memberships

With **built-in support** for:
- License tracking
- Partner delegation
- Instant access
- Self-service management

**One model to rule them all.**

---

*Document Version: 2.0*
*Core Model: OPAP (Organization Product Access Profile)*

# Operational Risk Intelligence System

Detects emerging airline operational disruptions, identifies where their effects may spread, and produces explainable warnings for ops staff. The system advises; humans decide.

## Language

### Modules

**Shared Operational Core**:
The module owning normalized **Events**, **Flight** state, **Dependencies**, time handling, and the **Alert** contract. Both risk modules depend on it; it depends on neither.

**Flight-Risk Module**:
The required module that detects downstream **Flights** at risk of delay propagation and produces explainable **Alerts**. Must not import from the **Baggage-Risk Module**.

**Baggage-Risk Module**:
The thin, optional module that consumes **Flight** state from the **Shared Operational Core** to flag synthetic bags at risk of missing their connection. Disabling it must not break the **Flight-Risk Module**.

### Domain terms

**Flight**:
A scheduled aircraft operation with an origin, destination, scheduled times, assigned aircraft, and assigned crew. A **Flight** is the unit the system reasons about.

**Event**:
A timestamped fact about the operational world — a revised arrival time, an aircraft availability change, a crew-ready signal. Every **Event** carries both an **Event Time** and a **Received-At Time**.

**Event Time**:
The instant the fact describes (e.g., "arrival now estimated 14:35 UTC").

**Received-At Time**:
The instant the system learned the fact. Replay uses this to prevent look-ahead bias.
_Avoid_: ingest time, system time

**Dependency**:
A relation that lets a disruption to one **Flight** propagate to another. The MVP models two kinds: **Aircraft Rotation** (P0) and **Crew Duty Continuity** (P1).

**Aircraft Rotation**:
A chain of **Flights** flown by the same tail (aircraft). A late inbound rotation makes its next outbound at risk.

**Crew Duty Continuity**:
A chain of **Flights** whose operating crew is a shared pool whose readiness depends on the inbound leg.

**Disruption**:
A downstream **Flight** whose projected departure is ≥ 15 minutes later than scheduled, within a 6-hour forward **Propagation Horizon** from a triggering **Event**. Thresholds are config.

**Propagation Horizon**:
The forward time window in which the engine searches for impacted **Flights**. MVP default: 6 hours.

**Alert**:
The system's warning about a **Disruption**. Carries the affected **Flight**, the triggering **Event**, the **Dependency** path, a risk category, a lead-time figure, a **Narrative**, and the system state it was derived from. An **Alert** has a stable `alert_id` and evolves through **Alert Versions**.

**Alert Version**:
One snapshot in an **Alert**'s evolving history. A new version is written whenever new **Events** change the risk picture for the affected **Flight**. Each version has its own `issued_at` and a `superseded_by` pointer to the next.

**Cleared Alert**:
The terminal state of an **Alert** whose projected delay has fallen below threshold because the triggering disruption recovered. Carries `cleared_at` and the recovery event reference.

**Narrative**:
A short, templated natural-language explanation generated from an **Alert**'s structured fields, rendered to the operator so an **Alert** can be acted on without reading the dependency graph.

**Minimum Turnaround Time (MTT)**:
The minimum ground time required to ready a **Flight**'s aircraft between inbound and outbound **Aircraft Rotation** legs. Declared per `(airport, aircraft_type)` in each **Scenario**, with a global default.

**Aircraft Ready Time**:
The earliest time a **Flight**'s aircraft is ready to depart: inbound rotation leg's projected arrival plus **MTT**. One of the two independent preconditions for departure.

**Crew Ready Time**:
The earliest time the operating crew is ready to depart: the `ready_at` on the **Flight**'s `crew_pool_id` as last updated by a `CrewReadinessChanged` **Event**. The second of the two independent preconditions for departure.

**Projected Departure**:
`max(Aircraft Ready Time, Crew Ready Time, scheduled_departure)`. A **Flight** departs only when *all* preconditions are met; being ready in one does not imply ready in the other.

**Stale Event**:
An **Event** whose `event_time` precedes `now_utc` by more than 30 minutes at the moment it is applied. Alerts derived from a **Stale Event** carry `confidence = "tentative"`.

**Confidence**:
An **Alert Version**'s qualifier. `"firm"` when the triggering **Event** is fresh; `"tentative"` when it is **Stale**. The dashboard renders tentative alerts with a muted badge.

**Lead Time**:
Minutes between the **Alert**'s **Received-At Time** and the affected **Flight**'s scheduled departure. The pilot measures this on real history; the MVP measures it on scenarios.

**Scenario**:
A hand-authored YAML fixture describing an initial **Flight** schedule, a stream of **Events** with explicit event/received times, and the expected **Alerts**. The unit of synthetic evaluation.

**Replay**:
Deterministic step-through of a **Scenario**'s **Events** in **Received-At** order. The engine never sees information whose **Received-At Time** is in the replay's future.

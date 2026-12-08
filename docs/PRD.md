# Product Requirements Document (PRD)
## Operational Risk Intelligence System — KAMA / Ethiopian Airlines

**Version:** 0.1 — Pre-application MVP  
**Date:** 2026-12-08  
**Primary challenge:** Ethiopian Airlines Group, **EAG-02 — A disruption seen before it spreads**  
**Secondary opportunity:** EAG-01 — Every connecting bag seen in time (optional, removable extension)  
**Status:** Product direction agreed; feature requirements and technical design to be developed in Kiro

## 1. Product vision

Build an **Operational Risk Intelligence System** that detects emerging airline operational disruptions, identifies where their effects may spread, and provides **early, explainable warnings** so operations staff can intervene before connections are lost.

The long-term vision is a shared operational intelligence foundation that can support multiple risk domains, including flight delay propagation and baggage misconnections. **The application and the pre-selection MVP focus on EAG-02.** EAG-01 is not a second committed deliverable.

**Product principle:** The system advises; airline staff make operational decisions.

## 2. Problem and opportunity

A late aircraft or unavailable crew can delay subsequent flights, affecting other connections across a hub-and-spoke network. Operations teams need to see **which downstream flights are at risk, why, and how much warning time remains** rather than merely seeing that an upstream flight is already delayed.

EAG-02 asks: *How can the operations team see a disruption coming, early enough to protect the connections?*

The EAG-01 brief describes a related but distinct problem: identifying connecting bags at risk of missing their onward flights. Flight arrival and departure changes influence baggage connection feasibility, suggesting opportunities to reuse flight events and operational state. **However, baggage tracking and mishandling detection require additional bag-level data and domain logic; they are not solved by flight prediction alone.**

## 3. Target users

- **Primary:** Airline operations control / network operations personnel assessing flight disruptions.
- **Secondary:** Operational supervisors reviewing alerts and their explanations.
- **Future/optional:** Ground and baggage-transfer teams assessing baggage connection risk.

Personas and detailed workflows are assumptions until validated with Ethiopian Airlines counterparts.

## 4. Scope and product strategy

### 4.1 In scope — EAG-02 MVP (must-have)

1. **Operational event input:** Load and validate synthetic flight schedules and simulated operational updates (e.g., revised arrival time, aircraft availability, crew readiness).
2. **Flight dependency representation:** Model relevant upstream/downstream relationships, including aircraft rotations and crew dependencies where simulated data supports them.
3. **Historical-style event replay:** Replay timestamped events in sequence to show what the system would have known *at each point in time*.
4. **Explainable risk detection:** Use a simple, reproducible baseline to flag downstream flights at risk of delay, with associated reasons and dependency paths.
5. **Impact visibility:** Display affected flights, estimated impact or risk category, contributing factors, and available lead time, with uncertainty/unknowns clearly indicated.
6. **Operations dashboard:** Provide a usable demo interface to inspect disruptions, impacted flights, and alerts.
7. **Evaluation harness:** Compare alerts against known outcomes in synthetic scenarios; report detection results and warning lead time without portraying synthetic results as real airline performance.
8. **Human decision boundary:** Provide decision support only; never automatically modify flight schedules, resource allocations, or live airline systems.

### 4.2 Optional extension — baggage connection risk (nice-to-have)

If time permits, demonstrate a **separate baggage-risk module** that consumes shared flight state to estimate whether *synthetic* connecting bags have enough time to transfer.

- May use synthetic bag-to-flight assignments, transfer windows, and scan/handling assumptions.
- Demonstrates architectural reuse and cross-domain effects, not full compliance with EAG-01.
- Must be possible to **disable or omit it without breaking EAG-02**.
- Should not delay the primary flight disruption MVP, evaluation, or application submission.

### 4.3 Explicitly out of scope before selection

- Production-grade, real-time Ethiopian Airlines integrations.
- Claims of validated real-world prediction accuracy or saved delay minutes.
- Autonomous operational interventions or changes to live decisions.
- A comprehensive EAG-01 baggage system, including its full bag-matching and resource-management requirements.
- Complex ML, graph neural networks, microservices, or cloud infrastructure unless justified by a demonstrable MVP need.
- Enterprise security certification, production-scale deployment, and operational rollout.

## 5. Core demonstration scenario

The MVP should support a clear, repeatable scenario such as:

1. An inbound aircraft's estimated arrival becomes 35 minutes late (**synthetic example**).
2. The engine recognizes that the aircraft is assigned to a later departure.
3. It identifies that departure and any further dependent flights as potentially at risk.
4. It raises an alert **before** the affected flight's scheduled departure, explaining the dependency and its estimated effect.
5. A user opens the alert to inspect the upstream event, downstream flights, and the timeline.
6. **Optional:** A synthetic baggage connection changes risk as inbound/outbound flight timing changes, demonstrating reuse of the shared flight state.

The demo should also show at least one case where the system **does not** raise an unnecessary alert, and one case with incomplete or stale information.

## 6. Acceptance criteria for the pre-application MVP

The MVP is demonstrable when:

- A user can run the system locally or in a controlled demo environment using **clearly labeled synthetic data**.
- A flight disruption can be introduced and its downstream impact displayed without manual hard-coding of the specific answer into the UI.
- Alerts include the affected flight, risk/estimated impact, explanation, and *when* the warning became available.
- The event replay does not use information that would only have become available **after** a prediction timestamp.
- Automated tests cover at least: no dependency, a chained aircraft dependency, a crew-related dependency where modeled, missing/stale updates, and events arriving out of order.
- Demo results are reproducible; failed or uncertain predictions are not hidden.
- The **flight-risk feature works with the baggage module completely disabled or absent**, with an automated test or equivalent repeatable check.
- The team can explain which capabilities are implemented, simulated, deferred, and unvalidated.

These are **demo acceptance criteria**, not proof that EAG-02 pilot targets have been met.

## 7. Architecture principles and modular boundaries

**Architecture choice: modular monolith.** One deployable application with clear internal modules; avoid separate microservices for the MVP.

- **Shared operational core:** normalized events, flight schedules/state, relevant dependencies, time handling, and common alert contracts.
- **Flight-risk module (required):** flight-specific delay propagation, scoring/baselines, explanations, and evaluation.
- **Baggage-risk module (optional):** bag-flight matching/transfer feasibility for the limited synthetic demo, consuming approved shared contracts.
- **Presentation layer:** module-specific views built on stable application interfaces.
- **Data adapters:** synthetic scenario fixtures now; potential real read-only data adapters later, subject to approval.

**Dependency rule:** The flight-risk module must not import or depend on baggage-specific code, tables, APIs, or UI. Shared infrastructure must remain useful without baggage. Isolation must be testable, not only documented.

Kiro should define actual interfaces, data structures, module ownership, and technology choices during the specification/design phase, rather than treating this PRD as a technical blueprint.

## 8. Data, integrity, and safety

- **Before acceptance:** Use synthetic/publicly permissible data only. Clearly label synthetic records and outcomes.
- **After acceptance, if authorized:** Evaluate selected historical operations/delay records and read-only system interfaces under Ethiopian Airlines' data-access rules and the eventual program agreements.
- Preserve timestamps and distinguish **event time** from **time the system received the event** to support honest replay and prevent look-ahead bias.
- Handle duplicate, missing, contradictory, stale, and out-of-order events explicitly.
- Record why a warning was produced and which input state it used.
- Never transmit private airline, crew, or passenger data to third-party AI services without explicit authorization and appropriate controls.
- Human operators retain all decision authority.

## 9. Success measures

### 9.1 Pre-application demonstration

- A reliable end-to-end disruption-propagation demo.
- Correct, explainable behavior on designed synthetic scenarios and edge cases.
- A reproducible evaluation workflow and a clearly labeled demonstration of warning lead time.
- A convincing explanation of why the design is extensible **without** making baggage a prerequisite.

No real-world improvement figures should be asserted from synthetic testing.

### 9.2 EAG-02 pilot measures from the challenge brief (future)

The Ethiopian Airlines brief identifies these measures for its **12-week pilot**:

- Hours of warning on historical disruptions.
- Alerts that were correct and disruptions that were caught.
- Share of Ethiopian Airlines delay minutes attributable to knock-on effects, measured in the pilot.
- Alerts that operations staff found useful.

The brief describes a **4-week immersion**, followed by a **12-week pilot**, initially using past records and then operating alongside live work **without changing live decisions**. It indicates that two years of operations/delay records, read access to chosen systems, and an operations-center counterpart would be made available within the program; **do not assume these are available for the application-stage MVP**.

## 10. Major risks and open questions

- **Actual data coverage:** Are aircraft rotations, crew linkages, estimated arrival times, and update timestamps present and reliable?
- **Prediction target:** Which delay threshold, time horizon, and operational action window matter most to the operations team?
- **False alerts:** How much alert volume can operators tolerate before warnings become noise?
- **Evaluation:** How should historical lead time and knock-on delay attribution be calculated with real records?
- **Feasibility of baggage extension:** What bag tracking and ground-resource data could support a useful EAG-01 module later?
- **Program scope:** Is demonstrating a secondary extension acceptable within a single EAG-02 application? Keep the submission explicitly EAG-02 unless organizers clarify otherwise.

Kiro should surface unresolved assumptions and propose questions for domain experts rather than inventing answers.

## 11. Delivery priorities

**P0 — Mandatory:** Shared event/state foundation; flight dependency mapping; deterministic propagation baseline; explainable alerts; small dashboard; synthetic replay; evaluation and tests.

**P1 — Strong enhancement:** Better scenario coverage, uncertainty handling, visual dependency paths, scenario comparison, and polished demo narrative.

**P2 — Optional:** Thin baggage connection-risk module, only after the EAG-02 end-to-end path is demonstrated and tested.

**Post-selection:** Work with the airline counterpart to refine requirements, validate data contracts, replay real historical records under authorization, and assess whether ML improves over a rules/statistics baseline.

## 12. Handoff instructions

Use this PRD and **both attached original Ethiopian Airlines challenge briefs** as context. Treat **EAG-02** as the only committed application scope; treat EAG-01 as optional future scope.

1. Create/confirm project steering documents.
2. Generate **requirements.md**, **design.md**, and **tasks.md** for the EAG-02 MVP, with small verifiable implementation tasks.
3. Separate confirmed facts from assumptions, propose a minimal implementation stack, and identify missing requirements.
4. Include explicit module-isolation tests and read-only simulation constraints.
5. **Stop after the specification documents are prepared for human review. Do not start implementation.**

## 13. Source documents

- **EAG-02:** *A disruption seen before it spreads* (Ethiopian Airlines Group / KAMA, Cohort 1, Challenge 02).
- **EAG-01:** *Every connecting bag seen in time* (Ethiopian Airlines Group / KAMA, Cohort 1, Challenge 01).

The briefs are the source for challenge framing, pilot scope, and pilot measures. MVP architecture, priorities, and product strategy above are project decisions and proposals, not commitments made by Ethiopian Airlines.

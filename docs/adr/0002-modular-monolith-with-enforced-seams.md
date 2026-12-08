# Modular monolith with import-linter-enforced seams

The system is one deployable Python application with three internal modules — **Shared Operational Core**, **Flight-Risk Module**, **Baggage-Risk Module** — whose boundaries are enforced in CI with [`import-linter`](https://github.com/seddonym/import-linter). The **Flight-Risk Module** must not import from the **Baggage-Risk Module** and vice versa; both may import only from the core. A dedicated isolation test (`tests/isolation/`) runs the flight-risk suite with the baggage package absent from `sys.modules` to prove the dependency rule holds at runtime, not only in static analysis.

**Why.** PRD §7 makes module isolation a first-class acceptance criterion: "The flight-risk module must not import or depend on baggage-specific code" and "Isolation must be testable, not only documented." A modular monolith keeps the MVP shippable in a single process and the demo reproducible; enforced seams keep the pilot-stage extraction path (separate services, if ever needed) a mechanical refactor rather than an untangling job. Microservices are explicitly rejected pre-selection (PRD §4.3): the operational payoff does not exist yet at this scale.

## Consequences

- Any new cross-module dependency must either (a) move the shared concept into `core/` or (b) go through a core-defined contract (e.g., the **Alert** schema).
- Adding a third risk module (e.g., gate conflicts) is additive — same pattern, no restructuring of existing modules.

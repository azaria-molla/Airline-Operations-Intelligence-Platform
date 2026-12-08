# Versioned alerts, not one-shot

An **Alert** is a versioned record with a stable `alert_id`. Every new **Event** that changes the risk picture for the affected **Flight** produces a new version with its own `issued_at`, updated `projected_delay_min`, updated **Dependency** path, and a `superseded_by` pointer. Alerts can also be **cleared** — a terminal version with `cleared_at` and the triggering recovery event — when the risk drops below the 15-minute threshold.

**Why.** Operational disruption firms up progressively: an alert at T−120 min is tentative, at T−60 min firmer, at T−30 min near-certain or recovered. Treating each alert as a single immutable fact loses the progression that is the whole point of "warning lead time" (PRD §9.2) and misrepresents how the system would behave against the EUROCONTROL-style reactionary-delay data in a real pilot. Versioning lets the demo scrub the alert history, lets the evaluation harness measure first-detection lead time separately from latest-estimate accuracy, and makes the recovery scenario representable in the same model rather than a special case. A single immutable alert would otherwise force either (a) deleting alerts when they clear, destroying the audit trail, or (b) emitting duplicate alert IDs per re-evaluation, losing continuity across the dashboard.

## Consequences

- The dashboard default view shows the latest version; the detail view scrubs the history.
- The evaluation harness distinguishes **first-detection lead time** from **latest-estimate accuracy** when reporting per **Scenario**.
- `cleared_at` is a first-class terminal state, not a delete — the recovery scenario depends on it.

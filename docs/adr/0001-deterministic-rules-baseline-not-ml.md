# Deterministic rules baseline, not ML, for the MVP

The MVP flags downstream **Flights** at risk using a deterministic graph walk with **Minimum Turnaround Time** math over **Aircraft Rotation** and **Crew Duty Continuity** edges. No ML, no probabilistic models, no uncertainty bands in P0.

**Why.** The disruption-propagation story is a reachability problem on a dependency graph — the hard part is building and maintaining the graph, not fitting a model. Lufthansa Group's published OPSD retrospective reports roughly a 20:5 developer split between data integration and optimization engines, strongly suggesting data quality and dependency clarity dominate predictive sophistication at this stage (see `docs/deep-research-report.md`). A deterministic baseline is also fully explainable, trivially reproducible in **Replay**, and cheap to evaluate against hand-authored **Scenarios**. Post-selection, the pilot can measure whether an ML layer beats this baseline on real historical records — the baseline is the honest floor to measure against, not a placeholder to be discarded.

## Considered Options

- **Probabilistic propagation (Bayesian / Monte Carlo over delay distributions).** Rejected for P0: adds uncertainty bands we cannot calibrate on synthetic data without inventing a distribution, and makes the explanation harder to render as the narrative sentence (Q17). Candidate for P1 once real data is in play.
- **ML-first (XGBoost / graph neural network on historical delays).** Rejected for pre-application: no real data available yet, and the explainability requirement in PRD §4.1(4) points away from opaque models for the MVP.

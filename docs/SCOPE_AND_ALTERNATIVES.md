# Scope and alternatives

GridGate does not claim to be the only tool in this space. Its research hypothesis is that it is useful
to connect, in one open and auditable workflow:

**historical interconnection outcomes + stage-specific development exposure + project-finance
underwriting + portfolio-level development capital allocation.**

## What GridGate is

* A decision-support and research tool for development-stage BESS projects.
* A transparent project-finance model with an inspectable Excel export.
* Local-first, open-source software that runs on public or user-supplied data.

## What GridGate is not

* Not a battery dispatch optimiser or price forecaster. It takes net revenue forecasts as inputs.
* Not a substitute for interconnection studies, transmission engineering or legal/tax advice.
* Not an investment recommendation engine; outputs follow from the stated assumptions.
* Not a live queue feed; queue datasets are historical snapshots.

## Alternatives and complements

Categories of existing tools (check each vendor's current offering; this list is not exhaustive and
implies no ranking or endorsement):

| Category | Examples | Relationship to GridGate |
|---|---|---|
| Techno-economic modelling | NREL / NLR System Advisor Model (SAM) | Detailed performance and cost modelling; GridGate focuses on development risk and financing |
| Energy-system / market modelling | PyPSA and similar open-source frameworks; commercial production-cost models | Can generate the merchant revenue forecasts GridGate consumes |
| Battery market analytics and dispatch | Commercial ERCOT/CAISO battery analytics and optimisation providers | Revenue inputs; GridGate does not duplicate dispatch |
| Interconnection queue data | LBNL Queued Up; ISO/RTO queue reports; commercial queue trackers | Data sources for GridGate's planned queue analytics |
| Project finance modelling | Bespoke Excel models, financial advisers, modelling platforms | GridGate's workbook is a transparent starting point, not a replacement for a banking model audit |
| Development / asset management software | Commercial development-tracking and portfolio tools | GridGate adds the valuation and capital-allocation link |

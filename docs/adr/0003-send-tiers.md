# Three send tiers, enforced in code

Date: 2026-12-24
Status: Accepted

## Context
The owner wants about 5% of sends to need approval. A model that writes a message should not be the only judge of its risk.

## Decision
L1 routine and L2 substantive messages send automatically. L3 waits for the owner. The final tier is the higher of the model's label and deterministic rules: money, health, safety, visa and legal, commitments, credentials, and any recipient not on the allowlist. 5% is a target to measure, not a quota.

## Consequences
Rules over-trigger at first. Tune them on shadow-mode data.

# Voice calls disclose the AI

Date: 2026-12-24
Status: Accepted; built in ADR-0015

## Context
The last requested feature answers the father's calls in the owner's cloned voice. A parent who learns to trust a synthetic voice is easier to defraud with one.

## Decision
Design: virtual audio device, streaming speech recognition, model, and TTS using the owner's own recorded sample. The call opens by saying it is the AI assistant. Money, health and emergencies hand over to the owner.

## Consequences
Not built. Local TTS latency on an 8 GB M1 must be measured before choosing local or cloud.

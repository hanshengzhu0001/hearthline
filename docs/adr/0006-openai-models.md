# Use OpenAI models

Date: 2026-12-24
Status: Accepted

## Context
The owner has OpenAI credit and no Anthropic credit, and asked for the 6.3 Sol model or similar. The account lists no 6.3 Sol.

## Decision
Draft with `gpt-6.2-sol` and transcribe voice with `gpt-4o-transcribe`; both are configurable. Requests set `store=False`. The model can search notes and the web, and has no tool that sends.

## Consequences
The parents' recent messages, voice clips and images, plus matching note excerpts, go to OpenAI.

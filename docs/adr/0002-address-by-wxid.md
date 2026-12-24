# Address chats by wxid and verify before sending

Date: 2026-12-24
Status: Accepted

## Context
A position-based click opened a third person's chat and captured private content.

## Decision
Resolve recipients to a wxid from the contact database. Refuse ambiguous names. Compare the open chat's name before typing and re-read the database after sending.

## Consequences
Some sends fail instead of going to the wrong person.

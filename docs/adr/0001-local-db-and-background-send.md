# Read the local database, send in the background

Date: 2026-12-24
Status: Proposed (needs owner authorization)

## Context
The owner wants to keep using the Mac while the agent works. Screenshot-and-click takes the pointer, and on 2026-12-24 it opened the wrong chat because it clicked by position. WeChat 4.1.5 exposes no accessibility elements.

## Decision
Read through wechatCLI's read-only database access and send through its process-targeted events. Pin the reviewed commit. Upgrade WeChat first.

## Consequences
No VM. Keys must be extracted once, and possibly again after WeChat updates. Unofficial: WeChat may restrict the account.

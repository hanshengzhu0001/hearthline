# Extract keys by attaching to the running WeChat, with SIP temporarily off

Date: 2026-12-24
Status: Accepted

## Context
On macOS 27.0.1 the temporary-copy approach (ADR-0001) is SIGKILLed: an ad-hoc signature cannot satisfy WeChat's app-sandbox/app-group entitlements, and stripping them loses access to the real container. Confirmed over three attempts, with and without the hardened-runtime flag. Reading images, voice and full history needs the decrypted databases, which need the keys. The owner authorized temporarily disabling SIP.

## Decision
The owner disables SIP in Recovery (`csrutil disable`), which is Apple's documented way to debug a hardened-runtime process. `scripts/attach_keys.py`, run as root with the system python that owns the lldb bindings, attaches to the already-running WeChat, breaks on `CCKeyDerivationPBKDF` while the owner opens chats, captures and verifies each 32-byte key against the live db files, writes them 0600, and detaches. WeChat is never killed, resigned or modified. The owner re-enables SIP afterwards.

## Consequences
Keys are extracted once (and again after a WeChat update) while SIP is off; the window of reduced protection is a reboot pair. Keys live only under ~/Library/Application Support, 0600, never in git. If a future macOS removes user-controlled SIP, this route also closes and only the Accessibility-only read path remains.

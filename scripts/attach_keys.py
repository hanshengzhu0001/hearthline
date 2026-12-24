#!/usr/bin/env python3
"""Extract WeChat 4.x database keys by ATTACHING to the running client.

Requires SIP disabled (Apple's documented way to debug a hardened-runtime
process) and root, so lldb may attach without resigning anything. We attach,
break on CCKeyDerivationPBKDF, ask the owner to click chats so WeChat opens its
databases, capture each verified 32-byte key, then DETACH — the real WeChat is
never killed or modified. Stdlib only; run under the system python that owns the
lldb bindings:  sudo PYTHONPATH=$(/usr/bin/lldb -P) /usr/bin/python3 scripts/attach_keys.py
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

PAGE_SZ, SALT_SZ, RESERVE_SZ = 4096, 16, 80
SQLITE_HDR = b"SQLite format 3\x00"
ROOT = Path.home() / "Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files"
KEYS_DIR = Path.home() / "Library/Application Support/wechatcli_keys"


def verify_key(enc_key: bytes, page1: bytes) -> bool:
    if len(enc_key) != 32 or len(page1) != PAGE_SZ:
        return False
    mac_salt = bytes(b ^ 0x3A for b in page1[:SALT_SZ])
    mac_key = hashlib.pbkdf2_hmac("sha512", enc_key, mac_salt, 2, 32)
    hm = hmac.new(mac_key, page1[SALT_SZ:PAGE_SZ - RESERVE_SZ + SALT_SZ], hashlib.sha512)
    hm.update(struct.pack("<I", 1))
    return hmac.compare_digest(hm.digest(), page1[PAGE_SZ - 64:PAGE_SZ])


def find_db_storage() -> tuple[Path, str]:
    cands = sorted(p for p in ROOT.glob("*/db_storage") if p.is_dir())
    if not cands:
        raise SystemExit(f"no db_storage under {ROOT}")
    cands.sort(key=lambda p: (p / "message").stat().st_mtime if (p / "message").is_dir()
               else p.stat().st_mtime, reverse=True)
    return cands[0], cands[0].parent.name


def collect_dbs(db_storage: Path) -> list[tuple[str, bytes]]:
    rows = []
    for p in sorted(db_storage.rglob("*.db")):
        if p.name.endswith(("-wal", "-shm")) or p.relative_to(db_storage).parts[0] == "migrate":
            continue
        page = p.read_bytes()[:PAGE_SZ] if p.is_file() else b""
        if len(page) == PAGE_SZ and not page.startswith(SQLITE_HDR):
            rows.append((str(p.relative_to(db_storage)), page))
    return rows


def write_keys(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path.with_suffix(".new"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(path.with_suffix(".new"), path)
    # hand ownership back to the login user so the venv tool can read it
    if os.geteuid() == 0:
        uid = int(os.environ.get("SUDO_UID", -1))
        if uid >= 0:
            os.chown(path, uid, int(os.environ.get("SUDO_GID", -1)))
            os.chown(path.parent, uid, int(os.environ.get("SUDO_GID", -1)))


def main() -> int:
    import lldb
    db_storage, account = find_db_storage()
    rows = collect_dbs(db_storage)
    salts = {page[:SALT_SZ] for _, page in rows}
    macsalts = {bytes(b ^ 0x3A for b in s): s for s in salts}
    out = KEYS_DIR / f"{account}.json"
    found: dict[str, str] = json.loads(out.read_text()) if out.exists() else {}
    print(f"account {account}: {len(rows)} databases, {len(found)} already known", flush=True)

    exe = "/Applications/WeChat.app/Contents/MacOS/WeChat"
    dbg = lldb.SBDebugger.Create()
    dbg.SetAsync(True)
    err = lldb.SBError()
    target = dbg.CreateTarget(exe)
    bp = target.BreakpointCreateByName("CCKeyDerivationPBKDF")
    if not bp.GetNumLocations():
        bp = target.BreakpointCreateByName("CCKeyDerivationPBKDF", "libcommonCrypto.dylib")
    launch = lldb.SBLaunchInfo([])
    launch.SetWorkingDirectory(str(Path(exe).parent))
    process = target.Launch(launch, err)
    if err.Fail() or not process.IsValid():
        raise SystemExit(f"launch failed (is SIP disabled? are you root?): {err.GetCString()}")
    print(f"launched WeChat under debugger pid {process.GetProcessID()}, "
          f"breakpoint at {bp.GetNumLocations()} location(s). It opens its databases now.", flush=True)

    def mem(addr, size):
        e = lldb.SBError()
        b = process.ReadMemory(addr, size, e)
        return bytes(b) if e.Success() and len(b) == size else b""

    deadline = time.monotonic() + 95
    last = 0.0
    try:
        while time.monotonic() < deadline and len(found) < len(rows):
            event = lldb.SBEvent()
            if not dbg.GetListener().WaitForEvent(1, event):
                if time.monotonic() - last > 15:
                    print(f"  verified {len(found)}/{len(rows)}; keep clicking chats…", flush=True)
                    last = time.monotonic()
                continue
            if lldb.SBProcess.GetStateFromEvent(event) != lldb.eStateStopped:
                continue
            for thread in process:
                if thread.GetStopReason() != lldb.eStopReasonBreakpoint:
                    continue
                frame = thread.GetFrameAtIndex(0)
                if not target.GetTriple().startswith("arm64"):
                    raise SystemExit("arm64 only")
                reg = lambda n: frame.FindRegister(n).GetValueAsUnsigned()
                pp, pl, sp, sl, prf, rounds = (reg("x%d" % i) for i in range(1, 7))
                if not (sl == SALT_SZ and 0 < pl <= 256 and prf == 5 and rounds in (2, 256000)):
                    continue
                salt_arg = mem(sp, SALT_SZ)
                salt = salt_arg if rounds == 256000 else macsalts.get(salt_arg)
                if salt not in salts:
                    continue
                secret = mem(pp, pl)
                key = (hashlib.pbkdf2_hmac("sha512", secret, salt, 256000, 32)
                       if rounds == 256000 else secret)
                changed = False
                for rel, page in rows:
                    if rel not in found and page[:SALT_SZ] == salt and verify_key(key, page):
                        found[rel] = key.hex()
                        changed = True
                if changed:
                    write_keys(out, found)
                    print(f"  verified {len(found)}/{len(rows)}", flush=True)
            process.Continue()
    finally:
        if process.IsValid() and process.GetState() not in (lldb.eStateExited, lldb.eStateInvalid):
            process.Kill()
        lldb.SBDebugger.Destroy(dbg)
    if found:
        write_keys(out, found)
        print(f"saved {len(found)} verified keys to {out}", flush=True)
    return 0 if found else 3


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ImportError:
        sys.exit("run with: sudo PYTHONPATH=$(/usr/bin/lldb -P) /usr/bin/python3 scripts/attach_keys.py")

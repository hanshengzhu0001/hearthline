#!/usr/bin/env bash
# Hearthline setup — one script. Idempotent.
#   ./setup.sh         deps + venv + config + knowledge index
#   ./setup.sh keys    one-time database key extraction (guides SIP)
set -euo pipefail
cd "$(dirname "$0")"
STATE="$HOME/Library/Application Support/wechat_ai"
PY=.venv/bin/python
blue(){ printf "\033[1;34m%s\033[0m\n" "$*"; }
warn(){ printf "\033[1;33m%s\033[0m\n" "$*"; }

keys(){
  command -v /usr/bin/lldb >/dev/null || { warn "Install Command Line Tools:  xcode-select --install"; exit 1; }
  if csrutil status 2>/dev/null | grep -q enabled; then
    warn "SIP is ON. macOS blocks debugging WeChat while SIP is enabled."
    warn "Reboot to Recovery (hold the power button), run  csrutil disable , reboot, open WeChat, then re-run:  ./setup.sh keys"
    warn "Re-enable afterwards with  csrutil enable . Keys only need extracting once (and after a WeChat update)."
    exit 1
  fi
  blue "Extracting your database keys (WeChat restarts under the debugger; keys saved 0600)…"
  PYTHONPATH="$(/usr/bin/lldb -P)" /usr/bin/python3 scripts/attach_keys.py
  blue "Done. You may re-enable SIP now:  csrutil enable (in Recovery)."
}

[ "${1:-}" = "keys" ] && { keys; exit 0; }

blue "1/5  Checking system…"
[ "$(uname -m)" = arm64 ] || { warn "Apple Silicon required."; exit 1; }
command -v brew >/dev/null || { warn "Install Homebrew first: https://brew.sh"; exit 1; }
command -v uv   >/dev/null || brew install uv
[ -f /opt/homebrew/lib/libopus.dylib ] || brew install opus
command -v ffmpeg >/dev/null || brew install ffmpeg

blue "2/5  Creating venv + installing…"
[ -d .venv ] || uv venv --python 3.12 .venv
uv pip install -q --python $PY -e . pytest

blue "3/5  Config…"
mkdir -p "$STATE"; chmod 700 "$STATE"
if [ ! -f "$STATE/config.toml" ]; then
  cp config.example.toml "$STATE/config.toml"; chmod 600 "$STATE/config.toml"
  warn "Edit $STATE/config.toml with your contacts and knowledge folders, then re-run ./setup.sh"
fi
if [ ! -f "$STATE/openai_key" ] && [ -z "${OPENAI_API_KEY:-}" ]; then
  warn "Set your key:  export OPENAI_API_KEY=sk-…   (or write it to $STATE/openai_key, chmod 600)"
fi

blue "4/5  Tests…"
$PY -m pytest -q

blue "5/5  Building your knowledge index…"
PYTHONPATH=src $PY - <<'PY' || true
from wechat_ai.knowledge import Knowledge
print(Knowledge().refresh())
PY

blue "✅ Ready."
echo "Next:  ./setup.sh keys        # one-time, needs SIP off"
echo "Then:  PYTHONPATH=src $PY -m wechat_ai.shadow --watch   # observe + draft, sends nothing"

"""Shadow mode: read the two parents' chats, write drafts to a local file, send nothing."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

from . import card, config, digest
from .brain import BRIEFING, EXCHANGE, REPORT, SPOKEN, Brain
from .gate import decide
from .config import Contact, contacts
from .knowledge import Knowledge
from .papers import prepare
from .voice import to_wav

DRAFTS = config.STATE / "drafts.jsonl"
QUIET_SECONDS = 45  # people send several short messages in a row


def resolve(db, name: str) -> str:
    """Exactly one contact with this remark or nickname, or stop."""
    hits = {h["username"] for h in db.search_contact(name) if name in (h.get("remark"), h.get("nick_name"))}
    hits = {h for h in hits if not h.endswith("@chatroom")}
    if len(hits) != 1:
        raise SystemExit(f"{name}: expected one contact, found {len(hits)}")
    return hits.pop()


def pending(newest_first: list[dict], me: str) -> list[dict]:
    """Messages received since the owner's last one, oldest first."""
    out = []
    for m in newest_first:
        if m.get("sender_username") == me:
            break
        out.append(m)
    return out[::-1]


def transcribe(client, silk: Path) -> str:
    with tempfile.TemporaryDirectory() as d:
        wav = to_wav(silk, Path(d) / "a.wav")
        with wav.open("rb") as f:
            return client.audio.transcriptions.create(
                model=config.TRANSCRIBE_MODEL, file=f, language="zh").text


def article(url: str) -> str:
    """Text of a WeChat article. Other hosts are left to the model's web search."""
    import urllib.request
    if not re.match(r"https?://mp\.weixin\.qq\.com/", url):
        return ""
    req = urllib.request.Request(url.replace("http://", "https://", 1), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        page = r.read(3_000_000).decode("utf-8", "replace")
    body = page.split('id="js_content"', 1)[-1]
    body = re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", body)[:12000]


class Shadow:
    def __init__(self, db, media, brain: Brain, people: list[Contact]):
        self.db, self.media, self.brain = db, media, brain
        self.me = db.get_self_info()["username"]
        self.people = {c.role: c for c in people}
        self.ids = {c.role: resolve(db, c.name) for c in people}

    def render(self, m: dict, user: str, images: list[Path], rich: bool) -> str:
        kind, text = str(m.get("type")), str(m.get("content") or "")
        try:
            if rich and kind == "图片":
                p = self.media.download_image(user, m["local_id"], str(config.STATE / "media"), shard=m.get("shard"))
                if p:
                    images.append(Path(p))
                return f"[图片{len(images)}]" if p else "[图片，本机没有缓存]"
            if rich and kind == "语音":
                p = self.media.download_voice(user, m["local_id"], str(config.STATE / "media"), shard=m.get("shard"))
                return f"[语音转文字] {transcribe(self.brain.client, Path(p))}" if p else "[语音，本机没有音频]"
            url = re.search(r"https?://[^\s\"'<>\]]+", text)
            if rich and url and (body := article(url.group().replace("&amp;", "&"))):
                return f"{text[:500]}\n[文章正文] {body}"
        except Exception as e:
            return f"[{kind}，读取失败：{type(e).__name__}]"
        return text[:1500] if kind == "文本" else f"[{kind}] {text[:500]}"

    def run_once(self, role: str) -> dict | None:
        user = self.ids[role]
        msgs = self.db.get_messages(user, limit=30)
        new = pending(msgs, self.me)
        if not new:
            return None
        images: list[Path] = []
        old = msgs[len(new):][::-1]
        history = "\n".join(f"{'我' if m.get('sender_username') == self.me else '对方'}：{self.render(m, user, [], False)}"
                            for m in old)
        incoming = "\n".join(self.render(m, user, images, True) for m in new)
        c = self.people[role]
        d = self.brain.draft(c.relation, c.style, history, incoming, tuple(images[-6:]),
                             task=self.briefing(role) + (SPOKEN if role in config.voice_replies() else ""))
        paper = None
        if d.paper_arxiv_id:
            try:
                paper = prepare(self.brain.client, d.paper_arxiv_id)
            except Exception as e:
                paper = {"error": type(e).__name__}
        # An unread message may hide something serious, so it always needs the owner.
        unread = "读取失败" in incoming or "本机没有" in incoming
        g = decide(recipient=user, incoming=incoming, draft=d.reply, model_tier=3 if unread or (paper and "error" in paper) else d.tier,
                   allowlist=frozenset(self.ids.values()))
        rec = {"at": datetime.now().isoformat(timespec="seconds"), "role": role, "seq": new[-1]["sort_seq"],
               "incoming": incoming[:3000], "reply": d.reply, "needs_reply": d.needs_reply, "tier": int(g.tier),
               "reasons": g.reasons, "why": d.why, "forward": d.forward and d.forward.model_dump(),
               "paper": paper, "card": self.card(d)}
        return self._save(rec)

    def briefing(self, role: str) -> str:
        text = config.briefing(role)
        return BRIEFING + text if text else ""

    def card(self, d) -> dict | None:
        """A checked picture for the paper under discussion. Without one, the text goes alone."""
        if not (d.needs_reply and d.card_arxiv_id):
            return None
        try:
            return card.make(self.brain.client, d.card_arxiv_id)
        except Exception as e:
            print(f"no card: {type(e).__name__}", file=sys.stderr, flush=True)
            return None

    def digest(self, who: str, day: date, reply: str, pic: dict | None) -> dict | None:
        """The report as a PDF, when there is a checked paper to explain in it. Without one, the text goes."""
        if not pic:
            return None
        try:
            return digest.make(self.brain.client, who, day, reply, pic)
        except Exception as e:
            print(f"no document: {type(e).__name__}", file=sys.stderr, flush=True)
            return None

    def covered(self, user: str) -> str:
        """arXiv ids the owner's side has already sent to this person."""
        ids = {i for m in self.db.get_messages(user, limit=400) if m.get("sender_username") == self.me
               for i in re.findall(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})", str(m.get("content") or ""))}
        return "、".join(sorted(ids)) or "无"

    def topics(self, user: str) -> str:
        """Articles and repos this person shared lately, newest first, without forwarded chats."""
        out: list[str] = []
        for m in self.db.get_messages(user, limit=400):
            text = str(m.get("content") or "")
            if m.get("sender_username") == self.me or str(m.get("type")) in ("图片", "语音", "音视频通话", "系统消息"):
                continue
            card = re.search(r"<title>(.*?)</title>", text, re.S)
            if card and not re.search(r"<type>5</type>", text):
                continue  # only links; forwarded chats, quotes and files are private or empty
            url = re.search(r"https?://[^\s\"'<>\]]+", text)
            if not url:
                continue
            link = url.group().replace("&amp;", "&")
            item = f"- {card.group(1).strip() if card else text[:200]} {link if len(link) < 200 else ''}"
            if len(out) < 3:
                try:
                    item += f"\n  正文节选：{article(link)[:2500]}"
                except Exception:
                    pass
            out.append(item)
            if len(out) == 10:
                break
        return "\n".join(out)

    def report(self, role: str, day: date) -> dict:
        """Draft an unprompted summary of `day` from the owner's own notes."""
        user, c = self.ids[role], self.people[role]
        msgs = self.db.get_messages(user, limit=30)
        history = "\n".join(f"{'我' if m.get('sender_username') == self.me else '对方'}：{self.render(m, user, [], False)}"
                            for m in msgs[::-1])
        hours = int((datetime.now() - datetime.combine(day, datetime.min.time())).total_seconds() // 3600) + 1
        task = REPORT.replace("{day}", f"{day:%Y-%m-%d}")
        if c.style == "persuasive" and (topics := self.topics(user)):
            task += EXCHANGE.replace("{done}", self.covered(user)).replace("{topics}", topics)
        task += self.briefing(role)
        d = self.brain.draft(c.relation, c.style, history, "（无）", task=task, hours=hours)
        g = decide(recipient=user, incoming="", draft=d.reply, model_tier=d.tier, allowlist=frozenset(self.ids.values()))
        pic = self.card(d)
        return self._save({"at": datetime.now().isoformat(timespec="seconds"), "role": role, "kind": "report",
                           "seq": msgs[0]["sort_seq"] if msgs else 0, "incoming": "", "reply": d.reply,
                           "needs_reply": d.needs_reply, "tier": int(g.tier), "reasons": g.reasons, "why": d.why,
                           "forward": d.forward and d.forward.model_dump(), "paper": None, "card": pic,
                           "doc": self.digest(c.relation, day, d.reply, pic)})

    def _save(self, rec: dict) -> dict:
        with open(os.open(DRAFTS, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec


def build() -> Shadow:
    from wechatcli import MediaDownloader, WeChatDB
    os.umask(0o077)
    people = contacts()
    if not people:
        raise SystemExit("no contacts configured; copy config.example.toml to STATE/config.toml")
    know = Knowledge()
    know.refresh()
    db = WeChatDB()
    return Shadow(db, MediaDownloader(db), Brain(know), people)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--watch", action="store_true")
    args = ap.parse_args()
    s = build()
    db = s.db
    done: dict[str, int] = {}
    while True:
        for role in s.ids:
            try:
                last = db.get_messages(s.ids[role], limit=1)
                if not last or last[0]["sort_seq"] == done.get(role):
                    continue
                if args.watch and time.time() - last[0]["create_time"] < QUIET_SECONDS:
                    continue
                rec = s.run_once(role)
                done[role] = last[0]["sort_seq"]
                if rec:
                    print(f"{rec['at']} {role} tier={rec['tier']} {rec['reasons']} draft saved", flush=True)
            except Exception as e:
                if not args.watch:
                    raise
                print(f"{role}: {type(e).__name__}", file=sys.stderr, flush=True)
        if not args.watch:
            return
        time.sleep(10)


if __name__ == "__main__":
    main()

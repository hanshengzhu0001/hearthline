"""Local full-text index over the owner's project folders."""
from __future__ import annotations

import logging
import re
import sqlite3
import time
import zipfile
from pathlib import Path

from . import config

SUFFIXES = {".md", ".txt", ".pdf", ".docx"}
CHUNK = 1500


def allowed(path: Path) -> bool:
    low = str(path).lower()
    return path.suffix.lower() in SUFFIXES and not any(x in low for x in config.EXCLUDE)


def extract(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        logging.getLogger("pypdf").setLevel(logging.CRITICAL)
        return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages[:40])
    if path.suffix.lower() == ".docx":
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        return re.sub(r"<[^>]+>", "", xml.replace("</w:p>", "\n"))
    return path.read_text("utf-8", "replace")


class Knowledge:
    def __init__(self, db: Path | None = None, root: Path = config.DESKTOP,
                 sources: tuple[str, ...] | None = None):
        sources = config.sources() if sources is None else sources
        self.root, self.sources = root, tuple(sources)
        self.con = sqlite3.connect(db or config.STATE / "knowledge.db", check_same_thread=False)
        self.con.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, mtime REAL)")
        self.con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(path, body, tokenize='trigram')")

    def _files(self) -> dict[str, Path]:
        return {str(p.relative_to(self.root)): p for s in self.sources
                for p in (self.root / s).rglob("*") if p.is_file() and allowed(p.relative_to(self.root))}

    def refresh(self) -> dict[str, int]:
        files, known = self._files(), dict(self.con.execute("SELECT path, mtime FROM files"))
        stats = {"files": len(files), "updated": 0, "failed": 0}
        for rel in known.keys() - files.keys():
            self._drop(rel)
        for rel, path in files.items():
            mtime = path.stat().st_mtime
            if known.get(rel) == mtime:
                continue
            self._drop(rel)
            try:
                text = extract(path)
            except Exception:
                stats["failed"] += 1
                text = ""
            self.con.executemany("INSERT INTO chunks VALUES(?,?)",
                                 [(rel, text[i:i + CHUNK]) for i in range(0, len(text), CHUNK)])
            self.con.execute("INSERT INTO files VALUES(?,?)", (rel, mtime))
            stats["updated"] += 1
        self.con.commit()
        return stats

    def _drop(self, rel: str) -> None:
        self.con.execute("DELETE FROM chunks WHERE path=?", (rel,))
        self.con.execute("DELETE FROM files WHERE path=?", (rel,))

    def search(self, query: str, limit: int = 6) -> list[dict[str, str]]:
        terms = [t for t in re.findall(r"\w+", query) if len(t) >= 3][:12]
        if not terms:
            return []
        rows = self.con.execute(
            "SELECT path, body FROM chunks WHERE chunks MATCH ? ORDER BY rank LIMIT ?",
            (" OR ".join(f'"{t}"' for t in terms), limit))
        return [{"path": p, "text": b} for p, b in rows]

    def recent(self, hours: int = 24) -> list[dict[str, str]]:
        """Notes changed lately: the evidence for a daily report."""
        cut = time.time() - hours * 3600
        notes = [(p.stat().st_mtime, r, p) for r, p in self._files().items()
                 if p.suffix == ".md" and p.stat().st_mtime > cut]
        return [{"path": r, "text": p.read_text("utf-8", "replace")[-2500:]}
                for _, r, p in sorted(notes, reverse=True)[:8]]

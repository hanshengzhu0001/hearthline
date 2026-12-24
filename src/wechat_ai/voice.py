"""Decode WeChat 4.x voice to WAV.

WeChat ships two voice containers, sometimes with a leading 0x02 byte:
  - '#!OPUS_RAW_V1' + 3 header bytes, then [uint16 LE len][opus packet]  (4.2.x)
  - '#!SILK_V3'                     , then [uint16 LE len][silk frame]    (older)
Both frame the same way. Opus packets go through libopus; SILK frames are
repacked into a clean reference stream for pysilk. Output is mono 16-bit WAV.
"""
from __future__ import annotations

import ctypes
import struct
import wave
from ctypes.util import find_library
from io import BytesIO
from pathlib import Path

OPUS_MAGIC = b"#!OPUS_RAW_V1"
SILK_MAGIC = b"#!SILK_V3"
OPUS_RATE, SILK_RATE = 16000, 24000
MAX_FRAME = 5760


def split(blob: bytes) -> tuple[str, list[bytes]]:
    if blob[:1] == b"\x02" and blob[1:].startswith((OPUS_MAGIC, SILK_MAGIC)):
        blob = blob[1:]
    if blob.startswith(OPUS_MAGIC):
        kind, j = "opus", len(OPUS_MAGIC) + 3
    elif blob.startswith(SILK_MAGIC):
        kind, j = "silk", len(SILK_MAGIC)
    else:
        raise ValueError("not WeChat voice")
    out, n = [], len(blob)
    while j + 2 <= n:
        ln = struct.unpack_from("<H", blob, j)[0]
        j += 2
        if ln == 0 or ln > 2000 or j + ln > n:
            break
        out.append(blob[j:j + ln])
        j += ln
    return kind, out


def _libopus() -> ctypes.CDLL:
    for name in ("/opt/homebrew/lib/libopus.dylib", "/usr/local/lib/libopus.dylib",
                 find_library("opus"), "libopus.dylib"):
        if name:
            try:
                return ctypes.CDLL(name)
            except OSError:
                continue
    raise RuntimeError("libopus not found (brew install opus)")


def _opus_pcm(frames: list[bytes]) -> bytes:
    lib = _libopus()
    lib.opus_decoder_create.restype = ctypes.c_void_p
    err = ctypes.c_int()
    dec = lib.opus_decoder_create(OPUS_RATE, 1, ctypes.byref(err))
    if err.value or not dec:
        raise RuntimeError(f"opus_decoder_create failed: {err.value}")
    try:
        pcm = (ctypes.c_int16 * MAX_FRAME)()
        out = bytearray()
        for pkt in frames:
            n = lib.opus_decode(ctypes.c_void_p(dec), pkt, len(pkt), pcm, MAX_FRAME, 0)
            if n > 0:
                out += bytes(pcm)[: n * 2]
        return bytes(out)
    finally:
        lib.opus_decoder_destroy(ctypes.c_void_p(dec))


def _silk_pcm(frames: list[bytes]) -> bytes:
    import pysilk
    stream = SILK_MAGIC + b"".join(struct.pack("<H", len(f)) + f for f in frames)
    out = BytesIO()
    pysilk.decode(BytesIO(stream), out, SILK_RATE)
    return out.getvalue()


def to_wav(src: Path, wav_path: Path) -> Path:
    kind, frames = split(src.read_bytes())
    if not frames:
        raise ValueError("no voice frames")
    pcm, rate = (_opus_pcm(frames), OPUS_RATE) if kind == "opus" else (_silk_pcm(frames), SILK_RATE)
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return wav_path

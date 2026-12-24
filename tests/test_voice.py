import struct

import pytest
from wechat_ai.voice import OPUS_MAGIC, SILK_MAGIC, split


def build(packets, magic=OPUS_MAGIC, hdr=b"\x02\x01\x00"):
    out = magic + hdr
    for p in packets:
        out += struct.pack("<H", len(p)) + p
    return out


def test_frames_parses_length_prefixed_packets():
    pkts = [b"a" * 253, b"b" * 1, b"c" * 161]
    assert split(build(pkts)) == ('opus', pkts)


def test_silk_and_leading_prefix():
    pkts = [b"a" * 17, b"b" * 39]
    assert split(build(pkts, SILK_MAGIC, b"")) == ('silk', pkts)
    assert split(b"\x02" + build(pkts)) == ('opus', pkts)


def test_rejects_non_wechat_voice():
    with pytest.raises(ValueError):
        split(b"OggS....")


def test_frames_stops_on_truncation():
    blob = OPUS_MAGIC + b"\x02\x01\x00" + struct.pack("<H", 500) + b"short"
    assert split(blob) == ('opus', [])

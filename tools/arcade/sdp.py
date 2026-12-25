# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Arcade sound packs (data/sound/*.sdp) -> lists and WAV samples."""
import collections
import os
import struct
import sys
import wave

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA, out

SOUND = os.path.join(DATA, "sound")

STEP = [256, 272, 304, 336, 368, 400, 448, 496, 544, 592, 656, 720, 800, 880, 960,
        1056, 1168, 1280, 1408, 1552, 1712, 1888, 2080, 2288, 2512, 2768, 3040, 3344,
        3680, 4048, 4464, 4912, 5392, 5936, 6528, 7184, 7904, 8704, 9568, 10528, 11584,
        12736, 14016, 15408, 16960, 18656, 20512, 22576, 24832]
INDEX = [-1, -1, -1, -1, 2, 4, 6, 8]


class Entry:
    __slots__ = ("id", "fmt", "group", "vol", "off", "size", "loop", "rate", "name")

    @property
    def channels(self):
        return 1 if self.group == 4 else 2

    @property
    def pcm16(self):
        return self.group == 1

    @property
    def seconds(self):
        if self.pcm16:
            return self.size / 4 / self.rate
        return self.size * 2 / self.channels / self.rate

    def decode(self, data):
        if self.pcm16:
            return list(struct.unpack("<%dh" % (len(data) // 2), data[:len(data) // 2 * 2]))
        return adpcm_decode(data, self.channels)


def read_pack(path):
    with open(path, "rb") as f:
        count, kind = struct.unpack("<II", f.read(8))
        f.seek(0x40)
        table = f.read(count * 0x40)
    base = 0x40 + count * 0x40
    entries = []
    for i in range(count):
        e = Entry()
        (e.id, e.fmt, _, e.group, e.vol, _, e.off, e.size, e.loop, e.rate) = struct.unpack_from(
            "<IHHIiIIIII", table, i * 0x40)
        e.name = table[i * 0x40 + 0x24:i * 0x40 + 0x40].split(b"\0")[0].decode("ascii", "replace")
        e.off += base
        entries.append(e)
    return kind, entries


def adpcm_decode(data, channels):
    """Konami's OKI-style ADPCM: 49 steps, high nibble first, predictor clamped to [-32767, 32767]."""
    pred = [0, 0]
    idx = [0, 0]
    outs = []
    for b in data:
        for k, nib in enumerate((b >> 4, b & 15)):
            ch = k if channels == 2 else 0
            step = STEP[idx[ch]]
            diff = step >> 3
            if nib & 4:
                diff += step
            if nib & 2:
                diff += step >> 1
            if nib & 1:
                diff += step >> 2
            p = pred[ch] - diff if nib & 8 else pred[ch] + diff
            pred[ch] = -32767 if p < -32767 else (32767 if p > 32767 else p)
            i = idx[ch] + INDEX[nib & 7]
            idx[ch] = 0 if i < 0 else (48 if i > 48 else i)
            outs.append(pred[ch])
    return outs


def clip_entry(pack, name):
    """the entry of the clip `name` in SOUND/pack."""
    path = os.path.join(SOUND, pack)
    e = next((x for x in read_pack(path)[1] if x.name == name), None)
    if e is None:
        raise SystemExit("%s: no clip %s" % (path, name))
    return e


def read_clip(pack, name):
    """(entry, decoded samples, interleaved) of the clip `name` in SOUND/pack."""
    e = clip_entry(pack, name)
    with open(os.path.join(SOUND, pack), "rb") as f:
        f.seek(e.off)
        return e, e.decode(f.read(e.size))


def write_wav(path, samples, channels, rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<%dh" % len(samples), *samples))


def packs():
    return sorted(f for f in os.listdir(SOUND) if f.endswith(".sdp"))


def main(argv):
    cmd = argv[0] if argv else "summary"
    if cmd == "list":
        kind, ents = read_pack(argv[1] if os.path.isabs(argv[1]) else os.path.join(SOUND, argv[1]))
        n = int(argv[2]) if len(argv) > 2 else len(ents)
        for e in ents[:n]:
            print("%6d %-24s owner%d codec%d %5d Hz %8.2f s loop=%s vol=%d" % (
                e.id, e.name, e.fmt, e.group, e.rate, e.seconds,
                "-" if e.loop == 0xFFFFFFFF else e.loop, e.vol))
        print("%d entries (kind %d)" % (len(ents), kind))
    elif cmd == "summary":
        for p in packs():
            kind, ents = read_pack(os.path.join(SOUND, p))
            pre = collections.Counter("_".join(e.name.split("_")[:2])[:8] for e in ents)
            print("%-24s %5d clips %8.1f min  rates %s  prefixes %s" % (
                p, len(ents), sum(e.seconds for e in ents) / 60,
                sorted(set(e.rate for e in ents)), dict(pre.most_common(6))))
    elif cmd == "names":
        with open(out("sdp_names.tsv"), "w", encoding="utf-8") as f:
            f.write("pack\tname\tid\tseconds\trate\tchannels\n")
            for p in packs():
                kind, ents = read_pack(os.path.join(SOUND, p))
                for e in ents:
                    f.write("%s\t%s\t%d\t%.3f\t%d\t%d\n" % (p, e.name, e.id, e.seconds, e.rate, e.channels))
        print(out("sdp_names.tsv"))
    elif cmd == "wav":
        path = argv[1] if os.path.isabs(argv[1]) else os.path.join(SOUND, argv[1])
        kind, ents = read_pack(path)
        want = set(argv[2:])
        with open(path, "rb") as f:
            for i, e in enumerate(ents):
                if want and e.name not in want and str(i) not in want:
                    continue
                f.seek(e.off)
                pcm = e.decode(f.read(e.size))
                dst = out("sound", os.path.splitext(os.path.basename(path))[0], e.name + ".wav")
                write_wav(dst, pcm, e.channels, e.rate)
                print(dst, "%.2f s" % e.seconds)


if __name__ == "__main__":
    main(sys.argv[1:])

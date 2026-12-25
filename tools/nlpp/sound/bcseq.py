# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Offline renderer for the sequence sounds of a CSAR (LP2_CTR.bcsar)."""
import argparse
import math
import os
import random
import struct
import sys

import numpy as np

import bcsar
import bcstm

RATE = 32000
LOOP_MIN_SECONDS = 10.0
MAX_SECONDS = 60.0
PEAK = 0.89
DRY_TICKS = 20000
ENV_MIN = -904.0
FRAME_MS = 5.0
ATTACK_TABLE = (0, 1, 5, 14, 26, 38, 51, 63, 73, 84, 92, 100, 109, 116, 123, 127,
                132, 137, 143)


class Archive:
    """the parts of a CSAR a sequence needs: sequence details, banks, wave archives and the files they name (internal ones from the FILE block, external ones next to the archive)."""

    def __init__(self, path=bcsar.BCSAR):
        self.path = path
        self.d = d = open(path, 'rb').read()
        blocks = {}
        for i in range(struct.unpack_from('<H', d, 0x10)[0]):
            t, _, off, size = struct.unpack_from('<HHII', d, 0x14 + i * 12)
            blocks[t] = off
        I = blocks[0x2001] + 8
        self.file_base = blocks[0x2002] + 8
        self.refs = {}
        for k in range(8):
            t, off = bcsar._ref(d, I + k * 8)
            self.refs[t] = I + off
        self.sounds = bcsar._table(d, self.refs[0x2100])
        self.banks = bcsar._table(d, self.refs[0x2101])
        self.wars = bcsar._table(d, self.refs[0x2103])
        self.files = bcsar._table(d, self.refs[0x2106])
        self._cache = {}

    def file(self, fid):
        """bytes of file `fid`, None when it is not in this archive."""
        if fid >= len(self.files):
            return None
        _, e = self.files[fid]
        t, fo = bcsar._ref(self.d, e)
        if t == 0x220C:
            _, _, off, size = struct.unpack_from('<HHiI', self.d, e + fo)
            if off < 0:
                return None
            return self.d[self.file_base + off:self.file_base + off + size]
        if t == 0x220D:
            rel = self.d[e + fo:self.d.index(b'\0', e + fo)].decode('ascii')
            p = os.path.join(os.path.dirname(self.path), rel)
            return open(p, 'rb').read() if os.path.exists(p) else None
        return None

    def sequence(self, index):
        """{file, banks: [bank index], start} of sound `index`, None if no sequence."""
        _, e = self.sounds[index]
        fid = struct.unpack_from('<I', self.d, e)[0]
        dt, do = bcsar._ref(self.d, e + 0x0C)
        if dt != 0x2203:
            return None
        x = e + do
        bt, bo = bcsar._ref(self.d, x)
        n = struct.unpack_from('<I', self.d, x + bo)[0]
        banks = [struct.unpack_from('<I', self.d, x + bo + 4 + 4 * i)[0] & 0xFFFFFF
                 for i in range(n)]
        flags = struct.unpack_from('<I', self.d, x + 0x0C)[0]
        start = struct.unpack_from('<I', self.d, x + 0x10)[0] if flags & 1 else 0
        return {'file': fid, 'banks': banks, 'start': start}

    def bank(self, index):
        """parsed Bank of bank table entry `index` (cached), None if unavailable."""
        key = ('bank', index)
        if key not in self._cache:
            b = None
            if index < len(self.banks):
                _, e = self.banks[index]
                fid = struct.unpack_from('<I', self.d, e)[0]
                data = self.file(fid)
                if data:
                    b = Bank(data, self)
            self._cache[key] = b
        return self._cache[key]

    def war(self, item):
        """parsed WaveArchive of wave archive item id `item` (cached)."""
        key = ('war', item & 0xFFFFFF)
        if key not in self._cache:
            w = None
            i = item & 0xFFFFFF
            if i < len(self.wars):
                _, e = self.wars[i]
                data = self.file(struct.unpack_from('<I', self.d, e)[0])
                if data:
                    w = WaveArchive(data)
            self._cache[key] = w
        return self._cache[key]


def _blocks(d):
    out = {}
    for i in range(struct.unpack_from('<H', d, 0x10)[0]):
        t, _, off, size = struct.unpack_from('<HHii', d, 0x14 + i * 12)
        out[t] = (off, size)
    return out


class WaveArchive:
    def __init__(self, d):
        self.d = d
        b = _blocks(d)
        info = b[0x6800][0] + 8
        self.base = b[0x6801][0] + 8
        n = struct.unpack_from('<I', d, info)[0]
        self.entries = [struct.unpack_from('<HHiI', d, info + 4 + 12 * i)[2:] for i in range(n)]
        self._waves = {}

    def wave(self, index):
        """Wave of entry `index` (decoded once), None if missing or not decodable."""
        if index not in self._waves:
            w = None
            if index < len(self.entries):
                off, size = self.entries[index]
                w = Wave.parse(self.d[self.base + off:self.base + off + size])
            self._waves[index] = w
        return self._waves[index]


class Wave:
    """decoded CWAV: pcm float32 [channels][samples] in -1..1, rate, loop."""

    def __init__(self, pcm, rate, loop, loop_start):
        self.pcm, self.rate, self.loop, self.loop_start = pcm, rate, loop, loop_start
        self.length = pcm.shape[1]

    @staticmethod
    def parse(d):
        if d[:4] != b'CWAV':
            return None
        b = _blocks(d)
        info = b[0x7000][0] + 8
        data = b[0x7001][0] + 8
        enc, loop, rate, ls, le = struct.unpack_from('<BBxxIII', d, info)
        tab = info + 0x14
        chans = []
        for c in range(struct.unpack_from('<I', d, tab)[0]):
            _, co = bcsar._ref(d, tab + 4 + 8 * c)
            ce = tab + co
            _, so = bcsar._ref(d, ce)
            at, ao = bcsar._ref(d, ce + 8)
            src = data + so
            if enc == 2:
                a = ce + ao
                coefs = struct.unpack_from('<16h', d, a)
                nbytes = (le + 13) // 14 * 8
                s = bcstm.decode_adpcm(d[src:src + nbytes], coefs, le)
                chans.append(s.astype(np.float32) / 32768.0)
            elif enc == 1:
                chans.append(np.frombuffer(d, '<i2', le, src).astype(np.float32) / 32768.0)
            elif enc == 0:
                chans.append(np.frombuffer(d, np.int8, le, src).astype(np.float32) / 128.0)
            else:
                return None
        if not chans or le == 0:
            return None
        return Wave(np.stack(chans), rate, bool(loop), min(ls, le - 1))


class Bank:
    def __init__(self, d, archive):
        self.d, self.archive = d, archive
        info = _blocks(d)[0x5800][0] + 8
        _, wo = bcsar._ref(d, info)
        _, io = bcsar._ref(d, info + 8)
        w = info + wo
        self.wave_ids = [struct.unpack_from('<II', d, w + 4 + 8 * i)
                         for i in range(struct.unpack_from('<I', d, w)[0])]
        t = info + io
        self.instruments = []
        for i in range(struct.unpack_from('<I', d, t)[0]):
            rt, ro = bcsar._ref(d, t + 4 + 8 * i)
            self.instruments.append(t + ro if rt == 0x5900 else None)

    def _pick(self, at, value):
        """offset of the entry a region table at `at` selects for value (key or velocity), None if none."""
        d = self.d
        t, o = bcsar._ref(d, at)
        tab = at + o
        if t == 0x6000:
            rt, ro = bcsar._ref(d, tab)
            return tab + ro if ro >= 0 and rt else None
        if t == 0x6001:
            n = d[tab]
            bounds = d[tab + 4:tab + 4 + n]
            refs = tab + 4 + (n + 3) // 4 * 4
            for i, hi in enumerate(bounds):
                if value <= hi:
                    rt, ro = bcsar._ref(d, refs + 8 * i)
                    return tab + ro if rt else None
            return None
        if t == 0x6002:
            lo, hi = d[tab], d[tab + 1]
            if not lo <= value <= hi:
                return None
            rt, ro = bcsar._ref(d, tab + 4 + 8 * (value - lo))
            return tab + ro if rt else None
        return None

    def region(self, prg, key, velocity):
        """the velocity region for (instrument, key, velocity) as a dict, None if none."""
        if prg >= len(self.instruments) or self.instruments[prg] is None:
            return None
        k = self._pick(self.instruments[prg], key)
        v = self._pick(k, velocity) if k is not None else None
        if v is None:
            return None
        d = self.d
        widx, flags = struct.unpack_from('<II', d, v)
        r = {'key': 60, 'volume': 127, 'pan': 64, 'pitch': 1.0, 'ignore_off': False,
             'adsr': (127, 127, 127, 0, 127)}
        p = v + 8
        for bit in range(32):
            if not flags >> bit & 1:
                continue
            if bit == 0:
                r['key'] = d[p]
            elif bit == 1:
                r['volume'] = d[p]
            elif bit == 2:
                r['pan'] = d[p]
            elif bit == 3:
                r['pitch'] = struct.unpack_from('<f', d, p)[0]
            elif bit == 4:
                r['ignore_off'] = bool(d[p])
            elif bit == 9:
                e = v + struct.unpack_from('<I', d, p)[0]
                _, eo = bcsar._ref(d, e)
                r['adsr'] = tuple(d[e + eo:e + eo + 5])
            p += 4
        if widx >= len(self.wave_ids):
            return None
        war_id, wave_index = self.wave_ids[widx]
        war = self.archive.war(war_id)
        r['wave'] = war.wave(wave_index) if war else None
        return r if r['wave'] is not None else None


def _attack_factor(a):
    a = max(0, min(127, a))
    f = (ATTACK_TABLE[127 - a] if a >= 109 else 255 - a) / 256.0
    return f ** (1.0 / FRAME_MS)


def _rate(r):
    """decay / release speed in 0.1 dB per ms."""
    r = max(0, min(127, r))
    if r == 127:
        per_frame = 65535.0
    elif r == 126:
        per_frame = 120.0
    elif r < 50:
        per_frame = (r * 2 + 1) / 128.0
    else:
        per_frame = 60.0 / (126 - r)
    return per_frame / FRAME_MS


def _sustain_level(s):
    if s <= 0:
        return ENV_MIN
    return max(ENV_MIN, 200.0 * math.log10((s / 127.0) ** 2))


class Envelope:
    def __init__(self, adsr):
        a, d, s, _, r = adsr
        self.attack = _attack_factor(a)
        self.decay = _rate(d)
        self.sustain = _sustain_level(s)
        self.release = _rate(r)
        self.phase = 'attack'
        self.value = ENV_MIN if self.attack > 0 else 0.0
        if self.attack == 0:
            self.phase = 'decay'

    def note_off(self):
        self.phase = 'release'

    def advance(self, ms):
        if self.phase == 'attack':
            if self.attack <= 0 or self.value >= -1.0 / 32:
                self.value, self.phase = 0.0, 'decay'
            else:
                need = math.log((1.0 / 32) / -self.value) / math.log(self.attack)
                if ms < need:
                    self.value *= self.attack ** ms
                    return
                ms -= need
                self.value, self.phase = 0.0, 'decay'
        if self.phase == 'decay':
            self.value -= self.decay * ms
            if self.value <= self.sustain:
                self.value, self.phase = self.sustain, 'sustain'
        elif self.phase == 'release':
            self.value = max(ENV_MIN, self.value - self.release * ms)

    def gain(self):
        return 0.0 if self.value <= ENV_MIN else 10.0 ** (self.value / 200.0)


_ramps = {}


def _ramp(n):
    """float32 [0, 1/n, ..., (n-1)/n] (shared, read-only)."""
    r = _ramps.get(n)
    if r is None:
        r = _ramps[n] = np.arange(n, dtype=np.float32) / n
    return r


class Voice:
    def __init__(self, track, region, key, velocity, length):
        self.track = track
        self.region = region
        self.wave = region['wave']
        self.key = key
        self.velocity = velocity
        self.length = length
        self.pos = 0.0
        self.done = False
        adsr = list(region['adsr'])
        for i, v in enumerate(track.adsr):
            if v is not None:
                adsr[(0, 1, 2, 4)[i]] = v
        self.env = Envelope(adsr)
        self.off = False

    def note_off(self):
        if not self.off and not self.region['ignore_off']:
            self.off = True
            self.env.note_off()

    def render(self, n, out):
        """add n samples to out [2][n]."""
        t = self.track
        w = self.wave
        semis = (self.key - self.region['key'] + t.transpose
                 + t.bend / 128.0 * t.bend_range)
        step = w.rate / RATE * self.region['pitch'] * 2.0 ** (semis / 12.0)
        ramp = _ramp(n)
        idx = self.pos + step * n * ramp.astype(np.float64)
        end_pos = self.pos + step * n
        valid = n
        if w.loop:
            span = w.length - w.loop_start
            if end_pos >= w.length:
                over = idx >= w.length
                idx[over] = w.loop_start + np.mod(idx[over] - w.loop_start, span)
                end_pos = w.loop_start + (end_pos - w.loop_start) % span
        elif end_pos >= w.length - 1:
            valid = int(np.searchsorted(idx, w.length - 1, side='left'))
            idx = idx[:valid]
            self.done = True
        self.pos = end_pos
        g0 = self.env.gain()
        self.env.advance(n * 1000.0 / RATE)
        g1 = self.env.gain()
        if self.off and g1 == 0.0:
            self.done = True
        if valid == 0 or (g0 == 0.0 and g1 == 0.0):
            return
        i0 = idx.astype(np.int64)
        frac = (idx - i0).astype(np.float32)
        i1 = i0 + 1
        if w.loop:
            i1[i1 >= w.length] = w.loop_start
        env = g0 + (g1 - g0) * ramp[:valid]
        amp = ((self.velocity / 127.0) ** 2 * (t.volume / 127.0) ** 2
               * (t.volume2 / 127.0) ** 2 * (t.player.main_volume / 127.0) ** 2
               * (self.region['volume'] / 127.0) ** 2)
        p = max(-1.0, min(1.0, (t.pan - 64) / 63.0 + (self.region['pan'] - 64) / 63.0))
        left, right = math.sqrt(min(1.0, 1.0 - p)), math.sqrt(min(1.0, 1.0 + p))
        s = None
        for c, g in enumerate((left, right)):
            if s is None or w.pcm.shape[0] > 1:
                ch = w.pcm[min(c, w.pcm.shape[0] - 1)]
                a = ch[i0]
                s = (a + (ch[i1] - a) * frac) * env
            out[c, :valid] += s * (amp * g)


class Track:
    def __init__(self, player, index, pc):
        self.player, self.index, self.pc = player, index, pc
        self.wait = 0
        self.alive = True
        self.stack = []
        self.vars = [-1] * 16
        self.cond = True
        self.prg = 0
        self.volume = 127
        self.volume2 = 127
        self.pan = 64
        self.transpose = 0
        self.bend = 0
        self.bend_range = 2
        self.tie = False
        self.note_wait = True
        self.mono = False
        self.adsr = [None, None, None, None]
        self.voices = []
        self.wait_voice = None
        self.looped_back = False

    def u8(self):
        v = self.player.code[self.pc]
        self.pc += 1
        return v

    def s8(self):
        v = self.u8()
        return v - 256 if v >= 128 else v

    def u16(self):
        v = struct.unpack_from('>H', self.player.code, self.pc)[0]
        self.pc += 2
        return v

    def s16(self):
        v = struct.unpack_from('>h', self.player.code, self.pc)[0]
        self.pc += 2
        return v

    def u24(self):
        c = self.player.code
        v = c[self.pc] << 16 | c[self.pc + 1] << 8 | c[self.pc + 2]
        self.pc += 3
        return v

    def varlen(self):
        v = 0
        while True:
            b = self.u8()
            v = v << 7 | b & 0x7F
            if not b & 0x80:
                return v

    def var(self, i):
        if i < 16:
            return self.player.vars[i]
        if i < 32:
            return self.player.globals[i - 16]
        return self.vars[i - 32] if i < 48 else 0

    def set_var(self, i, v):
        v = max(-32768, min(32767, int(v)))
        if i < 16:
            self.player.vars[i] = v
        elif i < 32:
            self.player.globals[i - 16] = v
        elif i < 48:
            self.vars[i - 32] = v

    def last_arg(self, mode, read):
        """the command's last argument: as coded, random or from a variable."""
        if mode == 'random':
            lo, hi = self.s16(), self.s16()
            return self.player.rng.randint(min(lo, hi), max(lo, hi))
        if mode == 'var':
            return self.var(self.u8())
        return read()

    def step(self):
        """run commands until the track waits or ends."""
        guard = 0
        while self.alive and self.wait == 0 and self.wait_voice is None:
            guard += 1
            if guard > 10000 or self.pc >= len(self.player.code):
                self.alive = False
                return
            self.command()

    def command(self):
        p = self.player
        at = self.pc
        op = self.u8()
        mode = None
        run = True
        timed = None
        while 0xA0 <= op <= 0xA5:
            if op == 0xA0:
                mode = 'random'
            elif op == 0xA1:
                mode = 'var'
            elif op == 0xA2:
                run = self.cond
            else:
                timed = op
            op = self.u8()
        if op < 0x80:
            vel = self.u8()
            length = self.last_arg(mode, self.varlen)
            if run:
                self.note(op, vel, length)
            return
        if op == 0x80:
            arg = self.last_arg(mode, self.varlen)
            if run:
                self.wait = max(0, arg)
        elif op == 0x81:
            arg = self.last_arg(mode, self.varlen)
            if run:
                self.prg = arg
        elif op == 0x88:
            n = self.u8()
            off = self.u24()
            if run:
                p.open_track(n, off)
        elif op == 0x89:
            off = self.u24()
            if run:
                if off <= at:
                    p.loop_back(self)
                self.pc = off
        elif op == 0x8A:
            off = self.u24()
            if run:
                self.stack.append(('call', self.pc))
                self.pc = off
        elif 0xB0 <= op <= 0xDF:
            arg = self.last_arg(mode, self.u8)
            if op in (0xC3, 0xC4) and mode is None and arg >= 128:
                arg -= 256
            if run:
                self.set_param(op, arg)
        elif 0xE0 <= op <= 0xEF:
            arg = self.last_arg(mode, self.s16)
            if run and op == 0xE1:
                p.tempo = max(1, arg)
        elif op == 0xF0:
            self.extended(mode, run)
        elif op == 0xFB:
            pass
        elif op == 0xFC:
            if run:
                self.loop_end()
        elif op == 0xFD:
            if run:
                while self.stack and self.stack[-1][0] != 'call':
                    self.stack.pop()
                if self.stack:
                    self.pc = self.stack.pop()[1]
                else:
                    self.alive = False
        elif op == 0xFE:
            self.u16()
        elif op == 0xFF:
            if run:
                self.alive = False
        else:
            p.unknown.add(op)
            self.alive = False
            return
        if timed == 0xA3:
            self.s16()
        elif timed == 0xA4:
            self.s16()
            self.s16()
        elif timed == 0xA5:
            self.u8()

    def set_param(self, op, v):
        if op == 0xB0:
            self.player.timebase = max(1, v)
        elif op == 0xB2:
            self.mono = bool(v)
        elif op == 0xC0:
            self.pan = v
        elif op == 0xC1:
            self.volume = v
        elif op == 0xC2:
            self.player.main_volume = v
        elif op == 0xC3:
            self.transpose = v
        elif op == 0xC4:
            self.bend = v
        elif op == 0xC5:
            self.bend_range = v
        elif op == 0xC7:
            self.note_wait = bool(v)
        elif op == 0xC8:
            self.tie = bool(v)
            if not v:
                for vo in self.voices:
                    vo.note_off()
        elif op in (0xD0, 0xD1, 0xD2, 0xD3):
            self.adsr[op - 0xD0] = v
        elif op == 0xD4:
            self.stack.append(('loop', self.pc, v))
        elif op == 0xD5:
            self.volume2 = v
        elif op == 0xDC:
            self.pan = v

    def loop_end(self):
        if not self.stack or self.stack[-1][0] != 'loop':
            return
        _, start, count = self.stack[-1]
        if count == 0:
            self.player.loop_back(self)
            self.pc = start
            return
        if count > 1:
            self.stack[-1] = ('loop', start, count - 1)
            self.pc = start
        else:
            self.stack.pop()

    def extended(self, mode, run):
        op = self.u8()
        if 0x80 <= op <= 0x9F:
            i = self.u8()
            v = self.last_arg(mode, self.s16)
            if run:
                self.var_op(op, i, v)
        elif op == 0xE0:
            self.last_arg(mode, self.u16)
        else:
            self.player.unknown.add(0xF000 | op)
            self.alive = False

    def var_op(self, op, i, v):
        x = self.var(i)
        if op == 0x80:
            self.set_var(i, v)
        elif op == 0x81:
            self.set_var(i, x + v)
        elif op == 0x82:
            self.set_var(i, x - v)
        elif op == 0x83:
            self.set_var(i, x * v)
        elif op == 0x84:
            if v:
                self.set_var(i, int(x / v))
        elif op == 0x85:
            self.set_var(i, x << v if v >= 0 else x >> -v)
        elif op == 0x86:
            r = self.player.rng.randint(0, abs(v))
            self.set_var(i, -r if v < 0 else r)
        elif op == 0x87:
            self.set_var(i, x & v)
        elif op == 0x88:
            self.set_var(i, x | v)
        elif op == 0x89:
            self.set_var(i, x ^ v)
        elif op == 0x8A:
            self.set_var(i, ~v)
        elif op == 0x8B:
            if v:
                self.set_var(i, int(math.fmod(x, v)))
        elif 0x90 <= op <= 0x95:
            self.cond = {0x90: x == v, 0x91: x >= v, 0x92: x > v,
                         0x93: x <= v, 0x94: x < v, 0x95: x != v}[op]

    def note(self, key, velocity, length):
        key = max(0, min(127, key))
        if self.player.dry:
            self.player.notes += 1
            return
        live = [v for v in self.voices if not v.off and not v.done]
        if self.tie and live:
            v = live[-1]
            v.key, v.velocity = key, velocity
            v.length = length if length > 0 else -1
        else:
            if self.mono:
                for v in live:
                    v.note_off()
            p = self.player
            bank_i, inst = self.prg >> 16, self.prg & 0xFFFF
            bank = p.banks[bank_i] if bank_i < len(p.banks) else None
            region = bank.region(inst, max(0, min(127, key + self.transpose)), velocity) if bank else None
            if region is None:
                p.missing += 1
                v = None
            else:
                v = Voice(self, region, key, velocity, length if length > 0 else -1)
                self.voices.append(v)
                p.voices.append(v)
        if self.note_wait:
            if length > 0:
                self.wait = length
            elif v is not None:
                self.wait_voice = v


class Player:
    def __init__(self, code, start, banks, seed):
        self.code = code
        self.banks = banks
        self.rng = random.Random(seed)
        self.vars = [-1] * 16
        self.globals = [-1] * 16
        self.tempo = 120
        self.timebase = 48
        self.main_volume = 127
        self.tracks = {0: Track(self, 0, start)}
        self.voices = []
        self.unknown = set()
        self.missing = 0
        self.looped = False
        self.dry = False
        self.notes = 0

    def open_track(self, n, off):
        if n not in self.tracks or not self.tracks[n].alive:
            self.tracks[n] = Track(self, n, off)

    def loop_back(self, track):
        if track.index == 0:
            self.looped = True

    def tick(self):
        """one sequencer tick: run every track, count note lengths down."""
        for t in list(self.tracks.values()):
            if not t.alive:
                continue
            if t.wait_voice is not None and t.wait_voice.done:
                t.wait_voice = None
            if t.wait > 0:
                t.wait -= 1
            t.step()
        for v in self.voices:
            if v.length > 0:
                v.length -= 1
                if v.length == 0:
                    v.note_off()

    def busy(self):
        return any(t.alive for t in self.tracks.values()) or bool(self.voices)


def render(archive, sound_index, seconds=MAX_SECONDS):
    """(int16 [2][n] at RATE, info dict) of sequence sound `sound_index`."""
    seq = archive.sequence(sound_index)
    if seq is None:
        return None
    data = archive.file(seq['file'])
    if not data or data[:4] != b'CSEQ':
        return None
    code_off = _blocks(data)[0x5000][0] + 8
    banks = [archive.bank(b) for b in seq['banks']]
    if not any(banks):
        return None
    p = Player(data[code_off:], seq['start'], banks, bcsar.SOUND_ID_BASE | sound_index)
    limit = int(seconds * RATE)
    loop_min = int(LOOP_MIN_SECONDS * RATE)
    chunks = []
    total = 0
    carry = 0.0
    looped = False
    while total < limit:
        p.looped = False
        p.tick()
        if p.looped and total >= loop_min:
            looped = True
            break
        if not p.busy():
            break
        carry += RATE * 60.0 / (p.tempo * p.timebase)
        n = min(int(carry), limit - total)
        carry -= int(carry)
        if n <= 0:
            continue
        buf = np.zeros((2, n), np.float32)
        for v in p.voices:
            v.render(n, buf)
        p.voices = [v for v in p.voices if not v.done]
        for t in p.tracks.values():
            t.voices = [v for v in t.voices if not v.done]
        chunks.append(buf)
        total += n
    mix = np.concatenate(chunks, axis=1) if chunks else np.zeros((2, 0), np.float32)
    peak = float(np.abs(mix).max()) if mix.size else 0.0
    scale = PEAK / peak if peak > PEAK else 1.0
    pcm = np.clip(np.round(mix * (scale * 32767.0)), -32768, 32767).astype(np.int16)
    return pcm, {'looped': looped, 'scaled': scale, 'unknown': sorted(p.unknown),
                 'missing_regions': p.missing}


def renderable(archive, sound_index):
    """True when the sound is a sequence whose code and at least one bank are in the archive and whose code plays a note within its first DRY_TICKS ticks (some sounds point at an empty placeholder sequence)."""
    seq = archive.sequence(sound_index)
    if seq is None:
        return False
    data = archive.file(seq['file'])
    if not data or data[:4] != b'CSEQ' or not any(archive.bank(b) for b in seq['banks']):
        return False
    p = Player(data[_blocks(data)[0x5000][0] + 8:], seq['start'], [],
               bcsar.SOUND_ID_BASE | sound_index)
    p.dry = True
    for _ in range(DRY_TICKS):
        p.tick()
        if p.notes or not p.busy():
            break
    return p.notes > 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['render'])
    ap.add_argument('sound', help='sound id, e.g. 0x1000401')
    ap.add_argument('out')
    ap.add_argument('--bcsar', default=bcsar.BCSAR)
    ap.add_argument('--seconds', type=float, default=MAX_SECONDS)
    a = ap.parse_args()
    r = render(Archive(a.bcsar), int(a.sound, 0) & 0xFFFFFF, a.seconds)
    if r is None:
        sys.exit('%s is not a renderable sequence sound' % a.sound)
    pcm, info = r
    bcstm.write_wav(a.out, RATE, pcm)
    x = pcm.astype(np.float64) / 32768.0
    print('%s: %.2f s, peak %.3f, rms %.4f, %s' % (
        a.out, pcm.shape[1] / RATE, np.abs(x).max(), np.sqrt((x ** 2).mean()), info))


if __name__ == '__main__':
    main()

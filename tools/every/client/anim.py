# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Animation clips (Unity 2018 generic, not humanoid)."""
import bisect
import os
import struct
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model
import every_audio as voice

SIZES = {1: 3, 2: 4, 3: 3, 4: 3}


def path_hash(path):
    """Unity's binding path hash: CRC32 of the path string."""
    return zlib.crc32(path.encode('utf-8')) & 0xffffffff


class Clip:
    def __init__(self, wrapper, name=None):
        env = voice.inner_env(model.wrappers()[wrapper])
        clips = [ob.read() for ob in env.objects if ob.type.name == 'AnimationClip']
        c = [x for x in clips if name is None or x.m_Name == name][0]
        self.name = c.m_Name
        mc = c.m_MuscleClip
        self.length = mc.m_StopTime - mc.m_StartTime
        self.start = mc.m_StartTime
        self.loop = bool(getattr(mc, 'm_LoopTime', False))
        cl = mc.m_Clip
        raw = np.array(cl.m_StreamedClip.data, dtype=np.uint32).tobytes()
        self.ns = cl.m_StreamedClip.curveCount
        self.keys = [[] for _ in range(self.ns)]
        p = 0
        while p + 8 <= len(raw):
            t, n = struct.unpack_from('<fI', raw, p)
            p += 8
            for _ in range(n):
                i, c0, c1, c2, c3 = struct.unpack_from('<I4f', raw, p)
                p += 20
                if i < self.ns:
                    self.keys[i].append((t, c0, c1, c2, c3))
        self.times = [[k[0] for k in ks] for ks in self.keys]
        d = cl.m_DenseClip
        self.nd = d.m_CurveCount
        self.dense = np.array(d.m_SampleArray, dtype=np.float32).reshape(-1, max(1, self.nd)) if self.nd else None
        self.drate, self.dbegin = d.m_SampleRate, d.m_BeginTime
        self.const = list(cl.m_ConstantClip.data)
        self.bindings = []
        k = 0
        for g in c.m_ClipBindingConstant.genericBindings:
            typ = g.typeID.value if hasattr(g.typeID, 'value') else int(g.typeID)
            size = SIZES.get(g.attribute, 1) if typ == 4 else 1
            self.bindings.append((g.path, g.attribute if typ == 4 else -g.attribute, k, size))
            k += size

    def curve(self, i, t):
        if i < self.ns:
            ts = self.times[i]
            j = bisect.bisect_right(ts, t) - 1
            if j < 0:
                j = 0
            if not ts:
                return 0.0
            k0, c0, c1, c2, c3 = self.keys[i][j]
            dt = t - k0
            return ((c0 * dt + c1) * dt + c2) * dt + c3
        i -= self.ns
        if i < self.nd:
            f = (t - self.dbegin) * self.drate
            f0 = int(max(0, min(len(self.dense) - 1, np.floor(f))))
            f1 = min(len(self.dense) - 1, f0 + 1)
            a = f - f0
            return float(self.dense[f0, i] * (1 - a) + self.dense[f1, i] * a)
        i -= self.nd
        return self.const[i] if i < len(self.const) else 0.0

    def sample(self, t):
        """{path hash: {attr: values}} at time t (seconds from the start)."""
        t = self.start + t
        out = {}
        for h, attr, k, size in self.bindings:
            out.setdefault(h, {})[attr] = [self.curve(k + j, t) for j in range(size)]
        return out


if __name__ == '__main__':
    clip = Clip(sys.argv[1])
    print(clip.name, '%.2fs' % clip.length, 'streamed', clip.ns, 'dense', clip.nd, 'const', len(clip.const),
          'bindings', len(clip.bindings))
    s = clip.sample(0.5)
    print(list(s.items())[:4])

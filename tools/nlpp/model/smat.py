# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""New Love Plus+ SMAT materials."""
import struct
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs


LUT_NAMES = {0: 'D0', 1: 'D1', 3: 'FR', 4: 'RB', 5: 'RG', 6: 'RR'}
for _i in range(8):
    LUT_NAMES[8 + _i] = 'SP%d' % _i
    LUT_NAMES[16 + _i] = 'DA%d' % _i

LUT_INPUTS = ['N.H', 'V.H', 'N.V', 'L.N', '-L.P (spot)', 'cos phi', '?6', '?7']
SCALES = {0: 1.0, 1: 2.0, 2: 4.0, 3: 8.0, 6: 0.25, 7: 0.5}
LIGHT_CONFIGS = {0: 'RR D0 SP', 1: 'RR FR SP', 2: 'RR D0 D1', 3: 'D0 D1 FR',
                 4: 'RR RG RB D0 D1 SP', 5: 'RR RG RB D0 FR SP', 6: 'RR D0 D1 FR SP',
                 8: 'all (RR RG RB D0 D1 FR SP)'}


def reg_name(r):
    if 0xC0 <= r < 0x100:
        return 'TEV/combiner %#x' % r
    if 0x140 <= r < 0x1C0:
        n, k = divmod(r - 0x140, 0x10)
        return 'LIGHT%d.%s' % (n, ['spec0', 'spec1', 'diffuse', 'ambient', 'xy', 'z',
                                   'spotxy', 'spotz', '?', 'config', 'da_bias', 'da_scale',
                                   '?', '?', '?', '?'][k])
    return {0x1C0: 'LIGHTING_AMBIENT', 0x1C2: 'LIGHTING_NUM_LIGHTS', 0x1C3: 'LIGHTING_CONFIG0',
            0x1C4: 'LIGHTING_CONFIG1', 0x1C5: 'LIGHTING_LUT_INDEX', 0x1C6: 'LIGHTING_DISABLE',
            0x1D0: 'LUTINPUT_ABS', 0x1D1: 'LUTINPUT_SELECT', 0x1D2: 'LUTINPUT_SCALE',
            0x1D9: 'LIGHT_PERMUTATION', 0x8F: 'LIGHTING_ENABLE'}.get(
        r, 'LUT_DATA%d' % (r - 0x1C8) if 0x1C8 <= r < 0x1D0 else 'reg %#x' % r)


class Cmd:
    """one PICA command header with its parameters."""

    def __init__(self, reg, mask, params, seq, off):
        self.reg, self.mask, self.params, self.seq, self.off = reg, mask, params, seq, off

    def regs(self):
        """[(register, parameter)] in write order."""
        return [(self.reg + (k if self.seq else 0), p) for k, p in enumerate(self.params)]


def parse_cmds(buf):
    """PICA command list -> [Cmd]."""
    out = []
    p = 0
    while p + 8 <= len(buf):
        p0, hdr = struct.unpack_from('<II', buf, p)
        reg, mask, extra, seq = hdr & 0xFFFF, (hdr >> 16) & 0xF, (hdr >> 20) & 0xFF, hdr >> 31
        params = [p0] + list(struct.unpack_from('<%dI' % extra, buf, p + 8))
        out.append(Cmd(reg, mask, params, seq, p))
        p += 8 + 4 * extra
        p += -p % 8
    return out


def encode_cmds(cmds):
    b = bytearray()
    for c in cmds:
        hdr = c.reg | (c.mask << 16) | ((len(c.params) - 1) << 20) | (c.seq << 31)
        b += struct.pack('<II', c.params[0], hdr)
        b += struct.pack('<%dI' % (len(c.params) - 1), *c.params[1:])
        b += bytes(-len(b) % 8)
    return bytes(b)


def lut_entry(v):
    """u32 LUT word -> (value 0..1, delta)."""
    val = (v & 0xFFF) / 4095.0
    d = (v >> 12) & 0xFFF
    if d & 0x800:
        d -= 0x1000
    return val, d / 2047.0


class Dump:
    """the DUMP chunk: lighting registers and the LUTs it uploads."""

    def __init__(self, payload):
        if payload[:4] != b'DUMP':
            raise ValueError('not DUMP')
        n, z0, z1 = struct.unpack_from('<III', payload, 4)
        self.head = payload[:16]
        self.cmd_bytes = n
        self.cmds = parse_cmds(payload[16:16 + n])
        self.trailer = payload[16 + n:]
        self.payload = payload

    def regs(self):
        """last value of each written register (LUT data excluded)."""
        r = {}
        for c in self.cmds:
            if 0x1C8 <= c.reg < 0x1D0:
                continue
            for k, v in c.regs():
                r[k] = v
        return r

    def luts(self):
        """{lut id: [256 words]} as uploaded (LUT_INDEX then LUT_DATA writes)."""
        luts = {}
        cur, idx = None, 0
        for c in self.cmds:
            if c.reg == 0x1C5:
                cur, idx = (c.params[-1] >> 8) & 0x1F, c.params[-1] & 0xFF
                luts.setdefault(cur, [0] * 256)
            elif 0x1C8 <= c.reg < 0x1D0:
                for v in c.params:
                    if idx < 256:
                        luts[cur][idx] = v
                    idx += 1
        return luts

    def encode(self):
        body = encode_cmds(self.cmds)
        if len(body) != self.cmd_bytes:
            raise ValueError('command list size changed: %d -> %d' % (self.cmd_bytes, len(body)))
        return self.head + body + self.trailer


def decode_config0(v):
    return {'shadow': v & 1, 'fresnel_sel': ['none', 'primary alpha', 'secondary alpha',
                                             'both alphas'][(v >> 2) & 3],
            'config': (v >> 4) & 0xF, 'luts': LIGHT_CONFIGS.get((v >> 4) & 0xF, '?'),
            'bits8_11': (v >> 8) & 0xF, 'clamp_highlights': (v >> 27) & 1,
            'bump_mode': (v >> 28) & 3, 'bump_unit': (v >> 22) & 3}


def decode_config1(v):
    names = [(16, 'D0'), (17, 'D1'), (19, 'FR'), (20, 'RB'), (21, 'RG'), (22, 'RR')]
    return {'enabled_luts': [n for b, n in names if not (v >> b) & 1],
            'spot_off': '%02x' % ((v >> 8) & 0xFF), 'dist_atten_off': '%02x' % ((v >> 24) & 0xFF),
            'shadow_off': '%02x' % (v & 0xFF)}


INPUT_ORDER = ['D0', 'D1', 'SP', 'FR', 'RB', 'RG', 'RR']


def decode_inputs(absr, sel, scale):
    """registers 0x1d0-0x1d2 -> {lut: (input, abs, scale)}."""
    out = {}
    for k, n in enumerate(INPUT_ORDER):
        out[n] = (LUT_INPUTS[(sel >> 4 * k) & 7], not (absr >> (4 * k + 1)) & 1,
                  SCALES.get((scale >> 4 * k) & 7, '?'))
    return out


def colours(matc):
    names = ['emission', 'ambient', 'diffuse', 'spec0', 'spec1', 'const0', 'const1',
             'const2', 'const3', 'const4', 'const5']
    out = {}
    for k, n in enumerate(names):
        a, b, g, r = matc[4 * k:4 * k + 4]
        out[n] = (r, g, b, a)
    return out


def show_material(m, k):
    print('  material %d' % k)
    for t, p in m.chunks:
        if t == 'MATC':
            for n, c in colours(p).items():
                print('    MATC %-8s %3d %3d %3d %3d' % ((n,) + c))
        elif t == 'DUMP':
            d = Dump(p)
            r = d.regs()
            for c in d.cmds:
                if 0x1C8 <= c.reg < 0x1D0:
                    continue
                for reg, v in c.regs():
                    print('    DUMP %-20s = %08x  (mask %x)' % (reg_name(reg), v, c.mask))
            if 0x1C3 in r:
                print('      config0', decode_config0(r[0x1C3]))
            if 0x1C4 in r:
                print('      config1', decode_config1(r[0x1C4]))
            if 0x1D0 in r or 0x1D1 in r:
                for n, v in decode_inputs(r.get(0x1D0, 0), r.get(0x1D1, 0), r.get(0x1D2, 0)).items():
                    print('      input %-3s %-12s abs %d scale %s' % ((n,) + v))
            for lid, words in d.luts().items():
                vals = [lut_entry(w)[0] for w in words]
                print('      LUT %-4s pos[0,.25,.5,.75,1-] %s  neg[-1,-.5,-0-] %s' % (
                    LUT_NAMES.get(lid, lid), ' '.join('%.3f' % vals[i] for i in (0, 32, 64, 96, 127)),
                    ' '.join('%.3f' % vals[i] for i in (128, 192, 255))))
            print('      trailer', d.trailer.hex(' ', 4))
        else:
            print('    %s %3d %s' % (t, len(p), p.hex(' ', 4)))


def load_mats(rec, img=None):
    import parts
    import unpack_img
    img = img or unpack_img.Img(unpack_img.DEFAULT_IMG)
    p, ents = parts.read_part(img, rec)
    for tag, name, data in ents:
        if tag == 'SMAT':
            return name, parts.parse_smat(data)
    return None, []


def main(argv):
    if argv and argv[0] == 'show':
        for rec in argv[1:]:
            name, mats = load_mats(int(rec))
            print('record %s %s: %d materials' % (rec, name, len(mats)))
            for k, m in enumerate(mats):
                show_material(m, k)
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])

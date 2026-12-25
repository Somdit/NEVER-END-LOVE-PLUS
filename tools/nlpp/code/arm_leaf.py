# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Evaluate a leaf function of NLPP's code.bin offline."""
import os
import struct
import sys

import capstone
from capstone import arm

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
CODE_BIN = local_paths.CODE_BIN
BASE = 0x100000
M = 0xffffffff
_code = None
_md = None
NAMES = {"sb": 9, "sl": 10, "fp": 11, "ip": 12, "sp": 13, "lr": 14, "pc": 15}
CONDS = ("eq", "ne", "hs", "lo", "hi", "ls", "ge", "lt", "gt", "le", "mi", "pl", "cs", "cc")
RETURN = 0xdead0000


def code():
    global _code, _md
    if _code is None:
        _code = open(CODE_BIN, "rb").read()
        _md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
        _md.detail = True
    return _code


def word(a):
    return struct.unpack_from("<I", code(), a - BASE)[0]


def run(pc, args, limit=4000, trace=False):
    """-> r0 when the function returns (bx lr / pop pc is not supported: leaf only)."""
    d = code()
    r = [0] * 16
    for i, v in enumerate(args):
        r[i] = v & M
    r[14] = RETURN

    def ix(reg):
        n = _md.reg_name(reg)
        return NAMES[n] if n in NAMES else int(n[1:])

    n = z = c = v = 0
    for _ in range(limit):
        if pc == RETURN:
            return r[0]
        ins = next(_md.disasm(d[pc - BASE:pc - BASE + 4], pc), None)
        if ins is None:
            raise ValueError("undecodable instruction at %#x" % pc)
        if trace:
            print("%08x %s %s" % (pc, ins.mnemonic, ins.op_str))
        ok = {arm.ARM_CC_AL: 1, arm.ARM_CC_EQ: z, arm.ARM_CC_NE: not z, arm.ARM_CC_HS: c, arm.ARM_CC_LO: not c,
              arm.ARM_CC_HI: c and not z, arm.ARM_CC_LS: (not c) or z, arm.ARM_CC_GE: n == v,
              arm.ARM_CC_LT: n != v, arm.ARM_CC_GT: (not z) and n == v, arm.ARM_CC_LE: z or n != v,
              arm.ARM_CC_MI: n, arm.ARM_CC_PL: not n}[ins.cc]
        m = ins.mnemonic
        ops = ins.operands

        def val(o):
            if o.type == arm.ARM_OP_IMM:
                return o.imm & M
            x = pc + 8 if ix(o.reg) == 15 else r[ix(o.reg)]
            if o.shift.type == arm.ARM_SFT_LSL:
                x = (x << o.shift.value) & M
            elif o.shift.type == arm.ARM_SFT_LSR:
                x >>= o.shift.value
            elif o.shift.type == arm.ARM_SFT_ASR:
                x = ((x - (1 << 32) if x >> 31 else x) >> o.shift.value) & M
            elif o.shift.type != arm.ARM_SFT_INVALID:
                raise ValueError("shift %d at %#x" % (o.shift.type, pc))
            return x

        nxt = pc + 4
        if not ok or m.startswith("nop"):
            pass
        elif m.startswith("bx"):
            nxt = r[ix(ops[0].reg)]
        elif m == "b" or (m[0] == "b" and m[1:] in CONDS):
            nxt = ops[0].imm
        elif m.startswith("ldr") and ops[1].type == arm.ARM_OP_MEM and ix(ops[1].mem.base) == 15:
            mem = ops[1].mem
            a = pc + 8 + (r[ix(mem.index)] << ops[1].shift.value if mem.index else mem.disp)
            x = word(a)
            if ix(ops[0].reg) == 15:
                nxt = x
            else:
                r[ix(ops[0].reg)] = x
        else:
            base = m[:3]
            if base in ("cmp", "cmn", "tst"):
                a, b = r[ix(ops[0].reg)], val(ops[1])
                if base == "tst":
                    res = a & b
                    n, z = res >> 31, res == 0
                else:
                    if base == "cmn":
                        b = (-b) & M
                    res = (a - b) & M
                    n, z, c, v = res >> 31, res == 0, a >= b, ((a ^ b) & (a ^ res)) >> 31
            elif base in ("sub", "rsb", "add", "and", "orr", "eor", "bic"):
                a = val(ops[1]) if len(ops) > 2 else r[ix(ops[0].reg)]
                b = val(ops[2]) if len(ops) > 2 else val(ops[1])
                if base == "rsb":
                    a, b = b, a
                cf, vf = c, v
                if base in ("sub", "rsb"):
                    res = (a - b) & M
                    cf, vf = a >= b, ((a ^ b) & (a ^ res)) >> 31
                elif base == "add":
                    res = (a + b) & M
                    cf, vf = a + b > M, ((~(a ^ b)) & (a ^ res) & 0x80000000) >> 31
                elif base == "and":
                    res = a & b
                elif base == "orr":
                    res = a | b
                elif base == "eor":
                    res = a ^ b
                else:
                    res = a & ~b & M
                r[ix(ops[0].reg)] = res
                if ins.update_flags:
                    n, z, c, v = res >> 31, res == 0, cf, vf
            elif base in ("mov", "mvn", "lsl", "lsr", "asr"):
                if base in ("lsl", "lsr", "asr") and len(ops) == 3:
                    x, k = r[ix(ops[1].reg)], ops[2].imm
                    if base == "lsl":
                        x = (x << k) & M
                    elif base == "lsr":
                        x >>= k
                    else:
                        x = ((x - (1 << 32) if x >> 31 else x) >> k) & M
                else:
                    x = val(ops[1])
                if base == "mvn":
                    x = ~x & M
                if ix(ops[0].reg) == 15:
                    nxt = x
                else:
                    r[ix(ops[0].reg)] = x
                if ins.update_flags:
                    n, z = x >> 31, x == 0
            else:
                raise ValueError("unsupported %s %s at %#x" % (m, ins.op_str, pc))
        pc = nxt
    raise ValueError("no return after %d instructions" % limit)


def selftest():
    cases = [(0x42419c, (0x55b0001,), 7), (0x42419c, (0x2c10001,), 11), (0x42419c, (0x7070001,), 5),
             (0x201234, (214, 1), 1), (0x201234, (232, 1), 0), (0x201488, (232, 1), 1),
             (0x201358, (997, 0), 1), (0x201528, (1007, 1), 1), (0x201528, (1024, 1), 0)]
    bad = [(hex(f), a, run(f, a), want) for f, a, want in cases if run(f, a) != want]
    if bad:
        raise SystemExit("arm_leaf self-test failed: %s" % bad)


if __name__ == "__main__":
    selftest()
    fn = int(sys.argv[1], 16)
    for a in sys.argv[2:]:
        args = [int(x, 0) for x in a.split(",")]
        print(a, run(fn, args))

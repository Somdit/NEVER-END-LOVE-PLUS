# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Checks an INSTALL."""
import glob
import os
import re
import shutil
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_manifest

BAKED_FILES = {
    "sms.inc": [("SMS_MANAKA_BIN_SIZE", "SMS_MANAKA_BIN_CRC", "sms/sms_manaka.bin"),
                ("SMS_RINKO_BIN_SIZE", "SMS_RINKO_BIN_CRC", "sms/sms_rinko.bin"),
                ("SMS_NENE_BIN_SIZE", "SMS_NENE_BIN_CRC", "sms/sms_nene.bin")],
    "sms_ui.inc": [("SMS_UI_PAK_SIZE", "SMS_UI_PAK_CRC", "ui/sms_ui.pak")],
}
BAKED = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]*_(?:SIZE|CRC))\s*=\s*(?:0x[0-9a-fA-F]+|\d+)u?")
SMS_MARKER = b"sdmc:/lpdlc/sms/"
OMBRE_MARKER = b"EVERY hair colour (ombre)"
RELEASE_FILES = {"parts.bin": "the appended parts", "every_head.cfg": "the EVERY heads"}


def const(text, name):
    m = re.search(r"(?<![A-Za-z0-9_])%s\s*=\s*(0x[0-9a-fA-F]+|\d+)u?" % name, text)
    return int(m.group(1), 0) if m else None


def uncovered(gen):
    """gen/*.inc size/CRC constants no BAKED_FILES entry covers."""
    known = {n for ents in BAKED_FILES.values() for e in ents for n in e[:2]}
    out = []
    for path in sorted(glob.glob(os.path.join(gen, "*.inc"))):
        for name in BAKED.findall(open(path, encoding="utf-8", errors="replace").read()):
            if name not in known:
                out.append("%s: %s" % (os.path.basename(path), name))
    return out


def check_baked(lpdlc, gen, plugin):
    """the SMS files against GEN_DIR's constants and the plugin."""
    probs = ["baked size/CRC constant %s: not listed in BAKED_FILES (a gen/ from before manifest.txt: run the "
             "generators again)" % u for u in uncovered(gen)]
    for inc, ents in BAKED_FILES.items():
        incp = os.path.join(gen, inc)
        if not os.path.isfile(incp):
            probs.append("%s: missing from %s" % (inc, gen))
            continue
        text = open(incp, encoding="utf-8").read()
        for size_name, crc_name, rel in ents:
            size, crc = const(text, size_name), const(text, crc_name)
            if size is None or crc is None:
                probs.append("%s: %s / %s not found in %s" % (rel, size_name, crc_name, inc))
                continue
            path = os.path.join(lpdlc, *rel.split("/"))
            if not os.path.isfile(path):
                probs.append("%s: missing" % rel)
                continue
            data = open(path, "rb").read()
            got = zlib.crc32(data) & 0xFFFFFFFF
            if (len(data), got) != (size, crc):
                probs.append("%s: %d bytes crc %08x, %s says %d bytes crc %08x" % (rel, len(data), got, inc, size, crc))
            elif crc.to_bytes(4, "little") not in plugin:
                probs.append("%s: the plugin was not built with this %s (its CRC %08x is not in the plugin)" % (rel, inc, crc))
            else:
                print("ok   %s: %d bytes crc %08x, as %s and the plugin" % (rel, size, crc, inc))
    return probs


def main(argv):
    flags = {a for a in argv[1:] if a.startswith("--")}
    args = [a for a in argv[1:] if not a.startswith("--")]
    unknown = flags - {"--release", "--manifest", "--keep"}
    release, keep = "--release" in flags, "--keep" in flags
    if unknown or not 1 <= len(args) <= 2 or ((not release or keep) and len(args) != 2):
        print(__doc__)
        if unknown:
            print("unknown option: " + " ".join(sorted(unknown)))
        return 2
    inst = args[0]
    gen = args[1] if len(args) == 2 else None
    lpdlc = os.path.join(inst, "sdmc", "lpdlc")
    plugins = glob.glob(os.path.join(inst, "sdmc", "luma", "plugins", "*", "*.3gx"))
    if len(plugins) != 1:
        print("FAIL: expected one sdmc/luma/plugins/*/*.3gx, found %d" % len(plugins))
        return 1
    if not os.path.isdir(lpdlc):
        print("FAIL: %s is missing" % lpdlc)
        return 1
    plugin = open(plugins[0], "rb").read()
    has_sms = SMS_MARKER in plugin
    probs = []
    if release and has_sms:
        probs.append("%s: not a release build (it has SMS: make RELEASE=1)" % plugins[0])
    if release and OMBRE_MARKER in plugin:
        probs.append("%s: not a release build (it has the ombre hair colours: make RELEASE=1)" % plugins[0])
    if "--manifest" in flags:
        data_manifest.write(lpdlc)
    probs += data_manifest.check(lpdlc)
    probs += ["%s: missing" % rel for rel in data_manifest.CHECKED
              if not os.path.isfile(os.path.join(lpdlc, *rel.split("/")))]
    if release:
        probs += ["%s: missing (the release has %s)" % (rel, what) for rel, what in RELEASE_FILES.items()
                  if not os.path.isfile(os.path.join(lpdlc, rel))]
        cfg = os.path.join(lpdlc, "every_head.cfg")
        if os.path.isfile(cfg) and any(line.startswith("o ") for line in open(cfg, encoding="ascii")):
            probs.append("every_head.cfg: has ombre lines (o), which the release leaves out (build_all.py --release)")
    elif has_sms:
        if not os.path.isdir(gen):
            print("FAIL: gen dir %s is missing" % gen)
            return 1
        probs += check_baked(lpdlc, gen, plugin)
    for p in probs:
        print("FAIL " + p)
    if not probs:
        print("ok   %s: %s plugin; manifest.txt matches its %d files"
              % (inst, "release" if release else "development", len(data_manifest.CHECKED)))
    if keep and not probs:
        dst = os.path.join(os.path.dirname(os.path.abspath(inst)), "gen")
        os.makedirs(dst, exist_ok=True)
        for f in glob.glob(os.path.join(gen, "*.inc")):
            shutil.copy2(f, dst)
        print("kept the gen of this build in " + dst)
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

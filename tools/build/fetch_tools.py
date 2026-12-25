# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The third-party programs, sources and fonts the build uses, fetched at pinned versions into $LPDLC_WORK/tools/<name> and $LPDLC_WORK/fonts/<name>."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tool_dirs
import local_paths

DEST = os.path.join(local_paths.WORK, "tools")
PACKED = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "programs")

TOOLS = {
    "il2cppdumper": (["https://github.com/Perfare/Il2CppDumper/releases/download/v6.7.46/"
                      "Il2CppDumper-win-v6.7.46.zip"],
                     "f5fc60dfc5c034c1ff3fc651514416ebd47658a63493207734537fd25fa2dea2", "zip", ""),
    "vgmstream": (["https://github.com/vgmstream/vgmstream/releases/download/r2117/vgmstream-win64.zip"],
                  "6c4a8a3813864fefed081bbd337dbc0ad93bf88e0b92f5db98d7ab258b22dc6c", "zip", ""),
    "bemaniutils": (["https://github.com/DragonMinded/bemaniutils/archive/"
                     "1e66fcd780afb3088ce8e78c88615a143db492ee.zip"],
                    "a44402b5cdfaca5b811e6360342148d59ce63e8037c0c2529be4c8b1d0089be1", "zip",
                    "bemaniutils-1e66fcd780afb3088ce8e78c88615a143db492ee"),
    "g722_1": (["https://github.com/timando/g722_1/archive/051e4aab8ba7e2179be61ad63ff279ed16fa7176.zip"],
               "24e22bc836ff7a71856e92a0701a3bef0eeb889d37e8279f14bf95efa0012a79", "zip",
               "g722_1-051e4aab8ba7e2179be61ad63ff279ed16fa7176"),
    "libogg": (["https://downloads.xiph.org/releases/ogg/libogg-1.3.5.tar.gz",
                "https://github.com/xiph/ogg/releases/download/v1.3.5/libogg-1.3.5.tar.gz"],
               "0eb4b4b9420a0f51db142ba3f9c64b333f826532dc0f48c6410ae51f4799b664", "tar.gz", "libogg-1.3.5"),
    "libvorbis": (["https://downloads.xiph.org/releases/vorbis/libvorbis-1.3.7.tar.gz",
                   "https://github.com/xiph/vorbis/releases/download/v1.3.7/libvorbis-1.3.7.tar.gz"],
                  "0e982409a9c3fc82ee06e08205b1355e5c6aa4c36bca58146ef399621b0ce5ab", "tar.gz", "libvorbis-1.3.7"),
    "tex3ds": (["https://pkg.devkitpro.org/packages/windows/x86_64/tex3ds-2.3.0-4-x86_64.pkg.tar.zst"],
               "a000c670bf49c5af203b688ff4c0ba0beaaf2a5b0cf4356f3da8c0ebb68848b4", "tar.zst",
               "opt/devkitpro/tools/bin"),
    "ffmpeg": (["https://github.com/GyanD/codexffmpeg/releases/download/9.0.1/ffmpeg-9.0.1-essentials_build.zip"],
               "fec81ae03971d9dd4be3ebe02e263bd2ec1d789483f931bdba5f5715e65da2e9", "zip",
               "ffmpeg-9.0.1-essentials_build/bin"),
}
GOOGLE_FONTS = "https://raw.githubusercontent.com/google/fonts/"
NOTO_REV = "66a36c8c94b1a5d992ee4e7f392fccfe4945767c"
MPLUS_REV = "d714b17ce2379f06daf6295617f961df605dccb5"
FILES = {
    "noto_sans_jp": [
        (GOOGLE_FONTS + NOTO_REV + "/ofl/notosansjp/NotoSansJP%5Bwght%5D.ttf",
         "c2f3b4d463500a2ddcd3849cded1fceeb9fd6d1c32e6cbecd568453ba50fc68f", "NotoSansJP-wght.ttf"),
        (GOOGLE_FONTS + NOTO_REV + "/ofl/notosansjp/OFL.txt",
         "1c05c68c34f9708415aada51f17e1b0092d2cea709bf4a94cd38114f9e73d7d9", "OFL.txt")],
    "mplus1p": [
        (GOOGLE_FONTS + MPLUS_REV + "/ofl/mplus1p/MPLUS1p-%s.ttf" % w, sha, "MPLUS1p-%s.ttf" % w)
        for w, sha in (("Regular", "2f294ad496432b1608f070d310e3aa2adcf1de4af429f4901df97ec4bd361ed1"),
                       ("Medium", "28b2f52a40ae988064810b71d67e127df75a16e08d7df4e192d1006e4075394f"),
                       ("Bold", "76eb077b0a31ca33ca40238e47da5a17e2786741607cec09678d7d2e5ab1afc1"),
                       ("ExtraBold", "d17f745712668b0dcd95e42b3634a90a76195228d4abf88a0be8e98ddbc441b2"),
                       ("Black", "815821a62ce085e453af318ca004768e336329d5a7d6f7bed272e97e7862d43e"))]
    + [(GOOGLE_FONTS + MPLUS_REV + "/ofl/mplus1p/OFL.txt",
        "da15da6b1496d4de18f97e2ad1b722ef8a1c121149c2c93b2cf7eac6ac27b35c", "OFL.txt")],
}
for _n, _files in FILES.items():
    TOOLS[_n] = ([u for u, _, _ in _files], hashlib.sha256("".join(s for _, s, _ in _files).encode()).hexdigest(),
                 "files", "")
BUILD = ("il2cppdumper", "vgmstream", "bemaniutils", "tex3ds", "ffmpeg", "noto_sans_jp", "mplus1p")
FOLDER = {"il2cppdumper": "Il2CppDumper", "libogg": "libogg-1.3.5", "libvorbis": "libvorbis-1.3.7"}
WORK_FOLDER = {"noto_sans_jp": ("fonts", "noto_sans_jp"), "mplus1p": ("fonts", "mplus1p")}


class FetchError(Exception):
    pass


def is_link(path):
    """a symlink or a junction (any reparse point)."""
    st = os.stat(path, follow_symlinks=False)
    return os.path.islink(path) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def remove_tree(path):
    """delete a folder this script unpacked."""
    for root, dirs, files in os.walk(path):
        for d in dirs + [root]:
            p = os.path.join(root, d) if d != root else root
            if is_link(p):
                raise FetchError("%s holds a link or junction (%s): delete it by hand" % (path, p))
    shutil.rmtree(path)


def folder(name):
    if name in WORK_FOLDER:
        return os.path.join(local_paths.WORK, *WORK_FOLDER[name])
    return os.path.join(DEST, FOLDER.get(name, name))


def current(name):
    try:
        with open(os.path.join(folder(name), ".fetched"), encoding="utf-8") as f:
            return f.read().strip() == TOOLS[name][1]
    except OSError:
        return False


def download(urls, sha):
    errors = []
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "lpdlc-fetch-tools"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
        except OSError as e:
            errors.append("%s: %s" % (url, e))
            continue
        got = hashlib.sha256(data).hexdigest()
        if got == sha:
            return data
        errors.append("%s: sha256 %s, expected %s" % (url, got, sha))
    raise FetchError("; ".join(errors))


def members(names, top):
    """(archive name, path relative to the tool folder) of the files under top."""
    pre = top + "/" if top else ""
    for n in names:
        if n.startswith(pre) and not n.endswith("/"):
            rel = n[len(pre):]
            if rel and ".." not in rel.split("/") and not rel.startswith("/"):
                yield n, rel


def unpack(data, kind, top, dst):
    if kind == "zip":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n, rel in members(z.namelist(), top):
                p = os.path.join(dst, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(z.read(n))
    elif kind == "tar.zst":
        tar = os.path.join(os.environ.get("SystemRoot") or os.environ.get("WINDIR") or "", "System32", "tar.exe")
        with tempfile.TemporaryDirectory() as tmp:
            pkg = os.path.join(tmp, "pkg.tar.zst")
            with open(pkg, "wb") as f:
                f.write(data)
            out = os.path.join(tmp, "x")
            os.makedirs(out)
            r = subprocess.run([tar, "-xf", pkg, "-C", out, top], capture_output=True, text=True, errors="replace")
            if r.returncode:
                raise FetchError("tar.exe could not unpack the package: %s" % (r.stderr or r.stdout).strip())
            src = os.path.join(out, *top.split("/"))
            for root, _, files in os.walk(src):
                for fn in files:
                    rel = os.path.relpath(os.path.join(root, fn), src)
                    p = os.path.join(dst, rel)
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    shutil.copyfile(os.path.join(root, fn), p)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            files = {m.name: m for m in t.getmembers() if m.isfile()}
            for n, rel in members(sorted(files), top):
                p = os.path.join(dst, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(t.extractfile(files[n]).read())


def after(name, dst):
    if name == "il2cppdumper":
        p = os.path.join(dst, "config.json")
        with open(p, encoding="utf-8-sig") as f:
            cfg = json.load(f)
        cfg["RequireAnyKey"] = False
        cfg["GenerateDummyDll"] = False
        with open(p, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)


def fetch(name, log=print):
    if current(name):
        after(name, folder(name))
        log("= tools/%s (current)" % name)
        return False
    urls, sha, kind, top = TOOLS[name]
    ready = os.path.join(PACKED, name + ".zip")
    log("> tools/%s: %s" % (name, "programs/%s.zip" % name if os.path.isfile(ready) else urls[0]))
    dst = folder(name)
    tmp = dst + ".tmp"
    if os.path.isdir(tmp):
        remove_tree(tmp)
    if os.path.isfile(ready):
        with open(ready, "rb") as f:
            data = f.read()
        size = len(data)
        unpack(data, "zip", "", tmp)
    elif kind == "files":
        os.makedirs(tmp)
        size = 0
        for url, file_sha, fn in FILES[name]:
            data = download([url], file_sha)
            with open(os.path.join(tmp, fn), "wb") as f:
                f.write(data)
            size += len(data)
    else:
        data = download(urls, sha)
        size = len(data)
        unpack(data, kind, top, tmp)
    after(name, tmp)
    with open(os.path.join(tmp, ".fetched"), "w", encoding="utf-8") as f:
        f.write(sha + "\n")
    if os.path.isdir(dst):
        remove_tree(dst)
    os.replace(tmp, dst)
    log("< tools/%s: %d bytes, sha256 ok" % (name, size))
    return True


def main(argv):
    if "--list" in argv:
        for n, (urls, sha, _, _) in TOOLS.items():
            print("%-13s %s  %s  %s" % (n, "current" if current(n) else "missing", sha[:12], urls[0]))
        return 0
    names = [a for a in argv if not a.startswith("-")] or list(TOOLS if "--all" in argv else BUILD)
    bad = [n for n in names if n not in TOOLS]
    if bad:
        print("unknown tool: %s (known: %s)" % (", ".join(bad), ", ".join(TOOLS)))
        return 1
    try:
        for n in names:
            fetch(n)
    except FetchError as e:
        print("ERROR:", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

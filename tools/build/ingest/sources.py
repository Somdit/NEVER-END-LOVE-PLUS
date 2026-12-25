# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The player's inputs as lists of inner files, whatever container they come in."""
import io
import os
import struct
import zipfile

from . import ctr

CHUNK = 1 << 20
EVERY_PACKAGE = "jp.konami.loveplusevery"
PLAYER_FILES = ("globalgamemanagers", "globalgamemanagers.assets", "level0", "sharedassets0.assets",
                "unity default resources", "boot.config", "Resources/unity_builtin_extra")
METADATA = "assets/bin/Data/Managed/Metadata/global-metadata.dat"
IL2CPP = "lib/arm64-v8a/libil2cpp.so"
ARCADE_READ = (("data/img/script", (".ifs",)), ("data/sound", None), ("data/img/model", (".ifs",)),
               ("data/img/motion", (".ifs",)), ("data/graphic", None))


class SourceError(Exception):
    pass


def _file_chunks(path, start=0, size=None):
    def chunks():
        with open(path, "rb") as f:
            f.seek(start)
            left = size
            while left is None or left > 0:
                b = f.read(CHUNK if left is None else min(CHUNK, left))
                if not b:
                    break
                if left is not None:
                    left -= len(b)
                yield b
    return chunks


def _bytes_chunks(data):
    def chunks():
        for i in range(0, len(data), CHUNK):
            yield data[i:i + CHUNK]
    return chunks


def identity(path):
    """what tells whether an input changed: the file's size and time, or for a folder the names, sizes and times of the files under it."""
    path = os.path.abspath(path)
    if os.path.isfile(path):
        st = os.stat(path)
        return ["file", path, st.st_size, st.st_mtime_ns]
    n, total, latest = 0, 0, 0
    for r, _, fs in os.walk(path):
        for f in fs:
            st = os.stat(os.path.join(r, f))
            n += 1
            total += st.st_size
            latest = max(latest, st.st_mtime_ns)
    return ["dir", path, n, total, latest]


class NlppSource:
    """kind: 'ncsd' / 'ncch' / 'cia' / 'folder'."""

    def __init__(self, path):
        self.path = os.path.abspath(path)
        if not os.path.exists(self.path):
            raise SourceError("not found")
        self.title_id = self.product_code = None
        if os.path.isdir(self.path):
            self.kind = "folder"
            self._folder()
        else:
            self.kind = ctr.kind_of(self.path)
            f, self.ncch = ctr.open_program(self.path)
            try:
                self.title_id, self.product_code = self.ncch.title_id, self.ncch.product_code
                self.ncch.check_decrypted()
            finally:
                f.close()

    def _folder(self):
        top = self.path
        romfs = top if os.path.isfile(os.path.join(top, "img.bin")) else os.path.join(top, "romfs")
        if not os.path.isfile(os.path.join(romfs, "img.bin")):
            raise SourceError("no RomFS in the folder")
        self.romfs_dir = romfs
        self.code_file = None
        bases = [top, os.path.join(top, "exefs"), os.path.dirname(romfs), os.path.join(os.path.dirname(romfs), "exefs")]
        for base in bases:
            for name in ("code.bin", ".code"):
                p = os.path.join(base, name)
                if os.path.isfile(p):
                    self.code_file = p
                    break
            if self.code_file:
                break

    def code(self, want_sha256=None):
        """the decompressed code."""
        if self.kind != "folder":
            f, ncch = ctr.open_program(self.path)
            try:
                return ncch.code()
            finally:
                f.close()
        if not self.code_file:
            return None
        data = open(self.code_file, "rb").read()
        if want_sha256 and _sha256(data) != want_sha256:
            try:
                plain = ctr.decompress_code(data)
            except ctr.FormatError:
                return data
            if _sha256(plain) == want_sha256:
                return plain
        return data

    def walk(self, want_code_sha256=None):
        code = self.code(want_code_sha256)
        if code is not None:
            yield "code.bin", len(code), _bytes_chunks(code)
        if self.kind == "folder":
            for r, ds, fs in os.walk(self.romfs_dir):
                ds.sort()
                for name in sorted(fs):
                    p = os.path.join(r, name)
                    rel = os.path.relpath(p, self.romfs_dir).replace(os.sep, "/")
                    yield "romfs/" + rel, os.path.getsize(p), _file_chunks(p)
            return
        f, ncch = ctr.open_program(self.path)
        try:
            l3 = ncch.romfs_level3()
            for rel, off, size in ctr.romfs_files(l3):
                yield "romfs/" + rel, size, _file_chunks(self.path, l3.start + off, size)
        finally:
            f.close()


class _Stored(io.RawIOBase):
    """a stored (uncompressed) zip member as a seekable file."""

    def __init__(self, path, start, size):
        self.f = open(path, "rb")
        self.start, self.size, self.pos = start, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def readinto(self, b):
        n = max(0, min(len(b), self.size - self.pos))
        self.f.seek(self.start + self.pos)
        d = self.f.read(n)
        b[:len(d)] = d
        self.pos += len(d)
        return len(d)

    def close(self):
        self.f.close()
        super().close()


class _Zip:
    """a zip file given as a path, or as a stored member of another zip (an OBB in an XAPK)."""

    def __init__(self, path, start=0, size=None):
        self.path, self.start = path, start
        self.size = os.path.getsize(path) if size is None else size
        self.zf = zipfile.ZipFile(self._raw())

    def _raw(self):
        return io.BufferedReader(_Stored(self.path, self.start, self.size), CHUNK)

    def stored_window(self, info):
        """(path, start) of a stored member's bytes in the real file."""
        f = self._raw()
        try:
            f.seek(info.header_offset)
            h = f.read(30)
        finally:
            f.close()
        nlen, xlen = struct.unpack_from("<HH", h, 26)
        return self.path, self.start + info.header_offset + 30 + nlen + xlen

    def member(self, info):
        if info.compress_type == zipfile.ZIP_STORED:
            p, s = self.stored_window(info)
            return _Zip(p, s, info.compress_size)
        raise SourceError("%s is compressed inside its container; expected it stored" % info.filename)

    def chunks(self, infos):
        """chunks() of one member, or of several members joined (a Unity split file)."""
        def chunks():
            for info in infos:
                with self.zf.open(info) as f:
                    while True:
                        b = f.read(CHUNK)
                        if not b:
                            break
                        yield b
        return chunks


def _split_join(names):
    """{joined name: [split names in order]} for Unity's name.split0, name.split1."""
    out = {}
    for n in names:
        base, dot, ext = n.rpartition(".")
        if dot and ext.startswith("split") and ext[5:].isdigit():
            out.setdefault(base, []).append((int(ext[5:]), n))
    return {k: [n for _, n in sorted(v)] for k, v in out.items()}


class EverySource:
    """kind: 'xapk' / 'apk+obb' / 'work'."""

    def __init__(self, path):
        self.path = os.path.abspath(path)
        if not os.path.exists(self.path):
            raise SourceError("not found")
        self.apks, self.obbs = [], {}
        self.work = None
        if os.path.isfile(self.path) and self.path.lower().endswith(".apk") and not self._is_xapk(self.path):
            self.kind = "apk+obb"
            self._apk(self.path)
        elif os.path.isfile(self.path):
            self.kind = "xapk"
            self._xapk(self.path)
        elif all(os.path.isdir(os.path.join(self.path, d)) for d in ("apk", "apkdata", "bindata")):
            self.kind = "work"
            self.work = self.path
            x = os.path.join(self.path, "apk", EVERY_PACKAGE + ".apk")
            if os.path.isfile(x):
                self._xapk(x, programs=False)
        else:
            self.kind = "apk+obb"
            self._folder(self.path)
        if not self.work and not self.apks:
            raise SourceError("no program APK found")
        if not self.obbs:
            raise SourceError("no OBB found")

    def _add(self, name, z):
        base = os.path.basename(name).lower()
        if base.endswith(".obb"):
            self.obbs["main" if base.startswith("main.") else "patch"] = z
        elif base.endswith(".apk"):
            self.apks.append(z)

    def _xapk(self, path, programs=True):
        try:
            outer = _Zip(path)
        except zipfile.BadZipFile:
            raise SourceError("not an XAPK")
        for info in outer.zf.infolist():
            low = info.filename.lower()
            if low.endswith(".obb") or (programs and low.endswith(".apk")):
                self._add(info.filename, outer.member(info))

    def _apk(self, path):
        folder = os.path.dirname(path)
        for name in [os.path.basename(path)] + sorted(n for n in os.listdir(folder) if n.lower().endswith(EVERY_PACKAGE + ".obb")):
            try:
                self._add(name, _Zip(os.path.join(folder, name)))
            except zipfile.BadZipFile:
                raise SourceError("%s is not a zip file" % name)

    def _folder(self, path):
        for r, ds, fs in os.walk(path):
            ds.sort()
            for name in sorted(fs):
                p = os.path.join(r, name)
                low = name.lower()
                if low.endswith((".xapk", ".zip")) or (low.endswith(".apk") and self._is_xapk(p)):
                    self._xapk(p)
                elif low.endswith((".apk", ".obb")):
                    try:
                        self._add(name, _Zip(p))
                    except zipfile.BadZipFile:
                        raise SourceError("%s is not a zip file" % name)

    @staticmethod
    def _is_xapk(path):
        try:
            return any(n.lower().endswith(".obb") for n in zipfile.ZipFile(path).namelist())
        except zipfile.BadZipFile:
            return False

    def obb_members(self, which):
        """the stored members (infos) of one OBB's asset bundles."""
        z = self.obbs.get(which)
        if z is None:
            return []
        return [i for i in z.zf.infolist() if i.filename.startswith("assets/AssetBundles/") and not i.is_dir()]

    def walk(self):
        if self.work:
            yield from self._walk_work()
        else:
            yield from self._walk_apks()
            main = self.obbs.get("main")
            if main is not None:
                for info in main.zf.infolist():
                    if info.filename.startswith("assets/bin/Data/") and not info.is_dir():
                        yield info.filename, info.file_size, main.chunks([info])
        for which in ("main", "patch"):
            z = self.obbs.get(which)
            for info in self.obb_members(which):
                yield "obb/%s/%s" % (which, info.filename), info.file_size, z.chunks([info])

    def _walk_apks(self):
        want = {IL2CPP, METADATA} | {"assets/bin/Data/" + n for n in PLAYER_FILES}
        seen = set()
        for z in self.apks:
            infos = {i.filename: i for i in z.zf.infolist() if not i.is_dir()}
            joined = _split_join(infos)
            for name in sorted(want - seen):
                if name in infos:
                    yield name, infos[name].file_size, z.chunks([infos[name]])
                    seen.add(name)
                elif name in joined:
                    parts = [infos[n] for n in joined[name]]
                    yield name, sum(i.file_size for i in parts), z.chunks(parts)
                    seen.add(name)

    def _walk_work(self):
        w = self.work
        flat = {IL2CPP: os.path.join(w, "apk", "lib_arm64-v8a_libil2cpp.so"),
                METADATA: os.path.join(w, "apk", "assets_bin_Data_Managed_Metadata_global-metadata.dat")}
        for name in PLAYER_FILES:
            flat["assets/bin/Data/" + name] = os.path.join(w, "apkdata", *name.split("/"))
        for name, p in sorted(flat.items()):
            if os.path.isfile(p):
                yield name, os.path.getsize(p), _file_chunks(p)
        bd = os.path.join(w, "bindata")
        for name in sorted(os.listdir(bd)):
            p = os.path.join(bd, name)
            if os.path.isfile(p):
                yield "assets/bin/Data/" + name, os.path.getsize(p), _file_chunks(p)


class ArcadeSource:
    kind = "folder"

    def __init__(self, path):
        self.path = os.path.abspath(path)
        if not os.path.isdir(os.path.join(self.path, "data")):
            raise SourceError("no data folder")

    def walk(self):
        for sub, exts in ARCADE_READ:
            base = os.path.join(self.path, *sub.split("/"))
            for r, ds, fs in os.walk(base):
                ds.sort()
                for name in sorted(fs):
                    if exts and not name.lower().endswith(exts):
                        continue
                    p = os.path.join(r, name)
                    rel = os.path.relpath(p, self.path).replace(os.sep, "/")
                    yield rel, os.path.getsize(p), _file_chunks(p)


def _sha256(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


SOURCES = {"nlpp": NlppSource, "every": EverySource, "arcade": ArcadeSource}


def open_source(name, path):
    try:
        return SOURCES[name](path)
    except (OSError, ctr.FormatError) as e:
        if isinstance(e, ctr.Encrypted):
            raise
        raise SourceError(str(e))

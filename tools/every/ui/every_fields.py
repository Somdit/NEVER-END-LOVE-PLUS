# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The Sprite fields of EVERY's scripts, read from their serialized MonoBehaviours in work/bindata."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.append(os.path.join(ROOT, "tools"))
import tool_dirs
import local_paths
DUMP = os.path.join(local_paths.WORK, "dump", "dump.cs")

_FIXED = {"bool": (1, True), "Boolean": (1, True), "byte": (1, True), "Byte": (1, True), "sbyte": (1, True),
          "char": (2, True), "short": (2, True), "ushort": (2, True),
          "int": (4, False), "Int32": (4, False), "uint": (4, False), "UInt32": (4, False), "float": (4, False),
          "Single": (4, False), "long": (8, False), "Int64": (8, False), "ulong": (8, False), "UInt64": (8, False),
          "double": (8, False), "Double": (8, False),
          "Vector2": (8, False), "Vector3": (12, False), "Vector4": (16, False), "Quaternion": (16, False),
          "Color": (16, False), "Color32": (4, False), "Rect": (16, False), "Vector2Int": (8, False),
          "Vector3Int": (12, False), "LayerMask": (4, False), "Bounds": (24, False)}

_CLASS = re.compile(r"^(?:(?:public|internal|private|protected) )*(?:(?:sealed|abstract|static) )*"
                    r"(class|struct|enum) ([\w.`]+(?:<[^>]*>)?)(?: : ([^/]+?))? // TypeDefIndex")
_FIELD = re.compile(r"^\t((?:(?:public|private|protected|internal|static|const|readonly|volatile) )+)(.+) (\S+?)"
                    r"(?: = .*)?; // ")


class Decl:
    __slots__ = ("kind", "name", "ns", "base", "fields", "serializable", "enum_size")

    def __init__(self, kind, name, ns, base, serializable):
        self.kind, self.name, self.ns, self.base = kind, name, ns, base
        self.serializable = serializable
        self.fields = []
        self.enum_size = 4


def _plain(name):
    """a type name without its generic arguments: List<Sprite> -> List."""
    return name.split("<", 1)[0]


def _arity(name):
    """the number of generic arguments of a type name."""
    if "<" not in name:
        return 0
    depth, n = 0, 1
    for ch in name[name.index("<") + 1:]:
        depth += ch == "<"
        depth -= ch == ">"
        n += ch == "," and depth == 0
    return n


def parse(path=DUMP):
    """{simple name: [Decl]} of every class / struct / enum of the dump."""
    decls = {}
    ns, attrs, cur, in_fields, fattrs = "", [], None, False, []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("// Namespace:"):
                ns, attrs = line[13:].strip(), []
                continue
            if line.startswith("["):
                attrs.append(line)
                continue
            if "// TypeDefIndex" in line and not line.startswith("\t"):
                m = _CLASS.match(line)
                if not m:
                    cur, attrs = None, []
                    continue
                base = None
                if m.group(3):
                    first, depth = "", 0
                    for ch in m.group(3):
                        if ch == "," and depth == 0:
                            break
                        depth += (ch == "<") - (ch == ">")
                        first += ch
                    first = first.strip()
                    base = first if m.group(1) == "class" else None
                cur = Decl(m.group(1), m.group(2), ns, base, any(a.startswith("[Serializable") for a in attrs))
                decls.setdefault(_plain(m.group(2)), []).append(cur)
                attrs, in_fields, fattrs = [], False, []
                continue
            if cur is None:
                continue
            if line.startswith("\t// Fields"):
                in_fields = True
                continue
            if line.startswith("\t// ") or line.startswith("}"):
                in_fields = False
                if line.startswith("}"):
                    cur = None
                continue
            if not in_fields:
                continue
            if line.startswith("\t["):
                fattrs.append(line)
                continue
            m = _FIELD.match(line)
            if not m:
                fattrs = []
                continue
            mods, typ, name = m.group(1).split(), m.group(2), m.group(3)
            if cur.kind == "enum":
                if name == "value__":
                    cur.enum_size = _FIXED.get(typ, (4, False))[0]
            elif not ({"static", "const", "readonly"} & set(mods)):
                ser = any(a.startswith("\t[SerializeField") for a in fattrs) or "public" in mods
                if ser and not any(a.startswith("\t[NonSerialized") for a in fattrs):
                    cur.fields.append((typ, name))
            fattrs = []
    return decls


class Layouts:
    """reads a MonoBehaviour's fields by its class (see the module notes)."""

    def __init__(self, decls):
        self.decls = decls
        self._uobj, self._sprite = {}, {}

    def find(self, name, ns_hint=""):
        """the Decl a type name refers to, or None when it is unknown or ambiguous."""
        c = self.decls.get(_plain(name))
        if not c:
            return None
        if len(c) > 1:
            c = [d for d in c if _arity(d.name) == _arity(name)] or c
        if len(c) == 1:
            return c[0]
        for pick in (lambda d: d.ns == ns_hint, lambda d: d.ns == "UnityEngine", lambda d: d.ns.startswith("UnityEngine")):
            p = [d for d in c if pick(d)]
            if len(p) == 1:
                return p[0]
        return None

    def is_uobject(self, d, depth=0):
        """d derives from UnityEngine.Object."""
        if d is None or depth > 30:
            return False
        key = id(d)
        if key not in self._uobj:
            if d.name == "Object" and d.ns == "UnityEngine":
                self._uobj[key] = True
            else:
                self._uobj[key] = bool(d.base) and self.is_uobject(self.find(d.base, d.ns), depth + 1)
        return self._uobj[key]

    def chain(self, d):
        """the serialized fields of d with its base classes' first, up to MonoBehaviour."""
        out, seen = [], 0
        while d is not None and seen < 30 and not (d.ns == "UnityEngine" and d.name in ("MonoBehaviour", "ScriptableObject")):
            out = [(typ, name, d.ns) for typ, name in d.fields] + out
            d = self.find(d.base, d.ns) if d.base else None
            seen += 1
        return out

    @staticmethod
    def _elem(typ):
        """the element type of T[] / List<T>, else None."""
        if typ.endswith("[]"):
            return typ[:-2]
        if typ.startswith("List<") and typ.endswith(">"):
            return typ[5:-1]
        return None

    def has_sprite(self, typ, ns="", depth=0):
        """a value of this type holds a Sprite field somewhere."""
        if depth > 7:
            return False
        e = self._elem(typ)
        if e is not None:
            return self.has_sprite(e, ns, depth + 1)
        if typ == "Sprite":
            return True
        d = self.find(typ, ns)
        if d is None or self.is_uobject(d) or d.kind == "enum" or not d.serializable:
            return False
        key = (id(d), depth)
        if key not in self._sprite:
            self._sprite[key] = any(self.has_sprite(t, d.ns, depth + 1) for t, _n, _ns in self.chain(d))
        return self._sprite[key]

    def read(self, raw, off, typ, ns, path, out, depth=0):
        """the offset after one value."""
        if depth > 7:
            raise ValueError("too deep")
        e = self._elem(typ)
        if e is not None:
            n, = struct.unpack_from("<i", raw, off)
            if not 0 <= n <= 100000:
                raise ValueError("count")
            off += 4
            if e in _FIXED:
                return (off + n * _FIXED[e][0] + 3) & ~3
            for k in range(n):
                off = self.read(raw, off, e, ns, "%s[%d]" % (path, k), out, depth + 1)
            return (off + 3) & ~3
        if typ in _FIXED:
            size, align = _FIXED[typ]
            return (off + size + 3) & ~3 if align else off + size
        if typ in ("string", "String"):
            n, = struct.unpack_from("<i", raw, off)
            if not 0 <= n <= len(raw):
                raise ValueError("string")
            return (off + 4 + n + 3) & ~3
        d = self.find(typ, ns)
        if d is None:
            raise ValueError("unknown type %s" % typ)
        if d.kind == "enum":
            return (off + d.enum_size + 3) & ~3 if d.enum_size < 4 else off + d.enum_size
        if self.is_uobject(d):
            fid, pid = struct.unpack_from("<iq", raw, off)
            if typ == "Sprite":
                out.append((path, fid, pid))
            return off + 12
        if not d.serializable:
            raise ValueError("not serializable %s" % typ)
        for t, name, fns in self.chain(d):
            off = self.read(raw, off, t, fns, "%s.%s" % (path, name), out, depth + 1)
        return off

    def fields(self, raw, d):
        """[(field path, file id, path id)] of the Sprite fields of a MonoBehaviour of class d, or None when its bytes do not read as that class."""
        if len(raw) < 32:
            return None
        n, = struct.unpack_from("<i", raw, 28)
        if not 0 <= n < 1024:
            return None
        off = 32 + ((n + 3) & ~3)
        out = []
        try:
            for t, name, fns in self.chain(d):
                off = self.read(raw, off, t, fns, name, out)
        except (ValueError, struct.error):
            return None
        return out if off == len(raw) else None


def sprite_fields(env, skip=("Image", "SpriteArray"), rx=None, dump=DUMP):
    """{sprite name: ['file:owner[Class].field']} of every component / asset whose class has a Sprite field (the owner: its GameObject's name, or the asset's name), the number read and {class: number not read}."""
    lay = Layouts(parse(dump))
    use, scripts = {}, {}
    done, failed = 0, {}
    for fn in sorted(env.files):
        for pid, o in env.objects(fn).items():
            if o.type.name != "MonoBehaviour":
                continue
            raw = bytes(o.get_raw_data())
            if len(raw) < 32:
                continue
            sref = struct.unpack_from("<iq", raw, 16)
            key = (fn, sref)
            if key not in scripts:
                scripts[key] = None
                try:
                    _tf, so = env.resolve(fn, *sref)
                    if so is not None and so.type.name == "MonoScript":
                        s = so.read()
                        scripts[key] = (s.m_Namespace, s.m_ClassName)
                except Exception:
                    pass
            if scripts[key] is None:
                continue
            ns, cls = scripts[key]
            if cls in skip or (rx and not re.search(rx, cls)):
                continue
            cands = [d for d in lay.decls.get(cls, []) if d.ns == ns and d.kind == "class"]
            if len(cands) != 1 or not any(lay.has_sprite(t, f_ns) for t, _n, f_ns in lay.chain(cands[0])):
                continue
            got = lay.fields(raw, cands[0])
            refs = []
            if got is not None:
                for path, fid, p in got:
                    if not p:
                        continue
                    _tf, so = env.resolve(fn, fid, p)
                    if so is None or so.type.name != "Sprite":
                        got = None
                        break
                    refs.append((path, so.read().name))
            if got is None:
                failed[cls] = failed.get(cls, 0) + 1
                continue
            done += 1
            owner = ""
            gfid, gpid = struct.unpack_from("<iq", raw, 0)
            if gpid:
                _tf, go = env.resolve(fn, gfid, gpid)
                owner = go.read().name if go is not None else ""
            else:
                n, = struct.unpack_from("<i", raw, 28)
                owner = raw[32:32 + n].decode("utf-8", "replace")
            for path, name in refs:
                use.setdefault(name, []).append("%s:%s[%s].%s" % (fn, owner, cls, path))
    return use, done, failed


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    import every_ui
    found, ok, bad = sprite_fields(every_ui.Env(), rx=sys.argv[1] if len(sys.argv) > 1 else None)
    for name in sorted(found):
        for w in found[name]:
            print(name, w)
    print("%d sprites; components read %d, not read: %s" % (
        len(found), ok, ", ".join("%s %d" % kv for kv in sorted(bad.items())) or "none"))

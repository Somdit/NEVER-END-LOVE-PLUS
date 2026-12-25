# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Add-ons."""
import importlib
import json
import os
import sys

ENV = "LPE_ADDONS"

_active = None
_listeners = []


class AddonError(Exception):
    pass


class Addon:
    """one add-on folder (its addon.json)."""

    def __init__(self, path):
        self.root = os.path.normpath(os.path.abspath(path))
        man = os.path.join(self.root, "addon.json")
        if not os.path.exists(man):
            raise AddonError("%s is not an add-on (no addon.json)" % self.root)
        d = json.load(open(man, encoding="utf-8"))
        self.name = d["name"]
        self.python = [os.path.normpath(os.path.join(self.root, p)) for p in d.get("python", ())]
        self.plugin = os.path.normpath(os.path.join(self.root, d["plugin"])) if d.get("plugin") else None
        self.module_name = d.get("module")
        self._module = None

    @property
    def module(self):
        if self._module is None and self.module_name:
            _add_paths(self.python)
            self._module = importlib.import_module(self.module_name)
        return self._module

    def hook(self, name, default=None):
        m = self.module
        return getattr(m, name, default) if m is not None else default

    def __repr__(self):
        return "Addon(%s, %s)" % (self.name, self.root)


def _add_paths(dirs):
    for d in dirs:
        if d not in sys.path:
            sys.path.append(d)


def use(paths):
    """make the add-ons in `paths` (folders) the ones in use."""
    global _active
    new = [Addon(p) for p in paths or ()]
    names = [a.name for a in new]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise AddonError("add-on given twice: %s" % ", ".join(dup))
    for a in new:
        _add_paths(a.python)
    _active = new
    for fn in list(_listeners):
        fn()
    return new


def active():
    """the add-ons in use (LPE_ADDONS until use() is called)."""
    if _active is None:
        use([p for p in os.environ.get(ENV, "").split(os.pathsep) if p.strip()])
    return _active


def on_change(fn):
    """call fn() now and whenever the add-ons in use change (registries built from them)."""
    _listeners.append(fn)
    fn()


def names():
    return [a.name for a in active()]


def paths():
    return [a.root for a in active()]


def python_dirs():
    return [d for a in active() for d in a.python]


def hooks(name):
    """[(addon, value)] of the add-ons in use that define `name`, in their order."""
    out = []
    for a in active():
        v = a.hook(name)
        if v is not None:
            out.append((a, v))
    return out


def merged(name):
    """the dicts `name` of the add-ons in use, merged in their order."""
    out = {}
    for a, v in hooks(name):
        clash = sorted(set(v) & set(out))
        if clash:
            raise AddonError("%s: %s %s is also given by another add-on" % (a.name, name, ", ".join(map(str, clash))))
        out.update(v)
    return out


def listed(name):
    """the lists `name` of the add-ons in use, joined in their order."""
    return [x for _, v in hooks(name) for x in v]


def stream_bgm():
    """{symbol: {'wav', 'loop', 'sha256', 'volume'}} of the add-ons' stream BGMs (every_sounds.select)."""
    return merged("STREAM_BGM")

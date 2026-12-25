# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's date UI built from the client's own prefabs."""
import collections
import copy
import json
import math
import os
import pickle
import re
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
import every_ui as eu

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import unity_env
NOTO = local_paths.NOTO_JP
OUT = os.path.join(local_paths.WORK, "every_date_ui")

F_OPTION = "0bd757ea2565b6444b96719fd4672053"
F_EFFECT = "fbeffb9e858f66742898dac11acd2534"
F_CURSOR = "1bbf3a243d08dbb43a93ac98631dd4f4"
F_DIALOG = "12037716abc220c48958a25774db55b8"
F_ROW = "083b2e94383313e498dac76c269348e5"
F_BTN = "fe1aff11d55a9db4a9ad4ead989c2164"
F_NODE = "8a8b027d25b397b41988aefb25ba7b42"
F_SCENE = "level15"
EFFECT_CONTROLLER = "d990595a84163574184b2c4f76f5622d"
CURSOR_CONTROLLER = "283bf37d4b2c5f84bafb743e261357ef"

DECRYPTED = os.path.join(local_paths.WORK, "every_decrypted")
LOCALIZATION = os.path.join(DECRYPTED, "localization.json")
SDF_ATLAS = os.path.join(DECRYPTED, "font", "RgKSirius-XB_SDF_atlas.png")
SDF_GLYPHS = os.path.join(DECRYPTED, "font", "RgKSirius-XB_SDF_glyphs.json")
MIN_FIT_PX = 8.0
PS_TIE_ORDER = 1
ROW_MIN_PX = 8.0
SDF_MATERIAL = dict(_GradientScale=6.0, _ScaleRatioA=0.8333, _FaceDilate=0.0, _OutlineWidth=0.0,
                    _WeightNormal=0.0, _WeightBold=0.75)
TEXT_SUPERSAMPLE_MAX = 8
_LOC = {}


def loc(key, fallback=""):
    """EVERY's UI string for a UILocalizer key (Resources/Localization, ja)."""
    if not _LOC and os.path.exists(LOCALIZATION):
        _LOC.update(json.load(open(LOCALIZATION, encoding="utf-8")))
    return _LOC.get(key, fallback)


def set_sprite_value(node, value):
    vi = node.value_indicator
    places = vi["places"]
    value = max(0, min(int(value), 10 ** len(places) - 1))
    m = re.match(r"^\{0(?::D(\d+))?\}$", vi["fmt"])
    if not m:
        raise NotImplementedError("SpriteValueIndicator format %r" % vi["fmt"])
    s = str(value).zfill(int(m.group(1) or 0))
    lead = vi["upper_zero"]
    for k, img in enumerate(reversed(places)):
        ch = s[k - (len(places) - len(s))] if k >= len(places) - len(s) else None
        lead = lead and (ch is None or ch == "0")
        idx = vi["zero_index"] if lead else (int(ch) if ch is not None else -1)
        ok = 0 <= idx < len(vi["digits"]) and (idx < 10 or lead)
        img.active = ok
        if ok:
            img.image = dict(img.image, sprite_ref=vi["digits"][idx][0], sprite=vi["digits"][idx][1])


class UINode:
    """one GameObject of a uGUI tree with the components the renderer uses."""

    def __init__(self, name, active, rt, pid=None, fn=None):
        self.name, self.active, self.rt = name, active, rt
        self.pid, self.fn = pid, fn
        self.children = []
        self.image = None
        self.tmp = None
        self.loc_key = None
        self.cg_alpha = None
        self.sorting = None
        self.sr = None
        self.has_ps = False
        self.layout_group = None
        self.indicator = None
        self.value_indicator = None
        self.comp_pids = []

    def find(self, path):
        n = self
        for part in path.split("/"):
            for k in n.children:
                if k.name == part:
                    n = k
                    break
            else:
                raise KeyError("%s: no %s under %s" % (path, part, n.name))
        return n

    def walk(self, path=""):
        p = path + "/" + self.name if path else self.name
        yield p, self
        for k in self.children:
            yield from k.walk(p)


def _f(raw, off):
    return struct.unpack_from("<f", raw, off)[0]


def _i(raw, off):
    return struct.unpack_from("<i", raw, off)[0]


def _pptr(raw, off):
    return struct.unpack_from("<iq", raw, off)


def tmp_plain(text):
    return re.sub(r"<[^>]+>", "", text).replace("\r", "")


APKDATA = os.path.join(local_paths.WORK, "apkdata")


def make_env():
    env = eu.Env()
    if os.path.isdir(APKDATA):
        import io as _io
        import logging
        logging.disable(logging.WARNING)
        old = sys.stdout
        sys.stdout = _io.StringIO()
        try:
            e2 = unity_env.load_dir(APKDATA)
        finally:
            sys.stdout = old
        for k, v in e2.files.items():
            if hasattr(v, "objects"):
                env.files.setdefault(os.path.basename(k).split(".split")[0], v)
    return env


class Loader:
    def __init__(self, env=None):
        self.env = env or make_env()
        self.sprites = {}
        self.trees = {}

    def script_class(self, fn, raw):
        try:
            tf, so = self.env.resolve(fn, *_pptr(raw, 16))
            return so.read().m_ClassName if so is not None else None
        except Exception:
            return None

    def _mb(self, fn, o, node):
        raw = bytes(o.get_raw_data())
        if len(raw) < 32:
            return
        enabled = raw[12] != 0
        cls = self.script_class(fn, raw) if len(raw) <= 40 else None
        if cls == "RectMask2D":
            node.rectmask = True
            return
        if cls == "Mask":
            node.mask = dict(show=len(raw) > 32 and raw[32] != 0)
            return
        big = self.script_class(fn, raw) if len(raw) >= 80 else None
        if big == "RawImage" and len(raw) == 96:
            node.rawimage = dict(enabled=enabled, texture=_pptr(raw, 68)[1])
            return
        if len(raw) >= 92 and big == "AutoButton":
            refs = []
            for off in (56, 68, 80):
                tf, so = self.env.resolve(fn, *_pptr(raw, off))
                refs.append((tf, so.path_id) if so is not None else None)
            node.auto_icons = dict(normal=refs[0], on=refs[1], disabled=refs[2])
            return
        if len(raw) in (48, 164):
            cls = self.script_class(fn, raw)
            if cls == "PrefabInstantiator":
                node.prefab_inst = (self._ref(fn, raw, 32), raw[44] != 0)
                return
            if cls == "PopUpBgInstantiator":
                total, header, footer = struct.unpack_from("<3f", raw, 44)
                if any(raw[off] for off in (64, 84, 104, 124, 144)):
                    raise NotImplementedError("PopUpBgInstantiator with a colour change in %s" % fn)
                node.popup_bg = (self._ref(fn, raw, 32),
                                 dict(total=total, header=header, footer=footer,
                                      width=_f(raw, 60) if raw[56] else None))
                return
        if len(raw) >= 136 and self.script_class(fn, raw) == "SpriteValueIndicator":
            n = _i(raw, 32)
            places = [_pptr(raw, 36 + 12 * k) for k in range(n)]
            off = 36 + 12 * n + 12
            tf, arr = self.env.resolve(fn, *_pptr(raw, off))
            ar = bytes(arr.get_raw_data())
            nl = _i(ar, 28)
            ao = 32 + nl + (-nl) % 4
            digits = []
            for k in range(_i(ar, ao)):
                sf, so = self.env.resolve(tf, *_pptr(ar, ao + 4 + 12 * k))
                digits.append(((sf, so.path_id), so.read().name) if so is not None else (None, None))
            off += 12
            fl = _i(raw, off)
            fmt = raw[off + 4:off + 4 + fl].decode("utf-8")
            off += 4 + fl + (-fl) % 4 + 12 + 8 + 12
            node.value_indicator = dict(place_refs=places, digits=digits, fmt=fmt, upper_zero=raw[off] != 0,
                                        zero_index=_i(raw, off + 4))
            return
        if len(raw) == 72:
            cls = self.script_class(fn, raw)
            if cls in ("HorizontalLayoutGroup", "VerticalLayoutGroup"):
                node.layout_group = dict(vertical=cls == "VerticalLayoutGroup", enabled=enabled,
                                         pad=struct.unpack_from("<4i", raw, 32), align=_i(raw, 48),
                                         spacing=_f(raw, 52), expand=(raw[56] != 0, raw[57] != 0),
                                         control=(raw[58] != 0, raw[59] != 0), scale=(raw[60] != 0, raw[61] != 0))
                return
        n = _i(raw, 28)
        if n:
            return
        if len(raw) >= 40:
            kl = _i(raw, 32)
            if 0 < kl < 128 and len(raw) >= 36 + kl:
                try:
                    s = raw[36:36 + kl].decode("utf-8")
                except UnicodeDecodeError:
                    s = ""
                if re.match(r"^(LABEL|BUTTON|TEXT)_", s):
                    node.loc_key = s
                    return
        if len(raw) < 80:
            return
        color = struct.unpack_from("<4f", raw, 44)
        if not all(-0.01 <= c <= 4.0 for c in color) or _i(raw, 64) != 0:
            return
        tl = _i(raw, 68)
        if 0 <= tl < 4096 and len(raw) > 300:
            te = 72 + tl + (-tl) % 4
            if te + 212 <= len(raw):
                try:
                    text = raw[72:72 + tl].decode("utf-8")
                except UnicodeDecodeError:
                    text = None
                size = _f(raw, te + 180)
                if text is not None and 0.5 < size < 400:
                    node.tmp = dict(text=text, size=size, color=struct.unpack_from("<4f", raw, te + 52),
                                    align=_i(raw, te + 208), autosize=raw[te + 192] != 0,
                                    size_min=_f(raw, te + 196), size_max=_f(raw, te + 200),
                                    style=_i(raw, te + 204), enabled=enabled,
                                    material=self._tmp_material(fn, raw, te + 16))
                    return
        fid, pid = _pptr(raw, 68)
        if fid == 0 and pid == 0 and len(raw) in (108, 112, 116):
            node.image = dict(sprite_ref=None, sprite=None, color=color, type=_i(raw, 80), preserve=False,
                              fill_center=True, fill_method=0, fill_amount=1.0, fill_origin=0,
                              clockwise=True, material=self._material(fn, raw), enabled=enabled)
            return
        tf, to = self.env.resolve(fn, fid, pid)
        if to is not None and to.type.name == "Sprite":
            node.image = dict(sprite_ref=(tf, pid if fid == 0 else to.path_id), sprite=to.read().name,
                              color=color, type=_i(raw, 80), preserve=raw[84] != 0, fill_center=raw[88] != 0,
                              fill_method=_i(raw, 92), fill_amount=_f(raw, 96), clockwise=raw[100] != 0,
                              fill_origin=_i(raw, 104), material=self._material(fn, raw), enabled=enabled)

    def _tmp_material(self, fn, raw, off):
        """a TMP text's shared material: name, floats and colours (outline, underlay...)."""
        fid, pid = _pptr(raw, off)
        if not pid:
            return None
        try:
            tf, m = self.env.resolve(fn, fid, pid)
            d = m.read_typetree()
        except Exception:
            return None
        sp = d["m_SavedProperties"]
        out = dict(name=d["m_Name"], keywords=d.get("m_ShaderKeywords", ""))
        for k, v in sp["m_Floats"]:
            out[k] = v
        for k, v in sp["m_Colors"]:
            out[k] = (v["r"], v["g"], v["b"], v["a"])
        return out

    def _material(self, fn, raw):
        fid, pid = _pptr(raw, 32)
        if not pid:
            return None
        try:
            tf, m = self.env.resolve(fn, fid, pid)
            return m.read().name if m is not None else None
        except Exception:
            return None

    def load(self, fn, root_name=None):
        """the uGUI tree(s) of prefab / scene file fn, a copy of its own for every call (the callers change them)."""
        if (fn, root_name) not in self.trees:
            self.trees[fn, root_name] = pickle.dumps(self._read_trees(fn, root_name), pickle.HIGHEST_PROTOCOL)
        return pickle.loads(self.trees[fn, root_name])

    def _read_trees(self, fn, root_name):
        env = self.env
        objs = env.objects(fn)
        tt = {}

        def T(pid):
            if pid not in tt:
                tt[pid] = objs[pid].read_typetree()
            return tt[pid]

        def build(pid):
            t = T(pid)
            go = T(t["m_GameObject"]["m_PathID"])
            rt = None
            if "m_AnchorMin" in t:
                g = lambda k: (t[k]["x"], t[k]["y"])
                rt = dict(amin=g("m_AnchorMin"), amax=g("m_AnchorMax"), pos=g("m_AnchoredPosition"),
                          size=g("m_SizeDelta"), pivot=g("m_Pivot"),
                          scale=(t["m_LocalScale"]["x"], t["m_LocalScale"]["y"]))
            node = UINode(go["m_Name"], bool(go["m_IsActive"]), rt, pid, fn)
            if rt is None:
                lp, ls = t["m_LocalPosition"], t["m_LocalScale"]
                node.tf = (lp["x"], lp["y"], ls["x"], ls["y"])
            for c in go["m_Component"]:
                ref = c["component"]
                if ref.get("m_FileID", 0) or ref["m_PathID"] not in objs:
                    continue
                node.comp_pids.append(ref["m_PathID"])
                o = objs[ref["m_PathID"]]
                tn = o.type.name
                if tn == "MonoBehaviour":
                    try:
                        self._mb(fn, o, node)
                    except Exception:
                        pass
                elif tn == "CanvasGroup":
                    node.cg_alpha = o.read_typetree()["m_Alpha"]
                elif tn == "Canvas":
                    ct = o.read_typetree()
                    if ct.get("m_OverrideSorting"):
                        node.sorting = ct.get("m_SortingOrder", 0)
                elif tn == "SpriteRenderer":
                    st = o.read_typetree()
                    sp = st["m_Sprite"]
                    tf, so = env.resolve(fn, sp["m_FileID"], sp["m_PathID"])
                    col = st["m_Color"]
                    node.sr = dict(sprite_ref=(tf, so.path_id) if so is not None else None,
                                   color=(col["r"], col["g"], col["b"], col["a"]))
                elif tn == "ParticleSystem":
                    node.has_ps = True
                    node.ps = o.read_typetree()
                elif tn == "ParticleSystemRenderer":
                    node.psr = o.read_typetree()
            node.children = [build(ch["m_PathID"]) for ch in t["m_Children"] if ch["m_PathID"] in objs]
            if node.layout_group is not None:
                for ch in node.children:
                    ch.indicator = node
            vi = node.value_indicator
            if vi is not None:
                by_comp = {cp: ch for ch in node.children for cp in ch.comp_pids}
                vi["places"] = [by_comp.get(r[1]) for r in vi.pop("place_refs")]
            return node

        roots = []
        for pid, o in objs.items():
            if o.type.name not in ("RectTransform", "Transform"):
                continue
            t = T(pid)
            if t["m_Father"]["m_PathID"]:
                continue
            n = build(pid)
            if root_name is None or n.name == root_name:
                self._instantiate(n, None)
                roots.append(n)
        return roots

    def _ref(self, fn, raw, off):
        """(file, path id) of the PPtr at raw[off] (kept in nodes: they are deep-copied)."""
        tf, o = self.env.resolve(fn, *_pptr(raw, off))
        return tf, o.path_id

    def _prefab_root(self, fn, pid):
        """the tree of the prefab whose root GameObject is object pid, or holds component pid."""
        tt = self.env.objects(fn)[pid].read_typetree()
        if "m_GameObject" in tt:
            tt = self.env.objects(fn)[tt["m_GameObject"]["m_PathID"]].read_typetree()
        return self.subtree(fn, tt["m_Name"])

    def _instantiate(self, node, parent):
        """what Popup.Common's instantiators add in their Awake, so the tree is the one EVERY shows: - PrefabInstantiator: Instantiate(_prefab, its transform, or its parent's with _destroyMyself, false)."""
        for k in list(node.children):
            self._instantiate(k, node)
        inst = getattr(node, "prefab_inst", None)
        if inst:
            (tf, pid), destroy = inst
            copy_ = self._prefab_root(tf, pid)
            holder = parent if destroy else node
            if destroy:
                parent.children[parent.children.index(node)] = copy_
            else:
                node.children.append(copy_)
            self._popup_stretch(copy_, holder)
        pb = getattr(node, "popup_bg", None)
        if pb:
            (tf, pid), arg = pb
            bg = self._prefab_root(tf, pid)
            h = float(int(arg["total"]) + 1) if int(arg["total"]) % 2 else arg["total"]
            w = arg["width"] if arg["width"] is not None else bg.rt["size"][0]
            bg.rt = dict(bg.rt, size=(w, h))
            top, bottom = arg["header"], arg["footer"]
            bg.find("HeaderMask").rt["size"] = (bg.find("HeaderMask").rt["size"][0], top)
            bg.find("FooterMask").rt["size"] = (bg.find("FooterMask").rt["size"][0], bottom)
            for path, t, b in (("CenterMask", top, bottom), ("CenterMask/CenterMaskImage", -top, -bottom)):
                r = bg.find(path).rt
                r.update(pos=(0.0, (b - t) / 2.0), size=(r["size"][0], -t - b))
            node.children.append(bg)
            node.popup_bg_copy = bg
            self._popup_stretch(node, parent)

    @staticmethod
    def _popup_stretch(node, parent):
        """PopUpBgInstantiator.Awake's end, under the parent it is instantiated into."""
        bg = getattr(node, "popup_bg_copy", None)
        if bg is not None and parent is not None and parent.rt["amin"][1] == 0 and parent.rt["amax"][1] == 1:
            for r in (node.rt, bg.rt):
                r.update(amin=(r["amin"][0], 0.0), amax=(r["amax"][0], 1.0), size=(r["size"][0], 0.0))

    def subtree(self, fn, path):
        """the node at slash path (first element = root name) of file fn."""
        root_name, _, rest = path.partition("/")
        for r in self.load(fn, root_name):
            try:
                return r.find(rest) if rest else r
            except KeyError:
                continue
        raise KeyError(path)

    def sprite(self, ref):
        if ref not in self.sprites and ref[0] == "png":
            im = Image.open(ref[1]).convert("RGBA")
            self.sprites[ref] = (im, (0.0, 0.0, 0.0, 0.0), 100.0, os.path.basename(ref[1]))
        if ref not in self.sprites:
            fn, pid = ref
            o = self.env.objects(fn)[pid]
            d = o.read()
            b = d.m_Border
            self.sprites[ref] = (d.image.convert("RGBA"), (b.X, b.Y, b.Z, b.W), d.m_PixelsToUnits or 100.0, d.name)
        return self.sprites[ref]

    def info_array(self):
        """DateCommandInfoArray of the CommandNode prefab: type -> (label key, default, active, disable sprite refs)."""
        env = self.env
        objs = env.objects(F_NODE)
        for pid, o in objs.items():
            if o.type.name != "MonoBehaviour":
                continue
            raw = bytes(o.get_raw_data())
            go = objs[struct.unpack_from("<q", raw, 4)[0]].read().name
            if go != "CommandNode" or len(raw) < 100:
                continue
            n = _i(raw, 72)
            ifid, ipid = _pptr(raw, 76 + 12 * n)
            try:
                tf, io = env.resolve(F_NODE, ifid, ipid)
            except Exception:
                continue
            if io is None or io.type.name != "MonoBehaviour":
                continue
            r = bytes(io.get_raw_data())
            p = 28
            nl = _i(r, p)
            p += 4 + nl + (-nl) % 4
            cnt = _i(r, p)
            p += 4
            out = {}
            for _ in range(cnt):
                typ = _i(r, p)
                sl = _i(r, p + 4)
                key = r[p + 8:p + 8 + sl].decode("utf-8")
                p += 8 + sl + (-sl) % 4
                refs = []
                for j in range(3):
                    fid, spid = _pptr(r, p)
                    p += 12
                    if spid:
                        sf, so = env.resolve(tf, fid, spid)
                        refs.append((sf, so.path_id) if so is not None else None)
                    else:
                        refs.append(None)
                out[typ] = (key, refs[0], refs[1], refs[2])
            return out
        raise KeyError("DateCommandInfoArray")


def apply_clip(root, clip, t):
    """set the properties clip animates on the nodes below root (paths relative to root)."""
    paths = {}
    for p, n in root.walk():
        rel = p.split("/", 1)[1] if "/" in p else ""
        paths[eu.crc(rel)] = n
    for h, cls, prop, vals in clip.sample(t):
        n = paths.get(h)
        if n is None:
            continue
        v = vals[0]
        if prop == "m_IsActive":
            n.active = v > 0.5
        elif cls == "RectTransform" and prop.startswith("m_AnchoredPosition") and n.rt:
            pos = list(n.rt["pos"])
            pos["xy".index(prop[-1])] = v
            n.rt["pos"] = tuple(pos)
        elif cls == "CanvasGroup" and prop == "m_Alpha":
            n.cg_alpha = v
        elif cls == "MonoBehaviour" and prop.startswith("m_Color.") and n.image:
            c = list(n.image["color"])
            c["rgba".index(prop[-1])] = v
            n.image["color"] = tuple(c)
        elif cls == "SpriteRenderer" and prop.startswith("m_Color.") and n.sr:
            c = list(n.sr["color"])
            c["rgba".index(prop[-1])] = v
            n.sr["color"] = tuple(c)
        elif cls == "Transform" and prop == "scale" and n.rt:
            n.rt["scale"] = (vals[0], vals[1])


STATE_CLIPS = {0: ("date_unselected_loop", None), 1: ("date_selected_on", "date_selected_loop"),
               2: ("date_decide", None), 3: ("unselected_hide", None)}


class DateScreen:
    """the date command screen as EVERY builds it, for one UI state."""

    def __init__(self, loader):
        self.L = loader
        self.env = loader.env
        self._cache = {}
        self.info = loader.info_array()

    def fresh(self, fn, path):
        key = (fn, path)
        if key not in self._cache:
            self._cache[key] = self.L.subtree(fn, path)
        return copy.deepcopy(self._cache[key])

    def clip(self, name):
        key = ("clip", name)
        if key not in self._cache:
            self._cache[key] = eu.clip_by_name(self.env, name)
        return self._cache[key]

    def label_text(self, key, fallback=""):
        return loc(key, fallback) if key else fallback

    @staticmethod
    def localize(root):
        """UILocalizer: the key's string replaces the prefab's placeholder text."""
        for _, n in root.walk():
            if n.loc_key and n.tmp:
                n.tmp["text"] = loc(n.loc_key, n.tmp["text"])

    def effect(self, typ, state, t, disabled, clock=0.0):
        e = self.fresh(F_EFFECT, "DateCommandSelectEffect01")
        e.rt["pos"] = (typ * 140 - 420, 0.0)
        e.group, e.min_px = True, ROW_MIN_PX
        key, d, a, x = self.info[typ]
        icon = e.find("Local_SRT/Icon_SRT/Icon_img")
        ref = x if disabled else (a if state in (1, 2) else d)
        icon.image["sprite_ref"] = ref
        icon.image["sprite"] = self.L.sprite(ref)[3] if ref else None
        e.find("Local_SRT/Icon_SRT").sorting = 2
        lab = e.find("Local_SRT/Label_SRT")
        lab.sorting = 3
        name_label = self.fresh(F_NODE, "CommandNode/NameLabel/Label")
        name_label.tmp["text"] = self.label_text(key, name_label.tmp["text"])
        cb = lab.find("command_bg")
        cb.children.append(name_label)
        ps_node = e.find("Local_SRT/ComandSelectBg_SRT/Plus01_ptcl")
        key = ("ps", F_EFFECT)
        if key not in self._cache:
            self._cache[key] = ParticleLoop(self.L, F_EFFECT, ps_node)
        ps_node.ps_sim = self._cache[key]
        ps_node.ps_clip_top = self._footer_skin
        ps_node.ps_time = clock + typ * 0.37
        first, loop = STATE_CLIPS[state]
        c = self.clip(first)
        if loop and t >= c.length:
            cl = self.clip(loop)
            apply_clip(e, cl, (t - c.length) % max(cl.length, 1e-6))
        else:
            apply_clip(e, c, t % max(c.length, 1e-6) if c.loop else min(t, c.length))
        return e

    def row(self, r, last):
        n = self.fresh(F_ROW, "CommandInvokableCard")
        n.group, n.min_px = True, ROW_MIN_PX
        base = n.find("TransparentBase")
        base.find("CommandName").tmp["text"] = r["name"]
        tv = base.find("Tension/TensionValue")
        tv.tmp["text"] = "+%d" % r["lp"]
        sr = base.find("SuccessRate")
        sr.find("SuccessRateValue").tmp["text"] = "%d %%" % r["rate"]
        lbl = sr.find("SuccessRateLabel")
        lbl.tmp["text"] = self.label_text(lbl.loc_key, lbl.tmp["text"])
        tl = base.find("Tension/TensionLabel")
        tl.tmp["text"] = self.label_text(tl.loc_key, tl.tmp["text"])
        sr.find("SuccsessRateBase/SuccsessRateContentNormal").image["fill_amount"] = r["rate"] / 100.0
        for k in range(1, 5):
            base.find("TensionIcons/CardTension%d" % k).active = k == r["tension"]
        base.find("Line").active = not last
        base.find("TensionParam").active = False
        ten = base.find("Tension")
        ten.flow = dict(elems=[ten.find("TensionIcon"), ten.find("TensionLabel"), tv], min_px=ROW_MIN_PX)
        tv.tmp["fit_text"] = "+999"
        sr.find("SuccessRateValue").tmp["fit_text"] = "100 %"
        sr.flow = dict(elems=[lbl, sr.find("SuccessRateValue"), sr.find("SuccsessRateBase")], min_px=ROW_MIN_PX,
                       obstacles=[base.find("TensionIcons/CardTension%d" % k) for k in range(1, 5)])
        btn = self.fresh(F_BTN, "btn_primary_s")
        btn.find("ButtonSize/ButtonImagePosition/Label").tmp["text"] = loc("BUTTON_Decide", "決定")
        pos = base.find("DecideButtonPosition")
        btn.rt["amin"] = btn.rt["amax"] = (0.5, 0.5)
        btn.rt["pos"] = (0.0, 0.0)
        pos.children.append(btn)
        return n

    def dialog(self, rows):
        d = self.fresh(F_DIALOG, "DateCommandCardSelectDialog")
        node_root = d.find("Window/NodeRoot")
        h = 8 + 100 * len(rows)
        node_root.rt["size"] = (node_root.rt["size"][0], h)
        for k, r in enumerate(rows):
            n = self.row(r, k == len(rows) - 1)
            n.rt.update(amin=(0.5, 1.0), amax=(0.5, 1.0), pivot=(0.5, 0.5), size=(680.0, 100.0),
                        pos=(0.0, -4.0 - 50.0 - 100.0 * k))
            node_root.children.append(n)
        return d

    def controller_clips(self, fn):
        """the clips of the AnimatorController in file fn, in its m_AnimationClips order."""
        key = ("ctrl", fn)
        if key not in self._cache:
            clips = []
            for pid, o in self.env.objects(fn).items():
                if o.type.name == "AnimatorController":
                    for cp in o.read_typetree()["m_AnimationClips"]:
                        tf, co = self.env.resolve(fn, cp["m_FileID"], cp["m_PathID"])
                        clips.append(eu.UIClip(self.env, tf, co.path_id))
            self._cache[key] = clips
        return self._cache[key]

    def cursor(self, x, t):
        """SchoolCommandSelectArrowEffect01 at the selected command."""
        c = self.fresh(F_CURSOR, "SchoolCommandSelectArrowEffect01")
        c.rt["pos"] = (x, 0.0)
        loop = self.controller_clips(CURSOR_CONTROLLER)[0]
        apply_clip(c, loop, t % max(loop.length, 1e-6))
        return c

    def footer(self, camera, auto=False, turbo=False):
        f = self.fresh(F_SCENE, "SceneScenario_SceneObject/SceneScenario/OverlayUI/OverlayCanvas/SafeAreaPanel/"
                       "ScenarioFooter")
        f.find("Background").active = False
        buttons = []
        for k in f.children:
            if k.name.endswith("ButtonPosition"):
                k.group = True
                buttons.append(k)
                bs = k.children[0].find("ButtonSize/ButtonImagePosition")
                k.flow = dict(elems=[bs.find("Label")], frame=bs, obstacles=[bs.find("Icon")], grow=True,
                              keep_margin=True, center=True)
        f.flow = dict(elems=sorted(buttons, key=lambda b: b.rt["pos"][0]), frame=f)
        f.find("GoTitleButton").active = False
        f.find("CameraButtonPosition").active = camera
        f.find("DisabledCameraButtonPosition").active = not camera
        for name, on in (("TurboButtonPosition/TurboButton", turbo), ("AutoButtonPosition/AutoButton", auto)):
            b = f.find(name)
            icons = getattr(b, "auto_icons", None)
            if icons:
                ic = b.find("ButtonSize/ButtonImagePosition/Icon")
                ref = icons["on" if on else "normal"]
                if ref and ic.image:
                    ic.image["sprite_ref"] = ref
                    ic.image["sprite"] = self.L.sprite(ref)[3]
        return f

    def build(self, st):
        W, H = st["canvas"]
        top, bottom = st.get("safe", (0, 0))
        root = UINode("Canvas", True, dict(amin=(0, 0), amax=(0, 0), pos=(0, 0), size=(W, H), pivot=(0, 0),
                                            scale=(1, 1)))
        safe = UINode("SafeAreaPanel", True, dict(amin=(0, 0), amax=(1, 1), pos=(0, (bottom - top) / 2.0),
                                                  size=(0, -(top + bottom)), pivot=(0.5, 0.5), scale=(1, 1)))
        root.children.append(safe)
        opt = self.fresh(F_OPTION, "DateOptionUI")
        safe.children.append(opt)
        sel = st.get("selected", 0)
        t = st.get("t", 1.0)
        dis = set(st.get("disabled", ()))
        cs = opt.find("CommandSelector")
        eroot = cs.find("BottomAnchor/CommandSelectorUI/EffectRoot")
        footer = self.footer(st.get("camera", False), st.get("auto", False), st.get("turbo", False))
        if st.get("footer_lpe"):
            lpe_footer(footer, *st["footer_lpe"])
        self._footer_skin = footer.find("DateModeSkin")
        for typ in range(1, 6):
            state = 2 if (st.get("decided") and typ == sel) else (1 if typ == sel else 0)
            eroot.children.append(self.effect(typ, state, t, typ in dis, st.get("clock", t)))
        if sel:
            cs.find("BottomAnchor/CommandSelectorUI/CommandCursorPosition").children.append(
                self.cursor(sel * 140 - 420, st.get("clock", t)))
        hdr = cs.find("HeaderInfos/TweenRoot")
        hdr.find("Debug").active = False
        hdr.find("DebugTensionParamToggle").active = False
        lp, lpmax = st.get("lp", 0), st.get("lp_max", 1000)
        gp = hdr.find("DateTensionGauge/GaugePane")
        gp.group = True
        for k in gp.children:
            if k.name == "CurrentValueBack" and k.tmp:
                k.tmp["text"] = "%04d" % lp
            elif k.name == "CurrentValue" and k.tmp:
                k.tmp["text"] = "%d" % lp
        gl = hdr.find("GaugeLeftAnchor")
        gl.find("Content").image["fill_amount"] = min(1.0, lp / float(lpmax))
        bar_w = gl.find("Content").rt["size"][0]
        for name, v in (("QualifyImage2", st.get("second_spot", 0)), ("QualifyImage3", st.get("third_spot", 0))):
            q = gl.find(name)
            q.active = v > 0
            q.rt["pos"] = (bar_w * min(1.0, v / float(lpmax)), q.rt["pos"][1])
        cs.find("SkinshipPointGuage").active = st.get("skinship", False)
        cs.find("SkinshipStartBtn").active = st.get("skinship", False)
        if st.get("dialog") and st.get("rows"):
            cs.find("DialogRoot").children.append(self.dialog(st["rows"]))
        safe.children.append(footer)
        self.localize(root)
        if st.get("tutorial"):
            t = tutorial_dialog(self, st["tutorial"])
            for _, n in t.walk():
                if n.sorting is None:
                    n.sorting = 10
            dim, t.image = t.image, None
            shade = UINode("HideBackImage", True, dict(amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(4000, 4000),
                                                       pivot=(0.5, 0.5), scale=(1, 1)))
            shade.image, shade.sorting = dim, 9
            root.children.append(shade)
            safe.children.append(t)
        return root


def widen_node(c, du):
    """Renderer.grow on the tree, in canvas units: c and every fixed-width node below it as wide as c grow to the right (its left edge stays)."""
    w0 = c.rt["size"][0]
    widened = set()

    def visit(n, parent_widened):
        r = n.rt
        if r and r["amin"][0] == r["amax"][0]:
            if abs(r["size"][0] - w0) < 0.6:
                r["size"] = (r["size"][0] + du, r["size"][1])
                widened.add(id(n))
                if n is c:
                    r["pos"] = (r["pos"][0] + du * r["pivot"][0], r["pos"][1])
            elif parent_widened and n is not c:
                r["pos"] = (r["pos"][0] - du * r["amin"][0], r["pos"][1])
        w = id(n) in widened or (r is not None and r["amin"][0] != r["amax"][0] and parent_widened)
        for k in n.children:
            visit(k, w)
    visit(c, False)


def lpe_footer(f, x_nashi, x_camera, widen_disabled):
    """the date footer of LovePlus EVERY 3DS: 早送り and オート removed, 何もしない at x_nashi on the left, the camera (enabled or disabled) at x_camera on the right (units, the buttons' centres)."""
    f.find("TurboButtonPosition").active = False
    f.find("AutoButtonPosition").active = False
    na = f.find("NoActionButtonPosition")
    na.rt["pos"] = (x_nashi, na.rt["pos"][1])
    for name in ("CameraButtonPosition", "DisabledCameraButtonPosition"):
        n = f.find(name)
        n.rt["pos"] = (x_camera, n.rt["pos"][1])
    if widen_disabled:
        widen_node(f.find("DisabledCameraButtonPosition"), widen_disabled)


class ParticleLoop:
    """a ParticleSystem as a seamless loop: emission over one period on a circle of time, so the frame at t and at t + period are identical (the runtime plays the baked loop)."""

    CANVAS_WORLD_SCALE = 1.70

    def __init__(self, loader, fn, node, period=4.0, seed=7, fps=30):
        import random
        ps, psr = node.ps, node.psr
        self.period = period
        ini = ps["InitialModule"]
        rng = random.Random(seed)

        def mm(x):
            st = x["minMaxState"]
            if st == 3:
                return lambda: rng.uniform(x["minScalar"], x["scalar"])
            return lambda: x["scalar"]
        life, size = mm(ini["startLifetime"]), mm(ini["startSize"])
        shape = ps["ShapeModule"]
        bx, by = shape["m_Scale"]["x"] / 2.0, shape["m_Scale"]["y"] / 2.0
        vel = ps["VelocityModule"]
        vy = mm(vel["y"]) if vel["enabled"] else (lambda: 0.0)
        vx = mm(vel["x"]) if vel["enabled"] else (lambda: 0.0)
        world = vel.get("inWorldSpace", False)
        rate = mm(ps["EmissionModule"]["rateOverTime"])
        uv = ps["UVModule"]
        self.tiles = (uv["tilesX"], uv["tilesY"]) if uv["enabled"] else (1, 1)
        self.random_row = uv.get("randomRow", False)
        self.fot = [(k["time"], k["value"]) for k in uv["frameOverTime"]["maxCurve"]["m_Curve"]] \
            if uv["enabled"] else [(0, 0), (1, 0)]
        self.fot_scale = uv["frameOverTime"]["scalar"] if uv["enabled"] else 0
        g = ps["ColorModule"]["gradient"]["maxGradient"] if ps["ColorModule"]["enabled"] else None
        self.alpha_keys = ([(g["atime%d" % i] / 65535.0, g["key%d" % i]["a"]) for i in range(g["m_NumAlphaKeys"])]
                           if g else [(0, 1), (1, 1)])
        self.spawns = []
        acc, t = 0.0, 0.0
        while t < period:
            acc += rate() / fps
            while acc >= 1.0:
                acc -= 1.0
                k = 1.0 / self.CANVAS_WORLD_SCALE if world else 1.0
                self.spawns.append(dict(t=t, life=life(), size=size(), x=rng.uniform(-bx, bx), y=rng.uniform(-by, by),
                                        vx=vx() * k, vy=vy() * k, row=rng.randrange(self.tiles[1])
                                        if self.random_row else 0))
            t += 1.0 / fps
        mat = psr["m_Materials"][0]
        tf, mo = loader.env.resolve(fn, mat["m_FileID"], mat["m_PathID"])
        md = mo.read_typetree()
        tint = dict(md["m_SavedProperties"]["m_Colors"]).get("_TintColor", {"a": 0.5})
        self.gain = 2.0 * tint["a"]
        tex = dict(md["m_SavedProperties"]["m_TexEnvs"])["_MainTex"]["m_Texture"]
        t2, to = loader.env.resolve(tf, tex["m_FileID"], tex["m_PathID"])
        im = np.asarray(to.read().image.convert("RGBA"), dtype=np.float64) / 255.0
        im[..., :3] *= im[..., 3:4]
        self.texture = im
        self._tiles = {}

    @staticmethod
    def _lerp(keys, x):
        if x <= keys[0][0]:
            return keys[0][1]
        for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
            if x <= t1:
                return v0 + (v1 - v0) * (x - t0) / max(t1 - t0, 1e-6)
        return keys[-1][1]

    def tile(self, row, col):
        if (row, col) not in self._tiles:
            h, w = self.texture.shape[:2]
            tw, th = w // self.tiles[0], h // self.tiles[1]
            self._tiles[(row, col)] = self.texture[row * th:(row + 1) * th, col * tw:(col + 1) * tw]
        return self._tiles[(row, col)]

    def particles(self, t):
        out = []
        for p in self.spawns:
            age = (t - p["t"]) % self.period
            if age >= p["life"]:
                continue
            x = age / p["life"]
            v = self._lerp(self.fot, x) * self.fot_scale
            col = min(self.tiles[0] - 1, int(v * self.tiles[0]))
            out.append(dict(x=p["x"] + p["vx"] * age, y=p["y"] + p["vy"] * age, size=p["size"],
                            alpha=self._lerp(self.alpha_keys, x), row=p["row"], col=col))
        return out


def _area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


FORMAT_FIELD = re.compile(r"\{\d")


def _past(ink, b, rows=True):
    """px the glyphs run past b."""
    if ink is None:
        return 0.0
    if not rows:
        return max(0.0, b[0] - ink[0], ink[2] - b[2])
    return max(0.0, b[0] - ink[0], ink[2] - b[2], b[1] - ink[1], ink[3] - b[3])


class Renderer:
    """draws a UINode tree into a premultiplied float RGBA image of W x H px."""

    def __init__(self, loader, s, size, origin=(0.0, 0.0), canvas_h=None, min_text_px=0, font=NOTO):
        self.L, self.s = loader, s
        self.W, self.H = size
        self.ox, self.oy = origin
        self.Hu = canvas_h
        self.min_text_px = min_text_px
        self.font_path = font
        self.fonts = {}
        self.items = []
        self.node_px = {}
        self.node_A = {}

    def px(self, x, y):
        return self.ox + self.s * x, self.oy + self.s * (self.Hu - y)

    def layout(self, node, prect, A, alpha, order, depth, out, anc=(), clips=()):
        """prect: parent's rect in its local units."""
        if not node.active:
            return
        rect = prect
        if node.rt:
            r = node.rt
            px0, py0, px1, py1 = prect
            ax0 = px0 + (px1 - px0) * r["amin"][0]
            ay0 = py0 + (py1 - py0) * r["amin"][1]
            ax1 = px0 + (px1 - px0) * r["amax"][0]
            ay1 = py0 + (py1 - py0) * r["amax"][1]
            w = (ax1 - ax0) + r["size"][0]
            h = (ay1 - ay0) + r["size"][1]
            cx = ax0 + (ax1 - ax0) * r["pivot"][0] + r["pos"][0]
            cy = ay0 + (ay1 - ay0) * r["pivot"][1] + r["pos"][1]
            sx, sy, tx, ty = A
            A = (sx * r["scale"][0], sy * r["scale"][1], tx + sx * cx, ty + sy * cy)
            rect = (-w * r["pivot"][0], -h * r["pivot"][1], w * (1 - r["pivot"][0]), h * (1 - r["pivot"][1]))
        self.node_px[id(node)] = self.to_px_rect(rect, A)[:4]
        self.node_A[id(node)] = A
        tf = getattr(node, "tf", None)
        if tf is not None:
            sx, sy, tx, ty = A
            A = (sx * tf[2], sy * tf[3], tx + sx * tf[0], ty + sy * tf[1])
            rect = (0.0, 0.0, 0.0, 0.0)
        if node.cg_alpha is not None:
            alpha *= node.cg_alpha
        if node.sorting is not None:
            order = node.sorting
        mask = getattr(node, "mask", None)
        if alpha > 0.001:
            if node.image and node.image.get("enabled", True) and (mask is None or mask["show"]):
                out.append((order, len(out), "image", node, rect, A, alpha, anc, clips))
            if node.tmp and node.tmp.get("enabled", True) and node.tmp["text"]:
                out.append((order, len(out), "text", node, rect, A, alpha, anc, clips))
            if node.sr and node.sr.get("sprite_ref"):
                out.append((order, len(out), "sr", node, rect, A, alpha, anc, clips))
            if getattr(node, "ps_sim", None) is not None:
                out.append((PS_TIE_ORDER, len(out), "ps", node, rect, A, alpha, anc, clips))
        kc = clips
        if getattr(node, "rectmask", False):
            kc = kc + (("rect", self.to_px_rect(rect, A)[:4]),)
        if mask is not None and node.image:
            kc = kc + (("mask", node, rect, A),)
        elif mask is not None and self.raw_image_masks and self.raw_mask(node):
            kc = kc + (("rect", self.to_px_rect(rect, A)[:4]),)
        for k in node.children:
            self.layout(k, rect, A, alpha, order, depth + 1, out, anc + (node,), kc)

    layout_groups = False
    tiled_borders = False
    mask_stencil = False
    raw_image_masks = True

    @staticmethod
    def raw_mask(node):
        r = getattr(node, "rawimage", None)
        return bool(r and r["enabled"] and not r["texture"])
    PLATE_LINES = 3.0
    PLATE_GROUP = 1.6
    PLATE_GAP = 0.125
    PLATE_TOL = 0.0625
    PLATE_TEXT_GAP = 0.5
    PLATE_STEP = 0.0125
    PLATE_SOLID_ALPHA = 0.5
    plate_fixed = None
    plate_audit = None
    unseen = False
    ICON_GLYPHS = 3.0
    ICON_TOUCH = 0.5
    PLATE_INK_GAP = 1.0
    PLATE_INK_NARROWED = 3.0
    PLATE_INK_TOL = 0.25

    def shown_box(self, it, box, masks):
        """box (px) cut by the item's RectMask2D / Mask ancestors (what a list row's clip lets show): by their rects, then, under a Mask, to the px its graphic covers (a RawImage mask's picture fades out inside its rect)."""
        for c in it[8]:
            cb = c[1] if c[0] == "rect" else self.node_px.get(id(c[1]))
            if cb is not None:
                box = (max(box[0], cb[0]), max(box[1], cb[1]), min(box[2], cb[2]), min(box[3], cb[3]))
        if box[2] <= box[0] or box[3] <= box[1] or all(c[0] == "rect" for c in it[8]):
            return box
        key = tuple(id(c[1]) if c[0] == "mask" else c[1] for c in it[8])
        if key not in masks:
            masks[key] = self.clip_mask(it[8])
        x0, y0 = max(0, int(math.floor(box[0]))), max(0, int(math.floor(box[1])))
        x1, y1 = min(self.W, int(math.ceil(box[2]))), min(self.H, int(math.ceil(box[3])))
        ys, xs = np.nonzero(masks[key][y0:y1, x0:x1] > 1.0 / 512)
        if not len(xs):
            return (box[0], box[1], box[0], box[1])
        return (max(box[0], x0 + xs.min()), max(box[1], y0 + ys.min()),
                min(box[2], x0 + xs.max() + 1), min(box[3], y0 + ys.max() + 1))

    def covered_after(self, items, it, box):
        """True when the images drawn after item it are opaque over every px of box (as a list row scrolled under a fixed pane): their drawn alpha (sprite, colour, CanvasGroup, clips)."""
        x0, y0 = max(0, int(math.floor(box[0]))), max(0, int(math.floor(box[1])))
        x1, y1 = min(self.W, int(math.ceil(box[2]))), min(self.H, int(math.ceil(box[3])))
        if x1 <= x0 or y1 <= y0:
            return True
        acc = np.zeros((y1 - y0, x1 - x0))
        for j in sorted(items, key=lambda j: (j[0], j[1])):
            if (j[0], j[1]) <= (it[0], it[1]) or j[2] != "image":
                continue
            r = self.node_px.get(id(j[3]))
            if r is None or r[2] <= x0 or r[0] >= x1 or r[3] <= y0 or r[1] >= y1:
                continue
            layer = np.zeros((self.H, self.W, 4))
            self.draw_image(layer, j[3].image, j[4], j[5], j[6], j[3])
            a = layer[y0:y1, x0:x1, 3]
            if j[8]:
                a = a * self.clip_mask(j[8])[y0:y1, x0:x1]
            acc = a + acc * (1.0 - a)
        return bool((acc >= 254.5 / 255.0).all())

    def icon_touches(self, items, plans):
        imgs = [(it, self.to_px_rect(it[4], it[5])[:4]) for it in items if it[2] == "image" and it[6] > 0.01
                and (it[3].image or {}).get("color", (1, 1, 1, 1))[3] > 0.01]
        masks = {}

        def overlap(a, b):
            return min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        out = {}
        for it in items:
            if it[2] != "text" or plans.get(it[1]) is None:
                continue
            ink = self.plan_ink(plans[it[1]])
            if ink is None:
                continue
            cx, cy = (ink[0] + ink[2]) / 2.0, (ink[1] + ink[3]) / 2.0
            big = self.ICON_GLYPHS * (ink[3] - ink[1])
            anc = set(id(a) for a in it[7])
            layer = self.clip_layer(it)
            shown = None
            for im, b in imgs:
                if id(im[3]) in anc or (b[0] <= cx <= b[2] and b[1] <= cy <= b[3]) or \
                        b[2] - b[0] > big or b[3] - b[1] > big or self.clip_layer(im) != layer:
                    continue
                w, h = overlap(ink, b)
                if w <= self.ICON_TOUCH or h <= self.ICON_TOUCH:
                    continue
                shown = shown or self.shown_box(it, ink, masks)
                b = self.shown_box(im, b, masks)
                w, h = overlap(shown, b)
                if w <= self.ICON_TOUCH or h <= self.ICON_TOUCH:
                    continue
                z = (max(shown[0], b[0]), max(shown[1], b[1]), min(shown[2], b[2]), min(shown[3], b[3]))
                if not self.covered_after(items, im, z):
                    out[(it[1], im[1])] = (w, h)
        return out

    @staticmethod
    def clip_layer(it):
        """the clips an item is drawn through: the rect clips' boxes and the masks' nodes."""
        return tuple(tuple(round(v, 2) for v in c[1]) if c[0] == "rect" else id(c[1]) for c in it[8])

    def align_anchor(self, it):
        """the x (px) a text item's horizontal alignment holds: its rect's left or right edge or centre (a text a flow re-spaced, node.fit: of the place fit_flows gave it)."""
        X0, _y0, X1 = self.to_px_rect(it[4], it[5])[:3]
        fit = getattr(it[3], "fit", None)
        if fit and id(fit["frame"]) in self.node_px:
            X0 = self.node_px[id(fit["frame"])][0] + fit["rel"]
            X1 = X0 + fit["w"]
        hor = it[3].tmp.get("align", 0x101) & 0xff
        return X0 if hor in (1, 8, 16) else (X1 if hor == 4 else (X0 + X1) / 2.0)

    LABEL_TOL = 0.5

    TRAILING = "".join(chr(c) for c in range(0x3001) if chr(c).isspace()) + "\u200b"

    def run_width(self, s, k, pt):
        """px of the advances of s at k px per font unit (a glyph the font lacks: half an em)."""
        return sum((self._gl(c) or {"adv": pt * 0.5})["adv"] * k for c in s)

    def drawn_widths(self, p):
        """a plan's line widths as TMP aligns them: up to the last drawn glyph's advance, the whitespace a line ends in left out (a line of whitespace only: 0)."""
        sc, sx, pt = p["sc"], p.get("sx", 1.0), p["pt"]
        return [self.run_width(s.rstrip(self.TRAILING), sc, pt) * sx for s in p["lines"]]

    def label_breaks(self, items, plans, offsets=None):
        spx = self.min_text_px / 8.0 if self.min_text_px else 1.0
        out = {}
        for it in items:
            p = plans.get(it[1]) if it[2] == "text" else None
            if p is None or not p.get("pens"):
                continue
            hor = it[3].tmp.get("align", 0x101) & 0xff
            a = self.align_anchor(it)
            why = []
            wider = p.get("sx", 1.0) > 1.0 + 1e-6
            if wider:
                why.append("wider than its glyphs (x %.3f)" % p["sx"])
            side, off = None, 0.0
            for pen, w in zip(p["pens"], self.drawn_widths(p)):
                at = pen if hor in (1, 8, 16) else (pen + w if hor == 4 else pen + w / 2.0)
                if abs(at - a) / spx > self.LABEL_TOL:
                    side = "left edge" if hor in (1, 8, 16) else "right edge" if hor == 4 else "centre"
                    off = (at - a) / spx
                    why.append("%s %.1f px off" % (side, off))
                    break
            if why and offsets is not None:
                offsets[it[1]] = (side, off, wider)
            if why:
                out[it[1]] = ", ".join(why)
        return out

    def clear_icons(self, items, plans):
        touches = self.icon_touches(items, plans)
        if not touches:
            return
        by_seq = {it[1]: it for it in items}
        natural = {}
        for seq, _im in touches:
            it = by_seq[seq]
            natural[seq] = self.text_plan(it[3].tmp, it[4], it[5], None)
        apart = self.icon_touches(items, natural)
        gap = self.min_text_px / 8.0
        for (seq, iseq), (w, h) in sorted(touches.items()):
            if (seq, iseq) in apart or w >= h:
                continue
            p = plans[seq]
            ink = self.plan_ink(p)
            b = self.shown_box(by_seq[iseq], self.to_px_rect(by_seq[iseq][4], by_seq[iseq][5])[:4], {})
            anchor = self.align_anchor(by_seq[seq])
            if (b[0] + b[2]) / 2.0 > (ink[0] + ink[2]) / 2.0:
                f = (b[0] - gap - anchor) / (ink[2] - anchor) if ink[2] > anchor else 0.0
            else:
                f = (anchor - b[2] - gap) / (anchor - ink[0]) if anchor > ink[0] else 0.0
            if not 0.0 < f < 1.0:
                continue
            pens = [anchor + (x - anchor) * f for x in p["pens"]]
            widths = [x * f for x in p["widths"]]
            plans[seq] = dict(p, sx=p.get("sx", 1.0) * f, pens=pens, widths=widths, x0=min(pens),
                              x1=max(x + v for x, v in zip(pens, widths)))

    def row_icon_gaps(self, items, plans):
        spx = self.min_text_px / 8.0 if self.min_text_px else 1.0
        imgs = [it for it in items if it[2] == "image" and it[6] > 0.01
                and (it[3].image or {}).get("color", (1, 1, 1, 1))[3] > 0.01]
        out = {}
        for it in items:
            p = plans.get(it[1]) if it[2] == "text" else None
            if p is None or not p.get("pens"):
                continue
            chain = tuple(it[7]) + (it[3],)
            nxt = None
            for i in range(len(chain) - 2, -1, -1):
                lg = chain[i].layout_group
                if lg is not None and lg["enabled"] and not lg["vertical"]:
                    kids = [k for k in chain[i].children if k.active and k.rt]
                    at = next((j for j, k in enumerate(kids) if k is chain[i + 1]), None)
                    if at is not None and at + 1 < len(kids):
                        nxt = kids[at + 1]
                    break
            if nxt is None:
                continue
            ink = self.plan_ink(p)
            if ink is None:
                continue
            big = self.ICON_GLYPHS * (ink[3] - ink[1])
            first = None
            for im in imgs:
                if nxt is not im[3] and nxt not in im[7]:
                    continue
                b = self.to_px_rect(im[4], im[5])[:4]
                if b[2] - b[0] > big or b[3] - b[1] > big or b[3] <= ink[1] or b[1] >= ink[3] or b[0] <= ink[0]:
                    continue
                if first is None or b[0] < first[1][0]:
                    first = (im, b)
            if first is None:
                continue
            nat = self.plan_ink(self.text_plan(it[3].tmp, it[4], it[5], None))
            if nat is None:
                continue
            keep, drawn = first[1][0] - nat[2], first[1][0] - ink[2]
            if keep > 0 and drawn < keep - self.PLATE_INK_TOL * spx:
                out[(it[1], first[0][1])] = (drawn, keep)
        return out

    def keep_row_gaps(self, items, plans):
        """OURS (small screens): a text that comes nearer the next node's icon in its row than EVERY's glyphs do (row_icon_gaps) is narrowed (advance and width, as fit_x) about the point its alignment holds until it keeps EVERY's gap."""
        by_seq = {it[1]: it for it in items}
        for (seq, iseq), (_drawn, keep) in sorted(self.row_icon_gaps(items, plans).items()):
            p = plans[seq]
            ink = self.plan_ink(p)
            b0 = self.to_px_rect(by_seq[iseq][4], by_seq[iseq][5])[0]
            anchor = self.align_anchor(by_seq[seq])
            f = (b0 - keep - anchor) / (ink[2] - anchor) if ink[2] > anchor else 0.0
            if not 0.0 < f < 1.0:
                continue
            pens = [anchor + (x - anchor) * f for x in p["pens"]]
            widths = [x * f for x in p["widths"]]
            plans[seq] = dict(p, sx=p.get("sx", 1.0) * f, pens=pens, widths=widths, x0=min(pens),
                              x1=max(x + v for x, v in zip(pens, widths)))

    def apply_layout_groups(self, node, pw, ph):
        w, h = pw, ph
        if node.rt:
            r = node.rt
            w = (r["amax"][0] - r["amin"][0]) * pw + r["size"][0]
            h = (r["amax"][1] - r["amin"][1]) * ph + r["size"][1]
        lg = node.layout_group
        if lg is not None and lg["enabled"] and not any(lg["control"]) and not any(lg["scale"]):
            kids = [k for k in node.children if k.active and k.rt]
            left, right, top, bottom = lg["pad"]
            ax = 1 if lg["vertical"] else 0
            fx, fy = (lg["align"] % 3) * 0.5, (lg["align"] // 3) * 0.5
            sizes = [k.rt["size"] for k in kids]
            run = sum(s[ax] for s in sizes) + lg["spacing"] * max(0, len(kids) - 1)
            if ax == 0:
                pos = left + (w - (run + left + right)) * fx
            else:
                pos = top + (h - (run + top + bottom)) * fy
            for k, (sw, sh) in zip(kids, sizes):
                pv = k.rt["pivot"]
                if ax == 0:
                    x = pos
                    y = top + (h - (sh + top + bottom)) * fy
                    pos += sw + lg["spacing"]
                else:
                    y = pos
                    x = left + (w - (sw + left + right)) * fx
                    pos += sh + lg["spacing"]
                k.rt = dict(k.rt, amin=(0.0, 1.0), amax=(0.0, 1.0),
                            pos=(x + sw * pv[0], -y - sh * (1 - pv[1])))
        for k in node.children:
            self.apply_layout_groups(k, w, h)

    def plan_ink(self, p):
        """(x0, y0, x1, y1) px of the glyphs a text plan draws (their atlas boxes)."""
        sc, sx = p["sc"], p.get("sx", 1.0)
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        for i, s in enumerate(p["lines"]):
            pen, base = p["pens"][i], p["base0"] + i * p["lh"]
            for ch in s:
                g = self._gl(ch)
                if g is None:
                    pen += p["pt"] * 0.5 * sc * sx
                    continue
                if g["rect"][2] > 0 and g["rect"][3] > 0:
                    gx, gy = pen + g["bx"] * sc * sx, base - g["by"] * sc
                    x0, y0 = min(x0, gx), min(y0, gy)
                    x1, y1 = max(x1, gx + g["rect"][2] * sc * sx), max(y1, gy + g["rect"][3] * sc)
                pen += g["adv"] * sc * sx
        return None if x1 < x0 else (x0, y0, x1, y1)

    @staticmethod
    def plate_images(items):
        """the image items that can be a text's plate: drawn, with some opacity."""
        return [it for it in items if it[2] == "image" and it[6] > 0.01
                and (it[3].image or {}).get("color", (1, 1, 1, 1))[3] > 0.01]

    def text_plate(self, it, imgs, lh):
        """(node, px box) of a text item's plate: the smallest image drawn before it under its rect's centre at most PLATE_LINES x lh (its line height at EVERY's em) tall."""
        box = self.to_px_rect(it[4], it[5])[:4]
        cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
        best = None
        for j in imgs:
            if (j[0], j[1]) >= (it[0], it[1]):
                continue
            b = self.node_px[id(j[3])]
            if b[0] <= cx <= b[2] and b[1] <= cy <= b[3] and (b[3] - b[1]) <= self.PLATE_LINES * lh:
                if best is None or _area(b) < _area(best[1]):
                    best = (j[3], b)
        return best

    def plate_gaps(self, items, plans):
        """{text seq: [(side, gap, kept)]}: a text's glyphs (their atlas boxes) nearer the left or right end of its plate (text_plate) than they may come, in screen px."""
        spx = self.min_text_px / 8.0
        imgs = self.plate_images(items)
        out = {}
        for it in items:
            p = plans.get(it[1]) if it[2] == "text" else None
            if p is None or not p.get("pens") or getattr(it[3], "fit", None) or \
                    any(getattr(a, "group", False) for a in it[7] + (it[3],)):
                continue
            nat = self.text_plan(it[3].tmp, it[4], it[5], None)
            plate = self.text_plate(it, imgs, nat["lh"])
            ink, ink0 = self.plan_ink(p), self.plan_ink(nat)
            if plate is None or ink is None or ink0 is None:
                continue
            b = plate[1]
            narrowed = self.text_plan(it[3].tmp, it[4], it[5], self.min_text_px).get("sx", 1.0) < 1.0 - 1e-6
            cap = self.PLATE_INK_NARROWED if narrowed else self.PLATE_INK_GAP
            bad = []
            for side, gap, gap0 in (("left", ink[0] - b[0], ink0[0] - b[0]), ("right", b[2] - ink[2], b[2] - ink0[2])):
                kept = min(gap0 / spx, cap)
                if gap / spx < kept - self.PLATE_INK_TOL:
                    bad.append((side, gap / spx, kept))
            if bad:
                out[it[1]] = bad
        return out

    def keep_plate_gaps(self, items, plans):
        """OURS (small screens): a text nearer its plate's end than plate_gaps allows is narrowed (advance and width, as fit_x) about the point its alignment holds until it keeps that gap."""
        spx = self.min_text_px / 8.0
        by_seq = {it[1]: it for it in items}
        imgs = self.plate_images(items)
        found = self.plate_gaps(items, plans)
        for seq, bad in found.items():
            it, p = by_seq[seq], plans[seq]
            b = self.text_plate(it, imgs, self.text_plan(it[3].tmp, it[4], it[5], None)["lh"])[1]
            ink = self.plan_ink(p)
            anchor = self.align_anchor(it)
            f = 1.0
            for side, _gap, kept in bad:
                if side == "right" and ink[2] > anchor:
                    f = min(f, (b[2] - kept * spx - anchor) / (ink[2] - anchor))
                elif side == "left" and ink[0] < anchor:
                    f = min(f, (anchor - b[0] - kept * spx) / (anchor - ink[0]))
            if not 0.0 < f < 1.0:
                continue
            pens = [anchor + (x - anchor) * f for x in p["pens"]]
            widths = [x * f for x in p["widths"]]
            plans[seq] = dict(p, sx=p.get("sx", 1.0) * f, pens=pens, widths=widths, x0=min(pens),
                              x1=max(x + v for x, v in zip(pens, widths)))
        return found

    def plate_kind(self, pnode, texts):
        """a unit's prefab element: its plate's and its texts' GameObjects (prefab file, path id), the same in every instance of the prefab and in every run."""
        ids = [pnode] + sorted((t for t in texts if t is not pnode), key=lambda t: (t.fn or "", t.pid or 0))
        return ";".join("%s:%s" % (os.path.basename(n.fn or ""), n.pid or 0) for n in ids)

    def fit_plates(self, root):
        """EVERY's labels at the small-screen minimum."""
        report = []
        self.plate_report = report
        self.plate_log = []
        self.plate_kinds = {}
        fixed = self.plate_fixed or {}
        parent = {}
        for _p, n in root.walk():
            for c in n.children:
                parent[id(c)] = n
        self._relayout(root)
        items = []
        self.layout(root, (0, 0, 0, 0), (1.0, 1.0, 0.0, 0.0), 1.0, 0, 0, items)
        imgs = self.plate_images(items)

        def group_min(it):
            for a in reversed(it[7]):
                if getattr(a, "group", False):
                    return getattr(a, "min_px", None) or self.min_text_px
            return self.min_text_px

        plates = {}
        for it in items:
            if it[2] != "text" or not tmp_plain(it[3].tmp["text"]).strip() or FORMAT_FIELD.search(it[3].tmp["text"]):
                continue
            if getattr(it[3], "plate_fitted", False):
                continue
            nat = self.text_plan(it[3].tmp, it[4], it[5], None)
            e = nat["sc"] * nat["pt"]
            gmin = group_min(it)
            if e <= 0 or gmin <= e * 1.001:
                continue
            box = self.to_px_rect(it[4], it[5])[:4]
            best = self.text_plate(it, imgs, nat["lh"])
            hold = best[1] if best else box
            rows = best is not None
            raised = self.text_plan(it[3].tmp, it[4], it[5], gmin)
            fits = raised.get("sx", 1.0) >= 0.995 and \
                _past(self.plan_ink(raised), hold, rows) <= _past(self.plan_ink(nat), hold, rows) + 0.5
            if best is None:
                best = (it[3], box)
            rec = plates.setdefault(id(best[0]), [best[0], best[1], 1.0, [], False])
            rec[2] = max(rec[2], gmin / e)
            rec[3].append(it[3])
            rec[4] = rec[4] or not fits

        def chain(n):
            out = [n]
            while id(out[-1]) in parent:
                out.append(parent[id(out[-1])])
            return out[::-1]

        def names(texts):
            return [tmp_plain(t.tmp["text"]) for t in texts]

        units = []
        for pnode, pb, k, texts, needed in plates.values():
            kind = self.plate_kind(pnode, texts)
            if pnode.tmp is not None and texts == [pnode]:
                units.append((pnode, k, [pnode], texts, kind, needed))
                continue
            pc = chain(pnode)
            lca_i = len(pc) - 1
            for t in texts:
                tc = chain(t)
                i = 0
                while i < min(len(pc), len(tc)) and pc[i] is tc[i]:
                    i += 1
                lca_i = min(lca_i, i - 1)
            u = lca_i
            while u >= 0 and id(pc[u]) in self.node_px and \
                    _area(self.node_px[id(pc[u])]) <= self.PLATE_GROUP * _area(pb):
                u -= 1
            u += 1
            if u == 0:
                if needed:
                    report.append(("canvas", pnode.name, names(texts), k,
                                   "the plate is the whole rendered element: its caller sizes the canvas"))
                continue
            if u <= lca_i:
                members = [pc[u]]
            else:
                members = [pc[lca_i + 1]] if lca_i + 1 < len(pc) else [pnode]
                for t in texts:
                    tc = chain(t)
                    if lca_i + 1 < len(tc) and all(tc[lca_i + 1] is not m for m in members):
                        members.append(tc[lca_i + 1])
            units.append((pnode, k, members, texts, kind, needed))

        ink_memo = {}
        solid_memo = {}
        natural = {}
        gap = self.PLATE_GAP * self.min_text_px
        tgap = self.PLATE_TEXT_GAP * self.min_text_px
        tol = self.PLATE_TOL * self.min_text_px
        pe = 0.01
        spx = self.min_text_px / 8.0
        canvas = (0.0, 0.0, float(self.W), float(self.H))

        def clipped(b, c):
            """what shows of box b inside clip box c (None: nothing)."""
            if c is None:
                return b
            r = (max(b[0], c[0]), max(b[1], c[1]), min(b[2], c[2]), min(b[3], c[3]))
            return r if r[2] > r[0] and r[3] > r[1] else None

        def drawn():
            """a fresh layout."""
            items = []
            self.node_px, self.node_A = {}, {}
            self.layout(root, (0, 0, 0, 0), (1.0, 1.0, 0.0, 0.0), 1.0, 0, 0, items)
            out = []
            for it in items:
                n = it[3]
                if it[2] == "text" and tmp_plain(n.tmp["text"]).strip():
                    key = (id(n), tuple(it[4]), tuple(it[5]), n.rt and tuple(n.rt["size"]))
                    if key not in ink_memo:
                        p = self.text_plan(n.tmp, it[4], it[5], group_min(it))
                        ink_memo[key] = (self.plan_ink(p), p.get("sx", 1.0))
                    box, sx = ink_memo[key]
                    if box is not None:
                        natural[id(n)] = (box[2] - box[0]) / (sx or 1.0)
                elif it[2] == "image" and it[6] > 0.01 and (n.image or {}).get("color", (1, 1, 1, 1))[3] > 0.01:
                    box = self.node_px[id(n)]
                else:
                    continue
                if box is None:
                    continue
                cbox = None
                for c in it[8]:
                    r = c[1] if c[0] == "rect" else self.node_px.get(id(c[1]))
                    cbox = r if cbox is None else clipped(cbox, r) or (r[0], r[1], r[0], r[1])
                out.append((n, box, it[7], tuple(id(c[1]) if c[0] == "mask" else c[1] for c in it[8]), cbox))
            return out

        def inside(e, members):
            return any(e[0] is m or any(a is m for a in e[2]) for m in members)

        def bounds(cur, members):
            """the unit's drawn box, its clip key and clip box (its plate's)."""
            es = [e for e in cur if inside(e, members)]
            if not es:
                return None
            bs = [e[1] for e in es]
            return ((min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)),
                    es[0][3], es[0][4])

        def depth(u, b, g):
            """how far u has to move to clear b, g px kept (across or along the rows, whichever is shorter), and on which side of u b lies."""
            if min(u[2] + g, b[2]) <= max(u[0] - g, b[0]) or min(u[3] + g, b[3]) <= max(u[1] - g, b[1]):
                return 0.0, None
            ax = (b[2] - (u[0] - g), "left") if b[0] + b[2] < u[0] + u[2] else ((u[2] + g) - b[0], "right")
            ay = (b[3] - (u[1] - g), "above") if b[1] + b[3] < u[1] + u[3] else ((u[3] + g) - b[1], "below")
            return min(ax, ay)

        def hits(cur, U0, U1, members, held):
            """what the grown unit now covers that it did not: (node, px, side)."""
            out = []
            for e in cur:
                if inside(e, members) or id(e[0]) in held:
                    continue
                if e[3] == U1[1]:
                    u0, u1, b, g = U0[0], U1[0], e[1], (tgap if e[0].tmp is not None else gap)
                else:
                    u0, u1, b, g = clipped(U0[0], U0[2]), clipped(U1[0], U1[2]), clipped(e[1], e[4]), 0.0
                    if u0 is None or u1 is None or b is None:
                        continue
                if b[0] <= u0[0] + tol and b[1] <= u0[1] + tol and b[2] >= u0[2] - tol and b[3] >= u0[3] - tol:
                    continue
                d1, side = depth(u1, b, g)
                d = d1 - depth(u0, b, g)[0]
                if d > tol:
                    out.append((e[0], d, side))
            return out

        def gives_way(h, members, u1):
            """a text on the unit's row with a fixed width gives way: its box ends at the unit (PLATE_TEXT_GAP apart) if its glyphs still fit there without narrowing."""
            s, _d, side = h
            if s.tmp is None or not s.rt or side not in ("left", "right") or \
                    parent.get(id(s)) is not parent.get(id(members[0])) or s.rt["amin"][0] != s.rt["amax"][0]:
                return None
            sb = self.node_px[id(s)]
            cut = (u1[0][2] + tgap) - sb[0] if side == "right" else sb[2] - (u1[0][0] - tgap)
            if cut <= 0 or (sb[2] - sb[0]) - cut < natural.get(id(s), 1e9) - tol:
                return None
            return cut

        def move(members, dx, dy):
            """the unit dx, dy px (x right, y down), each member in its parent's units."""
            for m in members:
                pa = self.node_A.get(id(parent.get(id(m))), (1.0, 1.0, 0.0, 0.0))
                m.rt = dict(m.rt, pos=(m.rt["pos"][0] + dx / (self.s * (pa[0] or 1.0)),
                                       m.rt["pos"][1] - dy / (self.s * (pa[1] or 1.0))))

        def bound(members, pnode, U0):
            """where the unit has to stay across: the nearest ancestor more than 4 x the plate, the canvas and the unit's clip."""
            pa = _area(self.node_px[id(pnode)])
            b = canvas
            for a in chain(members[0])[-2::-1]:
                r = self.node_px.get(id(a))
                if r is not None and _area(r) > 4 * pa:
                    b = clipped(b, r) or b
                    break
            return clipped(b, U0[2]) or b if U0[2] is not None else b

        def past(u, b):
            return max(0.0, b[0] - u[0], u[2] - b[2])

        def beyond(u, b):
            """how far box u runs past box b on each side (left, top, right, bottom), px."""
            return (max(0.0, b[0] - u[0]), max(0.0, b[1] - u[1]), max(0.0, u[2] - b[2]), max(0.0, u[3] - b[3]))

        def past_parent(u0, u1, pr):
            """per side, how much further the grown unit u1 runs past its parent's box pr than EVERY's u0 did, px."""
            return [a - b for a, b in zip(beyond(u1, pr), beyond(u0, pr))]

        def solid(node, pb):
            key = (id(node), tuple(round(v, 3) for v in pb))
            if key not in solid_memo:
                items = []
                self.node_px, self.node_A = {}, {}
                self.layout(root, (0, 0, 0, 0), (1.0, 1.0, 0.0, 0.0), 1.0, 0, 0, items)
                it = next((it for it in items if it[3] is node and it[2] == "image"), None)
                box = pb
                if it is not None:
                    x0, y0 = max(0, int(math.floor(pb[0]))), max(0, int(math.floor(pb[1])))
                    x1, y1 = min(self.W, int(math.ceil(pb[2]))), min(self.H, int(math.ceil(pb[3])))
                    if x1 > x0 and y1 > y0:
                        layer = np.zeros((self.H, self.W, 4))
                        self.draw_image(layer, node.image, it[4], it[5], it[6], node)
                        ys, xs = np.nonzero(layer[y0:y1, x0:x1, 3] >= self.PLATE_SOLID_ALPHA)
                        if len(ys):
                            box = (max(pb[0], x0 + xs.min()), max(pb[1], y0 + ys.min()),
                                   min(pb[2], x0 + xs.max() + 1.0), min(pb[3], y0 + ys.max() + 1.0))
                solid_memo[key] = box
            return solid_memo[key]

        def backdrop(cur, par):
            """the parent's drawn box: where the parent's image, or an image drawn at the parent's box (its background, in its own branch or another, as a panel's Background under a pane), shows solid (solid)."""
            pb = self.node_px.get(id(par))
            if pb is None or _area(pb) <= 0:
                return None
            for e in cur:
                if e[0].tmp is None and (e[0] is par or all(abs(e[1][i] - pb[i]) <= tol for i in range(4))):
                    return solid(e[0], pb)
            return None

        def span(lo, hi):
            """the first and last 3DS screen px a box edge pair touches."""
            return int(math.floor(lo / spx + 1e-6)), int(math.ceil(hi / spx - 1e-6)) - 1

        def added_px(u0, u1, pr):
            """per side (left, top, right, bottom), the 3DS screen px rows / columns the grown plate u1 touches outside its parent's box pr that EVERY's plate u0 did not."""
            far = beyond(u0, pr)
            more = past_parent(u0, u1, pr)
            out, edge = [], []
            for a in (0, 1):
                p0, p1 = span(pr[a], pr[a + 2])
                e0, e1 = span(u0[a], u0[a + 2])
                g0, g1 = span(u1[a], u1[a + 2])
                out.append((max(0, min(p0, e0) - g0), max(0, g1 - max(p1, e1))))
                edge.append((e0 <= p0, e1 >= p1))
            px = [out[0][0], out[1][0], out[0][1], out[1][1]]
            full = [edge[0][0], edge[1][0], edge[0][1], edge[1][1]]
            moved = [u0[0] - u1[0], u0[1] - u1[1], u1[2] - u0[2], u1[3] - u0[3]]
            return [max(n, 1 if far[i] > pe and more[i] > pe else 0, 1 if full[i] and moved[i] > pe else 0)
                    for i, n in enumerate(px)]

        opaque = 254.5 / 255.0

        def covered(cur, members, s, u1):
            """the unit's part near s (its box within the gap of s's, as its clip shows it), when what is drawn after the unit is opaque over every px of it: (px, [names of the images opaque there])."""
            e = next((e for e in cur if e[0] is s), None)
            if e is None:
                return None
            if e[3] == u1[1]:
                b, g = e[1], (tgap if s.tmp is not None else gap)
            else:
                b, g = clipped(e[1], e[4]), 0.0
            u = clipped(u1[0], u1[2])
            if b is None or u is None:
                return None
            z = clipped(u, (b[0] - g, b[1] - g, b[2] + g, b[3] + g))
            if z is None:
                return None
            x0, y0 = max(0, int(math.floor(z[0]))), max(0, int(math.floor(z[1])))
            x1, y1 = min(self.W, int(math.ceil(z[2]))), min(self.H, int(math.ceil(z[3])))
            if x1 <= x0 or y1 <= y0:
                return None
            items = []
            self.node_px, self.node_A = {}, {}
            self.layout(root, (0, 0, 0, 0), (1.0, 1.0, 0.0, 0.0), 1.0, 0, 0, items)
            mine = [(it[0], it[1]) for it in items if any(it[3] is m or any(a is m for a in it[7]) for m in members)]
            if not mine:
                return None
            last = max(mine)
            acc = np.zeros((y1 - y0, x1 - x0))
            who = []
            for it in sorted(items, key=lambda it: (it[0], it[1])):
                if (it[0], it[1]) <= last or it[2] != "image":
                    continue
                r = self.node_px.get(id(it[3]))
                if r is None or r[2] <= x0 or r[0] >= x1 or r[3] <= y0 or r[1] >= y1:
                    continue
                layer = np.zeros((self.H, self.W, 4))
                self.draw_image(layer, it[3].image, it[4], it[5], it[6], it[3])
                a = layer[y0:y1, x0:x1, 3]
                if it[8]:
                    a = a * self.clip_mask(it[8])[y0:y1, x0:x1]
                if (a >= opaque).any():
                    who.append(it[3].name)
                acc = a + acc * (1.0 - a)
            if not (acc >= opaque).all():
                return None
            return acc.size, sorted(set(who))

        def grow(unit, k, moves, check, undo, log):
            """unit scaled by k as the rule says."""
            pnode, _k, members, texts = unit[:4]
            par = parent.get(id(members[0]))
            held = set(id(n) for n in chain(members[0]))
            u0, pb0 = bounds(state["cur"], members), self.node_px[id(pnode)]
            if par is None or u0 is None:
                return None
            room = bound(members, pnode, u0)
            pr = backdrop(state["cur"], par)
            undo.extend((m, m.rt) for m in members)
            qx, qy = self.node_A[id(pnode)][2], self.node_A[id(pnode)][3]
            for m in members:
                pa = self.node_A.get(id(parent.get(id(m))), (1.0, 1.0, 0.0, 0.0))
                ax, ay = self.node_A[id(m)][2], self.node_A[id(m)][3]
                dx, dy = (k - 1.0) * (ax - qx) / (pa[0] or 1.0), (k - 1.0) * (ay - qy) / (pa[1] or 1.0)
                m.rt = dict(m.rt, scale=(m.rt["scale"][0] * k, m.rt["scale"][1] * k),
                            pos=(m.rt["pos"][0] + dx, m.rt["pos"][1] + dy))
            cur = state["cur"] = drawn()
            u1 = bounds(cur, members)
            if past(u1[0], room) > past(u0[0], room) + tol:
                if check and (u1[0][2] - u1[0][0]) > (room[2] - room[0]) + 2 * tol:
                    return (None, past(u1[0], room), "past its bound (ancestor, canvas or clip)")
                move(members, room[0] - u1[0][0] if u1[0][0] < room[0] else room[2] - u1[0][2], 0.0)
                cur = state["cur"] = drawn()
                u1 = bounds(cur, members)
            if pr is not None:
                pb = self.node_px[id(pnode)]
                n = max(added_px(pb0, pb, pr))
                if n:
                    over = past_parent(pb0, pb, pr)

                    def inward(a, b):
                        return a if a > pe and b <= pe else (-b if b > pe and a <= pe else 0.0)
                    dx, dy = inward(over[0], over[2]), inward(over[1], over[3])
                    moved = (pb[0] + dx, pb[1] + dy, pb[2] + dx, pb[3] + dy)
                    if ((dx or dy) and not max(added_px(pb0, moved, pr))
                            and past((u1[0][0] + dx, 0, u1[0][2] + dx, 0), room) <= past(u0[0], room) + tol):
                        move(members, dx, dy)
                        cur = state["cur"] = drawn()
                        u1 = bounds(cur, members)
                        n = 0
                if check and n:
                    return (None, n, "on the screen past its parent's box (%s)" % par.name)
            hard = [h for h in hits(cur, u0, u1, members, held) if gives_way(h, members, u1) is None]
            for _step in range(3 if moves else 0):
                sides = set(h[2] for h in hard)
                if len(sides) != 1:
                    break
                d = max(h[1] for h in hard)
                dx, dy = dict(left=(d, 0.0), right=(-d, 0.0), above=(0.0, d), below=(0.0, -d))[sides.pop()]
                if past((u1[0][0] + dx, 0, u1[0][2] + dx, 0), room) > past(u0[0], room) + tol:
                    break
                pb = self.node_px[id(pnode)]
                if pr is not None and max(added_px(pb0, (pb[0] + dx, pb[1] + dy, pb[2] + dx, pb[3] + dy), pr)):
                    break
                move(members, dx, dy)
                cur = state["cur"] = drawn()
                u1 = bounds(cur, members)
                hard = [h for h in hits(cur, u0, u1, members, held) if gives_way(h, members, u1) is None]
            if hard and check:
                return max(hard, key=lambda h: h[1])
            ways = []
            for h in hits(cur, u0, u1, members, held):
                cut = gives_way(h, members, u1)
                s, side = h[0], h[2]
                if cut is None:
                    over = covered(cur, members, s, u1)
                    if over is not None:
                        ways.append(("hidden", pnode.name, names(texts), k, "%s by %.1f px (%s): its %d px there "
                                     "under %s" % (s.name, h[1], side, over[0], ", ".join(over[1]))))
                        continue
                    ways.append(("covers", pnode.name, names(texts), k, "%s by %.1f px (%s)" % (s.name, h[1], side)))
                    continue
                sw = self.node_px[id(s)][2] - self.node_px[id(s)][0]
                ways.append(("gives way", pnode.name, names(texts), k,
                             "%s (%s) on its %s: box %.1f -> %.1f px wide" % (
                                 s.name, tmp_plain(s.tmp["text"]), side, sw, sw - cut)))
                du = cut / (self.s * (abs(self.node_A[id(s)][0]) or 1.0))
                dp = cut / (self.s * (abs(self.node_A[id(par)][0]) or 1.0))
                piv = s.rt["pivot"][0]
                undo.append((s, s.rt))
                s.rt = dict(s.rt, size=(s.rt["size"][0] - du, s.rt["size"][1]),
                            pos=(s.rt["pos"][0] + (dp * (1.0 - piv) if side == "right" else -dp * piv),
                                 s.rt["pos"][1]))
            cur = state["cur"] = drawn()
            pb = self.node_px[id(pnode)]
            u1 = bounds(cur, members)
            out = max(added_px(pb0, pb, pr)) if pr is not None else 0
            if out:
                ways.append(("parent", pnode.name, names(texts), k,
                             "the grown unit touches %d screen px further past its parent's box (%s)" % (out, par.name)))
            if self.plate_audit is not None:
                self.plate_audit.append(dict(plate=pnode.name, texts=names(texts), k=round(k, 3), parent=par.name, past=out))
            c = u1[2]
            if c is not None:
                def hidden(u):
                    return max(0.0, c[0] - u[0], c[1] - u[1], u[2] - c[2], u[3] - c[3])
                if hidden(u0[0]) <= tol < hidden(u1[0]):
                    ways.append(("clip", pnode.name, names(texts), k,
                                 "shown whole before, its clip now cuts %.1f px of it (a list row at this "
                                 "scroll)" % hidden(u1[0])))
            log.append((ways, (pnode.name, names(texts), round(k, 3),
                               [round(v, 1) for v in pb0], [round(v, 1) for v in pb])))
            return None

        def try_kind(us, k, moves, check, keep):
            """every instance at k, all or none: (None, logs) or (the first that does not fit, why)."""
            undo, log = [], []

            def restore():
                for m, rt in reversed(undo):
                    m.rt = rt
                state["cur"] = drawn()
            for unit in us:
                why = grow(unit, k, moves, check, undo, log)
                if why is not None:
                    restore()
                    return unit, why
            if not keep:
                restore()
            return None, log

        state = {"cur": drawn()}
        kinds = []
        for unit in units:
            if unit[4] not in [kd for kd, _us in kinds]:
                kinds.append((unit[4], []))
            next(us for kd, us in kinds if kd == unit[4]).append(unit)
        for kind, us in kinds:
            if kind in fixed:
                ks = fixed[kind]
                if ks > 1.0:
                    _bad, log = try_kind(us, ks, False, False, True)
                    for ways, rec in log:
                        report.extend(ways)
                        self.plate_log.append(rec)
                self.plate_kinds[kind] = ks
                continue
            if not any(u[5] for u in us):
                continue
            moves = len(us) == 1
            kmax = max(u[1] for u in us)
            bad, why = try_kind(us, kmax, moves, True, False)
            k = kmax
            if bad is not None:
                lo, hi, k = 1.0, kmax, 1.0
                while hi - lo > self.PLATE_STEP:
                    mid = (lo + hi) / 2.0
                    if try_kind(us, mid, moves, True, False)[0] is None:
                        lo = k = mid
                    else:
                        hi = mid
                s, d, side = why
                why = ("grown it would cover %s by %.1f px (%s)" % (s.name, d, side) if s is not None else
                       "grown it would run %.1f px %s" % (d, side))
                report.append(("no room" if k == 1.0 else "smaller", bad[0].name, names(bad[3]), kmax,
                               why + ("" if k == 1.0 else "; %d instance(s) at %.3f" % (len(us), k))))
            if k > 1.0:
                bad, log = try_kind(us, k, moves, True, True)
                if bad is not None:
                    k, log = 1.0, []
                for ways, rec in log:
                    report.extend(ways)
                    self.plate_log.append(rec)
            self.plate_kinds[kind] = k
        for unit in units:
            for t in unit[3]:
                t.plate_fitted = True
        return report

    def render(self, root, bg=None):
        if self.layout_groups:
            self.apply_layout_groups(root, 0.0, 0.0)
        if self.min_text_px:
            self.fit_plates(root)
            if self.layout_groups:
                self.apply_layout_groups(root, 0.0, 0.0)
        img = np.zeros((self.H, self.W, 4))
        if bg is not None:
            b = np.asarray(bg.convert("RGBA").resize((self.W, self.H), Image.LANCZOS), dtype=np.float64) / 255.0
            b[..., :3] *= b[..., 3:4]
            img[:] = b
        if self.min_text_px:
            self.fit_flows(root)
        items = []
        self.layout(root, (0, 0, 0, 0), (1.0, 1.0, 0.0, 0.0), 1.0, 0, 0, items)
        plans = self.resolve(items)
        self.plate_gaps_kept = {}
        if self.min_text_px:
            self.clear_icons(items, plans)
            self.keep_row_gaps(items, plans)
            self.plate_gaps_kept = self.keep_plate_gaps(items, plans)
        self.last_plans = plans
        self.last_items = items
        keep = getattr(self, "keep", None)
        if keep is not None:
            items = [it for it in items if keep(it[3], it[7], it[2])]
        items.sort(key=lambda it: (it[0], it[1]))
        if self.known is not None and all(it[2] == "image" for it in items):
            self.pixels_key = self.images_key(items)
            if self.pixels_key in self.known:
                return None
        masks, parts, scratch = {}, {}, None
        for order, seq, kind, node, rect, A, alpha, anc, clips in items:
            target = img
            if clips and kind != "ps":
                if scratch is None:
                    scratch = np.zeros(img.shape)
                target, self._box = scratch, None
            if kind == "image":
                self.draw_image(target, node.image, rect, A, alpha, node)
            elif kind == "text":
                self.draw_text(target, node.tmp, rect, A, alpha, plans.get(seq))
            elif kind == "sr":
                self.draw_sr(target, node, A, alpha)
            elif kind == "ps":
                layer = np.zeros_like(img)
                self.draw_ps(layer, node, A, alpha)
                cut = getattr(node, "ps_clip_top", None)
                if cut is not None and id(cut) in self.node_px:
                    top = int(math.floor(self.node_px[id(cut)][1]))
                    layer[max(0, top):] = 0
                if clips:
                    key = tuple(id(c[1]) if c[0] == "mask" else c[1] for c in clips)
                    if key not in masks:
                        masks[key] = self.clip_mask(clips)
                    layer *= masks[key][..., None]
                img[..., :3] = np.minimum(1.0, img[..., :3] + layer[..., :3])
                self.mark(0, self.H, 0, self.W)
                continue
            if clips and self._box is not None:
                y0, y1, x0, x1 = self._box
                t, d = scratch[y0:y1, x0:x1], img[y0:y1, x0:x1]
                t *= self.clip_part(clips, (y0, y1, x0, x1), parts)[..., None]
                d[:] = t + d * (1 - t[..., 3:4])
                t[:] = 0
        return img

    known = None
    pixels_key = None

    def images_key(self, items):
        """what the pixels of a pass of images depend on (draw_image, clip_part)."""
        def look(node, rect, A):
            im = dict(node.image)
            ref = im.pop("sprite_ref")
            return (id(self.L.sprite(ref)[0]) if ref is not None else None, repr(sorted(im.items(), key=lambda kv: kv[0])),
                    tuple(node.rt["pivot"]) if node.rt else None, tuple(rect), tuple(A))
        return (self.W, self.H, self.s, self.ox, self.oy, self.Hu, self.tiled_borders, self.mask_stencil,
                tuple((look(it[3], it[4], it[5]), it[6],
                       tuple(tuple(c[1]) if c[0] == "rect" else look(c[1], c[2], c[3]) for c in it[8])) for it in items))

    _box = None
    extent = None

    def mark(self, y0, y1, x0, x1):
        self._box, self.extent = (
            (y0, y1, x0, x1) if b is None else (min(b[0], y0), max(b[1], y1), min(b[2], x0), max(b[3], x1))
            for b in (self._box, self.extent))

    def clip_part(self, clips, box, parts):
        y0, y1, x0, x1 = box
        m = np.ones((y1 - y0, x1 - x0))
        for c in clips:
            if c[0] == "rect":
                u0, v0, u1, v1 = c[1]
                cols, rows = np.arange(x0, x1), np.arange(y0, y1)
                xs = np.clip(np.minimum(cols + 1, u1) - np.maximum(cols, u0), 0, 1)
                ys = np.clip(np.minimum(rows + 1, v1) - np.maximum(rows, v0), 0, 1)
                m *= ys[:, None] * xs[None, :]
                continue
            _, node, rect, A = c
            if id(node) not in parts:
                layer, keep, self._box = np.zeros((self.H, self.W, 4)), self._box, None
                self.draw_image(layer, dict(node.image, color=(1, 1, 1, 1)), rect, A, 1.0, node)
                b, self._box = self._box or (0, 0, 0, 0), keep
                a = layer[b[0]:b[1], b[2]:b[3], 3].copy()
                if self.mask_stencil:
                    a = np.clip(a * 255.0, 0.0, 1.0)
                parts[id(node)] = (b, a)
            b, a = parts[id(node)]
            whole = np.zeros_like(m)
            ya, yb, xa, xb = max(y0, b[0]), min(y1, b[1]), max(x0, b[2]), min(x1, b[3])
            if ya < yb and xa < xb:
                whole[ya - y0:yb - y0, xa - x0:xb - x0] = a[ya - b[0]:yb - b[0], xa - b[2]:xb - b[2]]
            m *= whole
        return m

    def clip_mask(self, clips):
        """coverage (H x W) of a chain of clips: RectMask2D rects (pixel-exact, soft at fractional edges) and Mask graphics (their alpha; Unity's stencil is binary, the soft edge is kept here for the small screen)."""
        m = np.ones((self.H, self.W))
        for c in clips:
            if c[0] == "rect":
                x0, y0, x1, y1 = c[1]
                xs = np.clip(np.minimum(np.arange(self.W) + 1, x1) - np.maximum(np.arange(self.W), x0), 0, 1)
                ys = np.clip(np.minimum(np.arange(self.H) + 1, y1) - np.maximum(np.arange(self.H), y0), 0, 1)
                m *= ys[:, None] * xs[None, :]
            else:
                _, node, rect, A = c
                layer = np.zeros((self.H, self.W, 4))
                im = dict(node.image, color=(1, 1, 1, 1))
                self.draw_image(layer, im, rect, A, 1.0, node)
                a = layer[..., 3]
                if self.mask_stencil:
                    a = np.clip(a * 255.0, 0.0, 1.0)
                m *= a
        return m

    def resolve(self, items):
        """text plans for the 3DS sizes."""
        plans = {}
        if not self.min_text_px:
            return plans
        rects = {it[1]: self.to_px_rect(it[4], it[5])[:4] for it in items}
        texts = [it for it in items if it[2] == "text"]

        def group_of(it):
            for a in reversed(it[7]):
                if getattr(a, "group", False):
                    return a
            return None

        def min_px(it):
            g = group_of(it)
            return getattr(g, "min_px", None) or self.min_text_px

        for it in texts:
            fit = getattr(it[3], "fit", None)
            if fit:
                plans[it[1]] = self.fitted_plan(it)
            else:
                plans[it[1]] = self.text_plan(it[3].tmp, it[4], it[5], min_px(it))
        members = {}
        for it in items:
            for a in it[7] + (it[3],):
                if getattr(a, "group", False):
                    members.setdefault(id(a), []).append(it)

        def inner(j):
            r = rects[j[1]]
            im = j[3].image
            if im.get("type") == 1 and im.get("sprite_ref"):
                spr, border, ppu, _ = self.L.sprite(im["sprite_ref"])
                k = 100.0 / ppu * self.s * abs(j[5][0])
                w = r[2] - r[0]
                bl, br = min(border[0] * k, 0.3 * w), min(border[2] * k, 0.3 * w)
                return (r[0] + bl, r[1], r[2] - br, r[3])
            return r

        def bound(it):
            for a in reversed(it[7]):
                if a.image and a.image.get("enabled", True):
                    for j in items:
                        if j[3] is a and j[2] == "image":
                            return inner(j)
                for k in a.children:
                    if k.image and k.rt and k.rt["amin"] == (0, 0) and k.rt["amax"] == (1, 1) and k.active:
                        for j in items:
                            if j[3] is k and j[2] == "image":
                                return inner(j)
            return None

        def ink(seq):
            p = plans[seq]
            return p["x0"], p["x1"], p["y0"], p["y1"]

        GAP = 2.0
        report = []
        for _pass in range(3):
            report = []
            for it in texts:
                g = group_of(it)
                if g is None or getattr(it[3], "fit", None):
                    continue
                seq = it[1]
                own = rects[seq]
                b = bound(it) or own
                L, Rr = min(b[0], own[0]) + GAP, max(b[2], own[2]) - GAP
                x0, x1, y0, y1 = ink(seq)
                cx = (own[0] + own[2]) / 2.0
                left_obs, right_obs = [], []
                for j in members.get(id(g), []):
                    if j[1] == seq:
                        continue
                    if j[2] == "text":
                        if j[1] not in plans:
                            continue
                        jr = rects[j[1]]
                        if all(abs(u - v) <= 0.5 for u, v in zip(jr, own)) and \
                                j[3].tmp.get("align", 0x101) == it[3].tmp.get("align", 0x101):
                            continue
                        e0, e1, f0, f1 = ink(j[1])
                    else:
                        e0, f0, e1, f1 = rects[j[1]]
                        im = j[3].image or {}
                        if im.get("color", (1, 1, 1, 1))[3] <= 0.01:
                            continue
                        if e0 <= own[0] + 0.5 and e1 >= own[2] - 0.5 and f0 <= own[1] + 0.5 and f1 >= own[3] - 0.5:
                            continue
                    if f1 <= y0 + 1 or f0 >= y1 - 1:
                        continue
                    if e0 <= cx <= e1:
                        continue
                    if (e0 + e1) / 2.0 < cx:
                        left_obs.append((e1, j))
                        L = max(L, e1 + GAP)
                    else:
                        right_obs.append((e0, j))
                        Rr = min(Rr, e0 - GAP)
                p = plans[seq]
                w = x1 - x0
                if w > Rr - L and w > 0:
                    sc_fit = p["sc"] * max(0.0, Rr - L) / w
                    sc_new = max(sc_fit, min(p["sc"], MIN_FIT_PX / p["pt"]))
                    if sc_new < p["sc"]:
                        plans[seq] = p = self.text_plan(it[3].tmp, it[4], it[5], None, sc=sc_new)
                        w = p["x1"] - p["x0"]
                if w > Rr - L and right_obs:
                    e0, j = min(right_obs, key=lambda o: o[0])
                    if j[2] == "text":
                        jb = bound(j) or rects[j[1]]
                        slack = (jb[2] - 1.0) - plans[j[1]]["x1"]
                        d = min(slack, w - (Rr - L))
                        if d > 0:
                            self.shift_plan(plans[j[1]], d)
                            Rr += d
                if p["x0"] < L:
                    self.shift_plan(p, L - p["x0"])
                if p["x1"] > Rr:
                    self.shift_plan(p, max(L - p["x0"], Rr - p["x1"]))
                if p["x1"] - p["x0"] > Rr - L + 0.25:
                    report.append("%s: %.1f px wide, %.1f px free" % (it[3].tmp["text"], p["x1"] - p["x0"], Rr - L))
        for r in report:
            print("  text fit:", r)
        return plans

    def _relayout(self, root):
        self.node_px, self.node_A = {}, {}
        self.layout(root, (0, 0, 0, 0), (1.0, 1.0, 0.0, 0.0), 1.0, 0, 0, [])

    def _inner(self, node):
        """a node's px interval."""
        r = self.node_px[id(node)]
        img = node.image
        if img is None:
            for k in node.children:
                if k.image and k.rt and k.rt["amin"] == (0, 0) and k.rt["amax"] == (1, 1) and k.active:
                    img = k.image
                    break
        if img and img.get("type") == 1 and img.get("sprite_ref"):
            spr, border, ppu, _ = self.L.sprite(img["sprite_ref"])
            k = 100.0 / ppu * self.s * abs(self.node_A[id(node)][0])
            w = r[2] - r[0]
            return r[0] + min(border[0] * k, 0.3 * w), r[2] - min(border[2] * k, 0.3 * w)
        return r[0], r[2]

    def _text_w(self, node, sc):
        tm = node.tmp
        t = tmp_plain(tm.get("fit_text") or tm["text"])
        pt = float(self.sdf()[1]["pointSize"])
        return max(sum((self._gl(c) or {"adv": pt * 0.5})["adv"] * sc for c in line) for line in t.split("\n"))

    def _min_sc(self, node, group_min):
        """the text's scale raised to the minimum em (px per font unit)."""
        pt = float(self.sdf()[1]["pointSize"])
        A = self.node_A[id(node)]
        sc = node.tmp["size"] / pt * self.s * abs(A[1])
        return max(sc, group_min / pt)

    def fit_flows(self, root):
        """flows declared by the composer (node.flow = dict(elems, frame, obstacles, grow)): inner flows first (deepest), then outer."""
        paths = list(root.walk())
        depth = {id(n): p.count("/") for p, n in paths}
        flows = [n for _, n in paths if getattr(n, "flow", None)]
        flows.sort(key=lambda n: -depth[id(n)])
        for n in flows:
            n.flow.pop("native", None)
        for _round in range(3):
            changed = False
            for n in flows:
                self._relayout(root)
                changed |= self.fit_flow(n)
            if not changed:
                break
        self._relayout(root)

    def fit_flow(self, c):
        f = c.flow
        GAP = 2.0
        if id(c) not in self.node_px or not c.active:
            return False
        frame = f.get("frame") or c
        L, R = self._inner(frame)
        cx = (L + R) / 2.0
        for o in f.get("obstacles", []):
            if not o.active or id(o) not in self.node_px:
                continue
            r = self.node_px[id(o)]
            if r[2] <= L or r[0] >= R:
                continue
            if (r[0] + r[2]) / 2.0 < cx:
                L = max(L, r[2] + GAP)
            else:
                R = min(R, r[0] - GAP)
        elems = [e for e in f["elems"] if e.active and id(e) in self.node_px]
        if not elems:
            return False
        pt = float(self.sdf()[1]["pointSize"])
        gmin = f.get("min_px", self.min_text_px)
        if "native" not in f:
            nat = []
            for e in elems:
                r = self.node_px[id(e)]
                if e.tmp:
                    A = self.node_A[id(e)]
                    w = self._text_w(e, e.tmp["size"] / pt * self.s * abs(A[1]))
                    al = e.tmp.get("align", 0x101) & 0xff
                    x0 = r[0] if al in (1, 8, 16) else (r[2] - w if al == 4 else (r[0] + r[2] - w) / 2.0)
                    nat.append((x0, x0 + w))
                else:
                    nat.append((r[0], r[2]))
            f["native"] = (L, R, nat)
        widths, scs = [], []
        for e in elems:
            if e.tmp:
                sc = self._min_sc(e, gmin)
                scs.append(sc)
                widths.append(self._text_w(e, sc))
            else:
                scs.append(None)
                r = self.node_px[id(e)]
                widths.append(r[2] - r[0])
        if "native" in f and f.get("keep_margin"):
            nL0, nR0, nat0 = f["native"]
            R = min(R, self._inner(frame)[1] - max(GAP, 0.5 * max(0.0, nR0 - nat0[-1][1])))
        room = R - L
        total = sum(widths) + GAP * (len(elems) - 1)
        if total > room:
            tw = sum(w for w, sc in zip(widths, scs) if sc)
            other = total - tw
            if tw > 0:
                k = max(0.0, room - other) / tw
                for i, e in enumerate(elems):
                    if scs[i]:
                        sc2 = max(scs[i] * k, min(scs[i], MIN_FIT_PX / pt))
                        widths[i] = widths[i] * sc2 / scs[i]
                        scs[i] = sc2
            total = sum(widths) + GAP * (len(elems) - 1)
        deficit = total - room
        if deficit > 0.25 and f.get("grow"):
            self.grow(c, deficit + 0.5)
            return True
        nL, nR, nat = f["native"]
        cur = []
        for i, e in enumerate(elems):
            if scs[i]:
                r = self.node_px[id(e)]
                al = e.tmp.get("align", 0x101) & 0xff
                x0 = r[0] if al in (1, 8, 16) else (r[2] - widths[i] if al == 4 else (r[0] + r[2] - widths[i]) / 2.0)
            else:
                x0 = self.node_px[id(e)][0]
            cur.append(x0)
        ok = cur[0] >= L - 0.01 and cur[-1] + widths[-1] <= R + 0.01
        for i in range(1, len(elems)):
            ok = ok and cur[i] >= cur[i - 1] + widths[i - 1] + GAP - 0.01
        if not ok and f.get("center") and total <= room:
            x = L + (room - total) / 2.0
            cur = []
            for i in range(len(elems)):
                cur.append(x)
                x += widths[i] + GAP
        elif not ok:
            gaps = [max(0.0, nat[0][0] - nL)] + [max(0.0, nat[i][0] - nat[i - 1][1]) for i in range(1, len(nat))] +                    [max(0.0, nR - nat[-1][1])]
            free = room - sum(widths)
            mins = [0.0] + [GAP] * (len(elems) - 1) + [0.0]
            sg = sum(gaps) or 1.0
            new = [max(m, g * free / sg) for g, m in zip(gaps, mins)]
            over = sum(new) - free
            if over > 0:
                spare = sum(n - m for n, m in zip(new, mins))
                if spare > 0:
                    new = [n - (n - m) * min(1.0, over / spare) for n, m in zip(new, mins)]
            x = L + new[0]
            cur = []
            for i in range(len(elems)):
                cur.append(x)
                x += widths[i] + new[i + 1]
        moved = False
        for i, e in enumerate(elems):
            if scs[i]:
                old = getattr(e, "fit", None)
                e.fit = dict(sc=scs[i], frame=frame, rel=cur[i] - self.node_px[id(frame)][0], w=widths[i])
                moved |= old is None or abs(old["rel"] - e.fit["rel"]) > 0.05 or abs(old["sc"] - scs[i]) > 1e-4
            else:
                dx = cur[i] - self.node_px[id(e)][0]
                if abs(dx) > 0.05:
                    A = self.node_A[id(e)]
                    sx = A[0] / (e.rt["scale"][0] or 1.0)
                    e.rt["pos"] = (e.rt["pos"][0] + dx / (self.s * sx), e.rt["pos"][1])
                    moved = True
        return moved

    def grow(self, c, d_px):
        """widen container c by d_px to the right (its left edge stays): c and every fixed-width node below it as wide as c grow."""
        A = self.node_A[id(c)]
        sx = A[0] / (c.rt["scale"][0] or 1.0)
        du = d_px / (self.s * sx)
        w0 = c.rt["size"][0]
        widened = set()

        def visit(n, parent_widened):
            r = n.rt
            if r and r["amin"][0] == r["amax"][0]:
                if abs(r["size"][0] - w0) < 0.6:
                    r["size"] = (r["size"][0] + du, r["size"][1])
                    widened.add(id(n))
                    if n is c:
                        r["pos"] = (r["pos"][0] + du * r["pivot"][0], r["pos"][1])
                    elif not parent_widened:
                        pass
                elif parent_widened and n is not c:
                    r["pos"] = (r["pos"][0] - du * r["amin"][0], r["pos"][1])
            w = id(n) in widened or (r is not None and r["amin"][0] != r["amax"][0] and parent_widened)
            for k in n.children:
                visit(k, w)
        visit(c, False)

    def fitted_plan(self, it):
        node = it[3]
        fit = node.fit
        p = self.text_plan(node.tmp, it[4], it[5], None, sc=fit["sc"])
        x0 = self.node_px[id(fit["frame"])][0] + fit["rel"]
        al = node.tmp.get("align", 0x101) & 0xff
        w = p["x1"] - p["x0"]
        tx = x0 if al in (1, 8, 16) else (x0 + fit["w"] - w if al == 4 else x0 + (fit["w"] - w) / 2.0)
        self.shift_plan(p, tx - p["x0"])
        return p

    @staticmethod
    def shift_plan(p, d):
        p["pens"] = [x + d for x in p["pens"]]
        p["x0"] += d
        p["x1"] += d

    def to_px_rect(self, rect, A):
        sx, sy, tx, ty = A
        x0, y0 = tx + sx * rect[0], ty + sy * rect[1]
        x1, y1 = tx + sx * rect[2], ty + sy * rect[3]
        flipx, flipy = x1 < x0, y1 < y0
        X0, Y0 = self.px(min(x0, x1), max(y0, y1))
        X1, Y1 = self.px(max(x0, x1), min(y0, y1))
        return X0, Y0, X1, Y1, flipx, flipy, abs(sx), abs(sy)

    def over(self, img, src, X, Y):
        """premultiplied src at float pixel X, Y (rounded) over img."""
        x0, y0 = int(round(X)), int(round(Y))
        h, w = src.shape[:2]
        xa, ya = max(0, x0), max(0, y0)
        xb, yb = min(self.W, x0 + w), min(self.H, y0 + h)
        if xa >= xb or ya >= yb:
            return
        s = src[ya - y0:yb - y0, xa - x0:xb - x0]
        d = img[ya:yb, xa:xb]
        img[ya:yb, xa:xb] = s + d * (1 - s[..., 3:4])
        self.mark(ya, yb, xa, xb)

    @staticmethod
    def premul(im):
        a = np.asarray(im, dtype=np.float64) / 255.0
        a[..., :3] *= a[..., 3:4]
        return a

    @staticmethod
    def resize(p, w, h, window=None):
        """p resized to w x h px."""
        w, h = max(1, int(round(w))), max(1, int(round(h)))
        x0, y0, x1, y1 = window or (0, 0, w, h)
        out = np.zeros((y1 - y0, x1 - x0, 4))
        for c in range(4):
            ch = Image.fromarray(p[..., c].astype(np.float32), "F")
            ch = ch.resize((w, h), Image.LANCZOS if (w < p.shape[1] or h < p.shape[0]) else Image.BILINEAR)
            out[..., c] = np.asarray(ch.crop(window) if window else ch, dtype=np.float64)
        np.clip(out, 0, 1, out=out)
        np.minimum(out[..., :3], out[..., 3:4], out=out[..., :3])
        return out

    def tint(self, p, color, alpha, material):
        c = np.array(color, dtype=np.float64)
        if material and material.startswith("Eff_"):
            c = np.clip(c * 2.0, 0, 1)
        if alpha == 1 and (c == 1).all():
            return p
        q = p.copy()
        q[..., :3] *= c[:3]
        q *= c[3] * alpha
        return q

    def draw_image(self, img, im, rect, A, alpha, node):
        X0, Y0, X1, Y1, fx, fy, ssx, ssy = self.to_px_rect(rect, A)
        wpx, hpx = X1 - X0, Y1 - Y0
        if wpx < 0.5 or hpx < 0.5:
            return
        if im["sprite_ref"] is None:
            p = np.ones((max(1, int(round(hpx))), max(1, int(round(wpx))), 4))
            self.over(img, self.tint(p, im["color"], alpha, im["material"]), X0, Y0)
            return
        spr, border, ppu, _ = self.L.sprite(im["sprite_ref"])
        k = 100.0 / ppu / im.get("ppu_mult", 1.0)
        typ = im["type"]
        sc = (k, self.s, ssx, ssy)
        if typ == 1 and any(border):
            out = self.scaled(spr, ("sliced", wpx, hpx, sc, bool(im["fill_center"])),
                              lambda sp: self.sliced(sp, border, k, wpx, hpx, ssx, ssy, im["fill_center"]))
        elif typ == 2 and self.tiled_borders and any(border):
            out = self.scaled(spr, ("tiled_sliced", wpx, hpx, sc),
                              lambda sp: self.tiled_sliced(sp, border, k, wpx, hpx, ssx, ssy))
        elif typ == 2:
            out = self.scaled(spr, ("tiled", wpx, hpx, sc), lambda sp: self.tiled(sp, k, wpx, hpx, ssx, ssy))
        else:
            if im["preserve"] and typ in (0, 1, 3):
                ar = spr.width / float(spr.height)
                if wpx / hpx > ar:
                    nw = hpx * ar
                    X0 += (wpx - nw) * (node.rt["pivot"][0] if node.rt else 0.5)
                    wpx = nw
                else:
                    nh = wpx / ar
                    Y0 += (hpx - nh) * (1 - (node.rt["pivot"][1] if node.rt else 0.5))
                    hpx = nh
            out = self.scaled(spr, ("quad", max(1, int(round(wpx))), max(1, int(round(hpx)))),
                              lambda sp: self.resize(sp, wpx, hpx))
            if typ == 3:
                out = self.filled(out, im)
        if fx:
            out = out[:, ::-1]
        if fy:
            out = out[::-1]
        self.over(img, self.tint(out, im["color"], alpha, im["material"]), X0, Y0)

    _scaled = collections.OrderedDict()
    _scaled_bytes = 0
    SCALED_MAX = 96 << 20

    @classmethod
    def scaled(cls, spr, how, make):
        """make(the sprite's premultiplied pixels), kept for the next render that draws the sprite the same way."""
        key = (id(spr),) + how
        got = cls._scaled.get(key)
        if got is not None:
            cls._scaled.move_to_end(key)
            return got[1]
        out = make(cls.premul(spr))
        if out.nbytes <= cls.SCALED_MAX // 4:
            cls._scaled[key] = (spr, out)
            cls._scaled_bytes += out.nbytes
            while cls._scaled_bytes > cls.SCALED_MAX:
                cls._scaled_bytes -= cls._scaled.popitem(last=False)[1][1].nbytes
        return out

    def sliced(self, sp, border, k, wpx, hpx, ssx, ssy, fill_center):
        l, b, r, t = border
        H, W = sp.shape[:2]
        bl, br = l * k * self.s * ssx, r * k * self.s * ssx
        bt, bb = t * k * self.s * ssy, b * k * self.s * ssy
        if bl + br > wpx:
            f = wpx / (bl + br)
            bl, br = bl * f, br * f
        if bt + bb > hpx:
            f = hpx / (bt + bb)
            bt, bb = bt * f, bb * f
        w, h = max(1, int(round(wpx))), max(1, int(round(hpx)))
        xs_src = (0, l, W - r, W)
        ys_src = (0, t, H - b, H)
        xs = (0, int(round(bl)), w - int(round(br)), w)
        ys = (0, int(round(bt)), h - int(round(bb)), h)
        out = np.zeros((h, w, 4))
        for i in range(3):
            for j in range(3):
                if i == 1 and j == 1 and not fill_center:
                    continue
                sx0, sx1, sy0, sy1 = int(xs_src[j]), int(xs_src[j + 1]), int(ys_src[i]), int(ys_src[i + 1])
                dx0, dx1, dy0, dy1 = xs[j], xs[j + 1], ys[i], ys[i + 1]
                if dx1 <= dx0 or dy1 <= dy0:
                    continue
                if sx1 <= sx0:
                    sx0, sx1 = min(sx0, W - 1), min(sx0, W - 1) + 1
                if sy1 <= sy0:
                    sy0, sy1 = min(sy0, H - 1), min(sy0, H - 1) + 1
                out[dy0:dy1, dx0:dx1] = self.resize(sp[sy0:sy1, sx0:sx1], dx1 - dx0, dy1 - dy0)
        return out

    def tiled_sliced(self, sp, border, k, wpx, hpx, ssx, ssy):
        """Unity's Tiled image of a bordered sprite: the corners and edges as sliced, the centre slice repeated (from the bottom-left) at the sprite's own scale."""
        l, b, r, t = border
        H, W = sp.shape[:2]
        out = self.sliced(sp, border, k, wpx, hpx, ssx, ssy, False)
        h, w = out.shape[:2]
        bl, br = int(round(l * k * self.s * ssx)), int(round(r * k * self.s * ssx))
        bt, bb = int(round(t * k * self.s * ssy)), int(round(b * k * self.s * ssy))
        cw, ch = w - bl - br, h - bt - bb
        centre = sp[int(t):H - int(b), int(l):W - int(r)]
        if cw > 0 and ch > 0 and centre.size:
            out[bt:bt + ch, bl:bl + cw] = self.tiled(centre, k, cw, ch, ssx, ssy)
        return out

    def tiled(self, sp, k, wpx, hpx, ssx, ssy):
        H, W = sp.shape[:2]
        tw, th = W * k * self.s * ssx, H * k * self.s * ssy
        tile = self.resize(sp, tw, th)
        w, h = max(1, int(round(wpx))), max(1, int(round(hpx)))
        out = np.zeros((h, w, 4))
        th_i, tw_i = tile.shape[:2]
        y = h
        while y > 0:
            x = 0
            y0 = max(0, y - th_i)
            while x < w:
                x1 = min(w, x + tw_i)
                out[y0:y, x:x1] = tile[th_i - (y - y0):, :x1 - x]
                x += tw_i
            y -= th_i
        return out

    @staticmethod
    def filled(p, im):
        h, w = p.shape[:2]
        a = max(0.0, min(1.0, im["fill_amount"]))
        m, o = im["fill_method"], im["fill_origin"]
        q = p.copy()
        if m == 0:
            n = int(round(w * a))
            if o == 0:
                q[:, n:] = 0
            else:
                q[:, :w - n] = 0
        elif m == 1:
            n = int(round(h * a))
            if o == 0:
                q[:h - n] = 0
            else:
                q[n:] = 0
        else:
            yy, xx = np.mgrid[0:h, 0:w]
            ang = (np.degrees(np.arctan2(xx - w / 2.0, -(yy - h / 2.0))) + 360) % 360
            if not im.get("clockwise", True):
                ang = (360 - ang) % 360
            q[ang > a * 360] = 0
        return q

    _sdf = None

    @classmethod
    def sdf(cls):
        """EVERY's TMP font: the RgKSirius-XB SDF atlas (alpha = distance) and its tables."""
        if cls._sdf is None and os.path.exists(SDF_ATLAS):
            atlas = np.asarray(Image.open(SDF_ATLAS).getchannel("A"), dtype=np.float32) / 255.0
            g = json.load(open(SDF_GLYPHS, encoding="utf-8"))
            cls._sdf = (atlas, g["face"], g["glyphs"], g["chars"])
        return cls._sdf

    def _gl(self, ch):
        atlas, face, glyphs, chars = self.sdf()
        gi = chars.get("%04X" % ord(ch))
        return glyphs.get(str(gi)) if gi is not None else None

    def text_plan(self, tm, rect, A, min_px=None, sc=None):
        """size and pen positions of a TMP text in px: TMP's own auto-size inside its rect, then (small screens) the em raised to min_px."""
        atlas, face, glyphs, chars = self.sdf()
        X0, Y0, X1, Y1, fx, fy, ssx, ssy = self.to_px_rect(rect, A)
        text = tmp_plain(tm["text"])
        size = tm["size"]
        pt = float(face["pointSize"])
        lines = text.split("\n")

        def width(s, k):
            return self.run_width(s, k, pt)
        if sc is None:
            sc = size / pt * self.s * ssy
            if tm.get("autosize"):
                w_max = max(width(s, sc) for s in lines) if lines else 0
                if w_max > (X1 - X0) and w_max > 0:
                    size = max(tm.get("size_min", 1.0), size * (X1 - X0) / w_max)
                    sc = size / pt * self.s * ssy
            if min_px and sc * pt < min_px:
                sc = min_px / pt
        sx = 1.0
        if tm.get("fit_x") and lines:
            w_max = max(width(s, sc) for s in lines)
            room = X1 - X0
            if min_px and tm.get("fit_pad_right"):
                room -= tm["fit_pad_right"] * min_px / 8.0
            if w_max > room > 0:
                sx = room / w_max
        asc, desc = face["ascentLine"] * sc, face["descentLine"] * sc
        lh = face["lineHeight"] * sc
        al = tm.get("align", 0x101)
        hor, ver = al & 0xff, al & 0xff00
        n = len(lines)
        if ver == 0x100:
            base0 = Y0 + asc
        elif ver == 0x400:
            base0 = Y1 + desc - (n - 1) * lh
        else:
            base0 = (Y0 + Y1) / 2.0 + (asc + desc) / 2.0 - (n - 1) * lh / 2.0
        widths = [width(s, sc) * sx for s in lines]
        pens = [X0 if hor in (1, 8, 16) else (X1 - wl if hor == 4 else (X0 + X1 - wl) / 2.0) for wl in widths]
        return dict(sc=sc, sx=sx, pt=pt, lines=lines, widths=widths, pens=pens, base0=base0, lh=lh,
                    x0=min(pens) if pens else X0, x1=max(p + w for p, w in zip(pens, widths)) if pens else X0,
                    y0=base0 - asc, y1=base0 + (n - 1) * lh - desc)

    def draw_text(self, img, tm, rect, A, alpha, plan=None):
        if self.sdf() is None:
            return self.draw_text_ttf(img, tm, rect, A, alpha)
        atlas, face, glyphs, chars = self.sdf()
        if plan is None:
            plan = self.text_plan(tm, rect, A, self.min_text_px or None)
        sc, pt, lines, lh, base0 = plan["sc"], plan["pt"], plan["lines"], plan["lh"], plan["base0"]
        sxf = plan.get("sx", 1.0)
        gl = self._gl
        m = self.material(tm.get("material"))
        m["_bold"] = (m["_WeightBold"] if tm.get("style", 0) & 1 else m["_WeightNormal"]) / 4.0
        gs = m["_GradientScale"]
        pad = int(math.ceil(gs))
        k = sc * 1.0
        ra = m["_ScaleRatioA"]
        under = (m.get("_UnderlayColor") and m.get("_UnderlayColor")[3] > 0
                 and "UNDERLAY_ON" in m.get("keywords", "UNDERLAY_ON"))
        quads = []
        runs = tm.get("char_colors")
        plain, ptr, qcol = tmp_plain(tm["text"]), 0, []
        for i, s in enumerate(lines):
            pen = plan["pens"][i]
            base = base0 + i * lh
            for ch in s:
                if runs is not None:
                    while ptr < len(plain) and plain[ptr] != ch:
                        ptr += 1
                    cur = runs[ptr] if ptr < len(plain) else None
                    ptr += 1
                g = gl(ch)
                if g is None:
                    pen += pt * 0.5 * sc * sxf
                    continue
                x, y, w, h = g["rect"]
                if w > 0 and h > 0:
                    yt = atlas.shape[0] - y - h
                    quads.append((pen + (g["bx"] - pad) * sc * sxf, base - (g["by"] + pad) * sc,
                                  (w + 2 * pad) * sc * sxf, (h + 2 * pad) * sc,
                                  atlas[max(0, yt - pad):yt + h + pad, max(0, x - pad):x + w + pad]))
                    if runs is not None:
                        qcol.append(cur)
                pen += g["adv"] * sc * sxf
        if not quads:
            return
        reach = max((m["_FaceDilate"] * ra + m.get("_bold", 0.0)) * gs + max(0.0, m["_OutlineWidth"] * ra * gs),
                    m.get("_UnderlayDilate", 0) * gs if under else -gs)
        margin = (gs - reach) * k
        q = 1 if margin >= 0.5 else (TEXT_SUPERSAMPLE_MAX if margin <= 0
                                     else min(TEXT_SUPERSAMPLE_MAX, int(math.ceil(0.5 / margin))))
        kq = k * q
        ux = int(round(m.get("_UnderlayOffsetX", 0) * gs * kq)) if under else 0
        uy = int(round(-m.get("_UnderlayOffsetY", 0) * gs * kq)) if under else 0
        mx, my = -(-abs(ux) // q), -(-abs(uy) // q)
        bx0 = max(0, int(math.floor(min(t[0] for t in quads))) - mx)
        by0 = max(0, int(math.floor(min(t[1] for t in quads))) - my)
        bx1 = min(self.W, int(math.ceil(max(t[0] + t[2] for t in quads))) + mx)
        by1 = min(self.H, int(math.ceil(max(t[1] + t[3] for t in quads))) + my)
        if bx0 >= bx1 or by0 >= by1:
            return
        BW, BH = (bx1 - bx0) * q, (by1 - by0) * q
        D = np.full((BH, BW), -1e9, dtype=np.float32)
        OWN = np.full((BH, BW), -1, dtype=np.int32) if runs is not None else None
        for qi, (gx, gy, dw, dh, src) in enumerate(quads):
            gx, gy, dw, dh = (gx - bx0) * q, (gy - by0) * q, dw * q, dh * q
            ix0, iy0 = int(math.floor(gx)), int(math.floor(gy))
            ow, oh = int(math.ceil(gx + dw)) - ix0, int(math.ceil(gy + dh)) - iy0
            if ow > 0 and oh > 0:
                xs = (np.arange(ow) + ix0 + 0.5 - gx) / dw * src.shape[1] - 0.5
                ys = (np.arange(oh) + iy0 + 0.5 - gy) / dh * src.shape[0] - 0.5
                xs = np.clip(xs, 0, src.shape[1] - 1)
                ys = np.clip(ys, 0, src.shape[0] - 1)
                x0i, y0i = np.floor(xs).astype(int), np.floor(ys).astype(int)
                x1i, y1i = np.minimum(x0i + 1, src.shape[1] - 1), np.minimum(y0i + 1, src.shape[0] - 1)
                fxw, fyw = xs - x0i, ys - y0i
                a = (src[np.ix_(y0i, x0i)] * (1 - fxw)[None, :] + src[np.ix_(y0i, x1i)] * fxw[None, :])
                b = (src[np.ix_(y1i, x0i)] * (1 - fxw)[None, :] + src[np.ix_(y1i, x1i)] * fxw[None, :])
                d = a * (1 - fyw)[:, None] + b * fyw[:, None]
                dist = (d - 0.5) * 2.0 * gs * kq
                xa, ya = max(0, ix0), max(0, iy0)
                xb, yb = min(BW, ix0 + ow), min(BH, iy0 + oh)
                if xa < xb and ya < yb:
                    sub = dist[ya - iy0:yb - iy0, xa - ix0:xb - ix0]
                    if OWN is not None:
                        OWN[ya:yb, xa:xb][sub > D[ya:yb, xa:xb]] = qi
                    D[ya:yb, xa:xb] = np.maximum(D[ya:yb, xa:xb], sub)
        dil = (m["_FaceDilate"] * ra + m.get("_bold", 0.0)) * gs * kq
        ow_px = m["_OutlineWidth"] * ra * gs * kq
        face_a = np.clip(D + dil - ow_px + 0.5, 0, 1)
        out_a = np.clip(D + dil + ow_px + 0.5, 0, 1)
        fc = np.array(tm["color"], dtype=np.float64)
        fcol = np.array(m.get("_FaceColor", (1, 1, 1, 1)), dtype=np.float64) * fc
        if OWN is not None:
            pal = np.array([np.array(m.get("_FaceColor", (1, 1, 1, 1))) * np.array(c if c is not None else fc)
                            for c in qcol] + [fcol], dtype=np.float64)
            fcol = pal[OWN]
        ocol = np.array(m.get("_OutlineColor", (0, 0, 0, 1)), dtype=np.float64)
        src = np.zeros((BH, BW, 4))
        if under:
            Du = np.roll(np.roll(D, uy, axis=0), ux, axis=1)
            soft = max(0.5, m.get("_UnderlaySoftness", 0) * gs * kq)
            ua = np.clip((Du + m.get("_UnderlayDilate", 0) * gs * kq) / soft + 0.5, 0, 1)
            uc = np.array(m["_UnderlayColor"], dtype=np.float64)
            ua = ua * uc[3]
            for c in range(3):
                src[..., c] = ua * uc[c]
            src[..., 3] = ua
        oa = (out_a - face_a) * ocol[3] if ow_px > 0 else np.zeros_like(face_a)
        fa = face_a * fcol[..., 3]
        layers = [(oa, ocol), (fa, fcol)]
        if "DOUBLE_OUTLINE_ON" in m.get("keywords", ""):
            ow2 = 2.0 * ow_px * m.get("_Outline2Width", 0.0)
            if ow2 > 0:
                o2col = np.array(m.get("_Outline2Color", (0, 0, 0, 1)), dtype=np.float64)
                in2_a = np.clip(D + dil - ow_px + ow2 + 0.5, 0, 1)
                layers = [((out_a - in2_a) * ocol[3], ocol), ((in2_a - face_a) * o2col[3], o2col), (fa, fcol)]
        for layer_a, col in layers:
            for c in range(3):
                src[..., c] = layer_a * col[..., c] + src[..., c] * (1 - layer_a)
            src[..., 3] = layer_a + src[..., 3] * (1 - layer_a)
        if q > 1:
            src = src.reshape(by1 - by0, q, bx1 - bx0, q, 4).mean(axis=(1, 3))
        src *= alpha
        box = img[by0:by1, bx0:bx1]
        img[by0:by1, bx0:bx1] = src + box * (1 - src[..., 3:4])
        self.mark(by0, by1, bx0, bx1)

    @staticmethod
    def material(m):
        out = dict(SDF_MATERIAL)
        if m:
            out.update(m)
        return out

    def font(self, px):
        px = max(1, int(round(px)))
        if px not in self.fonts:
            f = ImageFont.truetype(self.font_path, px)
            try:
                f.set_variation_by_name("Bold")
            except Exception:
                pass
            self.fonts[px] = f
        return self.fonts[px]

    def draw_text_ttf(self, img, tm, rect, A, alpha):
        X0, Y0, X1, Y1, fx, fy, ssx, ssy = self.to_px_rect(rect, A)
        text = tmp_plain(tm["text"])
        size = tm["size"] * self.s * ssy
        if self.min_text_px:
            size = max(size, self.min_text_px)
        f = self.font(size)
        lines = text.split("\n")
        asc, desc = f.getmetrics()
        lh = asc + desc
        widths = [f.getlength(s) for s in lines]
        tw, th = max(widths) if widths else 0, lh * len(lines)
        al = tm.get("align", 0x101)
        if al < 16:
            hx, vy = al % 3, al // 3
            hor = (1, 2, 4)[hx]
            ver = (0x100, 0x200, 0x400)[vy]
        else:
            hor, ver = al & 0xff, al & 0xff00
        ty = Y0 if ver == 0x100 else (Y1 - th if ver == 0x400 else (Y0 + Y1 - th) / 2.0)
        c = tm["color"]
        col = tuple(int(round(255 * max(0, min(1, v)))) for v in c[:3])
        a = max(0.0, min(1.0, c[3] * alpha))
        layer = Image.new("L", (self.W, self.H), 0)
        d = ImageDraw.Draw(layer)
        for i, (s, wl) in enumerate(zip(lines, widths)):
            tx = X0 if hor in (1, 8) else (X1 - wl if hor == 4 else (X0 + X1 - wl) / 2.0)
            d.text((tx, ty + i * lh), s, font=f, fill=255)
        m = np.asarray(layer, dtype=np.float64) / 255.0 * a
        src = np.zeros((self.H, self.W, 4))
        src[..., 3] = m
        for k in range(3):
            src[..., k] = m * col[k] / 255.0
        img[:] = src + img * (1 - m[..., None])
        self.mark(0, self.H, 0, self.W)

    def draw_ps(self, img, node, A, alpha):
        """the simulated particles of node at node.ps_time, additive (Legacy Particles/Additive: 2 x tint x vertex colour x texture; tint alpha 0.5 makes it 1 x)."""
        sim = node.ps_sim
        tex = sim.texture
        sx, sy, tx, ty = A
        for p in sim.particles(node.ps_time):
            w = p["size"] * abs(sx) * self.s
            if w < 0.5 or p["alpha"] <= 0.002:
                continue
            cx, cy = self.px(tx + sx * p["x"], ty + sy * p["y"])
            tile = sim.tile(p["row"], p["col"])
            t = self.resize(tile, w, w) * (p["alpha"] * alpha * sim.gain)
            x0, y0 = int(round(cx - w / 2.0)), int(round(cy - w / 2.0))
            h, ww = t.shape[:2]
            xa, ya = max(0, x0), max(0, y0)
            xb, yb = min(self.W, x0 + ww), min(self.H, y0 + h)
            if xa >= xb or ya >= yb:
                continue
            src = t[ya - y0:yb - y0, xa - x0:xb - x0]
            d = img[ya:yb, xa:xb]
            d[..., :3] = np.minimum(1.0, d[..., :3] + src[..., :3])
            d[..., 3] = np.minimum(1.0, d[..., 3] + src[..., 3] * (1 - d[..., 3]))

    def draw_sr(self, img, node, A, alpha):
        spr, border, ppu, _ = self.L.sprite(node.sr["sprite_ref"])
        sx, sy, tx, ty = A
        k = 100.0 / ppu
        w, h = spr.width * k * abs(sx) * self.s, spr.height * k * abs(sy) * self.s
        cx, cy = self.px(tx, ty)
        x0, y0 = int(round(cx - w / 2.0)), int(round(cy - h / 2.0))
        xa, ya = max(0, x0), max(0, y0)
        xb, yb = min(self.W, x0 + max(1, int(round(w)))), min(self.H, y0 + max(1, int(round(h))))
        if xa >= xb or ya >= yb:
            return
        part = (xa - x0, ya - y0, xb - x0, yb - y0)
        out = self.scaled(spr, ("part", max(1, int(round(w))), max(1, int(round(h)))) + part,
                          lambda sp: self.resize(sp, w, h, part))
        self.over(img, self.tint(out, node.sr["color"], alpha, None), xa, ya)


def to_image(p):
    a = np.clip(p[..., 3:4], 1e-6, 1)
    rgb = np.clip(np.round(p[..., :3] * 255), 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, "RGB")


PHONE_39 = dict(size=(436, 991), s=0.62, canvas=(750, 1478), origin=(210.5 - 375 * 0.62, 47.0))
STATE_39 = dict(canvas=[750, 1478], selected=1, t=2.0, lp=0, lp_max=1000, camera=False, auto=True, dialog=True,
                tutorial=1,
                rows=[dict(name="髪型を見る", lp=105, rate=77, tension=2),
                      dict(name="服装を見る", lp=105, rate=30, tension=1),
                      dict(name="自分の手元を見る", lp=45, rate=94, tension=3)])
DS_BOOK = dict(size=(240, 320), s=0.32, canvas=(750, 1000), origin=(0.0, 0.0))


def render_state(loader, screen, st, preset, bg=None, min_text_px=0):
    W, H = preset["canvas"]
    st = dict(st, canvas=[W, H])
    root = screen.build(st)
    r = Renderer(loader, preset["s"], preset["size"], preset["origin"], canvas_h=H, min_text_px=min_text_px)
    return r.render(root, bg)


TUTORIAL_PAGES = [os.path.join(local_paths.WORK, "every_decrypted", "png", "tutorial_navi", "6_31_%d.png" % i)
                  for i in range(1, 6)]
TUTORIAL_TITLE = "デートの進め方"
F_TUTORIAL = "40ffe263bc86f3249a9dc5d5b1c66f28"
F_POPUP9 = "2daf6e2023d3c4f468e19b09e3c10418"
F_DISABLED_M = "939376d1a6cfb9d4dbc6468f39f9f000"
F_PAGE_NODE = "d5020984f19629943a8f9c58ce0f3d8f"
F_PRIMARY_M = "5ead918d25f514e4895d9f7ad6dfb8fb"
TUTORIAL_WINDOW = (580.6, 721.0)
DIM_COLOR = (0.0, 0.0, 0.0, 0.5)


def tutorial_dialog(screen, page, n_pages=5):
    """ImageTutorialDialog over the date screen: dim, PopUpBg window, title, page image, page number, prev / next (disabled prev on page 1), side arrows, page dots."""
    L = screen.L
    root = UINode("DialogBg", True, dict(amin=(0, 0), amax=(1, 1), pos=(0, 0), size=(0, 0), pivot=(0.5, 0.5),
                                         scale=(1, 1)))
    root.image = dict(sprite_ref=None, sprite=None, color=DIM_COLOR, type=0, preserve=False, fill_center=True,
                      fill_method=0, fill_amount=1.0, fill_origin=0, clockwise=True, material=None, enabled=True)
    bg = UINode("Background", True, dict(amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 13), size=TUTORIAL_WINDOW,
                                         pivot=(0.5, 0.5), scale=(1, 1)))
    root.children.append(bg)
    win = screen.fresh(F_POPUP9, "PopUpBg9slice")
    win.rt.update(amin=(0, 0), amax=(1, 1), size=(0, 0), pos=(0, 0))
    bg.children.append(win)
    d = screen.fresh(F_TUTORIAL, "ImageTutorialDialog")
    root.children.append(d)
    d.find("Title").tmp["text"] = TUTORIAL_TITLE
    content = d.find("Contents")
    pg = UINode("Page", True, dict(amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0, 0), size=(546.0, 505.0),
                                   pivot=(0.5, 0.5), scale=(1, 1)))
    ref = ("png", TUTORIAL_PAGES[page - 1])
    pg.image = dict(sprite_ref=ref, sprite=os.path.basename(ref[1]), color=(1, 1, 1, 1), type=0, preserve=False,
                    fill_center=True, fill_method=0, fill_amount=1.0, fill_origin=0, clockwise=True, material=None,
                    enabled=True)
    content.children.append(pg)
    no = d.find("PageNoBg/PageNoText")
    no.tmp["text"] = loc("LABEL_ImageTutorialDialog_PageNoFormat", "{0} / {1}").replace("{0}", str(page)).replace(
        "{1}", str(n_pages))
    no.loc_key = None
    prev = d.find("PrevButtonPosition")
    if page == 1:
        dis = screen.fresh(F_DISABLED_M, "btn_disabled_m")
        dis.find("ButtonSize/ButtonImagePosition/Label").tmp["text"] = loc("LABEL_ImageTutorialDialog_PrevButton",
                                                                            "前へ")
        dis.find("ButtonSize/ButtonImagePosition/Label").tmp["color"] = (0.6, 0.6, 0.6, 1.0)
        prev.children = [dis]
    if page == n_pages:
        d.find("NextButtonPosition").active = False
        close = screen.fresh(F_PRIMARY_M, "btn_primary_m")
        lab = close.find("ButtonSize/ButtonImagePosition/Label")
        if lab.tmp:
            lab.tmp["text"] = loc("BUTTON_Close", "閉じる")
        d.find("CloseButton_MultiPage").children.append(close)
    d.find("LeftArrowPosition").active = page > 1
    d.find("RightArrowPosition").active = page < n_pages
    pip = d.find("PageIndicatorPosition")
    for i in range(n_pages):
        nd = screen.fresh(F_PAGE_NODE, "PageIndicatorNode")
        nd.rt["pos"] = ((i - (n_pages - 1) / 2.0) * 33.0, 0.0)
        nd.rt["amin"] = nd.rt["amax"] = (0.5, 0.5)
        if i == page - 1:
            sel = getattr(screen, "_page_select", None)
            if sel is None:
                for fn, pid, name in screen.env.find_named("Sprite", "^page_select$"):
                    sel = screen._page_select = (fn, pid)
                    break
            if sel:
                nd.image["sprite_ref"] = sel
        pip.children.append(nd)
    DateScreen.localize(root)
    return root


GIRL_BG = os.path.join(local_paths.WORK, "editor", "fidelity", "game", "4_girl.png")
SCREENSHOT_39 = os.path.join(ROOT, "docs", "images", "every_ref_39.png")


def previews(out):
    import ui_compare
    os.makedirs(out, exist_ok=True)
    L = Loader()
    scr = DateScreen(L)
    made = []
    img = render_state(L, scr, STATE_39, PHONE_39)
    to_image(img).save(os.path.join(out, "phone_39.png"))
    made.append("phone_39.png")
    if os.path.exists(SCREENSHOT_39):
        ui_compare.compare(os.path.join(out, "phone_39.png"), SCREENSHOT_39, os.path.join(out, "cmp_39"))
        os.replace(os.path.join(out, "cmp_39_side.png"), os.path.join(out, "side_39.png"))
    bg = Image.open(GIRL_BG) if os.path.exists(GIRL_BG) else None
    rows2 = [dict(name="髪型を見る", lp=105, rate=77, tension=2), dict(name="自分の手元を見る", lp=45, rate=94, tension=3)]
    base = dict(lp=160, lp_max=1000, second_spot=120, camera=False)
    shots = []
    for i, clk in enumerate((0.0, 0.35, 0.7, 1.05)):
        shots.append(("ds_idle_f%d" % i, dict(base, selected=3, t=2.0, clock=clk)))
    for i, t in enumerate((0.0, 0.1, 0.2, 0.33, 0.5)):
        shots.append(("ds_select_t%03d" % int(t * 1000), dict(base, selected=3, t=t, clock=t)))
    shots.append(("ds_cards", dict(base, selected=3, t=2.0, clock=0.0, dialog=True, rows=rows2)))
    shots.append(("ds_cards_disabled", dict(base, selected=4, t=2.0, clock=0.0, dialog=True, disabled=[2, 5],
                                            rows=[dict(name="頭にタッチする", lp=88, rate=55, tension=2)])))
    for i, t in enumerate((0.1, 0.3, 0.6)):
        shots.append(("ds_decide_t%03d" % int(t * 1000), dict(base, selected=3, t=t, clock=t, decided=True)))
    for i, clk in enumerate((0.0, 0.5, 1.0, 1.5, 2.0, 2.5)):
        shots.append(("ds_sparkle_f%d" % i, dict(base, selected=3, t=3.0, clock=clk)))
    for pg in (1, 2, 5):
        shots.append(("ds_tutorial_p%d" % pg, dict(base, lp=0, selected=1, t=2.0, clock=0.0, tutorial=pg)))
    for name, st in shots:
        im = render_state(L, scr, st, DS_BOOK, bg=bg, min_text_px=10)
        p = to_image(im)
        p.save(os.path.join(out, name + "_1x.png"))
        p.resize((p.width * 3, p.height * 3), Image.NEAREST).save(os.path.join(out, name + "_3x.png"))
        made.append(name)
    cards = Image.open(os.path.join(out, "ds_cards_1x.png"))
    c1 = cards.crop((0, 130, 240, 210)).resize((720, 240), Image.NEAREST)
    c2 = cards.crop((0, 285, 240, 320)).resize((720, 105), Image.NEAREST)
    crop = Image.new("RGB", (720, 355), (40, 40, 48))
    crop.paste(c1, (0, 0))
    crop.paste(c2, (0, 250))
    crop.save(os.path.join(out, "ds_rows_footer_3x.png"))
    names = [n for n, _ in shots]
    cols = 6
    sheet = Image.new("RGB", (cols * 490, ((len(names) + cols - 1) // cols) * 670), (40, 40, 48))
    d = ImageDraw.Draw(sheet)
    for i, n in enumerate(names):
        im = Image.open(os.path.join(out, n + "_1x.png")).resize((480, 640), Image.NEAREST)
        x, y = (i % cols) * 490, (i // cols) * 670
        sheet.paste(im, (x + 5, y + 5))
        d.text((x + 8, y + 648), n, fill=(255, 255, 255))
    sheet.save(os.path.join(out, "ds_sheet.png"))
    print("%d previews in %s" % (len(made), out))


def main(argv):
    if not argv:
        print(__doc__)
        return
    if argv[0] == "tree":
        L = Loader()
        for r in L.load(argv[1]):
            for p, n in r.walk():
                bits = []
                if n.image:
                    bits.append("IMG %s t%d c%s%s" % (n.image["sprite"], n.image["type"],
                                                      tuple(round(c, 2) for c in n.image["color"]),
                                                      " m=" + n.image["material"] if n.image["material"] else ""))
                if n.tmp:
                    bits.append("TMP %r %.0f a%x" % (n.tmp["text"][:20], n.tmp["size"], n.tmp["align"]))
                if n.loc_key:
                    bits.append("KEY " + n.loc_key)
                if n.cg_alpha is not None:
                    bits.append("CG %.2f" % n.cg_alpha)
                if n.sorting is not None:
                    bits.append("SORT %d" % n.sorting)
                if n.sr:
                    bits.append("SR")
                if n.has_ps:
                    bits.append("PS")
                print("%s%s %s" % ("" if n.active else "[off] ", p, " ".join(bits)))
        return
    if argv[0] == "previews":
        previews(argv[argv.index("--out") + 1] if "--out" in argv else OUT)
        return
    if argv[0] == "render":
        out = argv[argv.index("--out") + 1] if "--out" in argv else OUT
        os.makedirs(out, exist_ok=True)
        st = STATE_39
        if "--state" in argv:
            st = json.load(open(argv[argv.index("--state") + 1], encoding="utf-8"))
        L = Loader()
        scr = DateScreen(L)
        img = render_state(L, scr, st, PHONE_39)
        to_image(img).save(os.path.join(out, "phone_39.png"))
        print("wrote", os.path.join(out, "phone_39.png"))


if __name__ == "__main__":
    main(sys.argv[1:])

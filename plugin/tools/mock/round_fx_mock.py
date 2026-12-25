# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the animated top-screen layers of a 成長チャレンジ round as EVERY shows them."""
import copy
import math
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "tools"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs

import dailyplay_mock as dp
import every_ui as eu
import gen_cards_ui as gc
import growth_mock as gm
import ps_burst
import school_mock as sm

ed = gm.ed
S = gm.S
TW, TH = gc.TW, gc.TH
FPS = 30
SA4 = "sharedassets4.assets"
EFFECT = ("level4", 2, 474)
CAPTION_CTRL = ("level4", 2, 257)
TRAIL_CTRL, GOAL_CTRL, MAX_CTRL = 259, 260, 256
TRAIL_PREFAB, GOAL_PREFAB, MAX_PREFAB = ("SchoolCommandExecuteTrailEffect01", "SchoolCommandExecuteTrailGoalEffect01",
                                         "SchoolCommandNormaMaxEffect01")
TRAIL_PS = "Local_SRT/Trail_SRT/Eff_Sparkle01_ptcl"
GOAL_PS = "Local_SRT/Eff_Sparkle02_ptcl"

PLATE_Y_UNITS = 244.0
FOOTER_UNITS = 100.0
K, KV = 5.0, 10.0
GRAVITY = 9.81
SUB = 4
BALLOON_DF, TRAIL_STAGGER, ADD_COUNT_DF, MAX_DF, END_DF = -3, 2, 15, 18, 71
PROP_GRAVITY = 0x81293e98


def L():
    return gc.L()


def clip_value(clip, t, path, prop, default):
    h = eu.crc(path)
    for hh, _cls, p, vals in clip.sample(min(t, clip.length - 1e-4)):
        if hh == h and p == prop:
            return vals[0]
    return default


def ctrl_clips(fn, pid):
    env = L().env
    tt = env.objects(fn)[pid].read_typetree()
    out = {}
    for cp in tt["m_AnimationClips"]:
        cf, co = env.resolve(fn, cp["m_FileID"], cp["m_PathID"])
        c = eu.UIClip(env, cf, co.path_id)
        out[c.name] = c
    return out


def command_result_fields():
    """level4 UIBase/CommandResult's serialized fields that time the round (dump.cs 473628..473760: the field order; the PPtrs and arrays before them skipped as serialized), seconds / factors."""
    import struct
    for r in L().load("level4"):
        for p, n in r.walk():
            if not p.endswith("UIBase/CommandResult"):
                continue
            for pid in n.comp_pids:
                o = L().env.objects("level4")[pid]
                if o.type.name != "MonoBehaviour":
                    continue
                raw = bytes(o.get_raw_data())
                if L().script_class("level4", raw) != "CommandResult":
                    continue
                off = [32]

                def skip_pptr(k=1):
                    off[0] += 12 * k

                def floats(k):
                    v = struct.unpack_from("<%df" % k, raw, off[0])
                    off[0] += 4 * k
                    return v

                def count():
                    c, = struct.unpack_from("<i", raw, off[0])
                    off[0] += 4
                    return c
                skip_pptr(7)
                skip_pptr(count())
                skip_pptr(count())
                c = count()
                off[0] += 4 * c
                out = dict(zip(("activateWait", "resultIconWait", "resultIconDuration", "resultIconScale"), floats(4)))
                skip_pptr(4)
                out["prefabPositionY"], = floats(1)
                skip_pptr(2)
                out["effectMoveDuration"], = floats(1)
                skip_pptr(count())
                skip_pptr(4)
                out.update(zip(("cardWait", "trailWait", "noCardTrailWait", "playSeWait", "showAddValueWait",
                                "changeAddValueDuration", "showParamValueWait", "changeParamValueDuration",
                                "maxValueFadeOutDuration"), floats(9)))
                assert off[0] == len(raw), "CommandResult's layout"
                return out
    raise KeyError("CommandResult")


def scene_node(path):
    return gm.load("level4", sm.SCENE + "/" + path)


def trail_start():
    """UIBase/TrailEffectStartPosition: centre-anchored on EVERY's canvas, so on the top screen's centre."""
    pos = scene_node("TrailEffectStartPosition").rt["pos"]
    return TW / 2.0 + pos[0] * S, TH / 2.0 - pos[1] * S


def param_base():
    return gm.load(sm.PARAM_FILE, sm.PARAM_ROOT)


def box_centre(a):
    """Param0a's centre: BoyFriendParameters top-anchored (its pos y under the canvas top), the box at its own pos."""
    bf = scene_node("BoyFriendParameters")
    p = bf.find("Parameters/Param%02d" % a).rt["pos"]
    return TW / 2.0 + p[0] * S, (-bf.rt["pos"][1] - p[1]) * S


def _param_offset(path):
    for p, n in param_base().walk():
        if p.endswith("/" + path):
            return n.rt["pos"]
    raise KeyError(path)


def goal_px(a):
    """ParamBase/TrailGoalPosition of box a (the trail's end, the goal effect's place)."""
    cx, cy = box_centre(a)
    dx, dy = _param_offset("TrailGoalPosition")
    return cx + dx * S, cy - dy * S


def max_px(a):
    """ParamBase/MaxValuePane/MaxImagePosition of box a (the MAX effect's place, where MaxImage shows)."""
    cx, cy = box_centre(a)
    dx, dy = _param_offset("MaxImagePosition")
    return cx + dx * S, cy - dy * S


def plate_root_y():
    """the plate effect's root (px from the top): the white bar's centre PLATE_Y_UNITS - FOOTER_UNITS over the screen's bottom, the root caption_bg_mask's own y under it."""
    eff = plate_tree(1, 0)
    bar_dy = eff.find("Local_SRT/ExecuteBg_SRT/Bg_SRT/caption_bg_mask").rt["pos"][1]
    return TH - (PLATE_Y_UNITS - FOOTER_UNITS) * S + bar_dy * S


def plate_tree(kind, slot):
    """SchoolCommandSelectEffect01 as CommandResult.Init sets it: the kind's icon, its name and the time zone in their formats, Label_SRT hidden."""
    tf, _go = L().env.resolve(*EFFECT)
    eff = L().subtree(tf, "SchoolCommandSelectEffect01")
    fmt = ed.loc("LABEL_School_ExecutedCommand_NameFormat", "{0}")
    zfmt = ed.loc("LABEL_School_ExecutedCommand_TimeZoneFormat", "{0}")
    zone = ed.loc(sm.TIME_ZONE_KEYS[slot], ("MORNING", "AFTERNOON", "EVENING", "NIGHT")[slot])
    gm.edit(eff, texts={"Caption_text": fmt.replace("{0}", dp.kind_name(kind)), "TimeZone_text": zfmt.replace("{0}", zone)},
            sprites={"Icon_img": dp.face(kind)}, active={"Label_SRT": False})
    eff.active = True
    return eff


def caption_clips():
    env = L().env
    tf, a = env.resolve(*CAPTION_CTRL)
    out = {}
    for cp in a.read_typetree()["m_AnimationClips"]:
        cf, co = env.resolve(tf, cp["m_FileID"], cp["m_PathID"])
        out[co.read_typetree()["m_Name"]] = eu.UIClip(env, cf, co.path_id)
    return out


def sampled(clip, t):
    return {(h, prop): vals[0] for h, _cls, prop, vals in clip.sample(t)}


def effect_at(eff0, clip, t):
    """the effect in clip at t: apply_clip plus what it leaves out (the sizes, and the root's own x, added to Local_SRT: every part is under it)."""
    e = copy.deepcopy(eff0)
    ed.apply_clip(e, clip, t)
    v = sampled(clip, t)
    for p, n in e.walk():
        rel = p.split("/", 1)[1] if "/" in p else ""
        w = v.get((eu.crc(rel), "m_SizeDelta.x"))
        if w is not None and n.rt:
            n.rt = dict(n.rt, size=(w, n.rt["size"][1]))
    root_x = v.get((eu.crc(""), "m_AnchoredPosition.x"), 0.0)
    loc = e.find("Local_SRT")
    loc.rt = dict(loc.rt, pos=(loc.rt["pos"][0] + root_x, loc.rt["pos"][1]))
    return e


def plate_layer(eff, keep=None, rects=None):
    """the effect tree on a TW x TH layer, its root at (TW / 2, plate_root_y())."""
    orig = ed.Renderer.render
    if keep is not None:
        def render(rr, rt, bg=None):
            inner = getattr(rr, "keep", None)

            def k(node, anc, kindn):
                pth = "/".join(getattr(n, "name", "") for n in tuple(anc) + (node,))
                return keep(pth) and (inner(node, anc, kindn) if inner is not None else True)
            rr.keep = k
            try:
                return orig(rr, rt, bg)
            finally:
                rr.keep = inner
        ed.Renderer.render = render
    try:
        r = gm.render(eff, (TW / S, TH / S), rects=rects)
    finally:
        ed.Renderer.render = orig
    img, found = (r if rects else (r, None))
    cv = gm.blank(TW, TH)
    dy = int(round(plate_root_y() - TH / 2.0))
    gm.over(cv, img, 0, dy)
    if rects:
        for k_, rc in found.items():
            found[k_] = (rc.x, rc.y + dy, rc.w, rc.h)
        return cv, found
    return cv


def ps_node(prefab, rel):
    return L().subtree(SA4, prefab).find(rel)


class TrailParams:
    """Eff_Sparkle01_ptcl as serialized (the clip overrides emission, rate, lifetime, speed, radius, gravity, tint)."""

    def __init__(self):
        ps = ps_node(TRAIL_PREFAB, TRAIL_PS).ps
        ini = ps["InitialModule"]
        self.life_min = ini["startLifetime"]["minScalar"]
        self.size = (ini["startSize"]["minScalar"], ini["startSize"]["scalar"])
        self.maxn = ini["maxNumParticles"]
        self.rate_dist = ps["EmissionModule"]["rateOverDistance"]["scalar"]
        cl = ps["ClampVelocityModule"]["magnitude"]
        self.clamp = cl["scalar"]
        self.clamp_curve = [(k["time"], k["value"]) for k in cl["maxCurve"]["m_Curve"]]
        g = ps_burst.Grad(ps["ColorModule"]["gradient"])
        self.grad_a, self.grad_b = g.maxg[1], g.ming[1]


def lerp_keys(keys, x):
    if x <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if x <= t1:
            return v0 + (v1 - v0) * (x - t0) / max(t1 - t0, 1e-9)
    return keys[-1][1]


def trail_path(clip):
    """Local_SRT's (x, y) over the clip's flight (frames 0..11), normalised to the clip's own end."""
    end = (clip_value(clip, 11 / 30.0, "Local_SRT", "m_AnchoredPosition.x", 0.0),
           clip_value(clip, 11 / 30.0, "Local_SRT", "m_AnchoredPosition.y", 0.0))
    out = []
    for f in range(12):
        x = clip_value(clip, f / 30.0, "Local_SRT", "m_AnchoredPosition.x", 0.0)
        y = clip_value(clip, f / 30.0, "Local_SRT", "m_AnchoredPosition.y", 0.0)
        out.append((x / end[0], y / end[1]))
    return out, end


def path_at(path, j):
    j = min(max(j, 0.0), 11.0)
    j0, j1 = int(j), min(11, int(j) + 1)
    return (path[j0][0] + (path[j1][0] - path[j0][0]) * (j - j0), path[j0][1] + (path[j1][1] - path[j0][1]) * (j - j0))


class Trail:
    """one trail's emitter and particles, top-screen px, y down."""

    def __init__(self, clip, path, s0, g, seed, prm):
        self.clip, self.path, self.s0, self.g, self.prm = clip, path, s0, g, prm
        self.rng = random.Random(seed)
        self.rank_rng = random.Random(seed + 1000)
        self.parts = []
        self.prev = self.emitter(0.0)
        self.prev_j = 0.0
        self.acc = 0.0

    def prop(self, f, name, default):
        return clip_value(self.clip, f / FPS, TRAIL_PS, name, default)

    def emitter(self, f):
        nx, ny = path_at(self.path, f)
        return (self.s0[0] + (self.g[0] - self.s0[0]) * nx, self.s0[1] + (self.g[1] - self.s0[1]) * ny)

    def step(self, f, dt):
        prm = self.prm
        on = self.prop(f, "?%08x" % ps_burst.PROP_EMIT_ON, 1.0) > 0.5
        rate = self.prop(f, "?%08x" % ps_burst.PROP_RATE, 5.0)
        life_max = self.prop(f, "?%08x" % ps_burst.PROP_LIFE, 0.75)
        speed_max = self.prop(f, "?%08x" % ps_burst.PROP_SPEED, 85.0)
        radius = self.prop(f, "?%08x" % ps_burst.PROP_RADIUS, 1.0)
        grav = self.prop(f, "?%08x" % PROP_GRAVITY, 1.0)
        e = self.emitter(f)
        j = min(f, 11.0)
        if on:
            dist_world = math.hypot(e[0] - self.prev[0], e[1] - self.prev[1]) / S / K
            self.acc += rate * dt + prm.rate_dist * dist_world
            n = int(self.acc)
            self.acc -= n
            for i in range(n):
                if len(self.parts) >= prm.maxn:
                    break
                u = (i + self.rng.random()) / max(n, 1)
                a = self.rng.uniform(0, 2 * math.pi)
                r = radius * S
                sp = self.rng.uniform(0.0, speed_max) * KV * S
                self.parts.append(dict(j=self.prev_j + (j - self.prev_j) * u, ox=r * math.cos(a), oy=-r * math.sin(a),
                                       vx=sp * math.cos(a), vy=-sp * math.sin(a), age=0.0,
                                       life=self.rng.uniform(prm.life_min, life_max),
                                       size=self.rng.uniform(*prm.size) * K * S, mix=self.rng.random(), grav=grav,
                                       rank=self.rank_rng.random()))
        self.prev, self.prev_j = e, j
        alive = []
        for p in self.parts:
            p["age"] += dt
            if p["age"] >= p["life"]:
                continue
            x = p["age"] / p["life"]
            p["vy"] += GRAVITY * p["grav"] * KV * S * dt
            lim = prm.clamp * lerp_keys(prm.clamp_curve, x) * KV * S
            m = math.hypot(p["vx"], p["vy"])
            if m > lim:
                p["vx"] *= lim / m
                p["vy"] *= lim / m
            p["ox"] += p["vx"] * dt
            p["oy"] += p["vy"] * dt
            alive.append(p)
        self.parts = alive

    def visible(self, f):
        """[(j, ox, oy, size px, alpha, rank)] drawn at frame f: Legacy Particles/Alpha Blended (the texture's own colour, twice its alpha), the clip's renderer tint over the colour-over-lifetime gradients."""
        tint = self.prop(f, "?%08x" % ps_burst.PROP_TINT_A, 1.0)
        out = []
        for p in self.parts:
            x = p["age"] / p["life"]
            a = (lerp_keys(self.prm.grad_a, x) * (1 - p["mix"]) + lerp_keys(self.prm.grad_b, x) * p["mix"]) * tint
            if a > 0.01:
                out.append((p["j"], p["ox"], p["oy"], p["size"], a, p["rank"]))
        return out


def sparkle_texture():
    """Eff_Sparkle03 (the trail's and the goal burst's texture), straight RGBA 0..1."""
    sim = ps_burst.load_system(L(), SA4, ps_node(TRAIL_PREFAB, TRAIL_PS))
    t = sim.texture.copy()
    a = t[..., 3:4]
    t[..., :3] = np.where(a > 0, t[..., :3] / np.maximum(a, 1e-9), 0.0)
    return t


def trail_tile(tex, size):
    """the trail's sparkle at a size: premultiplied RGBA, alpha twice the texture's (clamped: Eff_Sparkle03_ul_mat's 2 x _TintColor)."""
    from PIL import Image
    s = max(2, int(round(size)))
    im = Image.fromarray(np.round(np.clip(tex, 0, 1) * 255).astype(np.uint8), "RGBA").resize((s, s), Image.LANCZOS)
    a = np.asarray(im, np.float64) / 255.0
    out = np.zeros((s, s, 4))
    al = np.minimum(1.0, 2.0 * a[..., 3:4])
    out[..., :3] = a[..., :3] * al
    out[..., 3:4] = al
    return out


def simulate_trails(targets, last, seeds=None):
    """the trails of `targets` (box attributes, in their order: each TRAIL_STAGGER frames after the one before) for frames 0..last of the first trail's clip: {frame: [(target, [(x, y, size, alpha)])]}."""
    clip = ctrl_clips(SA4, TRAIL_CTRL)["on_zokusei04"]
    path, _end = trail_path(clip)
    prm = TrailParams()
    s0 = trail_start()
    trails = [Trail(clip, path, s0, goal_px(a), (seeds or {}).get(a, 11 + a), prm) for a in targets]
    out = {}
    for f in range(last + 1):
        for s in range(SUB):
            ft = f - 1 + (s + 1) / float(SUB)
            for k, tr in enumerate(trails):
                d = k * TRAIL_STAGGER
                if ft - d >= -1e-9:
                    tr.step(max(0.0, ft - d), 1.0 / (FPS * SUB))
        row = []
        for k, (a, tr) in enumerate(zip(targets, trails)):
            if f - k * TRAIL_STAGGER < 0:
                continue
            g = goal_px(a)
            pts = []
            for j, ox, oy, size, al, _rank in tr.visible(f - k * TRAIL_STAGGER):
                nx, ny = path_at(path, j)
                pts.append((s0[0] + (g[0] - s0[0]) * nx + ox, s0[1] + (g[1] - s0[1]) * ny + oy, size, al))
            row.append((a, pts))
        out[f] = row
    return out


class GoalBurst:
    """the goal effect's Eff_Sparkle02_ptcl, additive, around the goal (offsets in px)."""

    def __init__(self, clip, seed):
        node = ps_node(GOAL_PREFAB, GOAL_PS)
        ps = node.ps
        ini = ps["InitialModule"]
        self.rate = ps["EmissionModule"]["rateOverTime"]["scalar"]
        self.life = (ini["startLifetime"]["minScalar"], ini["startLifetime"]["scalar"])
        self.size = (ini["startSize"]["minScalar"], ini["startSize"]["scalar"])
        self.maxn = ini["maxNumParticles"]
        self.radius = ps["ShapeModule"]["radius"]["value"]
        self.size_curve = [(k["time"], k["value"]) for k in ps["SizeModule"]["curve"]["maxCurve"]["m_Curve"]]
        self.alpha = ps_burst.Grad(ps["ColorModule"]["gradient"]).maxg[1]
        self.clip, self.rng = clip, random.Random(seed)
        self.parts = []
        self.acc = 0.0

    def step(self, f, dt):
        on = clip_value(self.clip, f / FPS, GOAL_PS, "m_IsActive", 0.0) > 0.5 and \
            clip_value(self.clip, f / FPS, GOAL_PS, "?%08x" % ps_burst.PROP_EMIT_ON, 1.0) > 0.5
        if on:
            self.acc += self.rate * dt
            while self.acc >= 1.0 and len(self.parts) < self.maxn:
                self.acc -= 1.0
                a = self.rng.uniform(0, 2 * math.pi)
                self.parts.append(dict(x=self.radius * S * math.cos(a), y=-self.radius * S * math.sin(a), age=0.0,
                                       life=self.rng.uniform(*self.life), size=self.rng.uniform(*self.size) * S))
        for p in self.parts:
            p["age"] += dt
        self.parts = [p for p in self.parts if p["age"] < p["life"]]

    def visible(self, f):
        """[(dx, dy, size px, k)] added at frame f: the renderer's tint alpha, the Transform's scale."""
        c = clip_value(self.clip, f / FPS, GOAL_PS, "?%08x" % ps_burst.PROP_TINT_A, 0.0)
        sc = clip_value(self.clip, f / FPS, GOAL_PS, "scale", 1.0)
        out = []
        for p in self.parts:
            x = p["age"] / p["life"]
            a = lerp_keys(self.alpha, x) * c
            if a > 0.01:
                out.append((p["x"], p["y"], p["size"] * lerp_keys(self.size_curve, x) * sc, a))
        return out


def simulate_burst(last, seed=31):
    """the goal burst for frames 0..last of the goal clip: {frame: [(dx, dy, size, k)]} around the goal."""
    clip = ctrl_clips(SA4, GOAL_CTRL)["on_zokusei04"]
    b = GoalBurst(clip, seed)
    out = {}
    for f in range(last + 1):
        for s in range(SUB):
            ft = f - 1 + (s + 1) / float(SUB)
            if ft >= -1e-9:
                b.step(max(0.0, ft), 1.0 / (FPS * SUB))
        out[f] = b.visible(f)
    return out


def burst_tile(tex, size):
    """the burst's sparkle at a size (px): the texture's premultiplied colour, added (Eff_Sparkle03_ad_mat, 2 x _TintColor 0.5)."""
    from PIL import Image
    s = max(2, int(round(size)))
    im = Image.fromarray(np.round(np.clip(tex, 0, 1) * 255).astype(np.uint8), "RGBA").resize((s, s), Image.LANCZOS)
    a = np.asarray(im, np.float64) / 255.0
    return a[..., :3] * a[..., 3:4]


def effect_tree(name, clip, f):
    e = copy.deepcopy(L().subtree(SA4, name))
    ed.apply_clip(e, clip, min(f / 30.0, clip.length - 1e-4))
    e.active = True
    return e


def render_units(e, units):
    try:
        return gm.render(e, units)
    except ValueError:
        return gm.blank(int(round(units[0] * S)), int(round(units[1] * S)))


def goal_layer(clip, f, units=(600.0, 600.0)):
    """the goal effect's images (Sparkle_img, Circle_img) at frame f, centred on a canvas of `units`."""
    return render_units(effect_tree(GOAL_PREFAB, clip, f), units)


def max_parts(clip, f, glow, units=(900.0, 900.0)):
    """the MAX effect with only its Circle0*_SRT glows (glow, added) or only the rest (the caption), the SpriteRenderer ghosts left to max_ghosts."""
    e = effect_tree(MAX_PREFAB, clip, f)
    for p, n in e.walk():
        if p.endswith("_sprite"):
            n.active = False
        is_glow = "/Circle0" in p + "/"
        if p.endswith("_SRT") and "/Circle0" in p and not glow:
            n.active = False
        if glow and p.count("/") == 2 and not is_glow:
            n.active = False
    return render_units(e, units)


def max_ghosts(clip, f):
    """EffMax01/02_sprite: the MAX sprite again, growing to 1.25 / 1.5 and fading (the clip's SpriteRenderer scale / 100 and colour, x2 effect convention): [(image, scale)]."""
    out = []
    tf, sp = L().env.resolve(SA4, 0, 345)
    name = sp.read().name
    cap = L().subtree(SA4, MAX_PREFAB).find("Local_SRT/Caption01_SRT/Max_img").rt["size"]
    for node in ("EffMax01_sprite", "EffMax02_sprite"):
        path = "Local_SRT/Caption01_SRT/" + node
        k = clip_value(clip, f / 30.0, path, "scale", 100.0) / 100.0
        a = min(1.0, 2.0 * clip_value(clip, f / 30.0, path, "m_Color.a", 0.0))
        cap_k = clip_value(clip, f / 30.0, "Local_SRT/Caption01_SRT", "scale", 1.0)
        w, h = int(round(cap[0] * S * k * cap_k)), int(round(cap[1] * S * k * cap_k))
        if a > 0.01 and w > 0 and h > 0:
            out.append(gm.spr(name, w, h, 1.0) * a)
    return out

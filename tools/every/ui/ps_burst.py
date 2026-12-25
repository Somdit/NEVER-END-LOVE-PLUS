# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""A Unity Shuriken (ParticleSystem) simulator for EVERY's one-shot UI effects, 2D (the canvas plane), for baking per-frame particle lists."""
import math
import random

import numpy as np

CANVAS_WORLD_SCALE = 1.70

PROP_EMIT_ON, PROP_RATE, PROP_LIFE, PROP_SIZE, PROP_SPEED = 0x40ca81b5, 0xabdf1c6f, 0xb69dd5a2, 0xd8d8c9a7, 0x3f693c81
PROP_RADIUS, PROP_THICK, PROP_TINT_A = 0xfa0820a1, 0xf9727955, 0x7100f6c6


def _curve(keys, x):
    if not keys:
        return 1.0
    if x <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if x <= t1:
            return v0 + (v1 - v0) * (x - t0) / max(t1 - t0, 1e-6)
    return keys[-1][1]


class MinMax:
    """a MinMaxCurve: constant, curve (x scalar), random between two constants / curves."""

    def __init__(self, d):
        self.st = d.get("minMaxState", 0)
        self.s = d.get("scalar", 0.0)
        self.mn = d.get("minScalar", 0.0)
        self.maxc = [(k["time"], k["value"]) for k in d.get("maxCurve", {}).get("m_Curve", [])]
        self.minc = [(k["time"], k["value"]) for k in d.get("minCurve", {}).get("m_Curve", [])]

    def at(self, x=0.0, r=0.5):
        if self.st == 0:
            return self.s
        if self.st == 1:
            return self.s * _curve(self.maxc, x)
        if self.st == 2:
            return self.s * (_curve(self.minc, x) + (_curve(self.maxc, x) - _curve(self.minc, x)) * r)
        return self.mn + (self.s - self.mn) * r


class Grad:
    """a MinMaxGradient: colour, gradient, random between two colours / gradients."""

    def __init__(self, d):
        self.st = d.get("minMaxState", 0)

        def col(c):
            return (c["r"], c["g"], c["b"], c["a"])

        def grad(g):
            ck = [(g["ctime%d" % i] / 65535.0, (g["key%d" % i]["r"], g["key%d" % i]["g"], g["key%d" % i]["b"]))
                  for i in range(g["m_NumColorKeys"])]
            ak = [(g["atime%d" % i] / 65535.0, g["key%d" % i]["a"]) for i in range(g["m_NumAlphaKeys"])]
            return ck, ak
        self.maxc, self.minc = col(d["maxColor"]), col(d["minColor"])
        self.maxg, self.ming = grad(d["maxGradient"]), grad(d["minGradient"])

    @staticmethod
    def _g(g, x):
        ck, ak = g
        rgb = [_curve([(t, c[i]) for t, c in ck], x) for i in range(3)]
        return (rgb[0], rgb[1], rgb[2], _curve(ak, x))

    def at(self, x=0.0, r=0.5):
        if self.st == 0:
            return self.maxc
        if self.st == 1:
            return self._g(self.maxg, x)
        if self.st == 2:
            return tuple(a + (b - a) * r for a, b in zip(self.minc, self.maxc))
        a, b = self._g(self.ming, x), self._g(self.maxg, x)
        return tuple(p + (q - p) * r for p, q in zip(a, b))


class BurstSystem:
    def __init__(self, ps, psr, texture, tint, seed=11):
        self.rng = random.Random(seed)
        ini = ps["InitialModule"]
        self.duration = ps.get("lengthInSec", 1.0)
        self.looping = ps.get("looping", False)
        self.world = ps.get("moveWithTransform", 0) == 1
        self.life = MinMax(ini["startLifetime"])
        self.speed = MinMax(ini["startSpeed"])
        self.size = MinMax(ini["startSize"])
        self.color = Grad(ini["startColor"])
        self.maxn = ini.get("maxNumParticles", 1000)
        em = ps["EmissionModule"]
        self.emit_on = em.get("enabled", True)
        self.rate = MinMax(em["rateOverTime"])
        self.rate_dist = MinMax(em["rateOverDistance"])
        self.bursts = [dict(time=b["time"], count=MinMax(b["countCurve"]), cycles=b["cycleCount"],
                            interval=b["repeatInterval"]) for b in em.get("m_Bursts", [])[:em.get("m_BurstCount", 0)]]
        sh = ps["ShapeModule"]
        self.shape_on = sh.get("enabled", False)
        self.shape = sh.get("type", 0)
        self.radius = sh["radius"]["value"]
        self.thick = sh.get("radiusThickness", 1.0)
        self.arc_mode = sh["arc"]["mode"]
        self.arc = sh["arc"]["value"]
        self.shape_scale = sh["m_Scale"]["x"]
        self.rand_dir = sh.get("randomDirectionAmount", 0.0)
        self.sph_dir = sh.get("sphericalDirectionAmount", 0.0)
        self.rand_pos = sh.get("randomPositionAmount", 0.0)
        cl = ps["ClampVelocityModule"]
        self.clamp = MinMax(cl["magnitude"]) if cl.get("enabled") else None
        self.dampen = cl.get("dampen", 0.0)
        sz = ps["SizeModule"]
        self.size_life = MinMax(sz["curve"]) if sz.get("enabled") else None
        sbs = ps["SizeBySpeedModule"]
        self.size_speed = (MinMax(sbs["curve"]), sbs["range"]["x"], sbs["range"]["y"]) if sbs.get("enabled") else None
        co = ps["ColorModule"]
        self.col_life = Grad(co["gradient"]) if co.get("enabled") else None
        uv = ps["UVModule"]
        self.tiles = (uv["tilesX"], uv["tilesY"]) if uv.get("enabled") else (1, 1)
        self.fot = MinMax(uv["frameOverTime"]) if uv.get("enabled") else None
        self.texture = texture
        self.tint = tint
        self.parts = []

    def _spawn(self, ex, ey, esc, props, k, n):
        rng = self.rng
        r_life, r_size, r_col, r_spd, r_uv, r_cg = (rng.random() for _ in range(6))
        life = props.get(PROP_LIFE, None)
        life = life if life is not None else self.life.at(0, r_life)
        if life <= 0:
            return
        radius = props.get(PROP_RADIUS, self.radius) * self.shape_scale
        thick = props.get(PROP_THICK, self.thick)
        if self.arc_mode == 3 and n > 0:
            th = math.radians(self.arc) * k / n
        else:
            th = rng.random() * math.radians(self.arc)
        d = radius * (1.0 - thick * rng.random()) if self.shape_on else 0.0
        px, py = math.cos(th) * d, math.sin(th) * d
        if self.shape in (0, 1, 2, 3):
            z = rng.uniform(-1, 1)
            s = math.sqrt(max(0.0, 1 - z * z))
            dx, dy = math.cos(th) * s, math.sin(th) * s
            px, py = dx * d, dy * d
        elif self.shape in (4, 7, 8, 9):
            dx, dy = 0.0, 0.0
        else:
            dx, dy = math.cos(th), math.sin(th)
        if self.rand_dir > 0 or self.sph_dir > 0:
            amt = max(self.rand_dir, self.sph_dir)
            z = rng.uniform(-1, 1)
            a = rng.random() * 2 * math.pi
            s = math.sqrt(max(0.0, 1 - z * z))
            dx, dy = dx * (1 - amt) + math.cos(a) * s * amt, dy * (1 - amt) + math.sin(a) * s * amt
        if self.rand_pos:
            px += rng.uniform(-1, 1) * self.rand_pos * self.shape_scale
            py += rng.uniform(-1, 1) * self.rand_pos * self.shape_scale
        spd = props.get(PROP_SPEED, None)
        spd = spd if spd is not None else self.speed.at(0, r_spd)
        size = props.get(PROP_SIZE, None)
        size = size if size is not None else self.size.at(0, r_size)
        p = dict(age=0.0, life=life, x=px, y=py, vx=dx * spd, vy=dy * spd, size=size,
                 col=self.color.at(0, r_col), r_uv=r_uv, r_cg=r_cg, sc=esc)
        if self.world:
            p["x"], p["y"] = ex + px * esc, ey + py * esc
        self.parts.append(p)

    def run(self, frames, fps, emitter, props_at, start_frame):
        """per frame: [(x, y canvas units, size canvas units, (r, g, b, a), tile index)]."""
        out = []
        sub = 2
        dt = 1.0 / (fps * sub)
        t_sys = 0.0
        acc_t = acc_d = 0.0
        burst_done = [0] * len(self.bursts)
        last = None
        for f in range(frames):
            ex, ey, esc, active = emitter(f)
            props = props_at(f)
            if f >= start_frame and active:
                for s in range(sub):
                    t_sys += dt
                    emit = props.get(PROP_EMIT_ON, 1.0) > 0.5 and self.emit_on
                    if not self.looping and t_sys > self.duration:
                        emit = False
                    if emit:
                        for i, b in enumerate(self.bursts):
                            cyc = b["cycles"] or 10 ** 6
                            while burst_done[i] < cyc and t_sys >= b["time"] + burst_done[i] * b["interval"]:
                                n = int(round(b["count"].at(0, self.rng.random())))
                                for k in range(n):
                                    if len(self.parts) < self.maxn:
                                        self._spawn(ex, ey, esc, props, k, n)
                                burst_done[i] += 1
                        rate = props.get(PROP_RATE, None)
                        rate = rate if rate is not None else self.rate.at(t_sys / max(self.duration, 1e-6), 0.5)
                        acc_t += rate * dt
                        if last is not None and self.world:
                            dist = math.hypot(ex - last[0], ey - last[1]) / CANVAS_WORLD_SCALE
                            acc_d += dist * self.rate_dist.at(0, self.rng.random()) / sub
                        while acc_t >= 1.0:
                            acc_t -= 1.0
                            if len(self.parts) < self.maxn:
                                self._spawn(ex, ey, esc, props, 0, 0)
                        while acc_d >= 1.0:
                            acc_d -= 1.0
                            if len(self.parts) < self.maxn:
                                u = self.rng.random()
                                lx = last[0] + (ex - last[0]) * u
                                ly = last[1] + (ey - last[1]) * u
                                self._spawn(lx, ly, esc, props, 0, 0)
                    for p in self.parts:
                        p["age"] += dt
                        if self.clamp is not None:
                            lim = self.clamp.at(min(1.0, p["age"] / p["life"]), 0.5)
                            v = math.hypot(p["vx"], p["vy"])
                            if v > lim and v > 0:
                                k = 1.0 - self.dampen * (1.0 - lim / v) * min(1.0, dt * 30)
                                p["vx"] *= k
                                p["vy"] *= k
                        p["x"] += p["vx"] * dt
                        p["y"] += p["vy"] * dt
                    self.parts = [p for p in self.parts if p["age"] < p["life"]]
            last = (ex, ey)
            lst = []
            tint_a = props.get(PROP_TINT_A, 1.0)
            for p in self.parts:
                x = min(1.0, p["age"] / p["life"])
                size = p["size"]
                if self.size_life is not None:
                    size *= self.size_life.at(x)
                if self.size_speed is not None:
                    c, lo, hi = self.size_speed
                    v = math.hypot(p["vx"], p["vy"])
                    size *= c.at(min(1.0, max(0.0, (v - lo) / max(hi - lo, 1e-6))))
                col = p["col"]
                if self.col_life is not None:
                    g = self.col_life.at(x, p["r_cg"])
                    col = tuple(a * b for a, b in zip(col, g))
                rgb = [min(1.0, c * 2.0 * t) for c, t in zip(col[:3], self.tint[:3])]
                a = col[3] * 2.0 * self.tint[3] * tint_a
                ntile = self.tiles[0] * self.tiles[1]
                fr = self.fot.at(x, p["r_uv"]) if self.fot is not None else 0.0
                tile = min(ntile - 1, int(fr * ntile)) if ntile > 1 else 0
                if self.world:
                    cx, cy, cs = p["x"], p["y"], p["sc"]
                else:
                    cx, cy, cs = ex + p["x"] * esc, ey + p["y"] * esc, esc
                lst.append((cx, cy, size * cs, (rgb[0], rgb[1], rgb[2], min(1.0, a)), tile))
            out.append(lst)
        return out

    def tile_image(self, i):
        h, w = self.texture.shape[:2]
        tx, ty = self.tiles
        tw, th = w // tx, h // ty
        col, row = i % tx, i // tx
        return self.texture[row * th:(row + 1) * th, col * tw:(col + 1) * tw]


def load_system(loader, fn, node, seed=11):
    """a BurstSystem for a node with has_ps: its texture (premultiplied) and tint."""
    ps, psr = node.ps, node.psr
    mat = psr["m_Materials"][0]
    tf, mo = loader.env.resolve(fn, mat["m_FileID"], mat["m_PathID"])
    md = mo.read_typetree()
    cols = dict(md["m_SavedProperties"]["m_Colors"])
    t = cols.get("_TintColor", {"r": 0.5, "g": 0.5, "b": 0.5, "a": 0.5})
    tint = (t["r"], t["g"], t["b"], t["a"])
    tex = dict(md["m_SavedProperties"]["m_TexEnvs"])["_MainTex"]["m_Texture"]
    t2, to = loader.env.resolve(tf, tex["m_FileID"], tex["m_PathID"])
    im = np.asarray(to.read().image.convert("RGBA"), dtype=np.float64) / 255.0
    im[..., :3] *= im[..., 3:4]
    sim = BurstSystem(ps, psr, im, tint, seed)
    sim.tex_key = (t2, to.path_id)
    return sim

# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws the 今日は何の日 calendar overlay on the PC."""
import datetime
import os
import re
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "tools", "nlpp"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import tool_dirs
import local_paths
import bclim
import gen_today

OUT = os.path.join(local_paths.WP, "preview")
IMG = os.path.join(local_paths.WORK, "nlpp", "img", "d00")
TALKWIN = os.path.join(IMG, "05365_dat_talkwin_auto_i")
BG = os.path.join(IMG, "00001_bg_0000_00", "bg_0000_00.jpg")

L = gen_today.build()

TINTS = {"sun": (250, 51, 120), "sat": (5, 158, 255), "day": (48, 48, 48)}
EARLIER_ALPHA = 140
GAP = 2
RING_TINT = (L.ring_tint & 255, (L.ring_tint >> 8) & 255, (L.ring_tint >> 16) & 255)
TALKWIN_DEPTH = 90


def mul255(x, y):
    t = x * y + 128
    return (t + (t >> 8)) >> 8


E5 = lambda v: (v << 3) | (v >> 2)
E6 = lambda v: (v << 2) | (v >> 4)
Q5 = lambda c: (c * 31 + 127) // 255
Q6 = lambda c: (c * 63 + 127) // 255


def to565(rgb):
    r, g, b = rgb
    return E5(Q5(r)), E6(Q6(g)), E5(Q5(b))


class View:
    """today.cpp View: grip, native width, logical size."""

    def __init__(self, grip, top):
        self.grip = grip
        self.nw = 400 if top else 320
        book = grip in (0, 2)
        self.lw, self.lh = (240, self.nw) if book else (self.nw, 240)

    def native(self, u, v):
        g, nw = self.grip, self.nw
        if g == 0:
            return nw - 1 - v, u
        if g == 1:
            return u, v
        if g == 2:
            return v, 239 - u
        return nw - 1 - u, 239 - v

    def player(self, fb):
        """The native framebuffer turned the way the player holds the 3DS."""
        return {0: fb.transpose(Image.ROTATE_90), 1: fb, 2: fb.transpose(Image.ROTATE_270),
                3: fb.transpose(Image.ROTATE_180)}[self.grip]

    def to_native(self, logical):
        """Inverse of player(): an upright picture as framebuffer content."""
        return {0: logical.transpose(Image.ROTATE_270), 1: logical, 2: logical.transpose(Image.ROTATE_90),
                3: logical.transpose(Image.ROTATE_180)}[self.grip]


def blit(fb, view, clip, s, ax, ay, ga=255, tint=None, rgb565=False):
    """today.cpp Blit()/Put()/Over(): 1:1, premultiplied over, integer rounding."""
    if not ga:
        return
    u0, v0 = ax + s.x, ay + s.y
    dp = fb.load()
    for lv in range(max(v0, clip[2]), min(v0 + s.h, clip[3])):
        for lu in range(max(u0, clip[0]), min(u0 + s.w, clip[1])):
            p = s.px[lv - v0, lu - u0]
            if s.mask:
                a = int(p)
                if not a:
                    continue
                if ga != 255:
                    a = mul255(a, ga)
                r, g, b = (mul255(c, a) for c in tint)
            else:
                r, g, b, a = (int(c) for c in p)
                if not a:
                    continue
                if ga != 255:
                    a, r, g, b = mul255(a, ga), mul255(r, ga), mul255(g, ga), mul255(b, ga)
            if not a:
                continue
            x, y = view.native(lu, lv)
            ia = 255 - a
            out = (r + mul255(dp[x, y][0], ia), g + mul255(dp[x, y][1], ia), b + mul255(dp[x, y][2], ia))
            dp[x, y] = to565(out) if rgb565 else out


def place(grip, other=False, screen=None, anchor=0):
    book = grip in (0, 2)
    if screen is None:
        screen = 1 if book else 0
    if other:
        screen ^= 1
    view = View(grip, screen == 0)
    if other:
        top = (view.lh - L.band_h) // 2
    elif anchor == 0:
        top = view.lh - TALKWIN_DEPTH - GAP - L.band_h
    else:
        top = TALKWIN_DEPTH + GAP
    return screen, view, top


def draw(fb, view, top, f, month, day, played, rgb565=False):
    """today.cpp Draw() body."""
    ox, oy = view.lw // 2 - L.today_x, top
    clip = (max(0, ox), min(view.lw, ox + L.band_w), 0, view.lh)
    kw = dict(rgb565=rgb565)
    blit(fb, view, clip, L.tabs[month - 1], ox, oy + (L.tab_dy[f] if f < len(L.tab_dy) else 0), **kw)
    blit(fb, view, clip, L.obi, ox, oy, **kw)
    dx = L.row_dx[f] if f < len(L.row_dx) else 0
    ay = oy + L.today_y
    today = datetime.date(2026, month, day)
    for i in range(-12, 5):
        ax = ox + L.today_x + L.slot_dx * i + dx
        if ax < clip[0] - L.slot_dx or ax > clip[1] + L.slot_dx:
            continue
        blit(fb, view, clip, L.day_today if i == 0 else L.day_other, ax, ay, **kw)
        d = today + datetime.timedelta(days=i)
        wd = (d.weekday() + 1) % 7
        tint = TINTS["sun"] if wd == 0 else TINTS["sat"] if wd == 6 else TINTS["day"]
        blit(fb, view, clip, L.nums[d.day - 1], ax, ay, EARLIER_ALPHA if i < 0 else 255, tint, **kw)
    if f >= len(L.row_dx):
        t = f - len(L.row_dx)
        r = 0 if t == 0 else 1 + (t - 1) % (len(L.rings) - 1)
        blit(fb, view, clip, L.rings[r], ox + L.today_x, ay, L.ring_alpha[r], RING_TINT, **kw)
        for h in range(2):
            off = h - 2
            if -off not in played:
                continue
            ht = t - 4 * h
            if ht >= 0:
                hs = L.hearts[h]
                blit(fb, view, clip, hs[min(ht, len(hs) - 1)], ox + L.today_x + L.slot_dx * off, ay, **kw)


TEXI = {9: 8, 10: 9, 11: 6, 12: 10, 13: 11, 1: 0, 3: 3}
TALKWIN_HALF_WIDTH = 130


def talkwin_tex(name):
    """NLPP .tex (GPU tiled) + .texi.xml -> PIL RGBA, cropped to the art size."""
    base = os.path.join(TALKWIN, name)
    xml = open(base + ".texi.xml", encoding="utf-8").read()
    g = lambda k: int(re.search(r'Name="%s"><Value>(-?\d+)' % k, xml).group(1))
    w, h, fmt, ow, oh = g("w"), g("h"), TEXI[g("format")], g("ow"), g("oh")
    data = open(base + ".tex", "rb").read()
    if fmt in (10, 11):
        im = bclim.decode_etc(data, w, h, fmt == 11)
    else:
        step = bclim.FMT[fmt][1] // 8
        im = Image.new("RGBA", (w, h))
        px = im.load()
        p = 0
        for ty in range(h // 8):
            for tx in range(w // 8):
                for i in range(64):
                    x, y = bclim.morton(i)
                    px[tx * 8 + x, ty * 8 + y] = bclim.pixel(fmt, data, p)
                    p += step
    return im.crop((0, 0, ow, oh))


def message_window(lw, lh):
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    cap = talkwin_tex("dat_talkwin_base_00")
    mid = talkwin_tex("dat_talkwin_base_01")
    nx, ny = lw // 2 - TALKWIN_HALF_WIDTH, lh - TALKWIN_DEPTH

    def put(im, x, y):
        if x < 0:
            im = im.crop((-x, 0, im.width, im.height))
            x = 0
        layer.alpha_composite(im, (x, y))

    put(cap, nx, ny + 16)
    put(mid.resize((round(mid.width * 7.14), mid.height), Image.NEAREST), nx + 30, ny + 16)
    put(cap.transpose(Image.FLIP_LEFT_RIGHT), nx + 230, ny + 16)
    pl0, pl1 = talkwin_tex("dat_talkwin_n_pl_00"), talkwin_tex("dat_talkwin_n_pl_01")
    put(pl0.crop((0, 0, 20, 16)), nx + 8, ny)
    put(pl1.resize((84, 16), Image.NEAREST), nx + 28, ny)
    put(pl0.crop((0, 0, 20, 16)).transpose(Image.FLIP_LEFT_RIGHT), nx + 112, ny)
    return layer


def backdrop(view, screen, window_here):
    if screen == 0:
        bg = Image.open(BG).convert("RGB").transpose(Image.ROTATE_90)
        sc = max(view.lw / bg.width, view.lh / bg.height)
        bg = bg.resize((round(bg.width * sc), round(bg.height * sc)), Image.LANCZOS)
        x0, y0 = (bg.width - view.lw) // 2, (bg.height - view.lh) // 2
        im = bg.crop((x0, y0, x0 + view.lw, y0 + view.lh)).convert("RGBA")
    else:
        im = Image.new("RGBA", (view.lw, view.lh), (236, 228, 238, 255))
        d = ImageDraw.Draw(im)
        for y in range(0, view.lh, 16):
            d.line((0, y, view.lw, y), fill=(226, 216, 230, 255))
    if window_here:
        im.alpha_composite(message_window(view.lw, view.lh))
    return im.convert("RGB")


def render(grip, f, month, day, played, other=False, rgb565=False):
    """Both screens as the player sees them, plus the raw framebuffer and the player's view of the calendar's screen."""
    cal_screen, view, top = place(grip, other)
    win_screen = 1 if grip in (0, 2) else 0
    shots = {}
    native = None
    for screen in (0, 1):
        v = View(grip, screen == 0)
        upright = backdrop(v, screen, screen == win_screen)
        fb = v.to_native(upright)
        if rgb565 and screen == cal_screen:
            fb = fb.point(lambda c: c)
            px = fb.load()
            for y in range(fb.height):
                for x in range(fb.width):
                    px[x, y] = to565(px[x, y])
        if screen == cal_screen:
            draw(fb, view, top, f, month, day, played, rgb565)
            native = fb.copy()
        shots[screen] = v.player(fb)
    if grip in (0, 2):
        first, second = (shots[0], shots[1]) if grip == 0 else (shots[1], shots[0])
        im = Image.new("RGB", (first.width + second.width + 12, 400), (20, 20, 24))
        im.paste(first, (0, (400 - first.height) // 2))
        im.paste(second, (first.width + 12, (400 - second.height) // 2))
    else:
        im = Image.new("RGB", (400, 240 + 240 + 12), (20, 20, 24))
        top_s, bot_s = shots[0], shots[1]
        if grip == 3:
            top_s, bot_s = bot_s, top_s
        im.paste(top_s, ((400 - top_s.width) // 2, 0))
        im.paste(bot_s, ((400 - bot_s.width) // 2, 252))
    return im, native, shots[cal_screen], top


def crop(shot, top, margin=8):
    """The band and the top of the message window, from the player's view."""
    return shot.crop((0, max(0, top - margin), shot.width, min(shot.height, top + L.band_h + margin + 40)))


def sheet(ims, gap=8):
    out = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), max(i.height for i in ims)),
                    (0, 0, 0))
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def main(argv):
    nums = [a for a in argv if a.isdigit()]
    today = datetime.date.today()
    month, day = (int(nums[0]), int(nums[1])) if len(nums) >= 2 else (today.month, today.day)
    played = {0, 2, 5}
    if "--played" in argv:
        played = {int(k) for k in argv[argv.index("--played") + 1].split(",") if k}
    os.makedirs(OUT, exist_ok=True)
    frames = [0, 5, 9, 20, 41, 60]
    book = [render(0, f, month, day, played) for f in frames]
    big = book[-1][0]
    shot, top = book[-1][2], book[-1][3]
    c1 = crop(shot, top)
    c565 = crop(*[render(0, 60, month, day, played, rgb565=True)[i] for i in (2, 3)])
    outs = {
        "today_crop_1x.png": c1,
        "today_crop_3x.png": c1.resize((c1.width * 3, c1.height * 3), Image.NEAREST),
        "today_crop_565_3x.png": c565.resize((c565.width * 3, c565.height * 3), Image.NEAREST),
        "today_book.png": sheet([b[0] for b in book]),
        "today_native.png": sheet([b[1] for b in book]),
        "today_book_big.png": big.resize((big.width * 2, big.height * 2), Image.NEAREST),
        "today_book_right.png": render(2, 60, month, day, played)[0],
        "today_landscape.png": render(1, 60, month, day, played)[0],
        "today_other.png": render(0, 60, month, day, played, other=True)[0],
    }
    for name, im in outs.items():
        p = os.path.join(OUT, name)
        im.save(p)
        print(p, im.size)
    s, v, top = place(0)
    print("grip 0: %s screen, logical %dx%d, band %dx%d at y %d..%d, window from y %d; played %s"
          % ("bottom" if s else "top", v.lw, v.lh, L.band_w, L.band_h, top, top + L.band_h,
             v.lh - TALKWIN_DEPTH, sorted(played)))


if __name__ == "__main__":
    main(sys.argv[1:])

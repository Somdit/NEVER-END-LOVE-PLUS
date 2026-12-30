# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Page 2 of NLPP's real-time home menu."""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
from bclim import darc_files
from home_art import decode
import bclan_dump

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
CAPTURE = os.path.join(ROOT, 'docs', 'images', 'cards_menu_tab.png')
BOT_X = 248
SW, SH = 240, 320
OUT = os.path.join(local_paths.WORK, 'cards', 'home_page2_mock')
NLPP_IMG = os.path.join(local_paths.WORK, 'nlpp', 'img')
MYROOM_ARC = os.path.join(NLPP_IMG, 'd02', '05380_Myroom', 'Myroom.arc')
LOCAL_MATCHING_ARC = os.path.join(NLPP_IMG, 'd00', '05200_LocalMatching', 'LocalMatching.arc')
SCHEDULE_ARC = os.path.join(NLPP_IMG, 'd00', '05256_Schedule', 'Schedule.arc')
MEASURED = os.path.join(HERE, 'home_page2_measured.json')
BG_JPG = os.path.join(local_paths.WORK, 'nlpp', 'img', 'd00', '00001_bg_0000_00', 'bg_0020_20.jpg')

PIECES = [
    ('main_flame_RGBA4', 3, 'rgb', None),
    ('main_flame01_RGBA4', 3, 'rgb', None),
    ('main_icon_scdule_RGBA4_NEW', 1, 'rgb', None),
    ('main_icon_mail_RGBA4_NEW', 1, 'rgb', None),
    ('main_icon_tel_RGBA4_NEW', 1, 'rgb', None),
    ('main_tex_yotei_RGBA4_NEW', 1, 'ink', None),
    ('main_tex_mail_RGBA4_NEW', 1, 'ink', None),
    ('main_tex_tel_RGBA4_NEW', 1, 'ink', None),
    ('main_icon_plus_RGBA4_NEW', 3, 'ink', (0, 165)),
    ('main_icon_special_RGBA4', 2, 'cov', (150, 215)),
    ('main_icon_special_maru_1RGBA4', 2, 'rgb', (150, 215)),
    ('main_icon_love_RGBA4', 2, 'ink', (150, 215)),
    ('main_tex_love_RGBA4', 1, 'ink', None),
    ('main_tex_seisyunno1P_RGBA4_NEW', 1, 'ink', None),
    ('common_icon_calender_RGBA4', 1, 'rgb', None),
    ('common_icon_web_RGBA4', 1, 'rgb', None),
    ('common_icon_map_RGBA4', 1, 'rgb', None),
    ('common_icon_MYdata_RGBA4', 1, 'rgb', None),
    ('common_icon_option_RGBA4', 1, 'rgb', None),
    ('common_icon_game_RGBA4', 1, 'rgb', None),
    ('common_icon_album_RGBA4', 1, 'rgb', None),
    ('common_icon_save_RGBA4', 1, 'rgb', None),
    ('common_icon_new_RGBA4', 3, 'cov', (195, 222)),
]


def corr(a, k):
    """valid cross-correlation of a (H,W) with k (h,w) via FFT."""
    H, W = a.shape
    h, w = k.shape
    kk = np.zeros((H, W), np.float32)
    kk[:h, :w] = k[::-1, ::-1]
    r = np.fft.irfft2(np.fft.rfft2(a) * np.fft.rfft2(kk), (H, W))
    return r[h - 1:, w - 1:]


def ncc_map(img, pat):
    p = pat - pat.mean()
    p /= np.sqrt((p ** 2).sum()) + 1e-6
    h, w = pat.shape
    ones = np.ones((h, w), np.float32)
    num = corr(img, p)
    s1 = corr(img, ones)
    s2 = corr(img * img, ones)
    return num / np.sqrt(np.maximum(s2 - s1 * s1 / (h * w), 1e-3))


def ncc_find(img, pat):
    """best (x, y, ncc) of grey patch pat in grey img."""
    ncc = ncc_map(img, pat)
    y, x = np.unravel_index(np.argmax(ncc), ncc.shape)
    return int(x), int(y), float(ncc[y, x])


def masked_ssd(img, tex, thr=230):
    """per-position RMS error of the opaque pixels (alpha >= thr) of tex over img (RGB)."""
    m = (tex[:, :, 3] >= thr).astype(np.float32)
    n = m.sum()
    tot = None
    for c in range(3):
        t = tex[:, :, c]
        e = corr(img[:, :, c] ** 2, m) - 2 * corr(img[:, :, c], m * t) + (m * t * t).sum()
        tot = e if tot is None else tot + e
    return np.sqrt(np.maximum(tot, 0) / (3 * n)), int(n)


def wallpaper():
    """bg JPG rotated into the book grip, plus the bottom screen's window found by NCC."""
    return Image.open(BG_JPG).convert('RGB').rotate(90, expand=True)


def measure():
    cap = Image.open(CAPTURE).convert('RGB')
    bot = np.asarray(cap.crop((BOT_X, 0, BOT_X + SW, SH)), np.float32)
    wp = wallpaper()
    wpg = np.asarray(wp.convert('L'), np.float32)
    capg = np.asarray(cap.convert('L'), np.float32)
    lx, ly, ln = ncc_find(wpg, capg[0:320, BOT_X:BOT_X + 12])
    rx, ry, rn = ncc_find(wpg, capg[180:320, BOT_X + 222:BOT_X + 240])
    win = (lx, ly)
    assert (rx - 222, ry - 180) == win, ((rx - 222, ry - 180), win)
    a = np.asarray(wp.crop((lx, ly, lx + 12, ly + 320)), np.float32).reshape(-1, 3)
    b = bot[:, 0:12].reshape(-1, 3)
    gain = [float(np.polyfit(a[:, c], b[:, c], 1)[0]) for c in range(3)]
    off = [float(np.polyfit(a[:, c], b[:, c], 1)[1]) for c in range(3)]
    layout = {'capture': os.path.relpath(CAPTURE, ROOT).replace('\\', '/'),
              'wallpaper': {'jpg': 'work/' + os.path.relpath(BG_JPG, local_paths.WORK).replace('\\', '/'), 'rotate': 90,
                            'window': win, 'ncc_left': round(ln, 4), 'ncc_right': round(rn, 4),
                            'gain': [round(g, 3) for g in gain], 'offset': [round(o, 1) for o in off]},
              'pieces': []}
    bg = np.asarray(wp.crop((win[0], win[1], win[0] + SW, win[1] + SH)), np.float32) * np.array(gain) + np.array(off)
    cov = np.clip(np.abs(bot - bg).max(2) / 60.0, 0, 1)
    grey = np.asarray(Image.fromarray(bot.astype(np.uint8)).convert('L'), np.float32)
    for name, count, method, band in PIECES:
        tex = tex_img(name) * 255.0
        h, w = tex.shape[:2]
        y0, y1 = band if band else (0, SH)
        if method == 'rgb':
            score = -masked_ssd(bot[y0:y1], tex)[0]
        elif method == 'ink':
            score = ncc_map(grey[y0:y1], -tex[:, :, 3])
        else:
            score = ncc_map(cov[y0:y1], tex[:, :, 3] / 255.0)
        score = score.copy()
        for _ in range(count):
            y, x = np.unravel_index(np.argmax(score), score.shape)
            s = float(score[y, x])
            hit = {'tex': name, 'x': int(x), 'y': int(y + y0), 'w': w, 'h': h, 'method': method,
                   ('rms' if method == 'rgb' else 'ncc'): round(-s if method == 'rgb' else s, 3)}
            if method == 'ink':
                c = bot[y + y0:y + y0 + h, x:x + w][tex[:, :, 3] > 128].mean(0)
                hit['colour'] = [int(v) for v in c]
            layout['pieces'].append(hit)
            score[max(0, y - h // 2):y + h // 2 + 1, max(0, x - w // 2):x + w // 2 + 1] = -1e9
    k, ink = fit_kernel(layout, bot)
    layout['draw_kernel'] = {'k': [[float(v) for v in row] for row in k], 'ink': float(ink)}
    with open(MEASURED, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(layout, f, ensure_ascii=False, indent=1)
        f.write('\n')
    for p in layout['pieces']:
        print('%-32s x%4d y%4d %3dx%-3d %s %s' % (p['tex'], p['x'], p['y'], p['w'], p['h'], p['method'],
                                                  p.get('rms', p.get('ncc'))), p.get('colour', ''))
    print('wallpaper window', win, 'ncc', ln, rn, 'gain', gain, 'offset', off)


ROOT_LYT = 'main_lyt_right_0.bclyt'


def parse_bclyt(b):
    """panes of a CTR bclyt: name, kind, local translation, size, visibility, parent, texture (pic1 -> mat1 -> txl1)."""
    p = struct.unpack_from('<H', b, 6)[0]
    tex, mats, panes, stack, last = [], [], [], [], None
    while p < len(b):
        m = b[p:p + 4]
        sz = struct.unpack_from('<I', b, p + 4)[0]
        if m == b'txl1':
            for i in range(struct.unpack_from('<I', b, p + 8)[0]):
                s = p + 12 + struct.unpack_from('<I', b, p + 12 + 4 * i)[0]
                tex.append(b[s:b.find(b'\0', s)].decode())
        elif m == b'mat1':
            for i in range(struct.unpack_from('<I', b, p + 8)[0]):
                o = p + struct.unpack_from('<I', b, p + 12 + 4 * i)[0]
                flags = struct.unpack_from('<I', b, o + 48)[0]
                mats.append(tex[struct.unpack_from('<H', b, o + 52)[0]] if flags & 3 else None)
        elif m in (b'pan1', b'pic1', b'bnd1', b'txt1', b'wnd1', b'prt1'):
            name = b[p + 12:p + 28].split(b'\0')[0].decode()
            tx, ty = struct.unpack_from('<2f', b, p + 36)
            w, h = struct.unpack_from('<2f', b, p + 68)
            pane = {'name': name, 'kind': m.decode(), 't': (tx, ty), 'size': (w, h),
                    'visible': bool(b[p + 8] & 1), 'parent': stack[-1] if stack else None, 'tex': None}
            if m == b'pic1':
                mi = struct.unpack_from('<H', b, p + 0x4c + 16)[0]
                pane['tex'] = mats[mi] if mi < len(mats) else None
            panes.append(pane)
            last = len(panes) - 1
        elif m == b'pas1':
            stack.append(last)
        elif m == b'pae1':
            stack.pop()
        p += sz
    return panes


def abs_t(panes, i):
    x = y = 0.0
    while i is not None:
        x += panes[i]['t'][0]
        y += panes[i]['t'][1]
        i = panes[i]['parent']
    return x, y


def menu_layout():
    """every pic of the home menu placed in the book grip from NLPP's own layout: root slot panes (rotated -90) in main_lyt_right_0, each slot holding the part main_pts_<slot>."""
    files = dict(darc_files(open(MYROOM_ARC, 'rb').read()))
    root = parse_bclyt(files[ROOT_LYT])
    out = []
    for i, pn in enumerate(root):
        if not pn['name'].startswith('main_pos_') or pn['name'] == 'main_pos_app02_0':
            continue
        slot = pn['name'][len('main_pos_'):]
        part = 'main_pts_' + slot + '.bclyt'
        if part not in files:
            continue
        tx, ty = abs_t(root, i)
        U, V = 120 - ty, 160 - tx
        pp = parse_bclyt(files[part])
        for j, q in enumerate(pp):
            if q['kind'] not in ('pic1', 'bnd1'):
                continue
            lx, ly = abs_t(pp, j)
            w, h = q['size']
            cu, cv = U + lx, V - ly
            out.append({'slot': slot, 'pic': q['name'], 'kind': q['kind'],
                        'tex': q['tex'][:-6] if q['tex'] else None,
                        'x': int(round(cu - w / 2)), 'y': int(round(cv - h / 2)), 'w': int(w), 'h': int(h),
                        'visible': q['visible']})
        for j, q in enumerate(pp):
            if q['name'] == 'comn_nul_new_0':
                lx, ly = abs_t(pp, j)
                np_ = parse_bclyt(files['comn_pts_new_0.bclyt'])
                for k, r in enumerate(np_):
                    if r['kind'] == 'pic1':
                        ax, ay = abs_t(np_, k)
                        w, h = r['size']
                        cu, cv = U + lx + ax, V - ly - ay
                        out.append({'slot': slot, 'pic': 'new:' + r['name'], 'kind': 'pic1',
                                    'tex': r['tex'][:-6] if r['tex'] else None,
                                    'x': int(round(cu - w / 2)), 'y': int(round(cv - h / 2)),
                                    'w': int(w), 'h': int(h), 'visible': r['visible']})
    return out


CAPTURE_STATE = {
    'main_pic_btn00_0', 'main_pic_btn00_3', 'main_pic_btn00_4', 'main_pic_btn00_1', 'main_pic_btn00_2',
    'main_pic_btn01_0', 'main_pic_btn01_3', 'main_pic_btn01_4', 'main_pic_btn01_1', 'main_pic_btn01_2',
    'main_pic_btn02_0', 'main_pic_btn02_3', 'main_pic_btn02_4', 'main_pic_btn02_1', 'main_pic_btn02_2',
    'main_pic_btn03_0', 'main_pic_btn03_4', 'main_pic_btn03_6', 'main_pic_btn03_1',
    'main_pic_app01_0', 'main_pic_app01_4', 'main_pic_app01_6', 'main_pic_app01_2',
    'main_pic_btn04_0', 'main_pic_btn05_0', 'main_pic_btn06_0', 'main_pic_btn07_0',
    'main_pic_btn08_0', 'main_pic_btn09_0', 'main_pic_btn10_0', 'main_pic_btn11_0',
    ('new', 'btn04_0'), ('new', 'btn05_0'), ('new', 'btn07_0'),
}
SLIDE_FRAMES = 13
SHOW_FRAMES = (0, 2, 4, 7, 10, 13)


_ARCS, _TEXTURES = {}, {}


def arc_files(arc):
    """{name: bytes} of an NLPP darc."""
    if arc not in _ARCS:
        _ARCS[arc] = dict(darc_files(open(arc, 'rb').read()))
    return _ARCS[arc]


def tex_img(name, arc=MYROOM_ARC):
    """a texture of an NLPP darc, decoded from its bclim: straight RGBA floats 0..1."""
    if (arc, name) not in _TEXTURES:
        im, _ = decode(arc_files(arc)[name + '.bclim'])
        _TEXTURES[(arc, name)] = np.asarray(im.convert('RGBA'), np.float32) / 255.0
    return _TEXTURES[(arc, name)]


def over(dst, src, x, y, alpha=1.0, tint=None):
    """straight-alpha src over dst (H, W, 3 floats 0..1)."""
    h, w = src.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x0 >= x1 or y0 >= y1:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[..., 3:4] * alpha
    c = s[..., :3] if tint is None else np.broadcast_to(np.array(tint, np.float32), s[..., :3].shape)
    dst[y0:y1, x0:x1] = c * a + dst[y0:y1, x0:x1] * (1 - a)


def measured():
    with open(MEASURED, encoding='utf-8') as f:
        return json.load(f)


def wallpaper_bottom(layout=None):
    w = (layout or measured())['wallpaper']
    x, y = w['window']
    a = np.asarray(wallpaper().crop((x, y, x + SW, y + SH)), np.float32)
    a = a * np.array(w['gain']) + np.array(w['offset'])
    return np.clip(a / 255.0, 0, 1)


def page1_pics():
    out = []
    for r in menu_layout():
        if r['kind'] != 'pic1':
            continue
        key = ('new', r['slot']) if r['pic'].startswith('new:') else r['pic']
        if key in CAPTURE_STATE:
            out.append((r['tex'], r['x'], r['y']))
    return out


def touch_rects():
    """every bnd1 of NLPP's menu in the book view: [(x0, y0, x1, y1)] inclusive."""
    return [(r['x'], r['y'], r['x'] + r['w'] - 1, r['y'] + r['h'] - 1)
            for r in menu_layout() if r['kind'] == 'bnd1']


def ink_of(texname):
    for p in measured()['pieces']:
        if p['tex'] == texname and 'colour' in p:
            return np.array(p['colour'], np.float32) / 255.0
    raise KeyError(texname)


def nlpp_cyan():
    """NLPP's accent: the most saturated opaque texel of main_flame (its cyan shadow)."""
    t = tex_img('main_flame_RGBA4')
    c = t[t[..., 3] > 0.9][:, :3]
    return c[np.argmax(c.max(1) - c.min(1))]


EVERY_HOME = os.path.join(OUT, 'every_home')
HOME_JSON = os.path.join(EVERY_HOME, 'home.json')
HOME_REF = (750.0, 1334.0)
HOME_PX = 0.5
HOME_GROUPS = ['ButtonSchool', 'ButtonDate', 'ButtonLoveplus', 'UpperRightButtons', 'ButtonSms',
               'ButtonEvent', 'ButtonCard', 'ButtonGacha', 'ButtonShop', 'ButtonMenu',
               'HomeHeader', 'ButtonBgBase', 'ProfileImageArea', 'AssistUIMain']
HOME_ENTRIES = ['ButtonCard', 'ButtonGacha', 'ButtonShop', 'ButtonSchool']
EXTRA_SPRITES = ['btn_left', 'btn_right']
OTHER_ENTRIES = {'ButtonItemList': ('icon_menu_item', 'LABEL_ItemList_Toggle_Item')}


def every_home():
    """(py -3.7) EVERY's SceneHome (level5) as the client composes it, drawn by tools/every_date_ui.Renderer (the reference renderer of the date UI) at the portrait reference 750 x 1334, 0.5 px per unit -> every_home/scenehome.png."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import every_date_ui as ed
    import every_ui as eu
    L = ed.Loader()
    root = L.load('level5', 'SceneHome_SceneObject')[0]
    scene = root.find('SceneHome')
    s = HOME_PX
    W, H = int(HOME_REF[0] * s), int(HOME_REF[1] * s)
    for d in ('', 'sprites'):
        os.makedirs(os.path.join(EVERY_HOME, d), exist_ok=True)
    layers, groups, entries = {}, {}, {}
    for cname in ('Canvas', 'BackgroundCanvas'):
        c = scene.find(cname)
        c.rt = dict(c.rt, size=HOME_REF, scale=(1.0, 1.0), pos=(0.0, 0.0), amin=(0.5, 0.5), amax=(0.5, 0.5),
                    pivot=(0.5, 0.5))
        r = ed.Renderer(L, s, (W, H), (W / 2.0, 0.0), canvas_h=HOME_REF[1] / 2.0)
        layers[cname] = r.render(c)
        if cname != 'Canvas':
            continue
        contents = c.find('Contents')
        for n in contents.children:
            if n.name in HOME_GROUPS and id(n) in r.node_px:
                x0, y0, x1, y1 = r.node_px[id(n)]
                groups[n.name] = {'active': n.active, 'rect': [round(v / s, 1) for v in (x0, y0, x1, y1)]}
        for name in HOME_ENTRIES:
            grp = contents.find(name)
            pieces = []
            for p, n in grp.walk():
                if id(n) not in r.node_px:
                    continue
                x0, y0, x1, y1 = [v / s for v in r.node_px[id(n)]]
                d = {'path': p, 'rect': [round(v, 1) for v in (x0, y0, x1, y1)], 'active': n.active}
                if n.image and n.image.get('sprite_ref'):
                    im = n.image
                    spr = L.sprite(im['sprite_ref'])
                    spr[0].save(os.path.join(EVERY_HOME, 'sprites', spr[3] + '.png'))
                    d.update(sprite=spr[3], color=list(im['color']))
                if n.tmp and n.tmp.get('text'):
                    d['tmp'] = {'text': n.tmp['text'], 'size': n.tmp['size'], 'color': list(n.tmp['color'])}
                if 'sprite' in d or 'tmp' in d:
                    pieces.append(d)
            entries[name] = pieces
    for name in EXTRA_SPRITES:
        ref = eu.sprite_by_name(L.env, name)[0]
        L.sprite(ref)[0].save(os.path.join(EVERY_HOME, 'sprites', name + '.png'))
    for name, (sprite, key) in OTHER_ENTRIES.items():
        spr = L.sprite(eu.sprite_by_name(L.env, sprite)[0])
        spr[0].save(os.path.join(EVERY_HOME, 'sprites', spr[3] + '.png'))
        entries[name] = [
            {'path': name + '/ButtonImagePosition/Icon', 'active': True, 'sprite': spr[3], 'color': [1.0] * 4},
            {'path': name + '/Label', 'active': True, 'tmp': {'text': ed.loc(key), 'size': 0, 'color': [0.0, 0.0, 0.0, 1.0]}}]
    img, top = layers['BackgroundCanvas'], layers['Canvas']
    img = top + img * (1 - top[..., 3:4])
    rgb = np.clip(np.where(img[..., 3:4] > 1e-4, img[..., :3] / np.maximum(img[..., 3:4], 1e-4), 0), 0, 1)
    Image.fromarray((rgb * 255).astype(np.uint8), 'RGB').save(os.path.join(EVERY_HOME, 'scenehome.png'))
    json.dump({'source': 'level5 SceneHome (BackgroundCanvas + Canvas), every_date_ui.Renderer',
               'reference': HOME_REF, 'px_per_unit': s, 'groups': groups, 'entries': entries},
              open(HOME_JSON, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('wrote', EVERY_HOME, len(groups), 'groups', {k: len(v) for k, v in entries.items()})


def home_data():
    return json.load(open(HOME_JSON, encoding='utf-8'))


def every_png(name):
    return np.asarray(Image.open(os.path.join(EVERY_HOME, 'sprites', name + '.png')).convert('RGBA'),
                      np.float32) / 255.0


def fit(t, w, h):
    """a straight-alpha image resized to w x h (premultiplied Lanczos)."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    pm = t.copy()
    pm[..., :3] *= pm[..., 3:4]
    chans = [np.asarray(Image.fromarray(pm[..., c]).resize((w, h), Image.LANCZOS), np.float32) for c in range(4)]
    out = np.clip(np.stack(chans, -1), 0, 1)
    out[..., :3] = np.where(out[..., 3:4] > 1e-4, out[..., :3] / np.maximum(out[..., 3:4], 1e-4), 0)
    return np.clip(out, 0, 1)


def entry_piece(entry, suffix):
    """the piece of a SceneHome entry whose path ends with suffix."""
    for p in home_data()['entries'][entry]:
        if p['path'].endswith(suffix):
            return p
    raise KeyError((entry, suffix))


NLPP_DISABLED = 128 / 255.0
PAGE2 = [
    ('btn00_0', 'big', 'ButtonCard', 'ButtonImagePosition/Icon', True),
    ('btn01_0', 'big', 'ButtonSchool', 'ButtonImage_School_Set/btn_home_school_main', True),
    ('btn02_0', 'big', 'ButtonShop', 'ButtonImagePosition/Icon', True),
    ('btn03_0', 'small', 'ButtonGacha', 'ButtonImagePosition/Icon', True),
    ('app01_0', 'small', 'ButtonItemList', 'ButtonImagePosition/Icon', True),
]
NLPP_BIG_ICONS = [('btn00_0', 'main_pic_btn00_3', 'main_pic_btn00_1'),
                  ('btn01_0', 'main_pic_btn01_3', 'main_pic_btn01_2'),
                  ('btn02_0', 'main_pic_btn02_3', 'main_pic_btn02_1')]
NLPP_SMALL_ICONS = [('btn03_0', 'main_pic_btn03_4', 'main_pic_btn03_6'),
                    ('app01_0', 'main_pic_app01_4', 'main_pic_app01_6')]
NLPP_LABELS = {
    'main_tex_yotei_RGBA4_NEW': '予定入力', 'main_tex_mail_RGBA4_NEW': 'メール', 'main_tex_tel_RGBA4_NEW': '電話',
    'main_tex_sleep_RGBA4_NEW': '寝る', 'optn_tex_optionsound_RGBA4': 'サウンド設定',
    'optn_tex_optionskip_RGBA4': 'スキップモード', 'optn_tex_optionhyouji_RGBA4': '表示設定',
    'optn_tex_optionjikan_RGBA4': '時間設定', 'optn_tex_optionkabegami_RGBA4': '壁紙設定',
    'mcmn_tex_status_RGBA4': 'ステータス', 'mcmn_tex_item_RGBA4': 'アイテム一覧',
    'mcmn_tex_tutorial_RGBA4': 'チュートリアル', 'mcmn_tex_camera_RGBA4': 'マイカメラ',
    'game_text_kanfu_RGBA4': 'イーアルカンフー＋', 'map_text_townviewer_RGBA4': '街ビューアー',
    'main_tex_ryokouiku_RGBA4_NEW': '旅行に行く',
}
BIG_LABEL_BY_COUNT = {2: 'main_tex_tel_RGBA4_NEW', 3: 'main_tex_mail_RGBA4_NEW', 4: 'main_tex_yotei_RGBA4_NEW'}
FONT_DIR = os.path.join(local_paths.WORK, 'fonts')
FONT_FILES = {'NotoSansJP': os.path.join(FONT_DIR, 'noto_sans_jp', 'NotoSansJP-wght.ttf')}
FONT_CANDIDATES = ['NotoSansJP@%d' % w for w in range(400, 1000, 100)] + \
                  ['MPLUS1p-%s' % w for w in ('Regular', 'Medium', 'Bold', 'ExtraBold', 'Black')]
FONTS_JSON = os.path.join(OUT, 'fonts.json')


def label_of(entry):
    """the entry's own label text (its TMP Label / SchoolLabel, localized by every_date_ui)."""
    for p in home_data()['entries'][entry]:
        if 'tmp' in p and p['path'].endswith(('/Label', '/SchoolLabel')):
            return p['tmp']['text']
    raise KeyError(entry)


def glyph_centres(texname):
    """the glyph runs of an NLPP label (column runs of alpha > 40, a split kana merged when its gap is under 4 px) and their centres."""
    a = tex_img(texname)[..., 3] > 40 / 255.0
    cols = a.any(0)
    runs, s = [], None
    for x, c in enumerate(list(cols) + [False]):
        if c and s is None:
            s = x
        if not c and s is not None:
            if runs and s - runs[-1][1] < 4:
                runs[-1] = (runs[-1][0], x - 1)
            else:
                runs.append((s, x - 1))
            s = None
    return runs, [(r[0] + r[1]) / 2.0 for r in runs]


LINE_BOTTOM = 16


def line_bottom(t):
    """a label texture's baseline: the median bottom ink row of its full-height glyphs (runs at least 12 px tall; ー and small kana are left out)."""
    a = t[..., 3]
    bottoms = []
    for x0, x1 in glyph_runs(a, 1):
        ys = np.where(a[:, x0:x1 + 1].max(1) > 40 / 255.0)[0]
        if ys[-1] - ys[0] + 1 >= 12:
            bottoms.append(int(ys[-1]))
    return int(np.median(bottoms))


def nlpp_glyphs():
    out = {}
    for tex, text in NLPP_LABELS.items():
        t = tex_img(tex)
        runs, _ = glyph_centres(tex)
        if len(runs) != len(text) or t.shape[0] != 18:
            continue
        dy = LINE_BOTTOM - line_bottom(t)
        for ch, (a, b) in zip(text, runs):
            if ch in out:
                continue
            g = np.zeros((18, b - a + 1, 4), np.float32)
            src = t[:, a:b + 1]
            if dy >= 0:
                g[dy:] = src[:18 - dy]
            else:
                g[:dy] = src[-dy:]
            out[ch] = g
    return out


def load_font(name, px):
    """a FONT_CANDIDATES font at px (a variable font set to the named weight)."""
    from PIL import ImageFont
    family, _, wght = name.partition('@')
    if wght:
        f = ImageFont.truetype(FONT_FILES[family], px)
        f.set_variation_by_axes([int(wght)])
        return f
    return ImageFont.truetype(os.path.join(FONT_DIR, 'mplus1p', name + '.ttf'), px)


def font_glyph(name, ch, px, line=False):
    """alpha mask of one character cropped to its ink."""
    f = load_font(name, px)

    def draw(c):
        im = Image.new('L', (px * 3, px * 3), 0)
        ImageDraw.Draw(im).text((px, px // 2), c, fill=255, font=f)
        return np.asarray(im, np.float32) / 255.0
    a = draw(ch)
    ys, xs = np.where(a > 0.05)
    if not len(ys):
        return a[:1, :1]
    if not line:
        return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    ry = np.where(draw('国').max(1) > 0.05)[0]
    top = ry[0] - max(0, 17 - (ry[-1] - ry[0] + 1)) // 2
    return a[top:top + 18, xs.min():xs.max() + 1]


def mask_score(a, b):
    """overlap of two ink masks centred on a common canvas (soft IoU)."""
    h, w = max(a.shape[0], b.shape[0]) + 2, max(a.shape[1], b.shape[1]) + 2
    A, B = np.zeros((h, w)), np.zeros((h, w))
    A[(h - a.shape[0]) // 2:(h - a.shape[0]) // 2 + a.shape[0], (w - a.shape[1]) // 2:(w - a.shape[1]) // 2 + a.shape[1]] = a
    B[(h - b.shape[0]) // 2:(h - b.shape[0]) // 2 + b.shape[0], (w - b.shape[1]) // 2:(w - b.shape[1]) // 2 + b.shape[1]] = b
    return float(np.minimum(A, B).sum() / max(1e-6, np.maximum(A, B).sum()))


def fonts():
    """rank the candidate fonts against NLPP's own label glyphs: every glyph of nlpp_glyphs() vs the font's glyph, sizes 14..20 px, soft IoU of the centred ink masks (shape, size and stroke weight at once) -> fonts.json."""
    gl = nlpp_glyphs()
    res = []
    for name in FONT_CANDIDATES:
        for px in range(14, 21):
            sc = [mask_score(g[..., 3] * (g[..., 3] > 40 / 255.0), font_glyph(name, ch, px)) for ch, g in gl.items()]
            res.append({'font': name, 'px': px, 'score': round(float(np.mean(sc)), 4)})
    res.sort(key=lambda r: -r['score'])
    json.dump({'glyphs': ''.join(gl), 'ranking': res}, open(FONTS_JSON, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for r in res[:10]:
        print(r)


def best_font():
    r = json.load(open(FONTS_JSON, encoding='utf-8'))['ranking'][0]
    return r['font'], r['px'], r


_LABEL_FONT = []


def label_font():
    """the label font: best_font()'s family (the shape ranking) at the weight whose ink matches NLPP's glyphs (font ink / NLPP ink over nlpp_glyphs at best_font's px, closest to 1)."""
    if not _LABEL_FONT:
        font, px, _ = best_font()
        family = font.split('@')[0].split('-')[0]
        gl = nlpp_glyphs()
        ref = sum(float(g[..., 3].sum()) for g in gl.values())
        same = [f for f in FONT_CANDIDATES if f.split('@')[0].split('-')[0] == family]
        ratio = {f: sum(float(font_glyph(f, ch, px, line=True).sum()) for ch in gl) / ref for f in same}
        _LABEL_FONT.append((min(same, key=lambda f: abs(ratio[f] - 1.0)), px))
    return _LABEL_FONT[0]


GLYPH_SEARCH = os.path.join(OUT, 'glyph_search')
LABEL_TEX_RX = r'(tex|txt|text|moji|label|ttl)'


def label_ink(texname=None):
    """the texel colour of NLPP's label textures: flat (52, 52, 52) in every alpha band of main_tex_love / main_tex_yotei / main_tex_mail / ... (the anti-aliasing is alpha only, no outline)."""
    t = tex_img(texname or 'main_tex_yotei_RGBA4_NEW')
    return t[..., :3][t[..., 3] > 0.9].mean(0)


PAGE1_LABELS = (('btn00_0', 'main_pic_btn00_2'), ('btn01_0', 'main_pic_btn01_1'),
                ('btn02_0', 'main_pic_btn02_2'), ('btn03_0', 'main_pic_btn03_1'))


def draw_kernel():
    d = measured()['draw_kernel']
    return np.array(d['k'], np.float64), d['ink']


def fit_kernel(layout, bot):
    cap = bot.mean(2) / 255.0
    lay = {(r['slot'], r['pic']): r for r in menu_layout()}
    labels = set(p for _, p in PAGE1_LABELS)
    under = wallpaper_bottom(layout)
    for r in menu_layout():
        key = ('new', r['slot']) if r['pic'].startswith('new:') else r['pic']
        if r['kind'] == 'pic1' and key in CAPTURE_STATE and r['pic'] not in labels:
            over(under, tex_img(r['tex']), r['x'], r['y'])
    white = under.min(2) > 0.97
    X, Y = [], []
    for s, p in PAGE1_LABELS:
        r = lay[(s, p)]
        a = np.pad(tex_img(r['tex'])[..., 3], 2)
        for y in range(-1, r['h'] + 1):
            for x in range(-1, r['w'] + 1):
                sy, sx = r['y'] + y, r['x'] + x
                if white[sy - 1:sy + 2, sx - 1:sx + 2].all():
                    X.append(a[y + 1:y + 4, x + 1:x + 4].ravel())
                    Y.append(1.0 - cap[sy, sx])
    k = np.linalg.lstsq(np.array(X), np.array(Y), rcond=None)[0].reshape(3, 3)
    return k / k.sum(), 1.0 - k.sum()


def nlpp_spread(layer):
    """a premultiplied layer as NLPP's menu draws its textures (draw_kernel): every channel convolved with K, one pixel of margin kept by the caller's canvas."""
    k, _ = draw_kernel()
    p = np.pad(layer, ((1, 1), (1, 1), (0, 0)))
    out = np.zeros_like(layer)
    h, w = layer.shape[:2]
    for dy in range(3):
        for dx in range(3):
            out += k[dy, dx] * p[dy:dy + h, dx:dx + w]
    return out


def shown_rows(alpha, thr=0.5):
    """(top, bottom) rows of an alpha mask as NLPP shows it: after nlpp_spread, alpha >= thr (half ink, the edge the eye reads as the glyph's)."""
    a = np.zeros((alpha.shape[0] + 4, alpha.shape[1] + 4, 4), np.float32)
    a[2:-2, 2:-2, 3] = alpha
    ys = np.where((nlpp_spread(a)[..., 3] >= thr).any(1))[0]
    return int(ys[0]) - 2, int(ys[-1]) - 2


def glyph_runs(alpha, merge=1):
    """column runs of ink (alpha > 40/255)."""
    cols = (alpha > 40 / 255.0).any(0)
    runs, s = [], None
    for x, c in enumerate(list(cols) + [False]):
        if c and s is None:
            s = x
        if not c and s is not None:
            if runs and s - runs[-1][1] <= merge:
                runs[-1] = (runs[-1][0], x - 1)
            else:
                runs.append((s, x - 1))
            s = None
    return runs


def glyph_search():
    import csv
    import re
    sys.path.insert(0, HERE)
    need = sorted(set(''.join(label_of(e) for _, _, e, _, _ in PAGE2)) - set(nlpp_glyphs()))
    font, _, _ = best_font()
    rx = re.compile(LABEL_TEX_RX, re.I)
    img_dir = os.path.join(local_paths.WORK, 'nlpp', 'img')
    refs = {}
    cands = {ch: [] for ch in need}
    seen = set()
    for row in csv.DictReader(open(os.path.join(img_dir, 'index.tsv'), encoding='utf-8'), delimiter='\t'):
        if row['ext'] != 'darc':
            continue
        try:
            files = darc_files(open(os.path.join(img_dir, row['path']), 'rb').read())
        except Exception:
            continue
        for name, blob in files:
            if not name.endswith('.bclim') or not rx.search(name) or len(blob) <= 72 or (name, len(blob)) in seen:
                continue
            seen.add((name, len(blob)))
            try:
                im, _ = decode(blob)
            except Exception:
                continue
            a = np.asarray(im.convert('RGBA'), np.float32) / 255.0
            if not 12 <= a.shape[0] <= 24:
                continue
            op = a[..., 3] > 0.9
            if op.sum() < 20:
                continue
            c = a[..., :3][op].mean(0)
            if c.max() > 0.45 or c.max() - c.min() > 0.08:
                continue
            for x0, x1 in glyph_runs(a[..., 3]):
                g = a[:, x0:x1 + 1, 3]
                ys = np.where(g.max(1) > 40 / 255.0)[0]
                g = g[ys[0]:ys[-1] + 1]
                if g.shape[0] < 6 or g.shape[1] < 4:
                    continue
                for ch in need:
                    ref = refs.get((ch, g.shape[0]))
                    if ref is None:
                        best = None
                        for px in range(6, 32):
                            m = font_glyph(font, ch, px)
                            if best is None or abs(m.shape[0] - g.shape[0]) < abs(best.shape[0] - g.shape[0]):
                                best = m
                        ref = refs[(ch, g.shape[0])] = best
                    sc = mask_score(g, ref)
                    cands[ch].append((sc, row['record'], row['name'], name, x0, x1, a.shape[0]))
    os.makedirs(GLYPH_SEARCH, exist_ok=True)
    found = {}
    for ch in need:
        top = sorted(cands[ch], reverse=True)[:6]
        found[ch] = [{'score': round(t[0], 3), 'record': t[1], 'arc': t[2], 'texture': t[3], 'run': [t[4], t[5]],
                      'height': t[6]} for t in top]
    json.dump({'need': need, 'textures_scanned': len(seen), 'found': found},
              open(os.path.join(GLYPH_SEARCH, 'found.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('need', need, 'scanned', len(seen))
    for ch in need:
        print(ch, [(f['score'], f['texture'], f['run']) for f in found[ch][:3]])


def label_glyphs(text, small=False):
    gl = nlpp_glyphs()
    font, px = label_font()
    if small:
        px = int(round(px * glyph_height('main_tex_love_RGBA4') / 17.0))
    ink = label_ink()
    own = not small and all(ch in gl for ch in text)
    out = []
    for ch in text:
        if own:
            out.append((gl[ch], 'nlpp'))
        else:
            m = font_glyph(font, ch, px, line=True)
            g = np.zeros(m.shape + (4,), np.float32)
            g[..., :3] = ink
            g[..., 3] = m
            out.append((g, 'font'))
    return out


def glyph_height(texname):
    a = tex_img(texname)[..., 3] > 40 / 255.0
    ys = np.where(a.any(1))[0]
    return int(ys[-1] - ys[0] + 1)


def big_label(text):
    """an NLPP big label: glyphs justified with equal gaps over the span NLPP uses for that many glyphs (電話 2 -> 100 px wide, メール 3 -> 100, 予定入力 4 -> 98: first ink at x 0, last at the right edge, equal gaps: 予定入力 10/10/10, メール 27/27)."""
    gs = label_glyphs(text)
    tex = BIG_LABEL_BY_COUNT.get(len(text))
    W = tex_img(tex).shape[1] if tex else 100
    H = 18
    total = sum(g.shape[1] for g, _ in gs)
    gap = (W - total) / float(max(1, len(gs) - 1))
    img = np.zeros((H, W, 4), np.float32)
    x = 0.0
    for g, _ in gs:
        paste_rgba(img, g, int(round(x)), 0)
        x += g.shape[1] + gap
    return img, [s for _, s in gs], gap


def ink_rows_cols(a, thr=40 / 255.0):
    ys, xs = np.where(a > thr)
    return ys.min(), ys.max(), xs.min(), xs.max()


def font_run(font, text, px, gap):
    """alpha of a text set glyph by glyph in the font's line box, gap px between glyph boxes."""
    gs = [font_glyph(font, ch, px, line=True) for ch in text]
    w = sum(g.shape[1] for g in gs) + gap * (len(gs) - 1)
    out = np.zeros((max(g.shape[0] for g in gs), w), np.float32)
    x = 0
    for g in gs:
        out[:g.shape[0], x:x + g.shape[1]] = np.maximum(out[:g.shape[0], x:x + g.shape[1]], g)
        x += g.shape[1] + gap
    return out


def small_label_metrics():
    t = tex_img('main_tex_love_RGBA4')[..., 3]
    y0, y1, x0, x1 = ink_rows_cols(t)
    gap = int(round(float(np.median(love_gaps()))))
    font, _ = label_font()
    best = None
    for px in range(12, 22):
        r = font_run(font, 'ラブプラス', px, gap)
        ry0, ry1, rx0, rx1 = ink_rows_cols(r)
        d = abs((ry1 - ry0) - (y1 - y0))
        if best is None or d < best[0]:
            best = (d, px, (x1 - x0 + 1) / float(rx1 - rx0 + 1))
    _, px, squeeze = best
    r = font_run(font, 'ラブプラス', px, gap)
    ry0, ry1, rx0, rx1 = ink_rows_cols(r)
    c = r[ry0:ry1 + 1, rx0:rx1 + 1]
    sq = np.clip(np.asarray(Image.fromarray(c).resize((x1 - x0 + 1, c.shape[0]), Image.LANCZOS)), 0, 1)
    return {'ink': [int(x0), int(y0), int(x1), int(y1)], 'gap': gap, 'px': px, 'squeeze': round(squeeze, 3),
            'coverage_nlpp': round(float(t[y0:y1 + 1, x0:x1 + 1].mean()), 3),
            'coverage_font': round(float(sq.mean()), 3)}


SHORT_SMALL_TEX = 'main_tex_sp_RGBA4_NEW'


def short_small_metrics():
    t = tex_img(SHORT_SMALL_TEX)[..., 3]
    y0, y1, x0, x1 = ink_rows_cols(t)
    runs = glyph_runs(t, 1)
    ws = [r[1] - r[0] + 1 for r in runs]
    return {'span': [int(x0), int(x1)], 'ink_h': int(y1 - y0 + 1), 'bottom': int(y1),
            'glyph_w_over_h': round(float(np.median(ws)) / (y1 - y0 + 1), 2),
            'gaps': [b_[0] - a_[1] - 1 for a_, b_ in zip(runs, runs[1:])]}


SMALL_LABEL_H = 16
SMALL_CAP_KEEP = 1


def small_label(text, width, room=(0, 0)):
    """an NLPP small-pill label, all font glyphs."""
    font, _ = label_font()
    m = small_label_metrics()
    s = short_small_metrics()
    lt, lb = shown_rows(tex_img('main_tex_love_RGBA4')[..., 3])

    def shown_h(q):
        t, b = shown_rows(font_run(font, 'ラブプラス', q, 0))
        return b - t + 1
    px = min(range(8, 25), key=lambda q: (abs(shown_h(q) - (lb - lt + 1)), q))
    dy = lb - shown_rows(font_run(font, 'ラブプラス', px, 0))[1]
    W = room[0] + width + room[1]
    img = np.zeros((SMALL_LABEL_H, W, 4), np.float32)
    ink = label_ink()
    gs = [font_glyph(font, ch, px, line=True) for ch in text]
    span_w = s['span'][1] - s['span'][0] + 1
    tw = sum(g_.shape[1] for g_ in gs)
    gap = max(float(m['gap']), (span_w - tw) / float(max(1, len(gs) - 1)))
    line_w = tw + gap * (len(gs) - 1)
    if line_w > W:
        run = font_run(font, text, px, m['gap'])
        c = np.clip(np.asarray(Image.fromarray(run).resize((width, run.shape[0]), Image.LANCZOS)), 0, 1)
        g = np.zeros(c.shape + (4,), np.float32)
        g[..., :3] = ink
        g[..., 3] = c
        paste_rgba(img, g, room[0], dy)
        return img, ['font'] * len(text), m['gap']
    x = room[0] + (width - line_w) / 2.0
    x = min(max(x, 0.0), W - line_w)
    for g_ in gs:
        gl = np.zeros(g_.shape + (4,), np.float32)
        gl[..., :3] = ink
        gl[..., 3] = g_
        paste_rgba(img, gl, int(round(x)), dy)
        x += g_.shape[1] + gap
    return img, ['font'] * len(text), round(gap, 1)


def small_room(pill, ring, pane, y0):
    a = tex_img('main_icon_special_RGBA4')[..., 3]
    rows = a[max(0, y0 - pill['y']):max(0, y0 + SMALL_LABEL_H - pill['y'])]
    right = pill['x'] + min(int(np.where(r > 0.5)[0].max()) for r in rows if (r > 0.5).any())
    left = ring['x'] + ring['w']
    return max(0, pane['x'] - left), max(0, right - SMALL_CAP_KEEP - (pane['x'] + pane['w'] - 1))


def love_gaps():
    """the gaps between ラブプラス's glyph boxes (no merging: its kana are 1-2 px apart)."""
    a = tex_img('main_tex_love_RGBA4')[..., 3] > 40 / 255.0
    cols = a.any(0)
    runs, s = [], None
    for x, c in enumerate(list(cols) + [False]):
        if c and s is None:
            s = x
        if not c and s is not None:
            runs.append((s, x - 1))
            s = None
    return [b[0] - a_[1] - 1 for a_, b in zip(runs, runs[1:])]


def paste_rgba(dst, src, x, y):
    h, w = src.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x0 >= x1 or y0 >= y1:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[..., 3:4]
    dst[y0:y1, x0:x1, :3] = s[..., :3] * a + dst[y0:y1, x0:x1, :3] * (1 - a)
    dst[y0:y1, x0:x1, 3:4] = a + dst[y0:y1, x0:x1, 3:4] * (1 - a)


def ink_box(t, thr=0.5):
    ys, xs = np.where(t[..., 3] > thr)
    return xs.min(), ys.min(), xs.max(), ys.max()


def icon_metrics(pairs):
    """NLPP's icons in their rings on page 1: per icon the ink box (alpha > 0.5) relative to the ring's centre."""
    lay = {(r['slot'], r['pic']): r for r in menu_layout()}
    rows = []
    for slot, ring_pic, icon_pic in pairs:
        ring, icon = lay[(slot, ring_pic)], lay[(slot, icon_pic)]
        t = tex_img(icon['tex'])
        x0, y0, x1, y1 = ink_box(t)
        rcx, rcy = ring['x'] + ring['w'] / 2.0, ring['y'] + ring['h'] / 2.0
        icx, icy = icon['x'] + (x0 + x1 + 1) / 2.0, icon['y'] + (y0 + y1 + 1) / 2.0
        rows.append({'icon': icon['tex'], 'ink_w': int(x1 - x0 + 1), 'ink_h': int(y1 - y0 + 1),
                     'dx': round(icx - rcx, 1), 'dy': round(icy - rcy, 1), 'ring': ring['w']})
    side = float(np.mean([max(r['ink_w'], r['ink_h']) for r in rows]))
    return {'icons': rows, 'side': round(side, 1),
            'dx': round(float(np.mean([r['dx'] for r in rows])), 1),
            'dy': round(float(np.mean([r['dy'] for r in rows])), 1)}


def fit_icon(t, side):
    """an EVERY icon cut to its ink and scaled so its longer ink side is `side`."""
    t = t[slice(*(lambda b: (b[1], b[3] + 1))(ink_box(t, 0.02))), slice(*(lambda b: (b[0], b[2] + 1))(ink_box(t, 0.02)))]
    k = side / float(max(t.shape[:2]))
    return fit(t, t.shape[1] * k, t.shape[0] * k)


def press_state(slot):
    a = bclan_dump.parse(arc_files(MYROOM_ARC)['main_pts_%s_tag_act00.bclan' % slot])
    du = dv = 0.0
    tex = {}
    for pane, tags in a['entries']:
        for magic, target, _, keys in tags:
            if magic == 'CLPA' and target == 'transX' and keys[-1][1]:
                du = keys[-1][1]
            elif magic == 'CLPA' and target == 'transY' and keys[-1][1]:
                dv = -keys[-1][1]
            elif magic == 'CLTP':
                tex[pane] = a['textures'][int(keys[-1][1])][:-len('.bclim')]
    return int(round(du)), int(round(dv)), tex


class Page2:
    """page 2 on NLPP's own wallpaper in page 1's grid: PAGE2 says which slot holds which EVERY entry."""

    def __init__(self, every=None):
        self.every = every or every_png
        self.big = icon_metrics(NLPP_BIG_ICONS)
        self.small = icon_metrics(NLPP_SMALL_ICONS)
        self.lay = {(r['slot'], r['pic']): r for r in menu_layout()}

    def entry(self, slot, kind, entry, icon_piece, live, pressed=False):
        """one entry as its own premultiplied layer (SH x SW x 4) and its notes."""
        lay, n = self.lay, slot[:5]
        du, dv, ptex = press_state(slot) if pressed else (0, 0, {})
        text = label_of(entry)
        src = self.every(entry_piece(entry, icon_piece)['sprite'])
        layer = np.zeros((SH, SW, 4), np.float32)
        if kind == 'big':
            pill, ring, plus = (lay[(slot, 'main_pic_%s_%d' % (n, k))] for k in (0, 3, 4))
            paste_rgba(layer, tex_img('main_flame_RGBA4'), pill['x'] + du, pill['y'] + dv)
            paste_rgba(layer, tex_img(ptex.get('main_pic_%s_3' % n, 'main_flame01_RGBA4')), ring['x'] + du, ring['y'] + dv)
            paste_rgba(layer, tex_img('main_icon_plus_RGBA4_NEW'), plus['x'] + du, plus['y'] + dv)
            m = self.big
            lab_ref = lay[('btn00_0', 'main_pic_btn00_2')]
            lab_x = pill['x'] + lab_ref['x'] - lay[('btn00_0', 'main_pic_btn00_0')]['x']
            lab_y = pill['y'] + lab_ref['y'] - lay[('btn00_0', 'main_pic_btn00_0')]['y']
            lab, srcs, gap = big_label(text)
        else:
            pill, ring = lay[(slot, 'main_pic_%s_0' % n)], lay[(slot, 'main_pic_%s_4' % n)]
            paste_rgba(layer, tex_img('main_icon_special_RGBA4'), pill['x'] + du, pill['y'] + dv)
            paste_rgba(layer, tex_img(ptex.get('main_pic_%s_4' % n, 'main_icon_special_maru_1RGBA4')),
                       ring['x'] + du, ring['y'] + dv)
            m = self.small
            lab_ref = lay[(slot, 'main_pic_%s_1' % n)]
            lab_y = lab_ref['y'] + int(round((lab_ref['h'] - SMALL_LABEL_H) / 2.0))
            room = small_room(pill, ring, lab_ref, lab_y)
            lab, srcs, gap = small_label(text, lab_ref['w'], room)
            lab_x = lab_ref['x'] - room[0]
        if len(set(srcs)) != 1:
            raise ValueError('%s: label %s mixes glyph sources %s' % (entry, text, srcs))
        icon = fit_icon(src, m['side'])
        cx = ring['x'] + ring['w'] / 2.0 + m['dx']
        cy = ring['y'] + ring['h'] / 2.0 + m['dy']
        ix, iy = int(round(cx - icon.shape[1] / 2.0)), int(round(cy - icon.shape[0] / 2.0))
        paste_rgba(layer, icon, ix + du, iy + dv)
        paste_rgba(layer, lab, lab_x + du, lab_y + dv)
        layer = nlpp_spread(layer)
        if not live:
            layer[..., :3] *= NLPP_DISABLED
        bnd = lay[(slot, 'main_bou_%s' % slot)]
        notes = {'entry': entry, 'kind': kind, 'slot': slot, 'live': live,
                 'pill': [pill['x'], pill['y'], pill['w'], pill['h']],
                 'icon': [ix, iy, icon.shape[1], icon.shape[0]],
                 'label': [lab_x, lab_y, lab.shape[1], lab.shape[0]], 'glyphs': srcs, 'gap': round(gap, 1),
                 'touch': [bnd['x'], bnd['y'], bnd['w'], bnd['h']] if live else None}
        return layer, notes

    def draw(self, img, dx=0):
        """the entries over img (SH x SW x 3), moved by dx."""
        notes = []
        for e in PAGE2:
            layer, nt = self.entry(*e)
            over_premul(img, layer, dx)
            notes.append(nt)
        return notes


def over_premul(img, layer, dx=0):
    """a premultiplied layer of the screen's size over img (SH x SW x 3), moved by dx."""
    if dx:
        moved = np.zeros_like(layer)
        if abs(dx) < SW:
            if dx > 0:
                moved[:, dx:] = layer[:, :SW - dx]
            else:
                moved[:, :SW + dx] = layer[:, -dx:]
        layer = moved
    img[:] = layer[..., :3] + img * (1 - layer[..., 3:4])


def free_columns():
    """book x columns no NLPP touch box (bnd1) covers, as runs [(x0, x1)]."""
    used = np.zeros(SW, bool)
    for x0, y0, x1, y1 in touch_rects():
        used[max(0, x0):min(SW, x1 + 1)] = True
    runs, s = [], None
    for x in range(SW + 1):
        free = x < SW and not used[x]
        if free and s is None:
            s = x
        if not free and s is not None:
            runs.append((s, x - 1))
            s = None
    return runs


def ink_crop(t, thr=0.02):
    ys, xs = np.where(t[..., 3] > thr)
    return t[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def dot_pitch():
    """NLPP's page-dot pitch: the step between the Matching_Dot panes of its vertical dot row (LocalMatching.arc Pts_Maching_Dot_V: 8 px)."""
    pp = parse_bclyt(arc_files(LOCAL_MATCHING_ARC)['Pts_Maching_Dot_V.bclyt'])
    ys = sorted(p['t'][0] for p in pp if p['tex'] == 'Matching_Dot.bclim')
    steps = {round(b - a) for a, b in zip(ys, ys[1:])}
    assert len(steps) == 1, steps
    return steps.pop()


def min_touch_h():
    """the height of NLPP's smallest touch box on its home menu (the icon tiles' bnd1, 42 px)."""
    return min(y1 - y0 + 1 for _, y0, _, y1 in touch_rects())


class Flip:

    def __init__(self, every=None):
        every = every or every_png
        self.strip = [r for r in free_columns() if r[1] == SW - 1][0]
        self.w = self.strip[1] - self.strip[0] + 1
        self.cyan = nlpp_cyan()
        self.ink = label_ink()
        self.dot = ink_crop(tex_img('Matching_Dot', LOCAL_MATCHING_ARC), 0.25)
        r = every('btn_right')
        self.arrow_r = fit(r, self.w, self.w * r.shape[0] / r.shape[1])
        self.arrow_l = fit(every('btn_left'), self.w, self.w * r.shape[0] / r.shape[1])
        gap = dot_pitch() - self.dot.shape[0]
        stack_h = self.arrow_r.shape[0] + 2 * (gap + self.dot.shape[0])
        self.arrow_y = int(round((SH - stack_h) / 2.0))
        self.dot_x = int(round(self.strip[0] + (self.w - self.dot.shape[1]) / 2.0))
        y = self.arrow_y + self.arrow_r.shape[0] + gap
        self.dot_y = (y, y + dot_pitch())
        touch_h = max(stack_h, min_touch_h())
        arrow_y1 = self.arrow_y + self.arrow_r.shape[0]
        left = 1 + max(x1 for _x0, y0, x1, y1 in touch_rects() if y0 < arrow_y1 and y1 >= self.arrow_y)
        self.touch = (left, self.arrow_y - (touch_h - stack_h) // 2, SW - left, touch_h)

    def pieces(self, page):
        """[(name, image, x, y, tint)] in book px."""
        out = [('arrow', self.arrow_r if page == 1 else self.arrow_l, self.strip[0], self.arrow_y, None)]
        for k in range(2):
            out.append(('dot%d' % (k + 1), self.dot, self.dot_x, self.dot_y[k], self.cyan if k == page - 1 else self.ink))
        return out

    def draw(self, img, page):
        for name, a, x, y, tint in self.pieces(page):
            over(img, a, x, y, tint=tint)

    def rects(self, page=1):
        return [(n, x, y, x + a.shape[1] - 1, y + a.shape[0] - 1) for n, a, x, y, _ in self.pieces(page)]


def to_img(a):
    return Image.fromarray(np.clip(np.round(a * 255), 0, 255).astype(np.uint8), 'RGB')


def save(img, name):
    to_img(img).save(os.path.join(OUT, name))


def page1(img, dx):
    """page 1 over img as NLPP draws it (its textures spread by draw_kernel)."""
    layer = np.zeros((SH, SW, 4), np.float32)
    for tex, x, y in page1_pics():
        paste_rgba(layer, tex_img(tex), x, y)
    over_premul(img, nlpp_spread(layer), dx)


def reference_sheet():
    ref = Image.open(os.path.join(EVERY_HOME, 'scenehome.png')).convert('RGB')
    d = ImageDraw.Draw(ref)
    data = home_data()
    cols = [(230, 60, 60), (40, 160, 230), (240, 170, 30), (60, 190, 90), (170, 80, 220)]
    for i, (k, v) in enumerate(sorted(data['groups'].items(), key=lambda kv: kv[1]['rect'][1])):
        if k in ('ProfileImageArea', 'AssistUIMain'):
            continue
        x0, y0, x1, y1 = [c * HOME_PX for c in v['rect']]
        c = cols[i % len(cols)]
        d.rectangle([x0, y0, x1, y1], outline=c)
        d.text((max(0, x0) + 2, y0 + 1), k.replace('Button', ''), fill=c)
    return ref


def zoom_strip(pairs, zoom, pad=8, cap=14):
    """[(caption, RGB array crop)] side by side at zoom (nearest)."""
    ims = [(c, to_img(a).resize((a.shape[1] * zoom, a.shape[0] * zoom), Image.NEAREST)) for c, a in pairs]
    W = pad + sum(im.width + pad for _, im in ims)
    H = pad + cap + max(im.height for _, im in ims) + pad
    sh = Image.new('RGB', (W, H), (36, 36, 44))
    dr = ImageDraw.Draw(sh)
    x = pad
    for c, im in ims:
        dr.text((x, pad), c, fill=(230, 230, 120))
        sh.paste(im, (x, pad + cap))
        x += im.width + pad
    return sh


def stack(sheets, pad=8):
    W = max(s.width for s in sheets)
    sh = Image.new('RGB', (W, sum(s.height for s in sheets)), (36, 36, 44))
    y = 0
    for s in sheets:
        sh.paste(s, (0, y))
        y += s.height
    return sh


def render():
    wall = wallpaper_bottom()
    cap = np.asarray(Image.open(CAPTURE).convert('RGB').crop((BOT_X, 0, BOT_X + SW, SH)), np.float32) / 255.0
    rb = wall.copy()
    page1(rb, 0)
    save(rb, 'v_page1_rebuilt.png')
    mask = np.ones((SH, SW), bool)
    mask[112:172, 221:240] = False
    rms = float(np.sqrt(((rb - cap)[mask] ** 2).mean()) * 255)
    save(np.clip(np.abs(rb - cap) * 4, 0, 1), 'v_page1_diff_x4.png')
    print('page 1 rebuilt vs capture: rms %.2f (0..255)' % rms)
    p2 = Page2()
    fl = Flip()
    p1 = wall.copy()
    page1(p1, 0)
    fl.draw(p1, 1)
    save(p1, 'a_page1.png')
    pg2 = wall.copy()
    notes = p2.draw(pg2)
    fl.draw(pg2, 2)
    save(pg2, 'c_page2.png')
    frames = {}
    for f in SHOW_FRAMES:
        dx = -int(round(SW * f / SLIDE_FRAMES))
        img = wall.copy()
        page1(img, dx)
        p2.draw(img, dx + SW)
        fl.draw(img, 1 if f * 2 < SLIDE_FRAMES else 2)
        frames['b_slide_f%02d' % f] = img
        save(img, 'b_slide_f%02d.png' % f)

    lay = {(r['slot'], r['pic']): r for r in menu_layout()}

    def cut(img, r, padx=2, pady=2):
        return img[max(0, r['y'] - pady):r['y'] + r['h'] + pady, max(0, r['x'] - padx):r['x'] + r['w'] + padx]
    p1_labels = [('page 1 %s' % n, cut(p1, lay[(s, p)])) for n, s, p in
                 [('yotei (4)', 'btn00_0', 'main_pic_btn00_2'), ('mail (3)', 'btn01_0', 'main_pic_btn01_1'),
                  ('tel (2)', 'btn02_0', 'main_pic_btn02_2'), ('loveplus (small)', 'btn03_0', 'main_pic_btn03_1')]]
    p2_labels = []
    for nt in notes:
        x, y, w, h = nt['label']
        r = {'x': x, 'y': y, 'w': w, 'h': h}
        src = ''.join('N' if s == 'nlpp' else 'f' for s in nt['glyphs'])
        p2_labels.append(('page 2 %s [%s] gap %s' % (nt['entry'].replace('Button', ''), src, nt['gap']), cut(pg2, r)))
    lab_sheet = stack([zoom_strip(p1_labels, 3), zoom_strip(p2_labels, 3)])
    lab_sheet.save(os.path.join(OUT, 'f_labels_3x.png'))
    pr = lay[('btn03_0', 'main_pic_btn03_0')]
    zoom_strip([('page 1 btn03 (loveplus)', cut(p1, pr, 3, 3)), ('page 2 btn03 (gacha)', cut(pg2, pr, 3, 3))],
               3).save(os.path.join(OUT, 'h_small_pill_3x.png'))
    rings1 = [('page 1 %s' % s, cut(p1, lay[(s, rp)], 2, 2)) for s, rp, _ in NLPP_BIG_ICONS + NLPP_SMALL_ICONS]
    rings2 = []
    for nt in notes:
        n = nt['slot'][:5]
        rp = 'main_pic_%s_3' % n if nt['kind'] == 'big' else 'main_pic_%s_4' % n
        rings2.append(('page 2 %s' % nt['entry'].replace('Button', ''), cut(pg2, lay[(nt['slot'], rp)], 2, 2)))
    stack([zoom_strip(rings1, 3), zoom_strip(rings2, 3)]).save(os.path.join(OUT, 'g_icons_3x.png'))

    ref = reference_sheet()
    pad, cap_h = 10, 16
    two = [to_img(p1).resize((2 * SW, 2 * SH), Image.NEAREST), to_img(pg2).resize((2 * SW, 2 * SH), Image.NEAREST)]
    W = max(pad + ref.width + pad + 2 * (2 * SW + pad), pad + len(frames) * (SW + pad))
    H = pad + cap_h + max(ref.height, 2 * SH) + pad + cap_h + SH + pad
    sh = Image.new('RGB', (W, H), (36, 36, 44))
    dr = ImageDraw.Draw(sh)
    dr.text((pad, pad), 'EVERY SceneHome (level5) as composed, 0.5 px/unit', fill=(230, 230, 120))
    sh.paste(ref, (pad, pad + cap_h))
    for i, (im, lab) in enumerate(zip(two, ['page 1 (NLPP), flip A, 2x', 'page 2 (NLPP grid, EVERY entries), 2x'])):
        x = pad + ref.width + pad + i * (2 * SW + pad)
        dr.text((x, pad), lab, fill=(230, 230, 120))
        sh.paste(im, (x, pad + cap_h))
    y2 = pad + cap_h + max(ref.height, 2 * SH) + pad
    for i, (k, v) in enumerate(frames.items()):
        x = pad + i * (SW + pad)
        dr.text((x, y2), '%s dx %d' % (k, -int(round(SW * int(k[-2:]) / SLIDE_FRAMES))), fill=(230, 230, 120))
        sh.paste(to_img(v), (x, y2 + cap_h))
    sh.save(os.path.join(OUT, 'd_contact_sheet.png'))

    info = {'page1_rms': round(rms, 2), 'free_columns': free_columns(), 'touch_rects': touch_rects(),
            'flip_A': fl.rects(), 'font': best_font()[2], 'label_font': label_font(), 'draw_kernel': draw_kernel()[0].round(3).tolist(), 'love_gaps': love_gaps(),
            'small_label': small_label_metrics(), 'short_small_label': short_small_metrics(),
            'icon_metrics_big': p2.big, 'icon_metrics_small': p2.small, 'page2': notes,
            'every_groups': home_data()['groups'],
            'slide_dx': {f: -int(round(SW * f / SLIDE_FRAMES)) for f in SHOW_FRAMES}}
    info = json.loads(json.dumps(info, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
    json.dump(info, open(os.path.join(OUT, 'render_info.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: info[k] for k in ('font', 'icon_metrics_big', 'icon_metrics_small', 'page2')}, ensure_ascii=False))


if __name__ == '__main__':
    {'measure': measure, 'every_home': every_home, 'fonts': fonts, 'glyphs': glyph_search, 'render': render}[sys.argv[1]]()

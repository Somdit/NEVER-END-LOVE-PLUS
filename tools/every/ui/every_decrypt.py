# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's whole-file 'encrypted' OBB bundles, decrypted and inventoried, plus the UI localization table and the TextMesh Pro font of the player data."""
import base64
import collections
import hashlib
import io
import json
import logging
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import lpe

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WORK = local_paths.WORK
OUT = os.path.join(WORK, 'every_decrypted')
BINDATA = os.path.join(WORK, 'bindata')

LOC_FILES = {
    'LocalizationText': '3cf686f32b5ba5c4fa702bdf03b3e2fa',
    'LocalizationText_0_key': 'c28d787cf8338e747b80134b314386e8',
    'LocalizationText_1_ja': 'acc63eaead6768c4c87195f89756f1ef',
    'LocalizationText_2_en': '361931fa84320a34eace9155f6dde1a5',
}
FONT_FILE = 'd9eb774c41e923648bd9be61831296a2'

DATE_KEY = re.compile(r'^(LABEL|TEXT|BUTTON)_(Date(?!TimeFormat)|Skinship_|FilterItem_Date|FilterGroup_Date'
                      r'|HomeActionOpen_Dialog_\w*(Date|Skinship))')


def obb_name(name):
    d = hashlib.md5(name.split('/', 1)[-1].encode('utf-8')).digest()
    return base64.urlsafe_b64encode(d).decode().rstrip('=') + '.unity3d'


def quiet_load(src):
    import UnityPy
    old = sys.stdout
    sys.stdout = io.StringIO()
    try:
        return UnityPy.load(src)
    finally:
        sys.stdout = old


def describe(env):
    """(logical bundle name, [object records]) of a loaded bundle."""
    name, objs = None, []
    for ob in env.objects:
        t = ob.type.name
        if t == 'AssetBundle':
            name = ob.read().m_Name
            continue
        rec = {'type': t, 'path_id': ob.path_id}
        try:
            d = ob.read()
            rec['name'] = getattr(d, 'm_Name', None) or getattr(d, 'name', None)
            if t == 'Texture2D':
                rec.update(w=d.m_Width, h=d.m_Height, fmt=d.m_TextureFormat.name)
            elif t == 'Sprite':
                r = d.m_Rect
                rec.update(w=int(r.width), h=int(r.height))
            elif t == 'AudioClip':
                rec.update(length=round(d.m_Length, 3))
        except Exception as e:
            rec['error'] = str(e)[:80]
        objs.append(rec)
    return name, objs


def export_png(env, group):
    """write every Texture2D and Sprite of a bundle as PNG under png/<group>/."""
    d = os.path.join(OUT, 'png', group)
    os.makedirs(d, exist_ok=True)
    n = 0
    for ob in env.objects:
        if ob.type.name not in ('Texture2D', 'Sprite'):
            continue
        o = ob.read()
        nm = re.sub(r'[\\/:*?"<>|]', '_', o.m_Name)
        p = os.path.join(d, nm + ('.png' if ob.type.name == 'Texture2D' else '.sprite.png'))
        if os.path.exists(p):
            continue
        try:
            o.image.save(p)
            n += 1
        except Exception as e:
            print('  png failed', group, nm, str(e)[:60])
    return n


def bundles(png=False):
    z = lpe.obbs()
    os.makedirs(os.path.join(OUT, 'bundles'), exist_ok=True)
    os.makedirs(os.path.join(OUT, 'lists'), exist_ok=True)
    inv = {'bundles': [], 'lists': []}
    t0 = time.time()
    nbytes = 0
    for obb, zf in z.items():
        for info in zf.infolist():
            f = info.filename
            if not (f.startswith('assets/AssetBundles/') and f.endswith('.unity3d')):
                continue
            with zf.open(info) as fh:
                head = fh.read(8)
            if head.startswith(b'UnityFS'):
                continue
            data = zf.open(info).read()
            rel = f[len('assets/AssetBundles/'):]
            plain = lpe.xor(data)
            if plain.startswith(b'UnityFS'):
                env = quiet_load(plain)
                name, objs = describe(env)
                if not name:
                    raise RuntimeError('no AssetBundle object in ' + rel)
                if obb_name(name) != os.path.basename(f):
                    print('  name hash mismatch', rel, name)
                p = os.path.join(OUT, 'bundles', name)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, 'wb') as o:
                    o.write(plain)
                nbytes += len(plain)
                inv['bundles'].append({'obb': obb, 'file': rel, 'name': name, 'size': len(data),
                                       'objects': objs})
                if png:
                    export_png(env, os.path.dirname(name) or 'root')
            else:
                txt = data.decode('utf-8')
                lines = [ln for ln in txt.split('\r\n') if ln]
                out = rel.replace('/', '__')[:-len('.unity3d')] + '.txt'
                with open(os.path.join(OUT, 'lists', out), 'w', encoding='utf-8', newline='') as o:
                    o.write(txt)
                inv['lists'].append({'obb': obb, 'file': rel, 'entries': len(lines),
                                     'format': 'deps' if ',' in lines[0] else 'sha256'})
    bad = 0
    for b in inv['bundles']:
        env = quiet_load(os.path.join(OUT, 'bundles', b['name']))
        n = sum(1 for ob in env.objects if ob.type.name != 'AssetBundle')
        if n != len(b['objects']):
            bad += 1
            print('  verify failed', b['name'])
    inv['verified'] = len(inv['bundles']) - bad
    with open(os.path.join(OUT, 'inventory.json'), 'w', encoding='utf-8') as o:
        json.dump(inv, o, ensure_ascii=False, indent=1)
    print('decrypted %d bundles (%.1f MB), %d plain-text lists, verified %d, %.0fs'
          % (len(inv['bundles']), nbytes / 1e6, len(inv['lists']), inv['verified'], time.time() - t0))
    summary(inv)
    return inv


def summary(inv):
    groups = collections.OrderedDict()
    for b in sorted(inv['bundles'], key=lambda b: b['name']):
        g = os.path.dirname(b['name'])
        s = groups.setdefault(g, {'bundles': 0, 'bytes': 0, 'types': collections.Counter(), 'sizes': collections.Counter()})
        s['bundles'] += 1
        s['bytes'] += b['size']
        for o in b['objects']:
            s['types'][o['type']] += 1
            if o['type'] == 'Texture2D':
                s['sizes']['%dx%d %s' % (o['w'], o['h'], o['fmt'])] += 1
    for g, s in groups.items():
        print('  %-24s %4d bundles %6.1f MB  %s  %s' % (g, s['bundles'], s['bytes'] / 1e6, dict(s['types']),
                                                     ', '.join('%s x%d' % kv for kv in s['sizes'].most_common(3))))


def _str(raw, o):
    n = struct.unpack_from('<i', raw, o)[0]
    s = raw[o + 4:o + 4 + n].decode('utf-8')
    return s, (o + 4 + n + 3) & ~3


def string_list_mb(raw):
    """(m_Name, list) of an Entity_LocalizationText: MonoBehaviour header (GameObject PPtr, m_Enabled, m_Script PPtr = 28 bytes), m_Name, then List<string> list."""
    name, o = _str(raw, 28)
    cnt = struct.unpack_from('<i', raw, o)[0]
    o += 4
    out = []
    for _ in range(cnt):
        s, o = _str(raw, o)
        out.append(s)
    if o != len(raw):
        raise ValueError('%s: %d trailing bytes' % (name, len(raw) - o))
    return name, out


def localization():
    lists = {}
    for want, fn in LOC_FILES.items():
        env = quiet_load(os.path.join(BINDATA, fn))
        for ob in env.objects:
            if ob.type.name == 'MonoBehaviour':
                name, lst = string_list_mb(ob.get_raw_data())
                assert name == want, (name, want)
                lists[name] = lst
    keys = lists['LocalizationText_0_key']
    ja, en = lists['LocalizationText_1_ja'], lists['LocalizationText_2_en']
    assert len(keys) == len(ja) == len(en)
    os.makedirs(OUT, exist_ok=True)
    loc = collections.OrderedDict(zip(keys, ja))
    with open(os.path.join(OUT, 'localization.json'), 'w', encoding='utf-8') as o:
        json.dump(loc, o, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, 'localization_en.json'), 'w', encoding='utf-8') as o:
        json.dump(collections.OrderedDict(zip(keys, en)), o, ensure_ascii=False, indent=1)
    date = collections.OrderedDict((k, v) for k, v in loc.items() if DATE_KEY.search(k))
    with open(os.path.join(OUT, 'date_ui.json'), 'w', encoding='utf-8') as o:
        json.dump(date, o, ensure_ascii=False, indent=1)
    print('localization: %d keys (%s), %d date-screen keys' % (len(keys), lists['LocalizationText'], len(date)))
    return loc


def font():
    """RgKSirius-XB SDF: atlas PNG, face info, glyph and character tables (TMP 1.4 layout)."""
    env = quiet_load(os.path.join(BINDATA, FONT_FILE))
    d = os.path.join(OUT, 'font')
    os.makedirs(d, exist_ok=True)
    out = {}
    for ob in env.objects:
        if ob.type.name == 'Texture2D':
            t = ob.read()
            t.image.save(os.path.join(d, 'RgKSirius-XB_SDF_atlas.png'))
            out['atlas'] = {'w': t.m_Width, 'h': t.m_Height, 'fmt': t.m_TextureFormat.name}
        elif ob.type.name == 'MonoBehaviour':
            raw = ob.get_raw_data()
            name, o = _str(raw, 28)
            o += 4 + 12 + 4
            version, o = _str(raw, o)
            _guid, o = _str(raw, o)
            o += 12 + 4
            fam, o = _str(raw, o)
            sty, o = _str(raw, o)
            point = struct.unpack_from('<i', raw, o)[0]
            fl = struct.unpack_from('<16f', raw, o + 4)
            o += 4 + 64
            face = dict(zip(('scale', 'lineHeight', 'ascentLine', 'capLine', 'meanLine', 'baseline',
                             'descentLine', 'superscriptOffset', 'superscriptSize', 'subscriptOffset',
                             'subscriptSize', 'underlineOffset', 'underlineThickness',
                             'strikethroughOffset', 'strikethroughThickness', 'tabWidth'), fl))
            face.update(family=fam, style=sty, pointSize=point)
            n = struct.unpack_from('<i', raw, o)[0]
            o += 4
            glyphs = {}
            for _ in range(n):
                idx, w, h, bx, by, adv, rx, ry, rw, rh, sc, ai = struct.unpack_from('<I5f4ifi', raw, o)
                o += 48
                glyphs[idx] = {'w': w, 'h': h, 'bx': bx, 'by': by, 'adv': adv,
                               'rect': [rx, ry, rw, rh], 'scale': sc, 'atlas': ai}
            n = struct.unpack_from('<i', raw, o)[0]
            o += 4
            chars = {}
            for _ in range(n):
                et, uni, gi, sc = struct.unpack_from('<iIIf', raw, o)
                o += 16
                chars['%04X' % uni] = gi
            missing = sum(1 for g in chars.values() if g not in glyphs)
            out.update(name=name, version=version, face=face, glyph_count=len(glyphs),
                       char_count=len(chars), missing_glyphs=missing)
            with open(os.path.join(d, 'RgKSirius-XB_SDF_glyphs.json'), 'w', encoding='utf-8') as f:
                json.dump({'face': face, 'glyphs': glyphs, 'chars': chars}, f, ensure_ascii=False)
    with open(os.path.join(d, 'font.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print('font: %s v%s, %d glyphs, %d characters, atlas %s, point size %d'
          % (out.get('name'), out.get('version'), out.get('glyph_count', 0), out.get('char_count', 0),
             out.get('atlas'), out['face']['pointSize']))
    return out


def main(argv):
    logging.disable(logging.WARNING)
    if 'loc' in argv:
        localization()
    elif 'font' in argv:
        font()
    else:
        bundles(png='--png' in argv)
        localization()
        font()


if __name__ == '__main__':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    main(sys.argv[1:])

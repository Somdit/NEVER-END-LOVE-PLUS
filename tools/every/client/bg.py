# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""2D backgrounds."""
import json
import os
import sys

import UnityPy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lpe
import every_audio as voice

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import unity_env
W = local_paths.WORK
CACHE = os.path.join(W, 'bg')
_table, _where = None, None


def table():
    """spot id -> [(season mask, time mask, sprite name)]."""
    global _table
    if _table is None:
        _table = {}
        env = unity_env.load_dir(os.path.join(W, 'bindata'))
        for ob in env.objects:
            if ob.type.name == 'TextAsset':
                d = ob.read()
                if d.m_Name == 'background2d':
                    for line in lpe.script_bytes(d).decode('utf-8').split():
                        spot, bits, _n, res = line.split('_', 3)
                        sprite = res.split('/')[-1]
                        if sprite:
                            _table.setdefault(int(spot), []).append((bits[:4], bits[4:7], sprite))
    return _table


def where(name):
    global _where
    if _where is None:
        _where = {}
        index = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
        for b in index['bundles']:
            for t, n in b.get('objects', []):
                if t == 'Sprite':
                    _where.setdefault(n, b)
    return _where.get(name)


def sprite_name(spot, time=0, season=0):
    rows = table().get(spot, [])
    for smask, tmask, name in rows:
        if smask[season] == '1' and tmask[time] == '1':
            return name
    return rows[0][2] if rows else None


def picture(spot, time=0, season=0):
    name = sprite_name(spot, time, season)
    if name is None:
        return None
    p = os.path.join(CACHE, name + '.png')
    if not os.path.exists(p):
        b = where(name)
        if b is None:
            return None
        for ob in voice.inner_env(b).objects:
            if ob.type.name == 'Sprite':
                s = ob.read()
                if s.m_Name == name:
                    os.makedirs(CACHE, exist_ok=True)
                    s.image.save(p)
                    break
        else:
            return None
    from PIL import Image
    return Image.open(p)


if __name__ == '__main__':
    spots = json.load(open(os.path.join(W, 'consts.json'), encoding='utf-8'))['Spot']
    spot = spots[sys.argv[1]] if not sys.argv[1].isdigit() else int(sys.argv[1])
    t = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    s = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    im = picture(spot, t, s)
    print(sprite_name(spot, t, s), im.size if im else None)

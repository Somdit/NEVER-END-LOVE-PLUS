# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Voices and sounds."""
import json
import os
import sys

import UnityPy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lpe

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
W = local_paths.WORK
CACHE = os.path.join(W, 'voice')

_here = os.getcwd()
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'vorbis', 'bin'))
import fsb5
import fsb5.vorbis
os.chdir(_here)

_where = None
_obbs = None


def where(name):
    """clip name (lowercase) -> its bundle record."""
    global _where
    if _where is None:
        _where = {}
        index = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
        for b in index['bundles']:
            for t, n in b.get('objects', []):
                if t == 'AudioClip':
                    _where.setdefault(n.lower(), b)
    return _where.get(name.lower())


def inner_env(b):
    global _obbs
    if _obbs is None:
        _obbs = lpe.obbs()
    data = _obbs[b['obb']].open(b['file']).read()
    if b['kind'] == 'wrapped':
        env = UnityPy.load(data)
        ta = [ob.read() for ob in env.objects if ob.type.name == 'TextAsset'][0]
        return UnityPy.load(lpe.xor(lpe.script_bytes(ta)))
    return UnityPy.load(lpe.xor(data))


def ogg_of(name):
    p = os.path.join(CACHE, name.lower() + '.ogg')
    if os.path.exists(p):
        return open(p, 'rb').read()
    b = where(name)
    if b is None:
        return None
    for ob in inner_env(b).objects:
        if ob.type.name != 'AudioClip':
            continue
        clip = ob.read()
        if clip.m_Name.lower() != name.lower():
            continue
        f = fsb5.FSB5(bytes(clip.m_AudioData))
        out = f.rebuild_sample(f.samples[0])
        os.makedirs(CACHE, exist_ok=True)
        open(p, 'wb').write(out)
        return out
    return None


if __name__ == '__main__':
    data = ogg_of(sys.argv[1])
    if data is None:
        sys.exit('no clip ' + sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(CACHE, sys.argv[1].lower() + '.ogg')
    if out != os.path.join(CACHE, sys.argv[1].lower() + '.ogg'):
        open(out, 'wb').write(data)
    print(out, len(data), 'bytes')

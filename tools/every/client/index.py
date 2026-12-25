# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Every asset of the client, indexed."""
import collections
import json
import os
import sys

import UnityPy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lpe

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import unity_env
W = local_paths.WORK
NAMED = {'TextAsset', 'AudioClip', 'Mesh', 'Texture2D', 'AnimationClip', 'GameObject', 'Material', 'Sprite',
         'MonoBehaviour', 'Avatar', 'Shader', 'VideoClip', 'Font', 'AnimatorController'}


def objects(env, out=None, counts=None):
    out = [] if out is None else out
    counts = collections.Counter() if counts is None else counts
    for ob in env.objects:
        t = ob.type.name
        counts[t] += 1
        if t in NAMED and t != 'MonoBehaviour' and t != 'GameObject':
            try:
                out.append((t, ob.read().m_Name))
            except Exception:
                out.append((t, '?'))
    return out, dict(counts)


def main():
    index = {'bundles': [], 'bindata': None}
    for obb, z in lpe.obbs().items():
        for i in z.infolist():
            if not i.filename.endswith('.unity3d'):
                continue
            data = z.open(i).read()
            rec = {'obb': obb, 'file': i.filename, 'size': i.file_size}
            try:
                if data.startswith(b'UnityFS'):
                    env = lpe_load(data)
                    ta = [ob.read() for ob in env.objects if ob.type.name == 'TextAsset']
                    rec['kind'] = 'wrapped'
                    rec['wrapper'] = ta[0].m_Name if ta else None
                    inner = lpe.xor(lpe.script_bytes(ta[0])) if ta else b''
                else:
                    rec['kind'] = 'encrypted'
                    inner = lpe.xor(data)
                if inner.startswith(b'UnityFS'):
                    rec['objects'], rec['counts'] = objects(lpe_load(inner))
                else:
                    rec['raw'] = inner[:16].hex()
            except Exception as e:
                rec['error'] = str(e)[:120]
            index['bundles'].append(rec)
    bd = os.environ.get('LPE_BINDATA', os.path.join(W, 'bindata'))
    if not os.path.isdir(bd):
        z = lpe.obbs()['main']
        for i in z.infolist():
            if i.filename.startswith('assets/bin/Data/') and not i.filename.endswith('/'):
                p = os.path.join(bd, i.filename[len('assets/bin/Data/'):])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, 'wb').write(z.open(i).read())
    index['bindata'] = bindata_objects(bd)
    out = os.environ.get('LPE_INDEX', os.path.join(W, 'index.json'))
    json.dump(index, open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    tot = collections.Counter()
    for b in index['bundles']:
        tot.update(b.get('counts', {}))
    print(len(index['bundles']), 'bundles;', tot.most_common(20))
    print('errors', sum(1 for b in index['bundles'] if 'error' in b), 'raw', sum(1 for b in index['bundles'] if 'raw' in b))


def bindata_objects(bd):
    """objects() of the bindata folder, one file at a time (unity_env.each_env)."""
    out, counts = [], collections.Counter()
    for env in unity_env.each_env(bd):
        objects(env, out, counts)
    return out, dict(counts)


def lpe_load(b):
    return UnityPy.load(b)


if __name__ == '__main__':
    main()

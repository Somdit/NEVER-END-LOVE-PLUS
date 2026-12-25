# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Lists the files each EVERY script refers to and whether the client has them."""
import collections
import json
import os
import re
import shutil
import sys

import UnityPy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lpe

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import unity_env
W = local_paths.WORK
SC = os.path.join(W, 'scripts')
PARTS = os.path.join(W, 'ingest', 'derive', 'every_scripts_parts')


def wrapped_bundles():
    """the wrapped bundles with a TextAsset, in index order."""
    index = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
    return [b for b in index['bundles']
            if b.get('kind') == 'wrapped' and any(t == 'TextAsset' for t, _ in b.get('objects', []))]


def extract():
    if os.path.isdir(SC) and os.listdir(SC):
        return
    os.makedirs(SC, exist_ok=True)
    extract_bundles(wrapped_bundles(), SC)
    extract_bindata()


def part(k, n):
    bundles = wrapped_bundles()
    folder = os.path.join(PARTS, str(k))
    os.makedirs(folder, exist_ok=True)
    extract_bundles(bundles[len(bundles) * k // n:len(bundles) * (k + 1) // n], folder)


def merge(n):
    """the parts' files moved into SC, part after part (a later part's file replaces an earlier one's, as in one run)."""
    os.makedirs(SC, exist_ok=True)
    for k in range(n):
        folder = os.path.join(PARTS, str(k))
        for f in sorted(os.listdir(folder)):
            os.replace(os.path.join(folder, f), os.path.join(SC, f))
    shutil.rmtree(PARTS)
    extract_bindata()


def extract_bundles(bundles, folder):
    obbs = lpe.obbs()
    for b in bundles:
        env = UnityPy.load(obbs[b['obb']].open(b['file']).read())
        ta = [ob.read() for ob in env.objects if ob.type.name == 'TextAsset'][0]
        inner = UnityPy.load(lpe.xor(lpe.script_bytes(ta)))
        for ob in inner.objects:
            if ob.type.name != 'TextAsset':
                continue
            d = ob.read()
            raw = lpe.script_bytes(d)
            text = raw.decode('utf-8', 'replace')
            kind = 'csv' if text.lstrip('﻿').startswith('ＩＤ') else 'txt'
            open(os.path.join(folder, '%s.%s' % (d.m_Name, kind)), 'w', encoding='utf-8').write(text)


def extract_bindata():
    """the player's own data's scripts too (bin/Data), where the bundles have none of that name."""
    for ob in (ob for env in unity_env.each_env(os.path.join(W, 'bindata')) for ob in env.objects):
        if ob.type.name == 'TextAsset':
            d = ob.read()
            text = lpe.script_bytes(d).decode('utf-8', 'replace')
            if text.startswith('%') or text.lstrip('﻿').startswith('ＩＤ'):
                kind = 'csv' if text.lstrip('﻿').startswith('ＩＤ') else 'txt'
                p = os.path.join(SC, '%s.%s' % (d.m_Name, kind))
                if not os.path.exists(p):
                    open(p, 'w', encoding='utf-8').write(text)


def main():
    extract()
    index = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
    have = collections.defaultdict(set)
    for b in index['bundles']:
        if b.get('wrapper'):
            have[b['wrapper'].lower()].add('wrapper')
        for t, n in b.get('objects', []):
            have[n.lower()].add(t)
    for t, n in index['bindata'][0]:
        have[n.lower()].add(t)
    scripts = {f[:-4] for f in os.listdir(SC) if f.endswith('.txt')}
    calls, voices, consts = collections.Counter(), collections.Counter(), collections.Counter()
    call_miss, voice_miss = collections.Counter(), collections.Counter()
    for f in os.listdir(SC):
        text = open(os.path.join(SC, f), encoding='utf-8').read()
        if f.endswith('.txt'):
            for m in re.finditer(r'^\s*call\s+%(\w+)', text, re.M):
                calls[m.group(1)] += 1
                if m.group(1) not in scripts:
                    call_miss[m.group(1)] += 1
            for m in re.finditer(r'[@#](\w+)\(\s*([A-Z][A-Z0-9_]+)', text):
                consts[(m.group(1), m.group(2))] += 1
        else:
            for line in text.splitlines()[1:]:
                cols = line.split(',')
                if len(cols) > 3 and cols[3].strip():
                    v = cols[3].strip()
                    voices[v] += 1
                    if v.lower() not in have:
                        voice_miss[v] += 1
    out = []
    out.append('scripts %d, line tables %d' % (len(scripts), sum(1 for f in os.listdir(SC) if f.endswith('.csv'))))
    out.append('calls: %d distinct, %d missing (%d uses)' % (len(calls), len(call_miss), sum(call_miss.values())))
    out.append('  missing e.g. %s' % call_miss.most_common(12))
    out.append('voices: %d distinct, %d missing (%d uses)' % (len(voices), len(voice_miss), sum(voice_miss.values())))
    out.append('  missing e.g. %s' % voice_miss.most_common(12))
    fam = collections.Counter()
    for (fn, c), k in consts.items():
        fam[fn] += k
    out.append('constant arguments by command: %s' % fam.most_common(25))
    out.append('distinct constants: %d' % len(consts))
    txt = '\n'.join(out)
    open(os.path.join(W, 'closure.txt'), 'w', encoding='utf-8').write(txt)
    print(txt)


if __name__ == '__main__':
    if sys.argv[1:2] == ['part']:
        part(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1:2] == ['merge']:
        merge(int(sys.argv[2]))
        main()
    else:
        main()

# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Backgrounds and voices for the 3DS engine (SD card, sdmc:/lpe/)."""
import argparse
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bg
import lpscript
import every_audio as voice

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
TEX3DS = local_paths.tex3ds()
W_UP, H_UP = 240, 400


def export_bg(out):
    d = os.path.join(out, 'bg')
    os.makedirs(d, exist_ok=True)
    rows = []
    n_ok = 0
    for spot, entries in sorted(bg.table().items()):
        for smask, tmask, sprite in entries:
            t3x = os.path.join(d, sprite + '.t3x')
            if not os.path.exists(t3x):
                b = bg.where(sprite)
                if b is None:
                    continue
                im = None
                for ob in voice.inner_env(b).objects:
                    if ob.type.name == 'Sprite' and ob.read().m_Name == sprite:
                        im = ob.read().image.convert('RGB')
                        break
                if im is None:
                    continue
                k = max(W_UP / im.width, H_UP / im.height)
                im = im.resize((round(im.width * k), round(im.height * k)))
                x, y = (im.width - W_UP) // 2, (im.height - H_UP) // 2
                png = t3x[:-4] + '.png'
                im.crop((x, y, x + W_UP, y + H_UP)).save(png)
                subprocess.run([TEX3DS, '-f', 'rgb565', '-z', 'none', '-o', t3x, png], check=True,
                               stdout=subprocess.DEVNULL)
                os.remove(png)
            n_ok += 1
            sm = sum(1 << i for i, c in enumerate(smask) if c == '1')
            tm = sum(1 << i for i, c in enumerate(tmask) if c == '1')
            name = sprite.encode()[:27]
            rows.append(struct.pack('<HBB', spot, sm, tm) + name + b'\0' * (28 - len(name)))
    open(os.path.join(d, 'bg.lpt'), 'wb').write(struct.pack('<I', len(rows)) + b''.join(rows))
    print('backgrounds: %d' % n_ok)


def export_voice(out):
    d = os.path.join(out, 'voice')
    os.makedirs(d, exist_ok=True)
    lib = lpscript.Library()
    lib.line('')
    names = sorted({v for _, _, v in lib.lines.values() if v and not v.startswith('DEFAULT')})
    ok = 0
    for i, n in enumerate(names):
        p = os.path.join(d, n.lower() + '.ogg')
        if not os.path.exists(p):
            try:
                data = voice.ogg_of(n)
            except Exception:
                data = None
            if not data:
                continue
            open(p, 'wb').write(data)
        ok += 1
        if i % 200 == 0:
            print('voice %d/%d' % (i, len(names)), flush=True)
    print('voices: %d of %d' % (ok, len(names)))


def export_se(out):
    """se/<name>.ogg: EVERY's sound effects and ambience (AudioClips sar_*), and its few BGM clips (bgm_*), named as the scripts name them lowercased."""
    d = os.path.join(out, 'se')
    os.makedirs(d, exist_ok=True)
    voice.where('x')
    names = sorted(n for n in voice._where if n.startswith(('sar_', 'bgm_')))
    ok = 0
    for n in names:
        p = os.path.join(d, n + '.ogg')
        if not os.path.exists(p):
            try:
                data = voice.ogg_of(n)
            except Exception:
                data = None
            if not data:
                continue
            open(p, 'wb').write(data)
        ok += 1
    print('sound effects: %d of %d' % (ok, len(names)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(local_paths.WORK, 'sd', 'lpe'))
    ap.add_argument('--bg', action='store_true')
    ap.add_argument('--voice', action='store_true')
    ap.add_argument('--se', action='store_true')
    a = ap.parse_args()
    if a.se:
        export_se(a.out)
    if a.bg:
        export_bg(a.out)
    if a.voice:
        export_voice(a.out)


if __name__ == '__main__':
    main()

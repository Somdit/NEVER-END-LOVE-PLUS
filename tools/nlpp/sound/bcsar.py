# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Minimal LP2_CTR.bcsar (CSAR 2.3) reader."""
import argparse
import os
import struct

import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')
BCSAR = os.path.join(local_paths.WORK, 'nlpp', 'romfs', 'Plus', 'Sound', 'LP2_CTR.bcsar')
SOUND_ID_BASE = 0x01000000


def _ref(d, o):
    t, _, off = struct.unpack_from('<HHi', d, o)
    return t, off


def _table(d, o):
    """[(type, absolute offset)] of a reference table at o."""
    n = struct.unpack_from('<I', d, o)[0]
    out = []
    for i in range(n):
        t, off = _ref(d, o + 4 + i * 8)
        out.append((t, o + off))
    return out


def strings(d):
    strg = struct.unpack_from('<I', d, 0x18)[0]
    base = strg + 8
    st = base + struct.unpack_from('<I', d, base + 4)[0]
    n = struct.unpack_from('<I', d, st)[0]
    names = []
    for i in range(n):
        _, _, off, sz = struct.unpack_from('<HHII', d, st + 4 + i * 12)
        names.append(d[st + off:st + off + sz].rstrip(b'\0').decode('ascii', 'replace'))
    return names


def load(path=BCSAR):
    """{'sounds': [dict], 'files': [dict]} - the INFO block parsed far enough for streams."""
    with open(path, 'rb') as f:
        head = f.read(0x40)
        info = struct.unpack_from('<I', head, 0x24)[0]
        size = struct.unpack_from('<I', head, 0x28)[0]
        f.seek(0)
        d = f.read(info + size)
    names = strings(d)
    I = info + 8
    refs = {}
    for k in range(8):
        t, off = _ref(d, I + k * 8)
        refs[t] = I + off
    files = []
    for t, e in _table(d, refs[0x2106]):
        ft, fo = _ref(d, e)
        if ft == 0x220D:
            p = d[e + fo:d.index(b'\0', e + fo)].decode('ascii')
            files.append({'kind': 'external', 'path': p})
        elif ft == 0x220C:
            files.append({'kind': 'internal'})
        else:
            files.append({'kind': 'none'})
    sounds = []
    for i, (t, e) in enumerate(_table(d, refs[0x2100])):
        fid, pid, vol = struct.unpack_from('<IIB', d, e)
        dt, do = _ref(d, e + 0x0C)
        flags = struct.unpack_from('<I', d, e + 0x14)[0]
        name = None
        if flags & 1:
            sid = struct.unpack_from('<I', d, e + 0x18)[0]
            name = names[sid] if sid < len(names) else None
        s = {'index': i, 'id': SOUND_ID_BASE | i, 'name': name, 'file_id': fid,
             'player': pid, 'volume': vol, 'type': {0x2201: 'stream', 0x2202: 'wave',
                                                   0x2203: 'seq'}.get(dt, hex(dt)),
             'entry_off': e}
        if fid < len(files) and files[fid]['kind'] == 'external':
            s['file'] = files[fid]['path']
        if dt == 0x2201:
            x = e + do
            tracks, ch = struct.unpack_from('<HH', d, x)
            tt, to = _ref(d, x + 4)
            pitch = struct.unpack_from('<f', d, x + 12)[0]
            s.update(track_mask=tracks, channels=ch, pitch=pitch, detail_off=x,
                     channels_off=x + 2)
            trk = []
            if tt == 0x0101:
                for _, te in _table(d, x + to):
                    tv, tp, tspan, tfl = struct.unpack_from('<4B', d, te)
                    ct, co = _ref(d, te + 4)
                    n = struct.unpack_from('<I', d, te + co)[0]
                    idx = list(d[te + co + 4:te + co + 4 + n])
                    trk.append({'volume': tv, 'pan': tp, 'channels': idx,
                                'off': te})
            s['tracks'] = trk
        sounds.append(s)
    return {'sounds': sounds, 'files': files, 'names': names}


def by_id(path=BCSAR):
    return {s['id']: s for s in load(path)['sounds']}


def patch_stream(path, out, sid, channels=None, volume=None):
    """Write a copy of the bcsar with stream sound `sid` set to `channels` channels (allocation count and the single track's channel index list 0..n-1) and/or a new sound volume."""
    db = load(path)
    s = db['sounds'][sid & 0xFFFFFF]
    if s['type'] != 'stream':
        raise SystemExit('%#x is not a stream sound' % sid)
    d = bytearray(open(path, 'rb').read())
    if channels is not None:
        if len(s['tracks']) != 1:
            raise SystemExit('expected one track, found %d' % len(s['tracks']))
        te = s['tracks'][0]['off']
        _, _, co = struct.unpack_from("<HHi", d, te + 4)
        tab = te + co
        n_old = struct.unpack_from('<I', d, tab)[0]
        room = _align4(n_old)
        if channels > max(room, 4) or channels > 4:
            raise SystemExit('channel index table has room for %d entries' % room)
        struct.pack_into('<H', d, s['channels_off'], channels)
        struct.pack_into('<I', d, tab, channels)
        d[tab + 4:tab + 4 + room] = bytes(range(channels)) + b'\0' * (room - channels)
    if volume is not None:
        d[s['entry_off'] + 8] = volume
    open(out, 'wb').write(d)
    t = load(out)['sounds'][sid & 0xFFFFFF]
    print('%s: %#x %s channels %d tracks %s volume %d' % (
        out, sid, t['name'], t['channels'], [x['channels'] for x in t['tracks']], t['volume']))


def _align4(n):
    return max(4, (n + 3) // 4 * 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['streams', 'sound', 'patch'])
    ap.add_argument('arg', nargs='?')
    ap.add_argument('--bcsar', default=BCSAR)
    ap.add_argument('--out', help='patch: output path for the patched copy')
    ap.add_argument('--channels', type=int, help='patch: channel count of the stream')
    ap.add_argument('--volume', type=int, help='patch: sound volume (0-255, NLPP BGM 80-210)')
    a = ap.parse_args()
    if a.cmd == 'patch':
        if not a.out or os.path.abspath(a.out) == os.path.abspath(a.bcsar):
            raise SystemExit('patch needs --out (a copy; the source is never changed)')
        patch_stream(a.bcsar, a.out, int(a.arg, 0), a.channels, a.volume)
        return
    db = load(a.bcsar)
    if a.cmd == 'streams':
        for s in db['sounds']:
            if s['type'] == 'stream':
                print('%#x\t%s\t%s\tch=%d tracks=%s pitch=%g vol=%d' % (
                    s['id'], s['name'], s.get('file'), s['channels'],
                    [t['channels'] for t in s['tracks']], s['pitch'], s['volume']))
    else:
        sid = int(a.arg, 0)
        s = db['sounds'][sid & 0xFFFFFF]
        for k, v in s.items():
            print('%s: %s' % (k, hex(v) if isinstance(v, int) and k.endswith(('off', 'id')) else v))


if __name__ == '__main__':
    main()

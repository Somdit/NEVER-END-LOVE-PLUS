# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY VR background scenes (vbs_* / vbp_* bundles) -> a plain dump for room3d.py."""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
OUT = os.path.join(local_paths.WORK, 'nlpp', 'room3d')

FACES = ('px', 'nx', 'py', 'ny', 'pz', 'nz')


class Scene:
    """one scene bundle: both asset files, PPtr resolution across them."""

    def __init__(self, name):
        import model
        import every_audio as voice
        self.name = name
        self.env = voice.inner_env(model.wrappers()[name])
        self.files = {f.name.lower(): f for f in self.env.assets}
        self.scene = [f for f in self.env.assets if not f.name.lower().endswith('.sharedassets')][0]
        self._tt = {}
        self.trs = {pid: o.read_typetree() for pid, o in self.scene.objects.items() if o.type.name == 'Transform'}

    def resolve(self, f, r):
        fid, pid = r['m_FileID'], r['m_PathID']
        if pid == 0:
            return None
        if fid == 0:
            return f, pid
        ext = f.externals[fid - 1].path.lower().split('/')[-1]
        tf = self.files.get(ext)
        return (tf, pid) if tf is not None else None

    def obj(self, fp):
        return fp[0].objects[fp[1]]

    def tt(self, fp):
        k = (fp[0].name, fp[1])
        if k not in self._tt:
            self._tt[k] = fp[0].objects[fp[1]].read_typetree()
        return self._tt[k]

    def go_name(self, r):
        return self.tt(self.resolve(self.scene, r))['m_Name']

    def path(self, pid):
        out = []
        while pid in self.trs:
            t = self.trs[pid]
            out.append(self.go_name(t['m_GameObject']))
            pid = t['m_Father']['m_PathID']
        return '/'.join(reversed(out))

    def go_transform(self, goref):
        g = self.tt(self.resolve(self.scene, goref))
        for c in g['m_Component']:
            r = c['component'] if isinstance(c, dict) and 'component' in c else c[1]
            if r['m_PathID'] in self.trs:
                return r['m_PathID']

    def world(self, pid):
        """Unity world matrix (4x4, column vectors) of a transform."""
        m = np.eye(4)
        while pid in self.trs:
            t = self.trs[pid]
            p, q, s = t['m_LocalPosition'], t['m_LocalRotation'], t['m_LocalScale']
            m = trs_matrix((p['x'], p['y'], p['z']), (q['x'], q['y'], q['z'], q['w']), (s['x'], s['y'], s['z'])) @ m
            pid = t['m_Father']['m_PathID']
        return m

    def objects_of(self, type_name):
        for f in self.env.assets:
            for pid, ob in f.objects.items():
                if ob.type.name == type_name:
                    yield f, pid


def trs_matrix(p, q, s):
    x, y, z, w = q
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = R * np.asarray(s)[None, :]
    m[:3, 3] = p
    return m


def mesh_arrays(sc, fp):
    """Unity Mesh -> dict(pos, normal, color, uv0, uv1, subs=[indices]) via UnityPy's reader."""
    m = sc.obj(fp).read()
    n = m.m_VertexCount
    out = {'pos': np.array(m.m_Vertices, np.float32).reshape(-1, 3)[:n]}
    if m.m_Normals:
        out['normal'] = np.array(m.m_Normals, np.float32).reshape(-1, 3)[:n]
    if m.m_Colors:
        c = np.array(m.m_Colors, np.float32).reshape(n, -1)
        out['color'] = c
    for k in (0, 1):
        uv = getattr(m, 'm_UV%d' % k, None)
        if uv:
            out['uv%d' % k] = np.array(uv, np.float32).reshape(-1, 2)[:n]
    idx = np.array(m.m_Indices, np.int64)
    subs, off = [], 0
    for sm in m.m_SubMeshes:
        subs.append(idx[off:off + sm.indexCount])
        off += sm.indexCount
    out['subs'] = subs
    out['name'] = m.m_Name
    return out


def texture_png(sc, fp, path):
    t = sc.obj(fp).read()
    im = t.image
    im.save(path)
    return im.size


def cubemap_faces(sc, fp, prefix):
    """Cubemap (ETC2 RGB ...) -> 6 PNGs in Unity face order, as decoded (no flip)."""
    import texture2ddecoder
    from PIL import Image
    d = sc.tt(fp)
    w, h, fmt = d['m_Width'], d['m_Height'], d['m_TextureFormat']
    data = bytes(d['image data'])
    if not data and d.get('m_StreamData', {}).get('path'):
        raise ValueError('streamed cubemap data not handled')
    face = len(data) // 6
    mips = d.get('m_MipCount', 1)
    out = []
    for i in range(6):
        fd = data[i * face:(i + 1) * face]
        if fmt == 45:
            raw = texture2ddecoder.decode_etc2(fd, w, h)
        elif fmt == 34:
            raw = texture2ddecoder.decode_etc1(fd, w, h)
        elif fmt == 47:
            raw = texture2ddecoder.decode_etc2a8(fd, w, h)
        else:
            raise ValueError('cubemap format %d' % fmt)
        im = Image.frombytes('RGBA', (w, h), raw, 'raw', 'BGRA').convert('RGB')
        p = '%s_%s.png' % (prefix, FACES[i])
        im.save(p)
        out.append(os.path.basename(p))
    return out, (w, h, fmt, mips)


def dump(name, out=None):
    out = out or os.path.join(OUT, name)
    os.makedirs(out, exist_ok=True)
    sc = Scene(name)
    info = {'scene': name, 'objects': [], 'materials': {}, 'textures': {}, 'cubemaps': {}, 'transforms': {}}
    for pid in sc.trs:
        info['transforms'][sc.path(pid)] = sc.world(pid).tolist()
    tex_done = {}

    def tex(fp):
        t = sc.tt(fp)
        nm = t['m_Name']
        if nm not in tex_done:
            if sc.obj(fp).type.name == 'Texture2D':
                fn = 'tex_%s.png' % nm
                size = texture_png(sc, fp, os.path.join(out, fn))
                tex_done[nm] = fn
                info['textures'][nm] = {'file': fn, 'size': size, 'format': t['m_TextureFormat']}
            elif sc.obj(fp).type.name == 'Cubemap':
                files, meta = cubemap_faces(sc, fp, os.path.join(out, 'cube_' + nm))
                tex_done[nm] = files
                info['cubemaps'][nm] = {'faces': files, 'size': meta[:2], 'format': meta[2]}
        return nm

    def material(r, f):
        fp = sc.resolve(f, r)
        if fp is None:
            return None
        m = sc.tt(fp)
        nm = m['m_Name']
        if nm in info['materials']:
            return nm
        sh = sc.resolve(fp[0], m['m_Shader'])
        shn = None
        if sh is not None:
            st = sc.tt(sh)
            pf = st.get('m_ParsedForm')
            shn = pf['m_Name'] if isinstance(pf, dict) else st.get('m_Name')
        sp = m['m_SavedProperties']
        texs = {}
        for k, v in sp['m_TexEnvs']:
            tfp = sc.resolve(fp[0], v['m_Texture'])
            if tfp is not None:
                texs[k] = {'name': tex(tfp), 'scale': [v['m_Scale']['x'], v['m_Scale']['y']],
                           'offset': [v['m_Offset']['x'], v['m_Offset']['y']]}
        info['materials'][nm] = {'shader': shn, 'keywords': m['m_ShaderKeywords'], 'textures': texs,
                                 'colors': {k: [c['r'], c['g'], c['b'], c['a']] for k, c in sp['m_Colors']},
                                 'floats': dict(sp['m_Floats'])}
        return nm

    meshes_done = {}
    for f, pid in sc.objects_of('MeshFilter'):
        mf = sc.tt((f, pid))
        tpid = sc.go_transform(mf['m_GameObject'])
        go = sc.tt(sc.resolve(f, mf['m_GameObject']))
        mfp = sc.resolve(f, mf['m_Mesh'])
        rend = None
        for c in go['m_Component']:
            r = c['component'] if isinstance(c, dict) and 'component' in c else c[1]
            cfp = sc.resolve(f, r)
            if cfp is not None and sc.obj(cfp).type.name == 'MeshRenderer':
                rend = sc.tt(cfp)
        key = (mfp[0].name, mfp[1])
        if key not in meshes_done:
            arr = mesh_arrays(sc, mfp)
            fn = 'mesh_%d_%s.npz' % (len(meshes_done), arr['name'])
            np.savez_compressed(os.path.join(out, fn), pos=arr['pos'], normal=arr.get('normal', np.zeros((0, 3))),
                                color=arr.get('color', np.zeros((0, 4))), uv0=arr.get('uv0', np.zeros((0, 2))),
                                uv1=arr.get('uv1', np.zeros((0, 2))),
                                **{'sub%d' % i: s for i, s in enumerate(arr['subs'])})
            meshes_done[key] = (fn, len(arr['subs']), len(arr['pos']), int(sum(len(s) for s in arr['subs']) // 3))
        fn, nsub, nv, nt = meshes_done[key]
        info['objects'].append({
            'path': sc.path(tpid), 'world': sc.world(tpid).tolist(), 'mesh': fn, 'submeshes': nsub,
            'verts': nv, 'tris': nt,
            'materials': [material(m, f) for m in rend['m_Materials']] if rend else [],
            'enabled': bool(rend['m_Enabled']) if rend else None,
            'lightmap': [rend['m_LightmapIndex'], [rend['m_LightmapTilingOffset'][k] for k in 'xyzw']] if rend else None,
        })
    for f, pid in sc.objects_of('LightmapSettings'):
        for i, lm in enumerate(sc.tt((f, pid))['m_Lightmaps']):
            tfp = sc.resolve(f, lm['m_Lightmap'])
            nm = tex(tfp) if tfp is not None else None
            info.setdefault('lightmaps', []).append(info['textures'][nm]['file'] if nm in info['textures'] else None)
    for f, pid in sc.objects_of('Skybox'):
        s = sc.tt((f, pid))
        info.setdefault('skyboxes', {})[sc.path(sc.go_transform(s['m_GameObject']))] = material(s['m_CustomSkybox'], f)
    for f, pid in sc.objects_of('MonoBehaviour'):
        try:
            d = sc.tt((f, pid))
            scr = sc.resolve(f, d['m_Script'])
            sname = sc.tt(scr)['m_Name'] if scr else None
            if sname in ('AnimationKind', 'CharacterShadow'):
                info.setdefault('girl', {})[sname] = {k: v for k, v in d.items() if not k.startswith('m_')}
        except Exception:
            pass
    json.dump(info, open(os.path.join(out, 'scene.json'), 'w', encoding='utf-8'), indent=1)
    nv = sum(o['verts'] for o in info['objects'])
    nt = sum(o['tris'] for o in info['objects'])
    print('%s: %d objects, %d verts, %d tris, textures %s, cubemaps %s -> %s' % (
        name, len(info['objects']), nv, nt, {k: v['size'] for k, v in info['textures'].items()},
        {k: v['size'] for k, v in info['cubemaps'].items()}, out))
    return out


def cmd_list():
    d = json.load(open(os.path.join(local_paths.WORK, 'master', 'json', 'MapMaster.json'), encoding='utf-8'))
    rows = d['map_info_list']['master_spot_manage']
    for r in rows:
        if r['msm_label'].startswith('VR_'):
            print(r['msm_spot_id'], r['msm_label'], r['msm_bgid'], 'day/eve/night', r['msm_dayterm'], r['msm_evening'], r['msm_night'])


def main(argv):
    if not argv:
        print(__doc__)
    elif argv[0] == 'dump':
        dump(argv[1], argv[2] if len(argv) > 2 else None)
    elif argv[0] == 'list':
        cmd_list()
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])

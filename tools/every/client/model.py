# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Girl models."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import every_audio as voice

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import tool_dirs
import local_paths
import unity_env
W = local_paths.WORK
TEX = os.path.join(W, 'tex')
_wrappers = None


def wrappers():
    global _wrappers
    if _wrappers is None:
        index = json.load(open(os.path.join(W, 'index.json'), encoding='utf-8'))
        _wrappers = {b['wrapper']: b for b in index['bundles'] if b.get('wrapper')}
    return _wrappers


def mat44(m):
    """UnityPy Matrix4x4 -> numpy 4x4 (row = Unity's row; column vectors)."""
    if hasattr(m, 'M'):
        return np.array(m.M, dtype=np.float64).reshape(4, 4)
    e = [getattr(m, 'e%d%d' % (r, c)) for r in range(4) for c in range(4)]
    return np.array(e, dtype=np.float64).reshape(4, 4)


class Mesh:
    pass


class Part:
    """bones: path -> (parent path, pos(3), rot quat xyzw (4), scale(3))."""

    def __init__(self, wrapper, env=None, root=None, smrs=None):
        """a part prefab by bundle name."""
        self.name = wrapper
        if env is None:
            env = voice.inner_env(wrappers()[wrapper])
        objects = list(env.objects.values()) if isinstance(env.objects, dict) else list(env.objects)
        tr = {}
        for ob in objects:
            if ob.type.name == 'Transform':
                t = ob.read()
                tr[ob.path_id] = (t.m_GameObject.read().m_Name, t.m_Father.path_id, t)
        if smrs is not None:
            keep = set()
            for ob in objects:
                if ob.path_id in smrs:
                    s = ob.read()
                    for k in [b.path_id for b in s.m_Bones] + [s.m_GameObject.read().m_Transform.path_id]:
                        while k in tr and k not in keep:
                            keep.add(k)
                            k = tr[k][1]
            tr = {k: v for k, v in tr.items() if k in keep}

        def path(k):
            names = []
            while k in tr:
                names.append(tr[k][0])
                k = tr[k][1]
            names.reverse()
            if 'root_joint' in names:
                return '/'.join(names[names.index('root_joint'):])
            return '/'.join(names[1:])

        self.bones = {}
        for k, (name, father, t) in tr.items():
            p = path(k)
            if not p:
                continue
            q = t.m_LocalRotation
            self.bones[p] = (path(father) if father in tr else '',
                             np.array([t.m_LocalPosition.X, t.m_LocalPosition.Y, t.m_LocalPosition.Z]),
                             np.array([q.X, q.Y, q.Z, q.W]),
                             np.array([t.m_LocalScale.X, t.m_LocalScale.Y, t.m_LocalScale.Z]))
        self.meshes = []
        for ob in objects:
            if ob.type.name != 'SkinnedMeshRenderer' or (smrs is not None and ob.path_id not in smrs):
                continue
            s = ob.read()
            m = s.m_Mesh.read()
            n = m.m_VertexCount
            me = Mesh()
            me.name = m.m_Name
            me.pos = np.array(m.m_Vertices, dtype=np.float32).reshape(-1, 3)[:n]
            me.normal = np.array(m.m_Normals, dtype=np.float32).reshape(-1, 3)[:n]
            me.uv = np.array(m.m_UV0, dtype=np.float32).reshape(-1, 2)[:n]
            me.weight = np.array([sk.weight for sk in m.m_Skin], dtype=np.float32)
            me.bone = np.array([sk.boneIndex for sk in m.m_Skin], dtype=np.int32)
            me.bones = [path(b.path_id) for b in s.m_Bones]
            me.bind = np.array([mat44(b) for b in m.m_BindPose])
            me.node = path(s.m_GameObject.read().m_Transform.path_id)
            idx = np.array(m.m_Indices, dtype=np.int32)
            mats = [x.read().m_Name for x in s.m_Materials]
            me.subs = []
            off = 0
            for k, sm in enumerate(m.m_SubMeshes):
                me.subs.append((idx[off:off + sm.indexCount], mats[k] if k < len(mats) else mats[-1]))
                off += sm.indexCount
            me.shapes = {}
            sh = m.m_Shapes
            if sh is not None and sh.channels:
                for c in sh.channels:
                    frame = sh.shapes[c.frameIndex + c.frameCount - 1]
                    vs = sh.vertices[frame.firstVertex:frame.firstVertex + frame.vertexCount]
                    me.shapes[c.name.split('.')[-1]] = (
                        np.array([v.index for v in vs], dtype=np.int32),
                        np.array([[v.vertex.X, v.vertex.Y, v.vertex.Z] for v in vs], dtype=np.float32))
            self.meshes.append(me)


def load_part(wrapper):
    if wrapper.endswith('_base'):
        return base_part(wrapper[:2])
    return Part(wrapper)


_bindata = None


def bindata():
    global _bindata
    if _bindata is None:
        _bindata = unity_env.load_dir(os.path.join(W, 'bindata'))
    return _bindata


def base_part(girl):
    """a girl's base body (head/face, eyes, eyebrows, mouth, tears, legs), kept in the player's own data under a 'moveRoot' object."""
    env = bindata()
    smrs, files = set(), {}
    for ob in env.objects:
        if ob.type.name != 'SkinnedMeshRenderer':
            continue
        s = ob.read()
        try:
            mats = [x.read().m_Name for x in s.m_Materials]
            t = s.m_GameObject.read().m_Transform.read()
        except Exception:
            continue
        while t.m_Father.path_id != 0:
            t = t.m_Father.read()
        if t.m_GameObject.read().m_Name == 'moveRoot' and mats and all(m.startswith(girl + '_') for m in mats):
            files.setdefault(ob.assets_file, set()).add(ob.path_id)
    for f, smrs in files.items():
        return Part(girl + '_base', f, None, smrs)
    raise KeyError('no base body for ' + girl)


def texture(material):
    """a material's colour texture (PIL), by the bundle naming."""
    p = os.path.join(TEX, material + '.png')
    if os.path.exists(p):
        from PIL import Image
        return Image.open(p)
    names = [material + s for s in ('_00_bsm_tga', '_00_bsm_alp_tga', '_bsm_tga')]
    if material.endswith('_alp'):
        names.append(material[:-4] + '_00_bsm_alp_tga')
    if '_eyeL_' in material or '_eyeR_' in material:
        layers = {}
        for ob in bindata().objects:
            if ob.type.name == 'Texture2D':
                t = ob.read()
                for k in ('wht', 'iri', 'pup', 'hig'):
                    if t.m_Name == material + '_00_' + k:
                        layers[k] = t.image.convert('RGBA')
        if 'wht' in layers:
            from PIL import Image
            im = layers['wht']
            for k in ('iri', 'pup', 'hig'):
                if k in layers:
                    im = Image.alpha_composite(im, layers[k].resize(im.size))
            os.makedirs(TEX, exist_ok=True)
            im.save(p)
            return im
    want = {material + '_00_bsm', material + '_00_bsm_alp', material}
    for ob in bindata().objects:
        if ob.type.name == 'Texture2D':
            t = ob.read()
            if t.m_Name in want:
                os.makedirs(TEX, exist_ok=True)
                t.image.save(p)
                return t.image
    for name in names:
        b = wrappers().get(name)
        if b is None:
            continue
        for ob in voice.inner_env(b).objects:
            if ob.type.name == 'Texture2D':
                im = ob.read().image
                os.makedirs(TEX, exist_ok=True)
                im.save(p)
                return im
    return None


def alpha_mask(material):
    b = wrappers().get(material + '_00_alp_tga')
    if b is None:
        return None
    for ob in voice.inner_env(b).objects:
        if ob.type.name == 'Texture2D':
            return ob.read().image.convert('L')
    return None


if __name__ == '__main__':
    for w in sys.argv[1:]:
        part = load_part(w)
        print(w, len(part.bones), 'bones')
        for me in part.meshes:
            print('  %-22s %5d verts %3d bones  %s' % (me.name, len(me.pos), len(me.bones),
                                                   [(len(i) // 3, mt, texture(mt) is not None) for i, mt in me.subs]))

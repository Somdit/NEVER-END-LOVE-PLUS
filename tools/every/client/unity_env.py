# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""UnityPy environments over a folder, in one file order on every file system."""
import gc
import os
import re


def files_sorted(path):
    """every file under path, os.walk's top-down order with each folder's names in NTFS order."""
    names = sorted(os.listdir(path), key=lambda n: (n.upper(), n))
    subs = [n for n in names if os.path.isdir(os.path.join(path, n))]
    out = [os.path.join(path, n) for n in names if n not in subs]
    for d in subs:
        out += files_sorted(os.path.join(path, d))
    return out


def exact_textures():
    """each sprite is cut from its own texture."""
    from UnityPy.export import SpriteHelper
    cut = SpriteHelper.get_image
    if getattr(cut, "by_file", False):
        return

    def get_image(sprite, texture, alpha_texture):
        cache = sprite.assets_file._cache
        alpha = getattr(alpha_texture, "path_id", 0)
        key = ("texture", texture.file_id, texture.path_id, getattr(alpha_texture, "file_id", 0), alpha)
        if key not in cache:
            cache.pop(texture.path_id, None)
            cache.pop((texture.path_id, alpha), None)
            cache[key] = cut(sprite, texture, alpha_texture)
        return cache[key]
    get_image.by_file = True
    SpriteHelper.get_image = get_image


def load_dir(path):
    """UnityPy.load(path) for a folder, its files in files_sorted order."""
    import UnityPy
    exact_textures()
    env = UnityPy.Environment()
    env.path = path
    env.load_files(files_sorted(path))
    return env


def each_env(path):
    """the environments of load_dir(path) one file at a time (a split file's parts together), in load_dir's order, so their objects come in the order load_dir's objects do."""
    import UnityPy
    exact_textures()
    files = files_sorted(path)
    done = set()
    for n, p in enumerate(files):
        m = re.match(r'(.*)\.split\d+$', p)
        base = m.group(1) if m else p
        if base in done:
            continue
        done.add(base)
        env = UnityPy.Environment()
        env.path = path
        env.load_files([q for q in files if re.match(re.escape(base) + r'\.split\d+$', q)] if m else [p])
        yield env
        del env
        if n % 500 == 499:
            gc.collect()

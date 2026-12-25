# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Puts every tool folder on sys.path, so that a tool imports any other tool module by name."""
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
DIRS = [os.path.join(TOOLS, *d.split("/")) for d in (
    "", "nlpp", "nlpp/archive", "nlpp/code", "nlpp/image", "nlpp/model", "nlpp/scene", "nlpp/script",
    "nlpp/sound", "every/accessory", "every/card", "every/client", "every/comm", "every/dlc", "every/hair",
    "every/head", "every/motion", "every/outfit", "every/school", "every/sound", "every/ui", "every/vr",
    "blender", "build", "sms",
    "../plugin/tools/gen", "../plugin/tools/mock", "../plugin/tools/sim", "../plugin/tools/check",
    "../plugin/tools/build")]


def _norm(p):
    return os.path.normcase(os.path.abspath(p or os.curdir))


def add():
    have = {_norm(p) for p in sys.path}
    for d in DIRS:
        d = os.path.normpath(d)
        if _norm(d) not in have:
            sys.path.append(d)
            have.add(_norm(d))


add()

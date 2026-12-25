# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The developer's checks."""
import os

ENV = "LPDLC_DEV_CHECKS"


def on():
    """the developer's checks are on (LPDLC_DEV_CHECKS=1)."""
    return os.environ.get(ENV) == "1"


def turn_on():
    """for this process and every tool it starts."""
    os.environ[ENV] = "1"

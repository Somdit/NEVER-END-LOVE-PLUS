# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Which of EVERY's 198 cards the gacha deals."""
OPEN_VERSION = 50


def is_open(card):
    """a card_info_list entry of CardMaster: the gacha deals it."""
    return card["mc_version"] <= OPEN_VERSION

# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Draws EVERY's present result dialog for the starting gift."""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tool_dirs
import local_paths
import growth_mock as gm
import every_school as es

F_PRESENT_RESULT = "46cd2c688d042b64e8e651898b67bc50"
CONTENT_SINGLE = 320.0
CAPTURE = os.path.join(local_paths.ROOT, "docs", "images", "cards_menu_tab.png")
HOME2 = os.path.join(local_paths.WP, "preview", "home_page2_1x.png")


def loc(key, fallback=""):
    return gm.ed.loc(key, fallback).replace("\r\n", "\n")


def rgba(path, box=None):
    im = Image.open(path).convert("RGBA")
    if box:
        im = im.crop(box)
    return np.asarray(im, np.float64) / 255.0


def result_dialog(count, count_in_message=False):
    """PresentGetResultDialog as SetValueSingleSuccess fills it for `count` tickets."""
    d = gm.load(F_PRESENT_RESULT)
    name = loc("LABEL_ItemName_CostumeTicket", "ファッションチケット")
    shown = name + ("×%d" % count if count_in_message else "")
    gm.edit(d, texts={"Header/TitleText": loc("LABEL_PresentBox_Result_Title", "受取完了"),
                      "SingleSuccess/Message": loc("LABEL_PresentBox_Result_SuccessMessageFormat", "{0}").replace("{0}", shown),
                      "NameAndNumBg/ItemName": loc("LABEL_PresentBox_Result_OwnItemNameFormat", "{0}").replace("{0}", name),
                      "NameAndNumBg/ItemNum": loc("LABEL_PresentBox_Result_Value_IncreaseFormat", "{0}").replace("{0}", str(count))},
            sprites={"SingleSuccess/ItemIcon": gm.TICKET_ICON},
            active={"Content/SingleSuccess": True, "Content/SingleFailed": False, "Content/Multi": False,
                    "Content/Multi2": False, "Content/Caution": False})
    gm.keep_aspect(d, "SingleSuccess/ItemIcon")
    gm.ep.place_buttons(d, [("Footer/CenterButtonPosition", gm.ebutton("default", loc("BUTTON_Close", "閉じる")))])
    return d, CONTENT_SINGLE


BUTTON = "Footer/CenterButtonPosition"


def layers(count):
    """the dialog for `count` tickets as home page 2 draws it (gen_cards_ui: home.pak's gift sprites), each the bottom screen's size, premultiplied: the holder (its dim and the window, over nothing), the same without 閉じる, and 閉じる alone."""
    def holder(edit=None):
        d, h = result_dialog(count)
        total = gm.ep.window_height(h)
        assert total <= gm.POP_MAX_TOTAL
        root = gm.popup_holder(d, total)
        if edit:
            edit(root, next(n for p, n in root.walk() if p.endswith(BUTTON)))
        return gm.render(root, gm.CANVAS)

    def hide(root, button):
        button.active = False
    full = holder()
    under = holder(hide)
    face = holder(lambda root, button: gm.isolate(root, [button]))
    return full, under, face


def main(argv):
    out = argv[0]
    top = rgba(CAPTURE, (0, 0, gm.TW, gm.TH))
    base = rgba(HOME2)
    d, h = result_dialog(es.START_TICKETS, "--count-in-message" in argv)
    bottom = gm.popup(base, d, h)[0]
    gm.save(gm.pair(top, bottom), out)
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1:])

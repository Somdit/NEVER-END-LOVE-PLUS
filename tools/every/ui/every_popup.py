# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""EVERY's ContentSizeSetPopUp."""

POP_W, POP_HEADER, POP_FOOTER, POP_EXTRA = 726.0, 71.0, 107.0, 184.0

CONTENT_HEIGHTS = (100, 120, 160, 180, 200, 206, 220, 226, 228, 240, 244, 246, 252, 260, 274, 296, 308,
                   320, 340, 350, 354, 362, 370, 382, 400, 404, 408, 410, 428, 434, 444, 453, 460, 470,
                   494, 514, 515, 520, 524, 530, 544, 556, 560, 570, 580, 592, 598, 600, 624, 635, 640,
                   660, 670, 676, 695, 715, 720, 740, 745, 750, 751, 758, 775, 776, 783, 810, 820, 830,
                   855, 868, 880, 887, 920, 952, 960, 980, 1000, 1014, 1032, 1050, 1075, 1092, 1103, 1144)
CONTENT_NONE = 1075


def content_height(h, cap=None):
    v = min((c for c in CONTENT_HEIGHTS if c >= h), default=CONTENT_NONE)
    return v if cap is None else min(v, cap)


def window_height(content):
    """the window's height in EVERY units for a content height."""
    return content + POP_EXTRA


def band_heights(no_header_bg=False, no_footer_bg=False):
    """PopUpBgContentSizeSetter.SetContentHeight(content, isNoheaderBg, isNoFooterBg): the header and footer band heights it passes to SetHeaderFooterHeight, 0 for a band the dialog's BGType (DialogBgBase.BGType NoHeaderBg / NoFooterBg) leaves out."""
    return (0.0 if no_header_bg else POP_HEADER), (0.0 if no_footer_bg else POP_FOOTER)


def set_bands(bg, header, footer):
    for path, h in (("HeaderMask", header), ("FooterMask", footer)):
        r = bg.find(path).rt
        r["size"] = (r["size"][0], h)
    for path, t, b in (("CenterMask", header, footer), ("CenterMask/CenterMaskImage", -header, -footer)):
        r = bg.find(path).rt
        r.update(pos=(0.0, (b - t) / 2.0), size=(r["size"][0], -t - b))
    return bg


def place_buttons(dialog, buttons):
    """ButtonBase.CreateWithLabel(prefab, position): each button instantiated under its position node (path from the dialog root), centred on it at its own size."""
    for path, b in buttons:
        slot = dialog.find(path)
        b.rt = dict(b.rt, amin=(0.5, 0.5), amax=(0.5, 0.5), pos=(0.0, 0.0))
        b.active = True
        slot.children.append(b)
    return dialog

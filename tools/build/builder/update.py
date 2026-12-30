# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The builder's window for an update."""
import os
import re
import shutil
import sys

import builder
import install
from builder import Builder, QMainWindow
from texts import t

PLUGIN_ON_CARD = "luma/plugins/%s/lpdlc.3gx" % install.TID
OLD = os.path.join(builder.ROOT, "plugin", "old")


def replace_plugin(new, place, kept):
    """new in the place of the installed plugin: the old one is copied to kept, the new one written beside it, compared and only then renamed over it -> done?."""
    tmp = place + ".tmp"
    try:
        if install.sha256(new) == install.sha256(place):
            return True
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copyfile(place, kept)
        if install.sha256(kept) != install.sha256(place):
            return False
        shutil.copyfile(new, tmp)
        if install.sha256(tmp) != install.sha256(new):
            return False
        os.replace(tmp, place)
        return install.sha256(place) == install.sha256(new)
    except OSError:
        return False
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


class Update(Builder):
    def run_check(self):
        """the games' files are not needed here."""

    def read_check(self):
        """the games' files are not needed here."""

    def installed(self):
        return os.path.join(self.path["target"], *install.target_path(PLUGIN_ON_CARD, self.output["azahar"]).split("/"))

    def look_at_target(self):
        path, azahar = self.path["target"], self.output["azahar"]
        if not path or not os.path.isdir(path):
            return self.set_state("target", state="empty")
        name = "Azahar" if azahar else os.path.splitdrive(path)[0] if builder.is_drive_root(path) else os.path.basename(path)
        if azahar and not os.path.isdir(os.path.join(path, "sdmc")):
            self.set_state("target", state="bad", title=name, note=t("bad_azahar"))
        elif not os.path.isfile(self.installed()):
            self.set_state("target", state="bad", title=name, note=t("no_mod"))
        else:
            self.set_state("target", state="good", title=t("free", name, int(builder.free_gb(path))))

    def page_of(self, key):
        return dict(super().page_of(key), step=0)

    def show(self):
        QMainWindow.show(self)
        self.go("title")

    def go(self, at, way=1):
        if at == "title":
            self.at = at
            self.screen.show_page({"kind": "title", "start": t("update_to", builder.VERSION)}, way)
        elif at == "confirm":
            self.at = at
            azahar = self.output["azahar"]
            place = self.place_name() + (" " if azahar and t("yes") == "是" else "")
            self.screen.show_page({"kind": "confirm", "names": [], "place": "azahar" if azahar else "sd", "text": t("update_confirm", place)}, way)
        else:
            super().go(at, way)

    def pressed(self, name):
        if name.startswith("lang:"):
            super().pressed(name)
            self.go("title")
        elif name == "start":
            self.find_again()
            self.go("target")
        elif name == "next":
            self.go("confirm")
        elif name == "back":
            self.go("title", -1)
        else:
            super().pressed(name)

    def find_again(self):
        """a remembered place without the mod (another card, another letter of the drive) is looked for again."""
        if not self.path["target"] or not os.path.isfile(self.installed()):
            self.find_target()
        self.look_at_target()

    def build(self):
        if not os.path.isfile(self.installed()):
            self.look_at_target()
            return self.go("target", -1)
        kept = os.path.join(OLD, "lpdlc_%s.3gx" % (re.sub(r"\W", "", self.screen_name()) or "sd"))
        if not replace_plugin(builder.PLUGIN, self.installed(), kept):
            self.end = {"kind": "done", "failed": True, "log": False, "title": t("update_failed"), "note": t("update_check")}
            return self.go("done")
        self.save_output()
        note = t("done_azahar") if self.output["azahar"] else t("update_card") if builder.is_drive_root(self.path["target"]) else ""
        self.end = {"kind": "done", "title": t("update_done"), "note": note}
        self.go("done")

    def screen_name(self):
        return "Azahar" if self.output["azahar"] else os.path.splitdrive(self.path["target"])[0]


if __name__ == "__main__":
    sys.exit(builder.main(sys.argv[1:], Update))

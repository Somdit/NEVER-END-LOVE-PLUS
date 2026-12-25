# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The editor's 检查 panel."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import codegen

LEVELS = ("error", "warn", "info")


def _item(items, level, rule, msg, sc=None, st=None, fix=None):
    items.append({"level": level, "rule": rule, "msg": msg, "scene": (sc or {}).get("id"),
                  "scene_name": (sc or {}).get("name", ""), "girl": (sc or {}).get("girl"),
                  "step": (st or {}).get("id"), "fix": fix})


def project_checks(project, items):
    scenes = project.get("scenes", ())
    by_id = {sc.get("id"): sc for sc in scenes}
    try:
        import build
        for p in build.check_stems(project):
            _item(items, "error", "stem", "脚本 stem 冲突: %s（在 设置 里改）" % p)
    except Exception as e:
        _item(items, "info", "stem", "stem 检查没有运行: %s" % e)
    for level, sc, msg in codegen.query_checks(project):
        _item(items, level, "trigger", msg, sc)
    for sc in scenes:
        if sc.get("disabled"):
            continue
        for st in codegen.walk_steps(sc.get("steps")):
            if st.get("disabled") or st.get("type") != "call":
                continue
            tgt = str(st.get("target") or "")
            if not tgt or tgt == "key:":
                _item(items, "error", "call", "「调用场景」没有目标", sc, st)
                continue
            if not tgt.startswith("scene:"):
                continue
            callee = by_id.get(tgt[6:])
            if callee is None:
                continue
            if callee.get("disabled"):
                _item(items, "error", "call", "调用的场景「%s」已停用（不会构建）" % callee.get("name"), sc, st)
            elif callee.get("girl") != sc.get("girl"):
                _item(items, "warn", "call", "调用的场景「%s」是另一个女主角的（%s）" % (callee.get("name"), callee.get("girl")), sc, st)
            if callee is sc:
                _item(items, "error", "call", "场景调用了它自己（游戏里会无限递归）", sc, st)
            elif sc.get("frame", True) and callee.get("frame", True):
                _item(items, "info", "frame", "调用的场景「%s」结尾会 @setInterruptCamera(1)：返回后自动再设为 0"
                      % callee.get("name"), sc, st)


def dlc_checks(project, items):
    """content of the current mod pipeline: appended motions / parts, plugin builtins, the build's own sounds, DLC entry stems."""
    import pipeline
    gname = {"tkn": "愛花", "kby": "凛子", "ang": "寧々"}
    parts = {p["id"]: p for p in pipeline.dlc_parts()}
    dlc_stems = set(pipeline.dlc_stems())
    import catalog
    every_only = {n: v for n, v in catalog.consts()["ScriptMotionList"].items()
                  if v >= pipeline.FIRST_NEW_MOTION and not n.startswith("SCRIPT_")}
    for sc in project.get("scenes", ()):
        if sc.get("disabled"):
            continue
        g = sc.get("girl")
        for st in codegen.walk_steps(sc.get("steps")):
            if st.get("disabled"):
                continue
            t = st.get("type")
            if t == "motion":
                for which in ("motion", "next"):
                    m = pipeline.dlc_motion(st.get(which)) if st.get(which) else None
                    eid = every_only.get(str(st.get(which) or ''))
                    if eid is not None:
                        _item(items, "error", "dlc", "%s 是 EVERY 独有的动作名（id %d）：NLPP 没有它，这个 id 现在是追加动作 %s"
                              % (st.get(which), eid, (pipeline.dlc_motion(eid) or {}).get("gloss", "（未用）")), sc, st)
                        continue
                    if not m:
                        try:
                            if int(str(st.get(which) or ""), 0) >= pipeline.FIRST_NEW_MOTION:
                                _item(items, "error", "dlc", "动作 id %s 不在当前管线的追加动作里（1370-1466）" % st.get(which), sc, st)
                        except ValueError:
                            pass
                        continue
                    if g not in m["girls"]:
                        _item(items, "warn", "dlc", "追加动作 %s（%s）只为 %s 转换过：%s 会套用别人的动作数据"
                              % (m["id"], m["gloss"], "、".join(gname[x] for x in m["girls"]) or "（没有女孩）", gname.get(g, g)),
                              sc, st)
                    else:
                        _item(items, "info", "dlc", "追加动作 %s：需要完整构建的 code.ips（id 上限 1370 -> 1500、"
                              "0x2221bc 文件上限补丁）；只复制 romfs 时她会停在 T 姿势" % m["id"], sc, st)
            elif t == "outfit" and st.get("mode") == "cloth":
                try:
                    pid = int(str(st.get("item")), 0)
                except ValueError:
                    continue
                if pid < pipeline.FIRST_NEW_PART:
                    continue
                p = parts.get(pid)
                if not p:
                    _item(items, "error", "dlc", "部件 %d 不是追加部件（tools/every/outfit/new_parts.py NEW_PARTS）" % pid, sc, st)
                elif p["girl_key"] != g:
                    _item(items, "error", "dlc", "追加部件 %d 是 %s 的，不是 %s 的" % (pid, gname[p["girl_key"]], gname.get(g, g)), sc, st)
                else:
                    _item(items, "warn", "dlc", "追加部件 %d（%s）需要 DLC 插件（sdmc:/lpdlc/parts.bin）；存档只保存它的原版替身 %d"
                          "（docs/plugin/dlc-save.md 3），没有插件时游戏不认识这个部件" % (pid, p["name"], p["fallback"]), sc, st)
            elif t == "raw":
                ids = pipeline.plugin_calls(st.get("code"))
                if ids:
                    _item(items, "info", "plugin", "原始脚本调用插件内置函数 %s：没有插件时返回参数个数（docs/plugin/plugin.md 4.3）"
                          % ", ".join("@func_%d" % i for i in ids), sc, st)
            elif t in ("bgm", "env", "se", "intro") and str(st.get("sound") or "").startswith("EVR_"):
                snd = str(st.get("sound"))
                if snd.startswith(("EVR_UI_", "EVR_CV_")):
                    _item(items, "warn", "dlc", "%s 的 id 随声音选择变化（插件按名字播放它）：脚本里写死的 id 在下次构建可能指向别的声音"
                          % snd, sc, st)
                else:
                    _item(items, "info", "dlc", "%s 是完整构建追加到 LP2_CTR.bcsar 的声音（三个脚本目录 id 相同）" % snd, sc, st)
            elif t == "call":
                tgt = str(st.get("target") or "")
                if tgt.startswith("key:") and tgt[4:8] in dlc_stems:
                    _item(items, "info", "dlc", "调用 DLC 脚本 %s（完整构建里才有）" % tgt[4:], sc, st)


def run(project):
    codegen.normalize(project)
    rep = {"items": [], "steps": {}, "scenes": {}}
    project_checks(project, rep["items"])
    try:
        dlc_checks(project, rep["items"])
    except Exception as e:
        _item(rep["items"], "info", "dlc", "管线检查没有运行: %s" % e)
    for g in codegen.GIRLS:
        try:
            codegen.generate(project, g, "script", rep)
        except codegen.GenError as e:
            _item(rep["items"], "error", "gen", "%s: %s" % (g, e))
    for sid, s in rep["scenes"].items():
        for k, c, t in s["blocks"]:
            if not codegen.fits((c, t)):
                sc = codegen.find_scene(project, sid)
                _item(rep["items"], "error", "size", "块 %s 超过上限（代码 %d / %d，文字 %d / %d 字节）：游戏会截断并卡死"
                      % (k, c, codegen.SOB_MAX, t, codegen.SDL_MAX), sc)
    order = {sc.get("id"): i for i, sc in enumerate(project.get("scenes", ()))}
    rep["items"].sort(key=lambda it: (LEVELS.index(it["level"]), order.get(it["scene"], -1)))
    rep["limits"] = {"code": codegen.SOB_MAX, "text": codegen.SDL_MAX}
    rep["errors"] = sum(1 for it in rep["items"] if it["level"] == "error")
    rep["warnings"] = sum(1 for it in rep["items"] if it["level"] == "warn")
    return rep


def key_names(project, rep=None):
    """{block key: scene name} including the part blocks of split scenes."""
    out = {}
    stems = codegen.settings(project)["stems"]
    for sc in project.get("scenes", ()):
        if sc.get("block"):
            out[codegen.scene_key(project, sc)] = sc.get("name", "")
            base = codegen.PART_BASE + int(sc["block"]) * codegen.PART_MAX
            for n in range(1, codegen.PART_MAX):
                out["%s_%04d_0" % (stems[sc["girl"]], base + n)] = sc.get("name", "") + "（拆分块）"
    for sid, s in ((rep or {}).get("scenes") or {}).items():
        sc = codegen.find_scene(project, sid) or {}
        for k, _, _ in s["blocks"]:
            out.setdefault(k, sc.get("name", "") + "（拆分块）")
    return out


def format_errors(rep):
    lines = []
    for it in rep["items"]:
        if it["level"] == "error":
            lines.append("- %s%s" % ("场景「%s」: " % it["scene_name"] if it.get("scene") else "", it["msg"]))
    return "\n".join(lines)


def main(argv):
    """py tools/editor/lint.py PROJECT."""
    import json
    import catalog
    if not argv:
        print(main.__doc__)
        return 1
    p = json.load(open(os.path.join(catalog.WORK, "editor", "projects", argv[0] + ".json"), encoding="utf-8"))
    rep = run(p)
    for it in rep["items"]:
        print("%-5s %-7s %s%s" % (it["level"], it["rule"], "[%s] " % it["scene_name"] if it.get("scene") else "", it["msg"]))
    for sid, s in rep["scenes"].items():
        print("size %s: %s" % (s["key"], ", ".join("%s %d/%d" % tuple(b) for b in s["blocks"])))
    print("%d errors, %d warnings" % (rep["errors"], rep["warnings"]))
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

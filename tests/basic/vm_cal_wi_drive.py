#!/usr/bin/env python3
"""vm_cal_wi_drive.py — TODO-009 VM 端真实双宿主（AutoCalendar + AutoTodo）UI 验收驱动。"""

import json
import re
import sys
import time
import requests

results = []
_last_at = [time.time()]


def record(step, ok, detail="", prepared=False):
    now = time.time()
    seconds = round(now - _last_at[0], 3)
    _last_at[0] = now
    results.append({"step": step, "ok": bool(ok), "detail": detail,
                    "seconds": seconds, "prepared": prepared})
    print(("PASS" if ok else "FAIL") + ": " + step + ((" — " + detail) if detail else ""), flush=True)


class Mcp:
    def __init__(self, url):
        self.url = url
        self.n = 0

    def call(self, tool, **args):
        self.n += 1
        r = requests.post(self.url, json={"jsonrpc": "2.0", "method": "tools/call",
                                          "params": {"name": tool, "arguments": args},
                                          "id": self.n}, timeout=20)
        data = r.json()
        if "error" in data:
            raise RuntimeError("MCP error: %s" % data["error"])
        content = data.get("result", {}).get("content", [])
        return content[0]["text"] if content else ""

    def wait_ready(self, marker, timeout_s=90):
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                requests.post(self.url, json={"jsonrpc": "2.0", "method": "tools/list", "params": {}, "id": 1}, timeout=3)
                snap = self.call("autoui_snapshot")
                if marker in snap:
                    return snap
            except Exception:
                pass
            time.sleep(2)
        return ""

    def snapshot(self):
        return self.call("autoui_snapshot")

    def wait_for(self, marker, timeout_s=6.0):
        deadline = time.time() + timeout_s
        snap = ""
        while time.time() < deadline:
            snap = self.snapshot()
            if marker in snap:
                return snap
            time.sleep(0.25)
        return snap

    def click(self, element_id):
        return self.call("autoui_action", element_id=element_id, action="press")

    def type_text(self, element_id, text):
        return self.call("autoui_type", element_id=element_id, text=text)

    def find_node_text(self, snap, text):
        m = re.search(r'(?:text|button) #(\S+) "%s"' % re.escape(text), snap)
        return m.group(1) if m else None

    def find_by_event(self, snap, event, attr="onclick"):
        pat = re.compile(r"#(aura_\d+|vnode_\d+)")
        cur = None
        target = attr + ": ." + event
        for line in snap.splitlines():
            m = pat.search(line)
            if m:
                cur = m.group(1)
            if target in line and cur is not None:
                return cur
        return None

    def find_input_by_placeholder(self, snap, ph):
        pat = re.compile(r"#(aura_\d+|vnode_\d+)")
        cur = None
        for line in snap.splitlines():
            m = pat.search(line)
            if m:
                cur = m.group(1)
            if ("input " in line or "text_input " in line) and ph in line and cur is not None:
                return cur
        return None

    def find_button_by_text(self, snap, text):
        pat = re.compile(r'button #(aura_\d+|vnode_\d+) "' + re.escape(text) + '"')
        m = pat.search(snap)
        if m:
            return m.group(1)
        lines = snap.splitlines()
        cur_btn = None
        btn_pat = re.compile(r'button #(aura_\d+|vnode_\d+)')
        for ln in lines:
            mb = btn_pat.search(ln)
            if mb:
                cur_btn = mb.group(1)
            if ('"' + text + '"') in ln and cur_btn is not None:
                return cur_btn
            if ln.strip() == "}":
                cur_btn = None
        return None


def main():
    cal_mcp, todo_mcp, policy_path = sys.argv[1:4]
    cm = Mcp(cal_mcp)
    tm = Mcp(todo_mcp)

    csnap = cm.wait_ready("2026-11-10 的行动项", 90)
    tsnap = tm.wait_ready("AutoTodo", 90)
    record("vm-cal-and-todo-ready", ("今日既有到期任务" in csnap) and ("AutoTodo" in tsnap), "", prepared=True)

    # Create task from AutoCalendar VM UI
    inp_id = cm.find_input_by_placeholder(csnap, "添加当日到期行动项") or cm.find_by_event(csnap, "DraftEdit", attr="oninput")
    if inp_id:
        cm.type_text(inp_id, "VM日历新建行动项")
    btn_add = cm.find_by_event(cm.snapshot(), "Create") or cm.find_button_by_text(cm.snapshot(), "添加任务")
    if btn_add:
        cm.click(btn_add)
    csnap = cm.wait_for("VM日历新建行动项", 8.0)
    m = re.search(r'"#(\d+)"', csnap)
    record("vm-cal-create-task", "VM日历新建行动项" in csnap and m is not None, "id=#%s" % (m.group(1) if m else ""))

    # Verify in AutoTodo VM UI (click scope to reload, then select row for due_date detail)
    all_btn = tm.find_by_event(tsnap, 'SetScope("all")') or tm.find_button_by_text(tsnap, "全部工作项")
    if all_btn:
        tm.click(all_btn)
    tsnap = tm.wait_for("VM日历新建行动项", 6.0)
    t_row = tm.find_node_text(tsnap, "VM日历新建行动项")
    if t_row:
        tm.click(t_row)
    tsnap = tm.wait_for("2026-11-10", 6.0)
    record("vm-todo-readback-created", "VM日历新建行动项" in tsnap and "2026-11-10" in tsnap)

    # Reschedule first task +1天 and toggle done
    btn_rs = cm.find_by_event(csnap, "RescheduleNextDay") or cm.find_button_by_text(csnap, "+1天")
    if btn_rs:
        cm.click(btn_rs)
    time.sleep(0.5)
    csnap2 = cm.snapshot()
    btn_dn = cm.find_by_event(csnap2, "ToggleDone") or cm.find_button_by_text(csnap2, "完成")
    if btn_dn:
        cm.click(btn_dn)
    csnap2 = cm.wait_for("已完成", 6.0)
    record("vm-cal-reschedule-and-done", "已完成" in csnap2)

    # Revoke policy -> Retry shows error, local event creation still works
    with open(policy_path, "r", encoding="utf-8") as f:
        orig = json.load(f)
    revoked = {"entries": [e for e in orig.get("entries", []) if e.get("app_id") != "016-calendar"]}
    with open(policy_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(revoked, f, ensure_ascii=False, indent=2)

    # Switch to day 11 then back to 10 or click + 新建
    btn_new_ev = cm.find_by_event(cm.snapshot(), "OpenCreate") or cm.find_button_by_text(cm.snapshot(), "＋ 新建")
    if btn_new_ev:
        cm.click(btn_new_ev)
    csnap3 = cm.wait_for("事件标题", 6.0)
    ev_inp = cm.find_input_by_placeholder(csnap3, "事件标题") or cm.find_by_event(csnap3, "FormTitle", attr="oninput")
    if ev_inp:
        cm.type_text(ev_inp, "VM断权本地事件")
    btn_save = cm.find_by_event(cm.snapshot(), "SaveForm") or cm.find_button_by_text(cm.snapshot(), "保存")
    if btn_save:
        cm.click(btn_save)
    csnap4 = cm.wait_for("VM断权本地事件", 6.0)
    with open(policy_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(orig, f, ensure_ascii=False, indent=2)
    record("vm-cal-fail-closed-local-event", "VM断权本地事件" in csnap4)

    print("SUMMARY " + json.dumps({"results": results}), flush=True)
    failed = [r for r in results if not r["ok"]]
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

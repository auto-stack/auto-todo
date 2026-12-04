#!/usr/bin/env python3
"""vm_schedule_drive.py — TODO-008 VM 端日程、重复与近期7天验证驱动"""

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

    def find_by_attr(self, snap, substr):
        pat = re.compile(r"#(aura_\d+|vnode_\d+)")
        cur = None
        for line in snap.splitlines():
            m = pat.search(line)
            if m:
                cur = m.group(1)
            if substr in line and cur is not None:
                return cur
        return None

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


def main():
    mcp_url, today = sys.argv[1:3]
    mcp = Mcp(mcp_url)
    snap = mcp.wait_ready("AutoTodo", timeout_s=90)
    if not snap:
        record("vm-sched-ready", False, "not ready", prepared=True)
        print("SUMMARY " + json.dumps({"results": results}))
        sys.exit(1)
    record("vm-sched-ready", True, "", prepared=True)

    # 1. Open Creator, fill title + due + weekly, create
    btn_new = mcp.find_by_event(snap, 'OpenCreator("action")') or mcp.find_node_text(snap, "+ 新建")
    if btn_new:
        mcp.click(btn_new)
    snap = mcp.wait_for("创建", timeout_s=4.0)
    inp_title = mcp.find_by_attr(snap, 'placeholder: "输入工作项标题')
    inp_due = mcp.find_by_attr(snap, 'placeholder: "YYYY-MM-DD"')
    if inp_title:
        mcp.type_text(inp_title, "VM每周例会")
    if inp_due:
        mcp.type_text(inp_due, today)
    btn_w = mcp.find_by_event(snap, 'NewRecurrence("weekly")') or mcp.find_node_text(snap, "每周")
    if btn_w:
        mcp.click(btn_w)
    btn_cr = mcp.find_by_event(snap, "CreateNew") or mcp.find_node_text(snap, "创建")
    if btn_cr:
        mcp.click(btn_cr)
    snap = mcp.wait_for("VM每周例会", timeout_s=5.0)
    row_w0 = mcp.find_node_text(snap, "VM每周例会")
    if row_w0:
        mcp.click(row_w0)
        time.sleep(0.3)
    snap = mcp.snapshot()

    # 2. Switch to "近期 7 天"
    btn_up = mcp.find_by_event(snap, 'SetScope("upcoming")') or mcp.find_node_text(snap, "近期 7 天")
    if btn_up:
        mcp.click(btn_up)
    deadline_u = time.time() + 4.0
    while time.time() < deadline_u:
        snap = mcp.snapshot()
        if "远期目标" not in snap:
            break
        time.sleep(0.25)
    record("vm-v03-upcoming-scope",
           "VM每周例会" in snap and "远期目标" not in snap)

    # 3. Switch to All, select VM每周例会, edit status -> done, verify rollover
    btn_all = mcp.find_by_event(snap, 'SetScope("all")') or mcp.find_node_text(snap, "全部工作项")
    if btn_all:
        mcp.click(btn_all)
    snap = mcp.wait_for("VM每周例会", timeout_s=5.0)
    row = mcp.find_node_text(snap, "VM每周例会")
    if row:
        mcp.click(row)
        time.sleep(0.3)
    snap = mcp.snapshot()
    btn_edit = mcp.find_by_event(snap, "OpenEdit") or mcp.find_node_text(snap, "编辑")
    if btn_edit:
        mcp.click(btn_edit)
    snap = mcp.wait_for("保存", timeout_s=4.0)
    btn_done = mcp.find_by_event(snap, 'EditStatus("done")')
    if btn_done:
        mcp.click(btn_done)
    btn_save = mcp.find_by_event(snap, "CommitEdit") or mcp.find_node_text(snap, "保存")
    if btn_save:
        mcp.click(btn_save)
    time.sleep(0.5)
    snap = mcp.snapshot()
    cnt = snap.count("VM每周例会")
    record("vm-v03-recurrence-rollover", cnt >= 2, "count=%d" % cnt)

    print("SUMMARY " + json.dumps({"results": results}))
    if any(not r["ok"] for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()

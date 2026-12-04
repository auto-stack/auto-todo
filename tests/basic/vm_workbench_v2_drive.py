#!/usr/bin/env python3
"""vm_workbench_v2_drive.py — TODO-007 VM 端验证驱动"""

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
    mcp_url = sys.argv[1]
    mcp = Mcp(mcp_url)
    snap = mcp.wait_ready("AutoTodo", timeout_s=90)
    if not snap:
        record("vm-ready", False, "AutoTodo window not ready", prepared=True)
        print("SUMMARY " + json.dumps({"results": results}))
        sys.exit(1)

    # 1. Initial view = board (AUTO_TODO_INITIAL_VIEW=board)
    snap = mcp.wait_for("待开始", timeout_s=6.0)
    record("vm-v03-initial-view-board", "待开始" in snap and "进行中" in snap, "", prepared=True)

    # 2. Switch to Tree, refresh via All scope, check rollup & blocked
    btn_tree = mcp.find_by_event(snap, 'SetView("tree")') or mcp.find_node_text(snap, "路线树")
    if btn_tree:
        mcp.click(btn_tree)
        time.sleep(0.4)
    snap = mcp.snapshot()
    btn_all = mcp.find_by_event(snap, 'SetScope("all")') or mcp.find_node_text(snap, "全部工作项")
    if btn_all:
        mcp.click(btn_all)
        time.sleep(0.6)
    snap = mcp.wait_for("1/2 已交付", timeout_s=6.0)
    record("vm-v02-rollup-and-blocked", "1/2 已交付" in snap and "阻塞" in snap)

    # 3. Today scope filters out done (Alpha子任务一) and 2099-12-31 (Beta子任务二)
    btn_today = mcp.find_by_event(snap, 'SetScope("today")') or mcp.find_node_text(snap, "今天")
    if btn_today:
        mcp.click(btn_today)
    deadline_t = time.time() + 5.0
    while time.time() < deadline_t:
        snap = mcp.snapshot()
        if "Beta子任务二" not in snap and "Alpha子任务一" not in snap:
            break
        time.sleep(0.25)
    record("vm-v02-today-scope-filter",
           "Alpha主目标" in snap and "Beta子任务二" not in snap and "Alpha子任务一" not in snap,
           "btn=%s" % btn_today)

    # 4. All scope + search + blocked filter across Tree -> Board -> List
    btn_all2 = mcp.find_by_event(snap, 'SetScope("all")') or mcp.find_node_text(snap, "全部工作项")
    if btn_all2:
        mcp.click(btn_all2)
    snap = mcp.wait_for("Beta子任务二", timeout_s=6.0)
    inp_search = mcp.find_by_event(snap, "SetSearch", attr="oninput")
    if inp_search:
        mcp.type_text(inp_search, "beta")
        time.sleep(0.3)
    snap = mcp.snapshot()
    btn_blk = mcp.find_by_event(snap, 'SetFilter("blocked")')
    if btn_blk:
        mcp.click(btn_blk)
        time.sleep(0.3)
    snap = mcp.snapshot()
    btn_board = mcp.find_by_event(snap, 'SetView("board")') or mcp.find_node_text(snap, "看板")
    if btn_board:
        mcp.click(btn_board)
        time.sleep(0.4)
    snap_b = mcp.snapshot()
    btn_list = mcp.find_by_event(snap_b, 'SetView("list")') or mcp.find_node_text(snap_b, "清单")
    if btn_list:
        mcp.click(btn_list)
        time.sleep(0.4)
    snap_l = mcp.snapshot()
    record("vm-v02-search-filter-cross-view",
           "Beta子任务二" in snap_b and "Alpha主目标" not in snap_b
           and "Beta子任务二" in snap_l and "Alpha子任务一" not in snap_l)

    # 5. Switch to Tree, select Beta子任务二, edit notes & P0, save
    btn_tree2 = mcp.find_by_event(snap_l, 'SetView("tree")') or mcp.find_node_text(snap_l, "路线树")
    if btn_tree2:
        mcp.click(btn_tree2)
    snap = mcp.wait_for("Beta子任务二", timeout_s=5.0)
    row_beta = mcp.find_by_event(snap, "SelectItem") or mcp.find_node_text(snap, "Beta子任务二")
    if row_beta:
        mcp.click(row_beta)
        time.sleep(0.4)
    snap = mcp.snapshot()
    btn_edit = mcp.find_by_event(snap, "OpenEdit") or mcp.find_node_text(snap, "编辑")
    if btn_edit:
        mcp.click(btn_edit)
        time.sleep(0.5)
    snap = mcp.wait_for("保存", timeout_s=4.0)
    inp_notes = mcp.find_by_event(snap, "EditNotes", attr="oninput") or mcp.find_by_attr(snap, 'placeholder: "工作项备注')
    if inp_notes:
        mcp.type_text(inp_notes, "VM备注详情")
        time.sleep(0.2)
    btn_p0 = mcp.find_by_event(snap, 'EditPriority("P0")') or mcp.find_node_text(snap, "P0")
    if btn_p0:
        mcp.click(btn_p0)
        time.sleep(0.2)
    btn_save = mcp.find_by_event(snap, "CommitEdit") or mcp.find_node_text(snap, "保存")
    if btn_save:
        mcp.click(btn_save)
    snap = mcp.wait_for("VM备注详情", timeout_s=5.0)
    record("vm-v03-edit-details-persist", "VM备注详情" in snap and "P0" in snap,
           "row=%s edit=%s notes=%s p0=%s save=%s" % (row_beta, btn_edit, inp_notes, btn_p0, btn_save))

    print("SUMMARY " + json.dumps({"results": results}))
    if any(not r["ok"] for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()

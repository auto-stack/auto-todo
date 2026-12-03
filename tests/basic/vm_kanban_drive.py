#!/usr/bin/env python3
"""vm_kanban_drive.py — TODO-005 VM 端真实 UI 验收驱动（AutoUI MCP）。

用法: python vm_kanban_drive.py <mcp-url> <manual|git> [board-title]
"""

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

    def snapshot(self):
        return self.call("autoui_snapshot")

    def click(self, element_id):
        return self.call("autoui_action", element_id=element_id, action="press")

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

    def find_node_text(self, snap, text):
        m = re.search(r'(?:text|button) #(\S+) "%s"' % re.escape(text), snap)
        return m.group(1) if m else None


def main():
    url = sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else "manual"
    board_title = sys.argv[3] if len(sys.argv) > 3 else ("普通看板" if mode == "manual" else "计划A")

    deadline = time.time() + 90
    up = False
    while time.time() < deadline:
        try:
            requests.post(url, json={"jsonrpc": "2.0", "method": "tools/list", "params": {}, "id": 1}, timeout=3)
            up = True
            break
        except Exception:
            time.sleep(2)
    record("vm-mcp-ready", up, url, prepared=True)
    if not up:
        print("SUMMARY " + json.dumps({"results": results}))
        sys.exit(1)

    mcp = Mcp(url)
    snap = ""
    deadline = time.time() + 60
    while time.time() < deadline:
        snap = mcp.snapshot()
        if "AutoTodo" in snap:
            break
        time.sleep(2)
    # Trigger SetScope("all") to reload boards after API pre-import
    all_btn_init = mcp.find_node_text(snap, "全部工作项")
    if all_btn_init:
        mcp.click(all_btn_init)
        time.sleep(1.0)
    deadline2 = time.time() + 20
    while time.time() < deadline2:
        snap = mcp.snapshot()
        if board_title in snap:
            break
        time.sleep(1.5)
    record("vm-shell", "AutoTodo" in snap and board_title in snap, "board in sidebar", prepared=True)

    bid_node = mcp.find_node_text(snap, board_title)
    if bid_node:
        mcp.click(bid_node)
        time.sleep(1.0)
    snap = mcp.snapshot()

    if mode == "manual":
        record("vm-v02-manual-opened", "手动卡一" in snap and "进行中卡" in snap and "完成卡" in snap, "")
        inp = mcp.find_by_event(snap, "ManualNewTitle", attr="oninput")
        add_btn = mcp.find_by_event(snap, "ManualAddCard")
        if inp and add_btn:
            mcp.call("autoui_type", element_id=inp, text="VM手动卡-新增")
            time.sleep(0.3)
            mcp.click(add_btn)
            time.sleep(1.0)
        snap = mcp.snapshot()
        record("vm-v02-manual-add", "VM手动卡-新增" in snap, "")

        # Select 手动卡二 & verify same id in 全部工作项
        c2 = mcp.find_node_text(snap, "手动卡二")
        if c2:
            mcp.click(c2)
            time.sleep(0.5)
        snap = mcp.snapshot()
        m_id = re.search(r"#(\d+)", snap)
        cid = m_id.group(1) if m_id else ""
        all_btn = mcp.find_node_text(snap, "全部工作项")
        if all_btn:
            mcp.click(all_btn)
            time.sleep(1.0)
        snap = mcp.snapshot()
        c2_all = mcp.find_node_text(snap, "手动卡二")
        if c2_all:
            mcp.click(c2_all)
            time.sleep(0.5)
        snap = mcp.snapshot()
        record("vm-v02-cross-view-same-id", cid != "" and ("#%s" % cid) in snap, "id=#%s" % cid)
    else:
        record("vm-v03-git-opened", "只读来源" in snap and "Drafting" in snap and "Executing" in snap, "")
        no_write = ("▶" not in snap) and ("◀" not in snap) and ("×" not in snap)
        record("vm-v04-git-no-write", no_write, "")
        src_btn = mcp.find_by_event(snap, "OpenGitSource")
        if src_btn:
            mcp.click(src_btn)
            time.sleep(0.8)
        snap = mcp.snapshot()
        record("vm-v03-git-source", "plan_id:" in snap or "docs/plans" in snap, "")
        tree_btn = mcp.find_node_text(snap, "路线树")
        if tree_btn:
            mcp.click(tree_btn)
            time.sleep(0.7)
        snap = mcp.snapshot()
        record("vm-v03-git-tree", "T-01" in snap or "Plan" in snap or "路线图" in snap, "")

    print("SUMMARY " + json.dumps({"results": results}))
    sys.exit(0 if all(r["ok"] for r in results) else 1)


if __name__ == "__main__":
    main()

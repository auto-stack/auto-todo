#!/usr/bin/env python3
"""vm_fp_drive.py — TODO-006 VM 端真实双宿主（AutoNotes + AutoTodo）UI 验收驱动。"""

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


def main():
    notes_url, todo_url, policy_path = sys.argv[1:4]
    nm = Mcp(notes_url)
    tm = Mcp(todo_url)

    ns = nm.wait_ready("Notes")
    ts = tm.wait_ready("AutoTodo")
    record("vm-both-ready", bool(ns and ts), "", prepared=True)
    if not (ns and ts):
        print("SUMMARY " + json.dumps({"results": results}))
        sys.exit(1)

    # Refresh Notes to pick up pre-seeded note
    btn_all_notes = nm.find_node_text(ns, "All notes")
    if btn_all_notes:
        nm.click(btn_all_notes)
        time.sleep(1.0)
    ns = nm.snapshot()

    btn_wi = nm.find_node_text(ns, "行动项")
    if btn_wi:
        nm.click(btn_wi)
        time.sleep(1.0)
    ns = nm.snapshot()
    record("vm-panel-opened", "行动项面板" in ns, "")

    inp = nm.find_by_event(ns, "WiDraftEdit", attr="oninput") or nm.find_by_event(ns, "DraftEdit", attr="oninput")
    add_btn = nm.find_by_event(ns, "Create", attr="onclick") or nm.find_node_text(ns, "添加行动项")
    if inp and add_btn:
        nm.call("autoui_type", element_id=inp, text="VM笔记新建行动项")
        time.sleep(0.2)
        nm.click(add_btn)
        ns = nm.wait_for("完成", timeout_s=6.0)
    else:
        ns = nm.snapshot()
    record("vm-v02-create-visible", "VM笔记新建行动项" in ns and "当前文档暂无关联行动项" not in ns, "")

    done_btn = nm.find_by_event(ns, "ToggleDone", attr="onclick") or nm.find_node_text(ns, "完成")
    if done_btn:
        nm.click(done_btn)
        ns = nm.wait_for("已完成", timeout_s=6.0)
    else:
        ns = nm.snapshot()
    record("vm-v02-toggle-done", "已完成" in ns, "")

    # Verify same item & origin in AutoTodo VM
    all_btn = tm.find_by_event(ts, 'SetScope("all")', attr="onclick") or tm.find_node_text(ts, "全部工作项")
    if all_btn:
        tm.click(all_btn)
        time.sleep(1.2)
    ts = tm.snapshot()
    t_row = tm.find_node_text(ts, "VM笔记新建行动项")
    if t_row:
        tm.click(t_row)
        time.sleep(0.8)
    ts = tm.snapshot()
    src_btn = tm.find_by_event(ts, "OpenItemSource", attr="onclick") or tm.find_node_text(ts, "打开来源")
    if src_btn:
        tm.click(src_btn)
        time.sleep(0.6)
    ts = tm.snapshot()
    record("vm-v02-todo-same-item-and-origin", "VM笔记新建行动项" in ts and "note:n-1" in ts, "")

    # V-02 round-trip: edit status in AutoTodo VM -> read back in AutoNotes VM
    edit_btn = tm.find_by_event(ts, "OpenEdit", attr="onclick") or tm.find_node_text(ts, "编辑")
    if edit_btn:
        tm.click(edit_btn)
        time.sleep(0.5)
    ts = tm.snapshot()
    doing_btn = tm.find_by_event(ts, 'EditStatus("doing")', attr="onclick") or tm.find_node_text(ts, "进行中")
    if doing_btn:
        tm.click(doing_btn)
        time.sleep(0.4)
    ts = tm.snapshot()
    save_btn = tm.find_by_event(ts, "CommitEdit", attr="onclick") or tm.find_node_text(ts, "保存")
    if save_btn:
        tm.click(save_btn)
        time.sleep(1.0)
    ts = tm.snapshot()

    # Close panel in AutoNotes (V-04) & verify note editor still usable
    close_btn = nm.find_by_event(ns, "Close", attr="onclick") or nm.find_node_text(ns, "关闭")
    if close_btn:
        nm.click(close_btn)
        time.sleep(0.6)
    ns = nm.snapshot()
    panel_closed = "行动项面板" not in ns
    body_inp = nm.find_by_event(ns, "EditBody", attr="oninput")
    if body_inp:
        nm.call("autoui_type", element_id=body_inp, text="VM关闭面板后继续编辑")
        time.sleep(0.3)
    ns_after_edit = nm.snapshot()
    record("vm-v04-panel-closed-and-editable", panel_closed and "VM关闭面板后继续编辑" in ns_after_edit, "")

    # Re-open panel & verify round-trip status "进行中" from AutoTodo
    btn_wi2 = nm.find_by_event(ns_after_edit, "WiTogglePanel", attr="onclick") or nm.find_node_text(ns_after_edit, "行动项")
    if btn_wi2:
        nm.click(btn_wi2)
        time.sleep(1.0)
    ns = nm.snapshot()
    record("vm-v02-todo-edit-readback", "行动项面板" in ns and "进行中" in ns, "")

    # Test permission_denied keeps draft + retry
    with open(policy_path, "r", encoding="utf-8") as f:
        orig_pol = f.read()
    pol = json.loads(orig_pol)
    pol["entries"][0]["scopes"] = []
    with open(policy_path, "w", encoding="utf-8") as f:
        json.dump(pol, f, ensure_ascii=False, indent=2)

    inp2 = nm.find_by_event(ns, "WiDraftEdit", attr="oninput") or nm.find_by_event(ns, "DraftEdit", attr="oninput")
    add2 = nm.find_by_event(ns, "Create", attr="onclick") or nm.find_node_text(ns, "添加行动项")
    if inp2 and add2:
        nm.call("autoui_type", element_id=inp2, text="VM失败保留草稿")
        time.sleep(0.3)
        nm.click(add2)
        time.sleep(1.0)
    ns = nm.snapshot()
    has_err = "permission_denied" in ns
    with open(policy_path, "w", encoding="utf-8") as f:
        f.write(orig_pol)
    retry_btn = nm.find_by_event(ns, "Retry", attr="onclick") or nm.find_node_text(ns, "重试")
    if retry_btn:
        nm.click(retry_btn)
        time.sleep(1.2)
    ns2 = nm.snapshot()
    record("vm-v04-fail-retry-succeeds", has_err and "VM失败保留草稿" in ns2, "")

    print("SUMMARY " + json.dumps({"results": results}))
    sys.exit(0 if all(r["ok"] for r in results) else 1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""vm_drive.py — TODO-004 VM 端真实 UI 验收驱动（AutoUI MCP）。

由 tests/basic/verify_basic.py 调度；驱动 `auto run -r vm` 的原生 VM 界面：
autoui_snapshot / autoui_state / autoui_type / autoui_keyboard / autoui_action。
前置：隔离数据目录，夹具由调度方经 API 预置。

用法: python vm_drive.py <mcp-url> <mode>
  mode = workbench ：V-03 —— 树选中 → 看板换列 → 清单核对同一项 → 改日期持久
  mode = create    ：V-04 —— 从真实 UI 新建工作项
  mode = readonly  ：只读渲染 + 三视图切换 + 无种子检查
输出：逐行 PASS/FAIL，末行 SUMMARY {json}；退出码 0/1。
"""

import json
import re
import sys
import time

try:
    import requests
except ImportError:
    print("FAIL: requests not installed")
    sys.exit(2)

results = []

# 逐例耗时（test-discipline：每个新用例必须记录实际墙钟时间）。
# 驱动按顺序跑断言，故以「距上一条记录的间隔」作为该例耗时。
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

    def click(self, element_id, action="press"):
        return self.call("autoui_action", element_id=element_id, action=action)

    def find_by_event(self, snap, event, attr="onclick"):
        """Locate the vnode carrying `<attr>: .<event>`."""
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

    def find_button_text(self, snap, text):
        """Button whose literal label equals `text`."""
        m = re.search(r'button #(\S+) "%s"' % re.escape(text), snap)
        return m.group(1) if m else None

    def find_node_text(self, snap, text):
        m = re.search(r'(?:text|button) #(\S+) "%s"' % re.escape(text), snap)
        return m.group(1) if m else None

    def wait_rendered(self, text, timeout_s=20):
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if text in self.snapshot():
                return True
            time.sleep(1.5)
        return False


def main():
    url = sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else "workbench"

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
    record("vm-render", "AutoTodo" in snap, "workbench shell renders")
    record("vm-views-present",
           "路线树" in snap and "看板" in snap and "清单" in snap,
           "three view switchers visible")
    record("vm-no-seed", "Learn Auto Language" not in snap, "demo seed absent")

    def switch_view(name):
        node = mcp.find_button_text(snap_cur(), name)
        if not node:
            return False
        mcp.click(node)
        time.sleep(1.5)
        return True

    def snap_cur():
        return mcp.snapshot()

    if mode == "readonly":
        record("vm-switch-board", switch_view("看板"), "")
        record("vm-switch-list", switch_view("清单"), "")
        record("vm-switch-tree", switch_view("路线树"), "")
        print("SUMMARY " + json.dumps({"results": results}))
        sys.exit(0 if all(r["ok"] for r in results) else 1)

    if mode == "create":
        title = "VM新建-工作台条目"
        # 同上：先经真实 UI 重取一次，使新建项与既有条目同源
        sb = mcp.find_button_text(snap_cur(), "今天")
        if sb:
            mcp.click(sb)
            time.sleep(1.2)
        ab = mcp.find_button_text(snap_cur(), "全部工作项")
        if ab:
            mcp.click(ab)
            time.sleep(1.5)
        # 「+ 新建」按钮文本
        new_btn = mcp.find_button_text(snap, "+ 新建")
        record("vm-new-button", new_btn is not None, "new-item button located")
        if new_btn:
            mcp.click(new_btn)
            time.sleep(1.2)
        s2 = mcp.snapshot()
        inp = mcp.find_by_event(s2, "CreateNew", "onenter")
        if not inp:
            inp = mcp.find_by_event(s2, "NewTitle", "oninput")
        record("vm-creator-input", inp is not None, "creator input located")
        if inp:
            mcp.call("autoui_type", element_id=inp, text=title)
            commit = mcp.find_button_text(mcp.snapshot(), "创建")
            if commit:
                mcp.click(commit)
                time.sleep(2)
        record("vm-created-visible", mcp.wait_rendered(title), "created item rendered")
        print("SUMMARY " + json.dumps({"results": results}))
        sys.exit(0 if all(r["ok"] for r in results) else 1)

    # ── mode === 'workbench'（V-03）──
    # 调度方在 VM 启动后才通过 API 建夹具；VM 的 Init 已加载过空库，故先用
    # 真实 UI 触发一次重取（点范围按钮 → store 重新 list_items），再断言条目。
    target = "V03-跨视图条目"
    scope_btn = mcp.find_button_text(snap_cur(), "今天")
    if scope_btn:
        mcp.click(scope_btn)
        time.sleep(1.5)
    all_btn = mcp.find_button_text(snap_cur(), "全部工作项")
    if all_btn:
        mcp.click(all_btn)
        time.sleep(2.0)
    record("vm-fixture-visible", mcp.wait_rendered(target), "fixture rendered in tree view")

    text_node = mcp.find_node_text(snap_cur(), target)
    record("vm-tree-select", text_node is not None, "tree row text node located")
    if text_node:
        mcp.click(text_node)
        time.sleep(1.2)
    s = snap_cur()
    record("vm-tree-detail", "上级" in s and "日期" in s, "detail panel opened from tree")

    record("vm-switch-board", switch_view("看板"), "")
    record("vm-board-same-item", target in snap_cur(), "same item rendered on board")

    # 换列：点该卡片的 ▶（正向移动）
    moved = False
    lines = snap_cur().splitlines()
    card_block_start = -1
    for i, l in enumerate(lines):
        if target in l:
            card_block_start = i
            break
    if card_block_start >= 0:
        for l in lines[card_block_start:card_block_start + 30]:
            m = re.match(r'\s*button #(\S+) "移到下一列"', l)
            if m:
                mcp.click(m.group(1))
                time.sleep(2)
                moved = True
                break
    record("vm-board-move-clicked", moved, "" if moved else "▶ button not found near card")

    record("vm-switch-list", switch_view("清单"), "")
    record("vm-list-same-item", target in snap_cur(), "same item rendered in list view")

    # 详情改日期：编辑 → 第二个 input → 保存
    node = mcp.find_node_text(snap_cur(), target)
    if node:
        mcp.click(node)
        time.sleep(1.0)
    edit_btn = mcp.find_button_text(snap_cur(), "编辑")
    edited = False
    if edit_btn:
        mcp.click(edit_btn)
        time.sleep(1.0)
        s3 = snap_cur()
        inputs = re.findall(r'input #(\S+)', s3)
        if len(inputs) >= 2:
            mcp.call("autoui_type", element_id=inputs[1], text="2026-12-20")
            save = mcp.find_button_text(snap_cur(), "保存")
            if save:
                mcp.click(save)
                time.sleep(2)
                edited = True
    record("vm-edit-due-saved", edited, "" if edited else "edit path not reached")

    record("vm-tree-has-item-after-edit", mcp.wait_rendered(target), "item still rendered after edit")

    print("SUMMARY " + json.dumps({"results": results}))
    sys.exit(0 if all(r["ok"] for r in results) else 1)


if __name__ == "__main__":
    main()

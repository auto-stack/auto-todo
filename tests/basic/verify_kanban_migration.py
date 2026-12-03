#!/usr/bin/env python3
"""TODO-005: AutoKanban manual + Git plan board migration verification.

Usage:
    python tests/basic/verify_kanban_migration.py --api-only
    python tests/basic/verify_kanban_migration.py --ui-only --profile vue
    python tests/basic/verify_kanban_migration.py --ui-only --profile vm
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_basic as vb

REPO = vb.REPO
KANBAN_REPO = os.path.normpath(os.path.join(REPO, "..", "auto-kanban"))
OS_REPO = os.path.normpath(os.path.join(REPO, "..", "auto-os"))

results = []
timings = []
_case_start = [None]


def begin_case():
    _case_start[0] = time.time()


def record(step, ok, detail="", prepared=False):
    elapsed = None
    if _case_start[0] is not None:
        elapsed = time.time() - _case_start[0]
        timings.append({"step": step, "seconds": round(elapsed, 3), "prepared": prepared})
        _case_start[0] = None
    suffix = ""
    if elapsed is not None and elapsed > 10.0 and not prepared:
        suffix = " [SLOW %.3fs]" % elapsed
    results.append({"step": step, "ok": bool(ok), "detail": detail,
                    "seconds": elapsed, "prepared": prepared})
    print(("PASS" if ok else "FAIL") + ": " + step +
          ((" — " + detail) if detail else "") + suffix, flush=True)
    return ok


def alloc_ports(n):
    import socket
    socks = []
    ports = []
    while len(ports) < n:
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        if p not in ports:
            socks.append(s)
            ports.append(p)
        else:
            s.close()
    for s in socks:
        s.close()
    return ports


def alloc_high_port():
    return alloc_ports(1)[0]


def start_kanban_service(cli, port, data_dir, extra_env=None, fault=None, log_path=None):
    env = dict(os.environ)
    env["AUTO_TODO_DATA"] = data_dir
    if fault:
        env["AUTO_TODO_FAULT"] = fault
    if extra_env:
        env.update(extra_env)
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [cli, "service", "--server", "rust", "--back-port", str(port)],
        cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    return proc, log


def start_kanban_verified(cli, port, data_dir, log_path, extra_env=None, fault=None, timeout_s=900):
    proc, log = start_kanban_service(cli, port, data_dir, extra_env=extra_env, fault=fault, log_path=log_path)
    backend = vb.wait_ready(port, proc=proc, timeout_s=timeout_s)
    return proc, log, backend


def write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def build_git_fixtures(workdir):
    """Build isolated multi-repo Git plan fixtures + boards.json."""
    repo_a = os.path.join(workdir, "repo-a")
    repo_b = os.path.join(workdir, "repo-b")
    repo_empty = os.path.join(workdir, "repo-empty")
    os.makedirs(os.path.join(repo_empty, "docs", "plans"), exist_ok=True)

    # repo-a: 5 states + legacy draft + phase/T-NN anchors + depends_on + duplicate + anchor_conflict + archived/
    write_text(os.path.join(repo_a, "docs", "plans", "101-active.md"), """---
plan_id: PLAN-101
status: executing
feature_name: 活跃计划A
current_step: 3
total_steps: 7
updated_at: 2026-12-01
depends_on: ["PLAN-102", "PLAN-404-MISSING"]
---

# PLAN-101

### Phase 1：基础
- [x] T-01 完成骨架
- [ ] T-02 联调测试
- [ ] T-02 重复锚点测试
""")
    write_text(os.path.join(repo_a, "docs", "plans", "102-draft.md"), """---
plan_id: PLAN-102
status: draft
feature_name: 停泊草案
updated_at: 2026-11-20
---
body
""")
    write_text(os.path.join(repo_a, "docs", "plans", "103-exec-done.md"), """---
plan_id: PLAN-103
status: execution_done
feature_name: 待复审计划
current_step: 4
total_steps: 4
updated_at: 2026-12-01
---
body
""")
    write_text(os.path.join(repo_a, "docs", "plans", "104-reviewed.md"), """---
plan_id: PLAN-104
status: reviewed
feature_name: 已复审待合入
current_step: 5
total_steps: 5
updated_at: 2026-12-02
---
body
""")
    write_text(os.path.join(repo_a, "docs", "plans", "105-dup-1.md"), """---
plan_id: PLAN-999
status: drafting
feature_name: 重复一号
---
a
""")
    write_text(os.path.join(repo_a, "docs", "plans", "106-dup-2.md"), """---
plan_id: PLAN-999
status: drafting
feature_name: 重复二号
---
b
""")
    write_text(os.path.join(repo_a, "docs", "plans", "archive", "090-delivered.md"), """---
plan_id: PLAN-090
status: archived
feature_name: 已交付历史
updated_at: 2026-11-01
---
completion_kind:delivered
""")
    write_text(os.path.join(repo_a, "docs", "plans", "archived", "091-unknown.md"), """# 无头历史文档
legacy notes without frontmatter
""")

    # repo-b: same PLAN-101 ID to prove cross-repo isolation
    write_text(os.path.join(repo_b, "docs", "plans", "101-other.md"), """---
plan_id: PLAN-101
status: drafting
feature_name: 仓库B同号计划
updated_at: 2026-12-02
---
repo b content
""")

    boards_path = os.path.join(workdir, "boards.json")
    boards_cfg = {
        "boards": [
            {"id": "manual", "title": "普通看板", "kind": "manual", "root_env": ""},
            {"id": "repo-a", "title": "计划A", "kind": "lang_plans", "root_env": "AUTO_KANBAN_REPO_A", "repo_key": "repo-a"},
            {"id": "repo-b", "title": "计划B", "kind": "lang_plans", "root_env": "AUTO_KANBAN_REPO_B", "repo_key": "repo-b"},
            {"id": "missing", "title": "缺失源", "kind": "lang_plans", "root_env": "AUTO_KANBAN_MISSING", "repo_key": "missing"},
            {"id": "empty", "title": "空计划板", "kind": "lang_plans", "root_env": "AUTO_KANBAN_EMPTY", "repo_key": "empty"},
            {"id": "os-roadmap", "title": "AutoOS路线", "kind": "lang_plans", "root_env": "AUTO_OS_ROOT", "repo_key": "auto-os",
             "roadmap_file": "docs/roadmaps/autonix-software-install.md"}
        ]
    }
    write_text(boards_path, json.dumps(boards_cfg, ensure_ascii=False, indent=2))
    extra_env = {
        "AUTO_KANBAN_BOARDS": boards_path,
        "AUTO_KANBAN_REPO_A": repo_a,
        "AUTO_KANBAN_REPO_B": repo_b,
        "AUTO_KANBAN_MISSING": os.path.join(workdir, "does-not-exist"),
        "AUTO_KANBAN_EMPTY": repo_empty,
        "AUTO_OS_ROOT": OS_REPO,
    }
    return boards_path, repo_a, repo_b, extra_env


def api_battery(cli, workdir):
    boards_path, repo_a, repo_b, extra_env = build_git_fixtures(workdir)
    manual_src = os.path.join(workdir, "manual.json")
    shutil.copyfile(os.path.join(KANBAN_REPO, "tests", "testdata", "manual", "manual.template.json"), manual_src)
    src_hash = vb.sha256_file(manual_src)
    extra_env["AUTO_KANBAN_DATA"] = manual_src

    port = vb.alloc_port()
    B = "http://127.0.0.1:%d" % port
    data = os.path.join(workdir, "api-data")
    os.makedirs(data, exist_ok=True)
    logp = os.path.join(workdir, "api.log")
    proc, log, backend = start_kanban_verified(cli, port, data, logp, extra_env=extra_env)
    try:
        if not record("api-service-ready", backend is not None, "port %d" % port, prepared=True):
            return

        # V-01a: Real manual board import + field-by-field & order reconciliation
        begin_case()
        code, res = http_post(B + "/api/kanban/import-manual", {
            "board_id": "manual", "board_title": "普通看板", "boards_path": "", "manual_path": ""
        })
        ok_imp = code == 200 and res.get("ok") is True and res.get("replayed") is False and res.get("receipt", {}).get("card_count") == 5
        record("v01-manual-import-ok", ok_imp, json.dumps(res, ensure_ascii=False)[:140])

        begin_case()
        _, items_r = vb.http("GET", B + "/api/items")
        items = [it for it in items_r.get("items", []) if it.get("board_id") == "manual"]
        got_fields = [(it["source_ref"].split(":")[-1], it["title"], it["status"], it["priority"], it["sort_order"], it["notes"]) for it in items]
        want_fields = [
            ("m1", "手动卡一", "todo", "P0", 0, '第一行\n第二行 "引号"'),
            ("m2", "手动卡二", "todo", "P2", 1, ""),
            ("m3", "手动卡三", "todo", "P1", 2, ""),
            ("m4", "进行中卡", "doing", "P2", 0, ""),
            ("m5", "完成卡", "done", "P1", 0, ""),
        ]
        record("v01-manual-fields-order-reconciled", sorted(got_fields) == sorted(want_fields), "count=%d" % len(items))

        # V-01b: Idempotent replay on identical snapshot
        begin_case()
        _, rep = http_post(B + "/api/kanban/import-manual", {
            "board_id": "manual", "board_title": "普通看板", "boards_path": "", "manual_path": ""
        })
        _, items_after = vb.http("GET", B + "/api/items")
        record("v01-idempotent-replay",
               rep.get("ok") is True and rep.get("replayed") is True and len(items_after.get("items", [])) == 5 and vb.sha256_file(manual_src) == src_hash,
               "replayed=%s count=%d" % (rep.get("replayed"), len(items_after.get("items", []))))

        # V-01c: Changed snapshot produces diff without duplicate import
        begin_case()
        changed_src = os.path.join(workdir, "manual-changed.json")
        with open(manual_src, "r", encoding="utf-8") as f:
            mj = json.load(f)
        mj["cards"] = [c for c in mj["cards"] if c["id"] != "m5"] + [
            {"id": "m6", "title": "新增卡", "detail": "", "column": "todo", "priority": "P2", "order": 3, "updated_at": "2026-12-03"}
        ]
        write_text(changed_src, json.dumps(mj, ensure_ascii=False))
        _, chg = http_post(B + "/api/kanban/import-manual", {
            "board_id": "manual", "board_title": "普通看板", "boards_path": "", "manual_path": changed_src
        })
        diff = json.loads(chg.get("diff_json") or "{}")
        record("v01-snapshot-changed-diff",
               chg.get("ok") is False and chg.get("err_code") == "snapshot_changed" and diff.get("added_ids") == ["m6"] and diff.get("removed_ids") == ["m5"],
               json.dumps(diff, ensure_ascii=False))

        # V-01d: Bad records + duplicate card ID rejected atomically on fresh board_id
        begin_case()
        bad_col = os.path.join(workdir, "bad-col.json")
        write_text(bad_col, json.dumps({"cards": [{"id": "m1", "title": "x", "column": "bogus", "priority": "P2", "order": 0}]}))
        bh1 = vb.sha256_file(bad_col)
        _, r_bad = http_post(B + "/api/kanban/import-manual", {"board_id": "manual-bad", "board_title": "", "boards_path": "", "manual_path": bad_col})
        _, it_bad = vb.http("GET", B + "/api/items")
        bad_items = [it for it in it_bad.get("items", []) if it.get("board_id") == "manual-bad"]
        record("v01-bad-record-rollback",
               r_bad.get("ok") is False and r_bad.get("err_code") == "invalid_source" and len(bad_items) == 0 and vb.sha256_file(bad_col) == bh1,
               r_bad.get("err_code", ""))

        begin_case()
        dup_id = os.path.join(workdir, "dup-id.json")
        write_text(dup_id, json.dumps({"cards": [
            {"id": "m1", "title": "a", "column": "todo", "priority": "P2", "order": 0},
            {"id": "m1", "title": "b", "column": "todo", "priority": "P2", "order": 1},
        ]}))
        _, r_dup = http_post(B + "/api/kanban/import-manual", {"board_id": "manual-bad", "board_title": "", "boards_path": "", "manual_path": dup_id})
        _, it_dup = vb.http("GET", B + "/api/items")
        dup_items = [it for it in it_dup.get("items", []) if it.get("board_id") == "manual-bad"]
        record("v01-dup-card-id-rollback",
               r_dup.get("ok") is False and r_dup.get("err_code") == "duplicate_card_id" and len(dup_items) == 0,
               r_dup.get("err_code", ""))

        # V-03a: Git board 5-states + legacy draft/parked + progress + archive_outcome + diagnostics
        begin_case()
        _, ga = vb.http("GET", B + "/api/git-boards/repo-a")
        cols = {c["plan_id"]: (c["column"], c["badge"], c["progress"], c["archive_outcome"], c["stable_id"]) for c in ga.get("cards", [])}
        diag_kinds = [d["kind"] for d in ga.get("diagnostics", [])]
        ok_ga = (
            ga.get("state") == "ok"
            and cols.get("PLAN-101") == ("executing", "", "3/7", "", "git:repo-a:PLAN-101")
            and cols.get("PLAN-102") == ("drafting", "parked", "—", "", "git:repo-a:PLAN-102")
            and cols.get("PLAN-103") == ("execution_done", "", "4/4", "", "git:repo-a:PLAN-103")
            and cols.get("PLAN-104") == ("reviewed", "", "5/5", "", "git:repo-a:PLAN-104")
            and cols.get("PLAN-090") == ("archived", "", "—", "delivered", "git:repo-a:PLAN-090")
            and cols.get("091-unknown") == ("archived", "", "—", "unknown", "git:repo-a:091-unknown")
            and len([c for c in ga.get("cards", []) if c["plan_id"] == "PLAN-999"]) == 2
            and "duplicate_id" in diag_kinds
            and "anchor_conflict" in diag_kinds
            and "dangling_ref" in diag_kinds
        )
        record("v03-git-5states-and-diagnostics", ok_ga, "cards=%d diags=%s" % (len(ga.get("cards", [])), diag_kinds))

        # V-03b: Cross-repo ID isolation (PLAN-101 in repo-a vs repo-b)
        begin_case()
        _, gb = vb.http("GET", B + "/api/git-boards/repo-b")
        gb_cards = gb.get("cards", [])
        sid_b = gb_cards[0].get("stable_id") if gb_cards else ""
        sid_a = cols.get("PLAN-101", ("", "", "", "", ""))[4]
        record("v03-cross-repo-id-isolation",
               sid_b == "git:repo-b:PLAN-101" and sid_a == "git:repo-a:PLAN-101",
               "a=%s b=%s" % (sid_a, sid_b))

        # V-03c: Archive move keeps stable_id and updates rel_path + readable source
        begin_case()
        p_active = os.path.join(repo_a, "docs", "plans", "101-active.md")
        p_arch = os.path.join(repo_a, "docs", "plans", "archive", "101-active.md")
        shutil.move(p_active, p_arch)
        _, ga2 = vb.http("GET", B + "/api/git-boards/repo-a")
        moved = [c for c in ga2.get("cards", []) if c["plan_id"] == "PLAN-101"]
        _, src_doc = http_post(B + "/api/git-boards/source", {"board_id": "repo-a", "rel_path": "docs/plans/archive/101-active.md"})
        record("v03-archive-move-id-stable",
               len(moved) == 1 and moved[0]["stable_id"] == "git:repo-a:PLAN-101" and moved[0]["rel_path"] == "docs/plans/archive/101-active.md" and src_doc.get("ok") is True and "PLAN-101" in src_doc.get("content", ""),
               moved[0].get("rel_path", "") if moved else "missing")

        # V-03d: Real AutoOS roadmap projection + source read
        begin_case()
        _, gos = vb.http("GET", B + "/api/git-boards/os-roadmap")
        kinds = set(n["kind"] for n in gos.get("nodes", []))
        _, rm_src = http_post(B + "/api/git-boards/source", {"board_id": "os-roadmap", "rel_path": "docs/roadmaps/autonix-software-install.md"})
        record("v03-real-os-roadmap-projection",
               gos.get("state") == "ok" and "roadmap" in kinds and "milestone" in kinds and "plan" in kinds and rm_src.get("ok") is True,
               "nodes=%d links=%d" % (len(gos.get("nodes", [])), len(gos.get("links", []))))

        # V-04: Missing vs empty + Git write rejection (source_readonly, zero file change)
        begin_case()
        _, gmiss = vb.http("GET", B + "/api/git-boards/missing")
        _, gemp = vb.http("GET", B + "/api/git-boards/empty")
        record("v04-missing-vs-empty-distinguished",
               gmiss.get("state") == "source_unavailable" and gemp.get("state") == "empty",
               "missing=%s empty=%s" % (gmiss.get("state"), gemp.get("state")))

        begin_case()
        arch_hash = vb.sha256_file(p_arch)
        _, w1 = http_post(B + "/api/boards/repo-a/cards", {"title": "x", "column": "todo", "detail": "", "priority": "P2"})
        _, w2 = vb.http("PUT", B + "/api/boards/repo-a/cards/1", {"title": "x", "detail": "", "priority": "P2", "expected_rev": 0})
        _, w3 = vb.http("PUT", B + "/api/boards/repo-a/cards/1/move", {"column": "done", "order": 0})
        _, w4 = vb.http("DELETE", B + "/api/boards/repo-a/cards/1")
        record("v04-git-writes-rejected-readonly",
               all(r.get("ok") is False and r.get("err_code") == "source_readonly" for r in (w1, w2, w3, w4)) and vb.sha256_file(p_arch) == arch_hash,
               "all 4 write endpoints returned source_readonly")

        # V-01e: Fault injection commit_fail → zero partial state, then clean retry succeeds
        vb.stop_run(proc, log, port, backend_pid=backend)
        data_flt = os.path.join(workdir, "api-data-flt")
        os.makedirs(data_flt, exist_ok=True)
        port_flt = vb.alloc_port()
        B_flt = "http://127.0.0.1:%d" % port_flt
        proc, log, backend = start_kanban_verified(cli, port_flt, data_flt, logp + ".flt", extra_env=extra_env, fault="commit_fail", timeout_s=600)
        port = port_flt
        begin_case()
        _, r_flt = http_post(B_flt + "/api/kanban/import-manual", {"board_id": "manual", "board_title": "", "boards_path": "", "manual_path": manual_src})
        _, it_flt = vb.http("GET", B_flt + "/api/items")
        record("v01-commit-fault-zero-partial",
               backend is not None and r_flt.get("ok") is False and r_flt.get("err_code") == "fault_injected" and len(it_flt.get("items", [])) == 0 and vb.sha256_file(manual_src) == src_hash,
               r_flt.get("err_code", ""))

        vb.stop_run(proc, log, port, backend_pid=backend)
        port_rec = vb.alloc_port()
        B_rec = "http://127.0.0.1:%d" % port_rec
        proc, log, backend = start_kanban_verified(cli, port_rec, data_flt, logp + ".rec", extra_env=extra_env, timeout_s=600)
        port = port_rec
        begin_case()
        _, r_rec = http_post(B_rec + "/api/kanban/import-manual", {"board_id": "manual", "board_title": "", "boards_path": "", "manual_path": manual_src})
        _, r_recs = vb.http("GET", B_rec + "/api/kanban/receipts")
        record("v01-retry-after-fault-ok",
               backend is not None and r_rec.get("ok") is True and r_rec.get("receipt", {}).get("card_count") == 5 and len(r_recs.get("receipts", [])) == 1,
               "receipts=%d" % len(r_recs.get("receipts", [])))

    finally:
        vb.stop_run(proc, log, port, backend_pid=backend)


def http_post(url, body):
    return vb.http("POST", url, body)


def ui_battery(cli, workdir, profile):
    _, _, _, extra_env = build_git_fixtures(workdir)
    manual_src = os.path.join(workdir, "manual-ui.json")
    shutil.copyfile(os.path.join(KANBAN_REPO, "tests", "testdata", "manual", "manual.template.json"), manual_src)
    extra_env["AUTO_KANBAN_DATA"] = manual_src

    back, front, mcp_v = alloc_ports(3)
    mcp_port = mcp_v if profile == "vm" else None
    data = os.path.join(workdir, "ui-data-" + profile)
    os.makedirs(data, exist_ok=True)
    logp = os.path.join(workdir, "ui-%s.log" % profile)

    env = dict(os.environ)
    env["AUTO_TODO_DATA"] = data
    if mcp_port is not None:
        env["AUTOUI_MCP_PORT"] = str(mcp_port)
    env.update(extra_env)

    def spawn_ui(suffix=""):
        cmd = [cli, "run", "--back-port", str(back), "--front-port", str(front)]
        if profile == "vm":
            env["AUTOUI_MCP_PORT"] = str(mcp_port)
            cmd = [cli, "run", "-r", "vm", "--back-port", str(back)]
        lg = open(logp + suffix, "w", encoding="utf-8")
        pr = subprocess.Popen(cmd, cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=lg, stderr=subprocess.STDOUT)
        bk = vb.wait_ready(back, proc=pr, timeout_s=600)
        if profile == "vue" and bk is not None:
            for _ in range(30):
                try:
                    import urllib.request
                    with urllib.request.urlopen("http://localhost:%d/" % front, timeout=3) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(1)
        return pr, lg, bk

    proc, log, backend = spawn_ui("")
    try:
        if not record("ui-ready-" + profile, backend is not None, "back=%d" % back, prepared=True):
            return
        # Pre-import manual board via API
        code, imp = http_post("http://127.0.0.1:%d/api/kanban/import-manual" % back, {
            "board_id": "manual", "board_title": "普通看板", "boards_path": "", "manual_path": ""
        })
        record("ui-pre-import-" + profile, code == 200 and imp.get("ok") is True, "", prepared=True)

        def run_drv(mode, title):
            if profile == "vue":
                pw = vb.find_playwright_module()
                env["PLAYWRIGHT_MODULE"] = pw
                cmd = ["node", os.path.join(REPO, "tests", "basic", "ui_kanban_drive.mjs"), "http://localhost:%d/" % front, mode, title]
            else:
                cmd = [sys.executable, os.path.join(REPO, "tests", "basic", "vm_kanban_drive.py"), "http://127.0.0.1:%d/mcp" % mcp_port, mode, title]
            try:
                r = subprocess.run(cmd, cwd=REPO, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=240)
            except subprocess.TimeoutExpired as e:
                print("DRIVER TIMEOUT STDOUT:\n" + ((e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))[-2000:], flush=True)
                print("DRIVER TIMEOUT STDERR:\n" + ((e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, bytes) else (e.stderr or ""))[-2000:], flush=True)
                raise
            print(r.stdout, flush=True)
            if r.returncode != 0:
                print(r.stderr[-1500:], flush=True)
            found_summary = False
            for line in r.stdout.splitlines():
                if line.startswith("SUMMARY "):
                    found_summary = True
                    for st in json.loads(line[len("SUMMARY "):])["results"]:
                        timings.append({"step": st["step"], "seconds": st.get("seconds"), "prepared": bool(st.get("prepared"))})
                        results.append({"step": st["step"], "ok": bool(st["ok"]), "detail": st.get("detail", ""),
                                        "seconds": st.get("seconds"), "prepared": bool(st.get("prepared"))})
            if not found_summary:
                results.append({"step": "drv-%s-%s" % (profile, mode), "ok": False,
                                "detail": "driver exited rc=%d without SUMMARY" % r.returncode,
                                "seconds": None, "prepared": False})

        run_drv("manual", "普通看板")
        run_drv("git", "计划A")

        # Restart persistence check (fresh ports avoid TIME_WAIT)
        vb.stop_run(proc, log, back, backend_pid=backend)
        back, front, mcp_v2 = alloc_ports(3)
        if profile == "vm":
            mcp_port = mcp_v2
        proc, log, backend = spawn_ui(".2")
        begin_case()
        _, items_r = vb.http("GET", "http://127.0.0.1:%d/api/items" % back)
        titles = [it["title"] for it in items_r.get("items", [])]
        record("v02-restart-persist-" + profile, backend is not None and "手动卡一" in titles and "手动卡二" in titles, "backend=%s items=%d" % (backend, len(titles)))
    finally:
        vb.stop_run(proc, log, back, backend_pid=backend)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["vue", "vm"], default=None)
    ap.add_argument("--api-only", action="store_true")
    ap.add_argument("--ui-only", action="store_true")
    args = ap.parse_args()

    cli = vb.resolve_cli()
    workdir = tempfile.mkdtemp(prefix="todo-kanban-verify-")
    print("workdir: " + workdir, flush=True)

    if args.ui_only:
        if not args.profile:
            print("FATAL: --ui-only needs --profile vue|vm", flush=True)
            sys.exit(1)
        ui_battery(cli, workdir, args.profile)
    else:
        api_battery(cli, workdir)
        if not args.api_only and args.profile:
            ui_battery(cli, workdir, args.profile)

    failed = [r for r in results if not r["ok"]]
    measured = [t for t in timings if t["seconds"] is not None and not t["prepared"]]
    slow = [t for t in measured if t["seconds"] > 10.0]
    if measured:
        print("\n---- per-case timing (measured cases, seconds) ----", flush=True)
        for t in measured:
            print("  %-42s %6.3f" % (t["step"], t["seconds"]), flush=True)
        print("  measured=%d max=%.3f over-10s=%d"
              % (len(measured), max(t["seconds"] for t in measured), len(slow)), flush=True)
    print("\n==== verify_kanban_migration summary: %d passed, %d failed ====" % (len(results) - len(failed), len(failed)))
    for r in failed:
        print("  FAILED: " + r["step"] + (" — " + r["detail"] if r["detail"] else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

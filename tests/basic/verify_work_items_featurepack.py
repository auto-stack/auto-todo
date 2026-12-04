#!/usr/bin/env python3
"""verify_work_items_featurepack.py — TODO-006 V-01..V-04 真实双宿主与服务契约验证。

用法:
    python tests/basic/verify_work_items_featurepack.py --api-only
    python tests/basic/verify_work_items_featurepack.py --ui-only --profile vue
    python tests/basic/verify_work_items_featurepack.py --ui-only --profile vm
"""

import argparse
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_basic as vb

TODO_REPO = vb.REPO
NOTES_REPO = os.path.normpath(os.path.join(TODO_REPO, "..", "auto-notes"))
IF_V1 = "work-items.fpack/1"
CRED_NOTES = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"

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


def http(method, url, body=None, timeout=15):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw
    except Exception as e:
        return 0, {"ok": False, "err_code": "conn_failed", "err_detail": str(e)[:120]}


def write_policy(path, scopes):
    doc = {
        "entries": [
            {
                "cred": CRED_NOTES,
                "principal": "auto-notes",
                "app_id": "015-notes",
                "operations": ["query", "create", "link", "set_done", "get", "receipt"],
                "scopes": scopes,
            }
        ]
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)


def spawn_service(cwd, port, extra_env, log_path, health_path="/api/health", timeout_s=600):
    env = dict(os.environ)
    env.update(extra_env)
    lg = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [vb.resolve_cli(), "service", "--server", "rust", "--back-port", str(port)],
        cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=lg, stderr=subprocess.STDOUT
    )
    deadline = time.time() + timeout_s
    backend = None
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        code, body = http("GET", "http://127.0.0.1:%d%s" % (port, health_path), timeout=2)
        if code == 200:
            if isinstance(body, str):
                try:
                    body = json.loads(body)
                except Exception:
                    pass
            if isinstance(body, dict) or health_path == "/api/v1/status":
                backend = vb.port_owner(port)
                if backend is not None:
                    break
        time.sleep(1)
    return proc, lg, backend


def api_battery(cli, workdir):
    todo_data = os.path.join(workdir, "todo-data")
    notes_data = os.path.join(workdir, "notes-data")
    os.makedirs(todo_data, exist_ok=True)
    os.makedirs(notes_data, exist_ok=True)
    policy_path = os.path.join(todo_data, "fp-policy.json")
    write_policy(policy_path, ["note:n-1"])

    p_todo, p_notes = alloc_ports(2)
    B_TODO = "http://127.0.0.1:%d" % p_todo
    B_NOTES = "http://127.0.0.1:%d" % p_notes

    t_proc, t_log, t_bk = spawn_service(
        TODO_REPO, p_todo,
        {"AUTO_TODO_DATA": todo_data, "TODO_FP_POLICY": policy_path},
        os.path.join(workdir, "todo-svc.log")
    )
    n_proc = n_log = n_bk = None
    try:
        if not record("v01-todo-service-ready", t_bk is not None, "port=%d" % p_todo, prepared=True):
            return

        # V-01a: Health probe
        begin_case()
        c_h, b_h = http("GET", B_TODO + "/api/health")
        record("v01-health-interface",
               c_h == 200 and b_h.get("status") == "ok" and b_h.get("interface") == IF_V1,
               json.dumps(b_h, ensure_ascii=False)[:120])

        # Seed a native item + a note in auto-notes
        _, nat = http("POST", B_TODO + "/api/items", {"kind": "action", "title": "V01-原生可关联项", "parent_id": 0, "due_date": ""})
        nat_id = nat.get("item", {}).get("id", 0)

        # V-01b: Rejections before any write (missing cred, bad cred, bad version, out-of-scope, git:)
        begin_case()
        _, r_nocred = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": "", "interface_version": IF_V1, "attempt_id": "a1", "operation_id": "op-rej-1",
            "scope": "note:n-1", "title": "x", "ref_title": "", "ref_locator": ""
        })
        _, r_badcred = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": "deadbeef", "interface_version": IF_V1, "attempt_id": "a2", "operation_id": "op-rej-2",
            "scope": "note:n-1", "title": "x", "ref_title": "", "ref_locator": ""
        })
        _, r_badver = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": CRED_NOTES, "interface_version": "work-items.fpack/2", "attempt_id": "a3", "operation_id": "op-rej-3",
            "scope": "note:n-1", "title": "x", "ref_title": "", "ref_locator": ""
        })
        _, r_oos = http("POST", B_TODO + "/api/fp/v1/query", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "scope": "note:n-2"
        })
        _, r_rec_rej = http("POST", B_TODO + "/api/fp/v1/receipt", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "operation_id": "op-rej-1"
        })
        _, it_before = http("GET", B_TODO + "/api/items")
        record("v01-rejections-zero-writes",
               r_nocred.get("err_code") == "permission_denied"
               and r_badcred.get("err_code") == "permission_denied"
               and r_badver.get("err_code") == "unsupported_version"
               and r_oos.get("err_code") == "permission_denied"
               and r_rec_rej.get("receipt", {}).get("status") == "not_observed"
               and len(it_before.get("items", [])) == 1,
               "all rejected before write")

        # V-01c: Create, link, set-done & read back via /api/items
        begin_case()
        _, r_cr = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "a4", "operation_id": "op-create-1",
            "scope": "note:n-1", "title": "V01-面板新建任务", "ref_title": "笔记一", "ref_locator": "note:n-1"
        })
        cr_id = r_cr.get("item", {}).get("id", 0)
        _, r_lk = http("POST", B_TODO + "/api/fp/v1/link", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "a5", "operation_id": "op-link-1",
            "scope": "note:n-1", "item_id": nat_id, "ref_title": "笔记一", "ref_locator": "note:n-1"
        })
        _, r_dn = http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "a6", "operation_id": "op-done-1",
            "scope": "note:n-1", "item_id": cr_id, "done": True, "expected_rev": 1
        })
        _, r_q = http("POST", B_TODO + "/api/fp/v1/query", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "scope": "note:n-1"
        })
        _, r_all = http("GET", B_TODO + "/api/items")
        q_ids = {x["id"] for x in r_q.get("items", [])}
        all_map = {x["id"]: x for x in r_all.get("items", [])}
        record("v01-create-link-setdone-same-id",
               r_cr.get("ok") is True and r_lk.get("ok") is True and r_dn.get("ok") is True
               and cr_id in q_ids and nat_id in q_ids
               and all_map.get(cr_id, {}).get("status") == "done"
               and all_map.get(cr_id, {}).get("source_ref") == "note:n-1",
               "cr_id=%d nat_id=%d" % (cr_id, nat_id))

        # V-01d: git: source_readonly, unauthorized-scope target, policy revocation
        begin_case()
        db_file = os.path.join(todo_data, "todos.db")
        con = sqlite3.connect(db_file)
        con.execute(
            "INSERT INTO work_items(id, kind, title, status, parent_id, due_date, sort_order, source_ref, notes, rev, priority, board_id, created_at, updated_at) "
            "VALUES(901, 'plan', 'V01-Git只读计划', 'todo', 0, '', 0, 'git:repo-a:PLAN-101', '', 1, '', 'git:repo-a', datetime('now'), datetime('now'))"
        )
        con.execute(
            "INSERT INTO work_items(id, kind, title, status, parent_id, due_date, sort_order, source_ref, notes, rev, priority, board_id, created_at, updated_at) "
            "VALUES(902, 'action', 'V01-越界笔记任务', 'todo', 0, '', 0, 'note:n-9', '', 1, '', '', datetime('now'), datetime('now'))"
        )
        con.commit()
        con.close()

        _, r_git_lk = http("POST", B_TODO + "/api/fp/v1/link", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "ag1", "operation_id": "op-git-lk",
            "scope": "note:n-1", "item_id": 901, "ref_title": "笔记一", "ref_locator": "note:n-1"
        })
        _, r_git_dn = http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "ag2", "operation_id": "op-git-dn",
            "scope": "note:n-1", "item_id": 901, "done": True, "expected_rev": 1
        })
        _, r_oos_lk = http("POST", B_TODO + "/api/fp/v1/link", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "ao1", "operation_id": "op-oos-lk",
            "scope": "note:n-1", "item_id": 902, "ref_title": "笔记一", "ref_locator": "note:n-1"
        })
        _, r_oos_dn = http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "ao2", "operation_id": "op-oos-dn",
            "scope": "note:n-1", "item_id": 902, "done": True, "expected_rev": 1
        })
        _, r_oos_get = http("POST", B_TODO + "/api/fp/v1/get", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "scope": "note:n-1", "item_id": 902
        })
        write_policy(policy_path, [])
        _, r_rev_cr = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "arev1", "operation_id": "op-revoked-1",
            "scope": "note:n-1", "title": "V01-撤权创建", "ref_title": "笔记一", "ref_locator": "note:n-1"
        })
        _, r_rev_rc = http("POST", B_TODO + "/api/fp/v1/receipt", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "operation_id": "op-create-1"
        })
        write_policy(policy_path, ["note:n-1"])
        con = sqlite3.connect(db_file)
        row901 = con.execute("SELECT status, rev FROM work_items WHERE id=901").fetchone()
        row902 = con.execute("SELECT status, rev FROM work_items WHERE id=902").fetchone()
        con.close()
        record("v01-git-readonly-and-scope-revocation",
               r_git_lk.get("err_code") == "source_readonly"
               and r_git_dn.get("err_code") == "source_readonly"
               and r_oos_lk.get("err_code") == "permission_denied"
               and r_oos_dn.get("err_code") == "permission_denied"
               and r_oos_get.get("err_code") == "permission_denied"
               and r_rev_cr.get("err_code") == "permission_denied"
               and r_rev_rc.get("receipt", {}).get("status") == "committed"
               and row901 == ("todo", 1) and row902 == ("todo", 1),
               "git=source_readonly oos=permission_denied revoked_receipt=committed")

        # V-03a: Idempotent replay, operation_conflict, stale_revision
        begin_case()
        _, r_rep = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "a4-retry", "operation_id": "op-create-1",
            "scope": "note:n-1", "title": "V01-面板新建任务", "ref_title": "笔记一", "ref_locator": "note:n-1"
        })
        _, r_conf = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "a4-bad", "operation_id": "op-create-1",
            "scope": "note:n-1", "title": "V01-篡改载荷", "ref_title": "笔记一", "ref_locator": "note:n-1"
        })
        _, r_stale = http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "attempt_id": "a7", "operation_id": "op-done-stale",
            "scope": "note:n-1", "item_id": cr_id, "done": False, "expected_rev": 1
        })
        record("v03-idempotent-and-conflicts",
               r_rep.get("ok") is True and r_rep.get("replayed") is True and r_rep.get("item", {}).get("id") == cr_id
               and r_conf.get("err_code") == "operation_conflict"
               and r_stale.get("err_code") == "stale_revision" and r_stale.get("current_rev") == 2,
               "replayed=%s stale_rev=%s" % (r_rep.get("replayed"), r_stale.get("current_rev")))

        # V-03b: Start AutoNotes backend pointing to SAME AutoTodo instance + concurrent callers
        n_proc, n_log, n_bk = spawn_service(
            NOTES_REPO, p_notes,
            {
                "NOTES_DATA_DIR": notes_data,
                "AUTO_ALLOW_PARTIAL_DB": "1",
                "NOTES_TEST_MODE": "1",
                "013_TODO_DAEMON": B_TODO,
                "WORK_ITEMS_FP_CRED": CRED_NOTES,
            },
            os.path.join(workdir, "notes-svc.log")
        )
        if not record("v03-notes-proxy-ready", n_bk is not None, "port=%d" % p_notes, prepared=True):
            return

        _, n_cr = http("POST", B_NOTES + "/api/notes", {"title": "设计评审笔记", "body": "正文", "folder": "", "request_id": "seed-api-1"})
        seed_nid = n_cr.get("id", 1) if isinstance(n_cr, dict) else 1
        begin_case()
        _, np_q = http("POST", B_NOTES + "/api/fp/todo/query", {"note_id": seed_nid})
        _, np_c = http("POST", B_NOTES + "/api/fp/todo/create", {
            "note_id": seed_nid, "title": "V03-双宿主并发任务", "operation_id": "op-proxy-1", "attempt_id": "att-p1"
        })
        np_id = np_c.get("item", {}).get("id", 0)
        _, t_chk = http("GET", B_TODO + "/api/items")
        record("v03-proxy-shared-data-root",
               np_q.get("ok") is True and np_c.get("ok") is True
               and any(x["id"] == np_id and x["title"] == "V03-双宿主并发任务" for x in t_chk.get("items", [])),
               "proxy_created_id=%d" % np_id)

        # V-03c: Restart AutoTodo & confirm receipt persists + unreachable error when down
        vb.stop_run(t_proc, t_log, p_todo, backend_pid=t_bk)
        begin_case()
        _, np_down = http("POST", B_NOTES + "/api/fp/todo/query", {"note_id": seed_nid})
        record("v03-proxy-unreachable-when-down",
               np_down.get("ok") is False and np_down.get("err_code") == "service_unreachable",
               np_down.get("err_code", ""))

        t_proc, t_log, t_bk = spawn_service(
            TODO_REPO, p_todo,
            {"AUTO_TODO_DATA": todo_data, "TODO_FP_POLICY": policy_path},
            os.path.join(workdir, "todo-svc.2.log")
        )
        begin_case()
        _, r_rc2 = http("POST", B_TODO + "/api/fp/v1/receipt", {
            "cred": CRED_NOTES, "interface_version": IF_V1, "operation_id": "op-proxy-1"
        })
        record("v03-restart-receipt-persisted",
               t_bk is not None and r_rc2.get("receipt", {}).get("status") == "committed"
               and r_rc2.get("item", {}).get("id") == np_id,
               "item_id=%d" % r_rc2.get("item", {}).get("id", 0))
    finally:
        if n_proc is not None:
            vb.stop_run(n_proc, n_log, p_notes, backend_pid=n_bk)
        if t_proc is not None:
            vb.stop_run(t_proc, t_log, p_todo, backend_pid=t_bk)


def wait_http_200(url, timeout_s=60):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(1)
    return False


def ui_battery(cli, workdir, profile):
    todo_data = os.path.join(workdir, "ui-todo-" + profile)
    notes_data = os.path.join(workdir, "ui-notes-" + profile)
    os.makedirs(todo_data, exist_ok=True)
    os.makedirs(notes_data, exist_ok=True)
    policy_path = os.path.join(todo_data, "fp-policy.json")
    write_policy(policy_path, ["note:n-1"])

    t_back, t_front, t_mcp, n_back, n_front, n_mcp = alloc_ports(6)
    B_TODO = "http://127.0.0.1:%d" % t_back
    B_NOTES = "http://127.0.0.1:%d" % n_back

    def spawn_app(cwd, back, front, mcp, extra_env, log_path, health_path="/api/health", timeout_s=900):
        env = dict(os.environ)
        env.update(extra_env)
        if profile == "vm":
            env["AUTOUI_MCP_PORT"] = str(mcp)
            cmd = [cli, "run", "-r", "vm", "--back-port", str(back)]
        else:
            cmd = [cli, "run", "--back-port", str(back), "--front-port", str(front)]
        lg = open(log_path, "w", encoding="utf-8")
        pr = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=lg, stderr=subprocess.STDOUT)
        bk = None
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if pr.poll() is not None:
                break
            code, _ = http("GET", "http://127.0.0.1:%d%s" % (back, health_path), timeout=2)
            if code == 200:
                bk = vb.port_owner(back)
                if bk is not None:
                    break
            time.sleep(1)
        if profile == "vue" and bk is not None:
            wait_http_200("http://localhost:%d/" % front, timeout_s=45)
        return pr, lg, bk

    t_proc, t_log, t_bk = spawn_app(
        TODO_REPO, t_back, t_front, t_mcp,
        {"AUTO_TODO_DATA": todo_data, "TODO_FP_POLICY": policy_path},
        os.path.join(workdir, "ui-todo-%s.log" % profile),
        health_path="/api/health"
    )
    n_proc = n_log = n_bk = None
    try:
        if not record("ui-todo-ready-" + profile, t_bk is not None, "back=%d" % t_back, prepared=True):
            return
        http("POST", B_TODO + "/api/items", {"kind": "action", "title": "现有原生任务", "parent_id": 0, "due_date": ""})

        n_proc, n_log, n_bk = spawn_app(
            NOTES_REPO, n_back, n_front, n_mcp,
            {
                "NOTES_DATA_DIR": notes_data,
                "AUTO_ALLOW_PARTIAL_DB": "1",
                "NOTES_TEST_MODE": "1",
                "013_TODO_DAEMON": B_TODO,
                "WORK_ITEMS_FP_CRED": CRED_NOTES,
            },
            os.path.join(workdir, "ui-notes-%s.log" % profile),
            health_path="/api/v1/status"
        )
        if not record("ui-notes-ready-" + profile, n_bk is not None, "back=%d" % n_back, prepared=True):
            return
        http("POST", B_NOTES + "/api/notes", {"title": "设计评审笔记", "body": "初始正文", "folder": "", "request_id": "seed-ui-1"})

        env_drv = dict(os.environ)
        if profile == "vue":
            env_drv["PLAYWRIGHT_MODULE"] = vb.find_playwright_module()
            cmd = [
                "node", os.path.join(TODO_REPO, "tests", "basic", "ui_fp_drive.mjs"),
                "http://localhost:%d/" % n_front,
                "http://localhost:%d/" % t_front,
                policy_path,
            ]
        else:
            cmd = [
                sys.executable, "-u", os.path.join(TODO_REPO, "tests", "basic", "vm_fp_drive.py"),
                "http://127.0.0.1:%d/mcp" % n_mcp,
                "http://127.0.0.1:%d/mcp" % t_mcp,
                policy_path,
            ]
        r = subprocess.run(cmd, cwd=TODO_REPO, env=env_drv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        print(r.stdout, flush=True)
        if r.returncode != 0:
            print(r.stderr[-1500:], flush=True)
        found = False
        for line in r.stdout.splitlines():
            if line.startswith("SUMMARY "):
                found = True
                for st in json.loads(line[len("SUMMARY "):])["results"]:
                    timings.append({"step": st["step"], "seconds": st.get("seconds"), "prepared": bool(st.get("prepared"))})
                    results.append({"step": st["step"], "ok": bool(st["ok"]), "detail": st.get("detail", ""),
                                    "seconds": st.get("seconds"), "prepared": bool(st.get("prepared"))})
        if not found:
            record("fp-driver-" + profile, False, "exited rc=%d without SUMMARY" % r.returncode)
    finally:
        if n_proc is not None:
            vb.stop_run(n_proc, n_log, n_back, backend_pid=n_bk)
        if t_proc is not None:
            vb.stop_run(t_proc, t_log, t_back, backend_pid=t_bk)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["vue", "vm"], default=None)
    ap.add_argument("--api-only", action="store_true")
    ap.add_argument("--ui-only", action="store_true")
    args = ap.parse_args()

    cli = vb.resolve_cli()
    workdir = tempfile.mkdtemp(prefix="todo-fp-verify-")
    print("workdir: " + workdir, flush=True)

    if args.ui_only:
        if not args.profile:
            print("FATAL: --ui-only needs --profile vue|vm")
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
    print("\n==== verify_work_items_featurepack summary: %d passed, %d failed ====" % (len(results) - len(failed), len(failed)))
    for r in failed:
        print("  FAILED: " + r["step"] + (" — " + r["detail"] if r["detail"] else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

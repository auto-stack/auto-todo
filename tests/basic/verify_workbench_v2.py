#!/usr/bin/env python3
"""verify_workbench_v2.py — TODO-007 V-01..V-03 工作台深化、关系编辑与入口偏好验证。

用法:
    python tests/basic/verify_workbench_v2.py --api-only
    python tests/basic/verify_workbench_v2.py --ui-only --profile vue
    python tests/basic/verify_workbench_v2.py --ui-only --profile vm
"""

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_basic as vb

TODO_REPO = vb.REPO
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


def spawn_service(cwd, port, extra_env, log_path, timeout_s=600):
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
        code, body = http("GET", "http://127.0.0.1:%d/api/health" % port, timeout=2)
        if code == 200 and isinstance(body, dict) and body.get("status") == "ok":
            backend = vb.port_owner(port)
            if backend is not None:
                break
        time.sleep(1)
    return proc, lg, backend


def api_battery(cli, workdir):
    data_dir = os.path.join(workdir, "todo-api-data")
    desk_file = os.path.join(workdir, "desktop-storage.json")
    os.makedirs(data_dir, exist_ok=True)
    with open(desk_file, "w", encoding="utf-8") as f:
        json.dump({"todo.initial_view": "board"}, f)

    p_api, = alloc_ports(1)
    B = "http://127.0.0.1:%d" % p_api
    proc, lg, bk = spawn_service(
        TODO_REPO, p_api,
        {"AUTO_TODO_DATA": data_dir, "AUTO_OS_DESKTOP_STORAGE": desk_file},
        os.path.join(workdir, "api-svc.log")
    )
    try:
        if not record("api-service-ready", bk is not None, "port=%d" % p_api, prepared=True):
            return

        # V-01a: preferences desktop_storage -> PUT -> invalid_view -> env override
        begin_case()
        _, pref1 = http("GET", B + "/api/preferences")
        _, pref_bad = http("PUT", B + "/api/preferences", {"initial_view": "invalid"})
        _, pref_put = http("PUT", B + "/api/preferences", {"initial_view": "list"})
        _, pref2 = http("GET", B + "/api/preferences")
        record("v01-preferences-desktop-and-put",
               pref1.get("ok") and pref1.get("initial_view") == "board" and pref1.get("source") == "desktop_storage"
               and pref_bad.get("ok") is False and pref_bad.get("err_code") == "invalid_view"
               and pref_put.get("ok") and pref2.get("initial_view") == "list" and pref2.get("source") == "preferences_file",
               "desk=%s put=%s" % (pref1.get("initial_view"), pref2.get("initial_view")))

        # V-01b: PUT /api/items/:id/details + invalid_priority + stale_revision + git source_readonly
        begin_case()
        _, c1 = http("POST", B + "/api/items", {"kind": "goal", "title": "V01目标", "parent_id": 0, "due_date": ""})
        _, c2 = http("POST", B + "/api/items", {"kind": "action", "title": "V01子任务", "parent_id": c1["item"]["id"], "due_date": ""})
        id1 = c1["item"]["id"]
        id2 = c2["item"]["id"]
        rev2 = c2["item"]["rev"]
        _, d_bad_p = http("PUT", B + "/api/items/%d/details" % id2, {"id": id2, "notes": "x", "priority": "P9", "expected_rev": rev2})
        _, d_ok = http("PUT", B + "/api/items/%d/details" % id2, {"id": id2, "notes": "验收备注", "priority": "P0", "expected_rev": rev2})
        _, d_stale = http("PUT", B + "/api/items/%d/details" % id2, {"id": id2, "notes": "覆盖", "priority": "P1", "expected_rev": rev2})
        record("v01-details-priority-and-optimistic-rev",
               d_bad_p.get("err_code") == "invalid_priority"
               and d_ok.get("ok") and d_ok["item"]["notes"] == "验收备注" and d_ok["item"]["priority"] == "P0" and d_ok["item"]["rev"] == rev2 + 1
               and d_stale.get("err_code") == "stale_revision",
               "rev=%d->%d" % (rev2, d_ok.get("item", {}).get("rev", 0)))

        # V-01c: reparent cycle check + missing parent + depends cycle check
        begin_case()
        _, cyc_self = http("PUT", B + "/api/items/%d" % id1, {
            "id": id1, "title": "V01目标", "status": "todo", "due_date": "", "parent_id": id1, "expected_rev": 0
        })
        _, cyc_anc = http("PUT", B + "/api/items/%d" % id1, {
            "id": id1, "title": "V01目标", "status": "todo", "due_date": "", "parent_id": id2, "expected_rev": 0
        })
        _, no_par = http("PUT", B + "/api/items/%d" % id2, {
            "id": id2, "title": "V01子任务", "status": "todo", "due_date": "", "parent_id": 99999, "expected_rev": 0
        })
        _, lk_ok = http("POST", B + "/api/links", {"from_id": id2, "to_id": id1, "kind": "depends"})
        _, lk_cyc = http("POST", B + "/api/links", {"from_id": id1, "to_id": id2, "kind": "depends"})
        _, lk_del = http("DELETE", B + "/api/links/%d" % lk_ok["link"]["id"])
        record("v01-reparent-and-depends-cycle-guards",
               cyc_self.get("err_code") == "cycle_rejected"
               and cyc_anc.get("err_code") == "cycle_rejected"
               and no_par.get("err_code") == "not_found"
               and lk_ok.get("ok") and lk_cyc.get("err_code") == "cycle_rejected" and lk_del.get("ok"),
               "self=%s anc=%s dep_cyc=%s" % (cyc_self.get("err_code"), cyc_anc.get("err_code"), lk_cyc.get("err_code")))

        # V-01d: git: item source_readonly on /details
        db_file = os.path.join(data_dir, "todos.db")
        con = sqlite3.connect(db_file)
        con.execute("INSERT INTO work_items(id,kind,title,status,parent_id,due_date,sort_order,source_ref,notes,rev,priority,board_id) VALUES(901,'plan','GitReadonly','todo',0,'',0,'git:auto-todo:PLAN-001','',1,'','')")
        con.commit()
        con.close()
        begin_case()
        _, d_git = http("PUT", B + "/api/items/901/details", {"id": 901, "notes": "hack", "priority": "P0", "expected_rev": 1})
        record("v01-git-details-readonly", d_git.get("err_code") == "source_readonly", d_git.get("err_code", ""))

        # V-01e: AUTO_TODO_INITIAL_VIEW env override beats preferences.json
        vb.stop_run(proc, lg, p_api, backend_pid=bk)
        proc, lg, bk = spawn_service(
            TODO_REPO, p_api,
            {"AUTO_TODO_DATA": data_dir, "AUTO_TODO_INITIAL_VIEW": "board"},
            os.path.join(workdir, "api-svc-2.log")
        )
        begin_case()
        _, pref_env = http("GET", B + "/api/preferences")
        record("v01-env-initial-view-override",
               bk is not None and pref_env.get("initial_view") == "board" and pref_env.get("source") == "env",
               "view=%s src=%s" % (pref_env.get("initial_view"), pref_env.get("source")))
    finally:
        if proc is not None:
            vb.stop_run(proc, lg, p_api, backend_pid=bk)


def wait_http_200(url, timeout_s=45):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def ui_battery(cli, workdir, profile):
    data_dir = os.path.join(workdir, "todo-ui-" + profile)
    os.makedirs(data_dir, exist_ok=True)
    p_front, p_back, p_mcp = alloc_ports(3)
    B = "http://127.0.0.1:%d" % p_back

    env_run = dict(os.environ)
    env_run["AUTO_TODO_DATA"] = data_dir
    env_run["AUTO_TODO_INITIAL_VIEW"] = "board"
    if profile == "vm":
        env_run["AUTOUI_MCP_PORT"] = str(p_mcp)
        cmd_run = [cli, "run", "-r", "vm", "-B", str(p_back)]
    else:
        cmd_run = [cli, "run", "-r", "vue", "-B", str(p_back), "-F", str(p_front)]

    log_path = os.path.join(workdir, "ui-%s.log" % profile)
    proc = lg = bk = None
    for attempt in range(2):
        lg = open(log_path + (".%d" % attempt if attempt else ""), "w", encoding="utf-8")
        proc = subprocess.Popen(cmd_run, cwd=TODO_REPO, env=env_run, stdin=subprocess.DEVNULL, stdout=lg, stderr=subprocess.STDOUT)
        bk = None
        deadline = time.time() + 900
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            code, _ = http("GET", B + "/api/health", timeout=2)
            if code == 200:
                bk = vb.port_owner(p_back)
                if bk is not None:
                    break
            time.sleep(1)
        if bk is not None:
            break
        try:
            with open(log_path + (".%d" % attempt if attempt else ""), "r", encoding="utf-8", errors="replace") as f:
                print("WARN ui-%s attempt %d log tail:\n%s" % (profile, attempt + 1, "".join(f.readlines()[-12:])), flush=True)
        except Exception:
            pass
        vb.stop_run(proc, lg, p_back, backend_pid=bk)
        proc = lg = None
        time.sleep(2)
    if profile == "vue" and bk is not None:
        wait_http_200("http://localhost:%d/" % p_front, timeout_s=45)
    try:
        if not record("ui-ready-" + profile, bk is not None, "back=%d" % p_back, prepared=True):
            return

        # Seed deterministic items using server today
        _, lr = http("GET", B + "/api/items")
        today = lr.get("today", "2026-12-04")
        _, r_goal = http("POST", B + "/api/items", {"kind": "goal", "title": "Alpha主目标", "parent_id": 0, "due_date": today})
        gid = r_goal["item"]["id"]
        _, r_c1 = http("POST", B + "/api/items", {"kind": "action", "title": "Alpha子任务一", "parent_id": gid, "due_date": today})
        c1id = r_c1["item"]["id"]
        _, r_c2 = http("POST", B + "/api/items", {"kind": "action", "title": "Beta子任务二", "parent_id": gid, "due_date": "2099-12-31"})
        c2id = r_c2["item"]["id"]
        http("PUT", B + "/api/items/%d" % c1id, {"id": c1id, "title": "Alpha子任务一", "status": "done", "due_date": today, "parent_id": gid, "expected_rev": 0})
        http("POST", B + "/api/links", {"from_id": c2id, "to_id": gid, "kind": "depends"})

        env_drv = dict(os.environ)
        if profile == "vue":
            env_drv["PLAYWRIGHT_MODULE"] = vb.find_playwright_module()
            cmd = [
                "node", os.path.join(TODO_REPO, "tests", "basic", "ui_workbench_v2_drive.mjs"),
                "http://localhost:%d/" % p_front, B
            ]
        else:
            cmd = [
                sys.executable, "-u", os.path.join(TODO_REPO, "tests", "basic", "vm_workbench_v2_drive.py"),
                "http://127.0.0.1:%d/mcp" % p_mcp, B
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
            record("workbench-v2-driver-" + profile, False, "exited rc=%d without SUMMARY" % r.returncode)
    finally:
        if proc is not None:
            vb.stop_run(proc, lg, p_back, backend_pid=bk)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["vue", "vm"], default=None)
    ap.add_argument("--api-only", action="store_true")
    ap.add_argument("--ui-only", action="store_true")
    args = ap.parse_args()

    cli = vb.resolve_cli()
    workdir = tempfile.mkdtemp(prefix="todo-v2-verify-")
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
    print("\n==== verify_workbench_v2 summary: %d passed, %d failed ====" % (len(results) - len(failed), len(failed)))
    for r in failed:
        print("  FAILED: " + r["step"] + (" — " + r["detail"] if r["detail"] else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

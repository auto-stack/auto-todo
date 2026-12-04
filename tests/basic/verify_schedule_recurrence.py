#!/usr/bin/env python3
"""verify_schedule_recurrence.py — TODO-008 V-01..V-03 日程安排、重复规则与近期视图验证。

用法:
    python tests/basic/verify_schedule_recurrence.py --api-only
    python tests/basic/verify_schedule_recurrence.py --ui-only --profile vue
    python tests/basic/verify_schedule_recurrence.py --ui-only --profile vm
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
    data_dir = os.path.join(workdir, "todo-sched-api")
    os.makedirs(data_dir, exist_ok=True)
    # V-02: Seed a legacy v2 database WITHOUT recurrence/next_occurrence_id columns to verify auto-upgrade
    db_file = os.path.join(data_dir, "todos.db")
    con = sqlite3.connect(db_file)
    con.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT NOT NULL)")
    con.execute("INSERT INTO meta(k, v) VALUES('schema_v', '2'), ('next_id', '10')")
    con.execute("CREATE TABLE work_items(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, parent_id INTEGER NOT NULL DEFAULT 0, due_date TEXT NOT NULL DEFAULT '', sort_order INTEGER NOT NULL DEFAULT 0, source_ref TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '', priority TEXT NOT NULL DEFAULT '', board_id TEXT NOT NULL DEFAULT '')")
    con.execute("CREATE TABLE item_links(id INTEGER PRIMARY KEY, from_id INTEGER NOT NULL, to_id INTEGER NOT NULL, kind TEXT NOT NULL)")
    con.execute("INSERT INTO work_items(id, kind, title, status, parent_id, due_date, sort_order, rev) VALUES(5, 'action', '旧v2保留任务', 'todo', 0, '2026-12-05', 0, 1)")
    con.commit()
    con.close()

    p_api, = alloc_ports(1)
    B = "http://127.0.0.1:%d" % p_api
    proc, lg, bk = spawn_service(TODO_REPO, p_api, {"AUTO_TODO_DATA": data_dir}, os.path.join(workdir, "api-svc.log"))
    try:
        if not record("api-service-ready", bk is not None, "port=%d" % p_api, prepared=True):
            return

        # V-02: Legacy v2 auto-upgrade check
        begin_case()
        _, lr = http("GET", B + "/api/items")
        old_item = [x for x in lr.get("items", []) if x["id"] == 5]
        record("v02-v2-column-auto-upgrade",
               lr.get("ok") and len(old_item) == 1 and old_item[0].get("recurrence") == "" and old_item[0].get("next_occurrence_id") == 0,
               "items=%d" % len(lr.get("items", [])))

        # V-01a: daily / weekly / monthly (leap & non-leap clamping) + idempotent done->todo->done
        begin_case()
        _, r_d = http("POST", B + "/api/items/scheduled", {"kind": "action", "title": "每日站会", "parent_id": 0, "due_date": "2026-12-31", "recurrence": "daily"})
        _, r_w = http("POST", B + "/api/items/scheduled", {"kind": "action", "title": "周报", "parent_id": 0, "due_date": "2026-12-04", "recurrence": "weekly"})
        _, r_m1 = http("POST", B + "/api/items/scheduled", {"kind": "action", "title": "月末闰年", "parent_id": 0, "due_date": "2024-01-31", "recurrence": "monthly"})
        _, r_m2 = http("POST", B + "/api/items/scheduled", {"kind": "action", "title": "月末平年", "parent_id": 0, "due_date": "2026-01-31", "recurrence": "monthly"})
        for it_res in (r_d, r_w, r_m1, r_m2):
            iid = it_res["item"]["id"]
            http("PUT", B + "/api/items/%d/move" % iid, {"id": iid, "status": "done", "order": 0})
        # Idempotent re-open + re-done on daily item must NOT spawn a 2nd successor
        did = r_d["item"]["id"]
        http("PUT", B + "/api/items/%d/move" % did, {"id": did, "status": "todo", "order": 0})
        http("PUT", B + "/api/items/%d/move" % did, {"id": did, "status": "done", "order": 0})
        _, lr2 = http("GET", B + "/api/items")
        items2 = lr2.get("items", [])
        d_next = [x for x in items2 if x["title"] == "每日站会" and x["status"] == "todo"]
        w_next = [x for x in items2 if x["title"] == "周报" and x["status"] == "todo"]
        m1_next = [x for x in items2 if x["title"] == "月末闰年" and x["status"] == "todo"]
        m2_next = [x for x in items2 if x["title"] == "月末平年" and x["status"] == "todo"]
        record("v01-recurrence-rollover-and-idempotent",
               len(d_next) == 1 and d_next[0]["due_date"] == "2027-01-01"
               and len(w_next) == 1 and w_next[0]["due_date"] == "2026-12-11"
               and len(m1_next) == 1 and m1_next[0]["due_date"] == "2024-02-29"
               and len(m2_next) == 1 and m2_next[0]["due_date"] == "2026-02-28",
               "d=%s w=%s m_leap=%s m_nonleap=%s" % (
                   d_next[0]["due_date"] if d_next else "",
                   w_next[0]["due_date"] if w_next else "",
                   m1_next[0]["due_date"] if m1_next else "",
                   m2_next[0]["due_date"] if m2_next else ""))

        # V-01b: GET /api/items/scheduled inclusive bounds + invalid/inverted date rejections
        begin_case()
        _, sc_ok = http("GET", B + "/api/items/scheduled?from_date=2026-12-01&to_date=2026-12-31")
        _, sc_bad1 = http("GET", B + "/api/items/scheduled?from_date=2026-02-30&to_date=2026-03-01")
        _, sc_bad2 = http("GET", B + "/api/items/scheduled?from_date=2026-12-10&to_date=2026-12-01")
        sc_titles = [x["title"] for x in sc_ok.get("items", [])]
        record("v01-scheduled-range-query-and-guards",
               sc_ok.get("ok") and "周报" in sc_titles and "每日站会" in sc_titles
               and sc_bad1.get("err_code") == "invalid_date" and sc_bad2.get("err_code") == "invalid_date",
               "count=%d" % len(sc_titles))

        # V-01c: PUT /api/items/:id/schedule validation & stale_revision
        begin_case()
        wid = w_next[0]["id"]
        wrev = w_next[0]["rev"]
        _, u_nodue = http("PUT", B + "/api/items/%d/schedule" % wid, {"id": wid, "due_date": "", "recurrence": "weekly", "expected_rev": wrev})
        _, u_badrec = http("PUT", B + "/api/items/%d/schedule" % wid, {"id": wid, "due_date": "2026-12-12", "recurrence": "hourly", "expected_rev": wrev})
        _, u_baddate = http("PUT", B + "/api/items/%d/schedule" % wid, {"id": wid, "due_date": "2025-02-29", "recurrence": "weekly", "expected_rev": wrev})
        _, u_stale = http("PUT", B + "/api/items/%d/schedule" % wid, {"id": wid, "due_date": "2026-12-12", "recurrence": "weekly", "expected_rev": wrev + 9})
        _, u_ok = http("PUT", B + "/api/items/%d/schedule" % wid, {"id": wid, "due_date": "2026-12-12", "recurrence": "monthly", "expected_rev": wrev})
        record("v01-update-schedule-guards",
               u_nodue.get("err_code") == "recurrence_requires_due"
               and u_badrec.get("err_code") == "invalid_recurrence"
               and u_baddate.get("err_code") == "invalid_date"
               and u_stale.get("err_code") == "stale_revision"
               and u_ok.get("ok") and u_ok["item"]["due_date"] == "2026-12-12" and u_ok["item"]["recurrence"] == "monthly",
               "due=%s rec=%s" % (u_ok.get("item", {}).get("due_date"), u_ok.get("item", {}).get("recurrence")))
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
    data_dir = os.path.join(workdir, "todo-sched-ui-" + profile)
    os.makedirs(data_dir, exist_ok=True)
    p_front, p_back, p_mcp = alloc_ports(3)
    B = "http://127.0.0.1:%d" % p_back

    env_run = dict(os.environ)
    env_run["AUTO_TODO_DATA"] = data_dir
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
        vb.stop_run(proc, lg, p_back, backend_pid=bk)
        proc = lg = None
        time.sleep(2)
    if profile == "vue" and bk is not None:
        wait_http_200("http://localhost:%d/" % p_front, timeout_s=45)

    try:
        if not record("ui-ready-" + profile, bk is not None, "back=%d" % p_back, prepared=True):
            return

        _, lr = http("GET", B + "/api/items")
        today = lr.get("today", "2026-12-04")
        # Seed one far-future item that must NOT appear in "近期 7 天"
        http("POST", B + "/api/items", {"kind": "action", "title": "远期目标", "parent_id": 0, "due_date": "2099-01-01"})

        env_drv = dict(os.environ)
        if profile == "vue":
            env_drv["PLAYWRIGHT_MODULE"] = vb.find_playwright_module()
            cmd = ["node", os.path.join(TODO_REPO, "tests", "basic", "ui_schedule_drive.mjs"), "http://localhost:%d/" % p_front, today]
        else:
            cmd = [sys.executable, "-u", os.path.join(TODO_REPO, "tests", "basic", "vm_schedule_drive.py"), "http://127.0.0.1:%d/mcp" % p_mcp, today]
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
            record("schedule-driver-" + profile, False, "exited rc=%d without SUMMARY" % r.returncode)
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
    workdir = tempfile.mkdtemp(prefix="todo-sched-verify-")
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
    print("\n==== verify_schedule_recurrence summary: %d passed, %d failed ====" % (len(results) - len(failed), len(failed)))
    for r in failed:
        print("  FAILED: " + r["step"] + (" — " + r["detail"] if r["detail"] else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

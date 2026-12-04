#!/usr/bin/env python3
"""verify_calendar_work_items.py — TODO-009 V-01/V-02 真实双宿主（AutoCalendar + AutoTodo）验证。

用法:
    python tests/basic/verify_calendar_work_items.py --api-only
    python tests/basic/verify_calendar_work_items.py --ui-only --profile vue
    python tests/basic/verify_calendar_work_items.py --ui-only --profile vm
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_basic as vb
import verify_work_items_featurepack as vfp

TODO_REPO = vb.REPO
CAL_REPO = os.path.normpath(os.path.join(TODO_REPO, "..", "auto-calendar"))
IF_V1 = "work-items.fpack/1"
CRED_NOTES = vfp.CRED_NOTES
CRED_CAL = "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"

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


def write_dual_policy(path, include_cal=True, notes_scopes=None, cal_scopes=None):
    if notes_scopes is None:
        notes_scopes = ["note:n-1"]
    if cal_scopes is None:
        cal_scopes = ["calendar:schedule"]
    entries = [
        {
            "cred": CRED_NOTES,
            "principal": "auto-notes",
            "app_id": "015-notes",
            "operations": ["query", "create", "link", "set_done", "get", "receipt", "unlink"],
            "scopes": notes_scopes,
        }
    ]
    if include_cal:
        entries.append({
            "cred": CRED_CAL,
            "principal": "auto-calendar",
            "app_id": "016-calendar",
            "operations": ["query_schedule", "schedule_create", "reschedule", "set_done", "get", "receipt", "unlink"],
            "scopes": cal_scopes,
        })
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"entries": entries}, f, ensure_ascii=False, indent=2)


def api_battery(workdir):
    todo_data = os.path.join(workdir, "todo-data")
    cal_data = os.path.join(workdir, "cal-data")
    os.makedirs(todo_data, exist_ok=True)
    os.makedirs(cal_data, exist_ok=True)
    policy_path = os.path.join(todo_data, "fp-policy.json")
    write_dual_policy(policy_path, include_cal=True)

    p_todo, p_cal = vfp.alloc_ports(2)
    B_TODO = "http://127.0.0.1:%d" % p_todo
    B_CAL = "http://127.0.0.1:%d" % p_cal

    t_proc, t_log, t_bk = vfp.spawn_service(
        TODO_REPO, p_todo,
        {"AUTO_TODO_DATA": todo_data, "TODO_FP_POLICY": policy_path},
        os.path.join(workdir, "todo-svc.log"),
        health_path="/api/health",
        timeout_s=900,
    )
    c_proc = c_log = c_bk = None
    try:
        if not record("v01-todo-service-ready", t_bk is not None, "port=%d" % p_todo, prepared=True):
            return

        c_proc, c_log, c_bk = vfp.spawn_service(
            CAL_REPO, p_cal,
            {
                "AUTO_CALENDAR_DATA": cal_data,
                "AUTO_CALENDAR_TEST_MODE": "1",
                "AUTO_CALENDAR_FAKE_DATE": "2026-11-10",
                "AUTO_CALENDAR_FAKE_TIME": "09:00",
                "AUTO_CALENDAR_FAKE_OFFSET_MIN": "0",
                "WORK_ITEMS_FP_URL": B_TODO,
                "WORK_ITEMS_FP_CRED": CRED_CAL,
            },
            os.path.join(workdir, "cal-svc.log"),
            health_path="/api/v1/status",
            timeout_s=900,
        )
        if not record("v01-cal-service-ready", c_bk is not None, "port=%d" % p_cal, prepared=True):
            return

        # Seed recurring native item (2026-11-10, daily), board item (2026-11-10), and out-of-range item (2026-11-20)
        _, r_seed_rec = vfp.http("POST", B_TODO + "/api/items/scheduled", {
            "kind": "action", "title": "V01-每日重复日程任务", "parent_id": 0,
            "due_date": "2026-11-10", "recurrence": "daily", "priority": "high"
        })
        rec_id = r_seed_rec.get("item", {}).get("id", 0)
        vfp.http("POST", B_TODO + "/api/items/scheduled", {
            "kind": "action", "title": "V01-远期任务", "parent_id": 0,
            "due_date": "2026-11-20", "recurrence": "", "priority": ""
        })
        db_file = os.path.join(todo_data, "todos.db")
        con = sqlite3.connect(db_file)
        con.execute(
            "INSERT INTO work_items(id, kind, title, status, parent_id, due_date, sort_order, source_ref, notes, rev, priority, board_id, recurrence, next_occurrence_id, created_at, updated_at) "
            "VALUES(901, 'plan', 'V01-Git只读计划', 'todo', 0, '2026-11-10', 0, 'git:repo-a:PLAN-101', '', 1, '', 'git:repo-a', '', 0, datetime('now'), datetime('now'))"
        )
        con.execute(
            "INSERT INTO work_items(id, kind, title, status, parent_id, due_date, sort_order, source_ref, notes, rev, priority, board_id, recurrence, next_occurrence_id, created_at, updated_at) "
            "VALUES(902, 'action', 'V01-手动板任务', 'todo', 0, '2026-11-10', 0, 'manual:b1:t1', '', 1, '', 'manual:b1', '', 0, datetime('now'), datetime('now'))"
        )
        con.commit()
        con.close()

        # V-01a: query-schedule & auth/date rejections
        begin_case()
        _, r_qs = vfp.http("POST", B_TODO + "/api/fp/v1/query-schedule", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "scope": "calendar:schedule", "from_date": "2026-11-01", "to_date": "2026-11-15"
        })
        qs_ids = [x["id"] for x in r_qs.get("items", [])]
        _, r_bad_date = vfp.http("POST", B_TODO + "/api/fp/v1/query-schedule", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "scope": "calendar:schedule", "from_date": "2026-11-15", "to_date": "2026-11-01"
        })
        _, r_bad_scope = vfp.http("POST", B_TODO + "/api/fp/v1/query-schedule", {
            "cred": CRED_NOTES, "interface_version": IF_V1,
            "scope": "calendar:schedule", "from_date": "2026-11-01", "to_date": "2026-11-15"
        })
        _, r_bad_ver = vfp.http("POST", B_TODO + "/api/fp/v1/query-schedule", {
            "cred": CRED_CAL, "interface_version": "work-items.fpack/9",
            "scope": "calendar:schedule", "from_date": "2026-11-01", "to_date": "2026-11-15"
        })
        record("v01-query-schedule-and-rejects",
               r_qs.get("ok") is True and rec_id in qs_ids and 901 not in qs_ids and 902 not in qs_ids
               and r_bad_date.get("err_code") == "invalid_date"
               and r_bad_scope.get("err_code") == "permission_denied"
               and r_bad_ver.get("err_code") == "unsupported_version",
               "qs_ids=%s" % qs_ids)

        # V-01b: schedule-create + idempotent replay + conflict
        begin_case()
        _, r_sc1 = vfp.http("POST", B_TODO + "/api/fp/v1/schedule-create", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a1", "operation_id": "op-cal-sc-1",
            "scope": "calendar:schedule", "title": "V01-日历新建日程项",
            "due_date": "2026-11-10", "recurrence": "",
            "ref_title": "2026-11-10", "ref_locator": "calendar:2026-11-10"
        })
        sc_id = r_sc1.get("item", {}).get("id", 0)
        _, r_sc_rep = vfp.http("POST", B_TODO + "/api/fp/v1/schedule-create", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a2", "operation_id": "op-cal-sc-1",
            "scope": "calendar:schedule", "title": "V01-日历新建日程项",
            "due_date": "2026-11-10", "recurrence": "",
            "ref_title": "2026-11-10", "ref_locator": "calendar:2026-11-10"
        })
        _, r_sc_conf = vfp.http("POST", B_TODO + "/api/fp/v1/schedule-create", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a3", "operation_id": "op-cal-sc-1",
            "scope": "calendar:schedule", "title": "V01-冲突标题",
            "due_date": "2026-11-10", "recurrence": "",
            "ref_title": "2026-11-10", "ref_locator": "calendar:2026-11-10"
        })
        record("v01-schedule-create-idempotent-and-conflict",
               r_sc1.get("ok") is True and r_sc1.get("replayed") is False and sc_id > 0
               and r_sc_rep.get("ok") is True and r_sc_rep.get("replayed") is True
               and r_sc_rep.get("item", {}).get("id") == sc_id
               and r_sc_conf.get("err_code") == "operation_conflict",
               "sc_id=%d" % sc_id)

        # V-01c: reschedule + stale_revision + source_readonly + invalid_date
        begin_case()
        _, r_rs1 = vfp.http("POST", B_TODO + "/api/fp/v1/reschedule", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a4", "operation_id": "op-cal-rs-1",
            "scope": "calendar:schedule", "item_id": sc_id,
            "due_date": "2026-11-11", "expected_rev": 1
        })
        _, r_rs_stale = vfp.http("POST", B_TODO + "/api/fp/v1/reschedule", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a5", "operation_id": "op-cal-rs-stale",
            "scope": "calendar:schedule", "item_id": sc_id,
            "due_date": "2026-11-12", "expected_rev": 1
        })
        _, r_rs_ro = vfp.http("POST", B_TODO + "/api/fp/v1/reschedule", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a6", "operation_id": "op-cal-rs-ro",
            "scope": "calendar:schedule", "item_id": 901,
            "due_date": "2026-11-12", "expected_rev": 1
        })
        _, r_rs_bad = vfp.http("POST", B_TODO + "/api/fp/v1/reschedule", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a7", "operation_id": "op-cal-rs-bad",
            "scope": "calendar:schedule", "item_id": sc_id,
            "due_date": "2026-02-30", "expected_rev": 2
        })
        record("v01-reschedule-and-readonly",
               r_rs1.get("ok") is True and r_rs1.get("item", {}).get("due_date") == "2026-11-11"
               and r_rs1.get("current_rev") == 2
               and r_rs_stale.get("err_code") == "stale_revision"
               and r_rs_ro.get("err_code") == "source_readonly"
               and r_rs_bad.get("err_code") == "invalid_date",
               "new_due=%s" % r_rs1.get("item", {}).get("due_date"))

        # V-01d: calendar:schedule set-done triggers atomic recurrence rollover + idempotent replay
        begin_case()
        _, r_dn1 = vfp.http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a8", "operation_id": "op-cal-dn-1",
            "scope": "calendar:schedule", "item_id": rec_id,
            "done": True, "expected_rev": 1
        })
        _, r_dn_rep = vfp.http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": CRED_CAL, "interface_version": IF_V1,
            "attempt_id": "a9", "operation_id": "op-cal-dn-1",
            "scope": "calendar:schedule", "item_id": rec_id,
            "done": True, "expected_rev": 1
        })
        _, r_all = vfp.http("GET", B_TODO + "/api/items")
        all_items = r_all.get("items", [])
        spawned = [x for x in all_items if x.get("title") == "V01-每日重复日程任务" and x.get("id") != rec_id]
        record("v01-calendar-set-done-recurrence-rollover",
               r_dn1.get("ok") is True and r_dn1.get("item", {}).get("status") == "done"
               and r_dn_rep.get("ok") is True and r_dn_rep.get("replayed") is True
               and len(spawned) == 1 and spawned[0].get("due_date") == "2026-11-11",
               "spawned=%d due=%s" % (len(spawned), spawned[0].get("due_date") if spawned else ""))

        # V-01e: unlink removes fp_item_refs while keeping item intact and revoking note:* access
        begin_case()
        _, r_nc = vfp.http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": CRED_NOTES, "interface_version": IF_V1,
            "attempt_id": "n1", "operation_id": "op-note-cr-1",
            "scope": "note:n-1", "title": "V01-待解绑笔记任务",
            "ref_title": "笔记", "ref_locator": "note:n-1"
        })
        nc_id = r_nc.get("item", {}).get("id", 0)
        _, r_ul = vfp.http("POST", B_TODO + "/api/fp/v1/unlink", {
            "cred": CRED_NOTES, "interface_version": IF_V1,
            "attempt_id": "n2", "operation_id": "op-note-ul-1",
            "scope": "note:n-1", "item_id": nc_id
        })
        _, r_after_ul = vfp.http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": CRED_NOTES, "interface_version": IF_V1,
            "attempt_id": "n3", "operation_id": "op-note-dn-after",
            "scope": "note:n-1", "item_id": nc_id, "done": True, "expected_rev": 1
        })
        _, r_all2 = vfp.http("GET", B_TODO + "/api/items")
        kept = any(x["id"] == nc_id for x in r_all2.get("items", []))
        record("v01-unlink-preserves-item-and-revokes-notes",
               r_ul.get("ok") is True and kept and r_after_ul.get("err_code") == "permission_denied",
               "nc_id=%d" % nc_id)

        # V-01f: AutoCalendar proxy endpoints e2e + fail-closed isolation
        begin_case()
        _, p_cr = vfp.http("POST", B_CAL + "/api/v1/work-items/create", {
            "date": "2026-11-11", "title": "V01-代理新建行动项", "operation_id": "op-proxy-cr-1"
        })
        pid = p_cr.get("item", {}).get("id", 0)
        _, p_dn = vfp.http("POST", B_CAL + "/api/v1/work-items/set-done", {
            "item_id": pid, "done": True, "expected_rev": 1, "operation_id": "op-proxy-dn-1"
        })
        _, p_rs = vfp.http("POST", B_CAL + "/api/v1/work-items/reschedule", {
            "item_id": pid, "due_date": "2026-11-12", "expected_rev": 2, "operation_id": "op-proxy-rs-1"
        })
        _, p_day12 = vfp.http("POST", B_CAL + "/api/v1/work-items/day", {"date": "2026-11-12"})
        day12_ids = [x["id"] for x in p_day12.get("items", [])]

        # Revoke 016-calendar policy -> proxy fails closed, local event CRUD still succeeds
        write_dual_policy(policy_path, include_cal=False)
        _, p_fail = vfp.http("POST", B_CAL + "/api/v1/work-items/day", {"date": "2026-11-12"})
        _, ev_ok = vfp.http("POST", B_CAL + "/api/v1/events", {
            "title": "V01-本地日历事件不受影响",
            "start": "2026-11-10 10:00", "end": "2026-11-10 11:00", "notes": ""
        })
        record("v01-calendar-proxy-e2e-and-fail-closed",
               p_cr.get("ok") is True and pid > 0 and p_dn.get("ok") is True
               and p_rs.get("ok") is True and pid in day12_ids
               and p_fail.get("ok") is False and ev_ok.get("ok") is True,
               "pid=%d fail_err=%s" % (pid, p_fail.get("err_code", "")))
    finally:
        if c_proc is not None:
            vb.stop_run(c_proc, c_log, p_cal, backend_pid=c_bk)
        if t_proc is not None:
            vb.stop_run(t_proc, t_log, p_todo, backend_pid=t_bk)


def alloc_safe_ports(n):
    import random, socket
    socks = []
    ports = []
    candidates = list(range(18100, 18990))
    random.shuffle(candidates)
    for p in candidates:
        if len(ports) >= n:
            break
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            socks.append(s)
            ports.append(p)
        except OSError:
            s.close()
    for s in socks:
        s.close()
    return ports


def ui_battery(workdir, profile):
    todo_data = os.path.join(workdir, "ui-todo-data-" + profile)
    cal_data = os.path.join(workdir, "ui-cal-data-" + profile)
    os.makedirs(todo_data, exist_ok=True)
    os.makedirs(cal_data, exist_ok=True)
    policy_path = os.path.join(todo_data, "fp-policy.json")
    write_dual_policy(policy_path, include_cal=True)

    t_back, t_front, t_mcp, c_back, c_front, c_mcp = alloc_safe_ports(6)
    B_TODO = "http://127.0.0.1:%d" % t_back

    t_proc = t_log = t_bk = None
    c_proc = c_log = c_bk = None
    cli = vb.resolve_cli()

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
            code, _ = vfp.http("GET", "http://127.0.0.1:%d%s" % (back, health_path), timeout=2)
            if code == 200:
                bk = vb.port_owner(back)
                if bk is not None:
                    break
            time.sleep(1)
        if bk is not None and profile == "vue":
            vfp.wait_http_200("http://127.0.0.1:%d/" % front, 90)
        return pr, lg, bk

    try:
        t_proc, t_log, t_bk = spawn_app(
            TODO_REPO, t_back, t_front, t_mcp,
            {"AUTO_TODO_DATA": todo_data, "TODO_FP_POLICY": policy_path},
            os.path.join(workdir, "ui-todo-%s.log" % profile),
            health_path="/api/health",
            timeout_s=900,
        )
        if not record("ui-todo-ready-" + profile, t_bk is not None, "back=%d" % t_back, prepared=True):
            return
        vfp.http("POST", B_TODO + "/api/items/scheduled", {
            "kind": "action", "title": "今日既有到期任务", "parent_id": 0,
            "due_date": "2026-11-10", "recurrence": "daily", "priority": "high"
        })

        c_proc, c_log, c_bk = spawn_app(
            CAL_REPO, c_back, c_front, c_mcp,
            {
                "AUTO_CALENDAR_DATA": cal_data,
                "AUTO_CALENDAR_TEST_MODE": "1",
                "AUTO_CALENDAR_FAKE_DATE": "2026-11-10",
                "AUTO_CALENDAR_FAKE_TIME": "09:00",
                "AUTO_CALENDAR_FAKE_OFFSET_MIN": "0",
                "WORK_ITEMS_FP_URL": B_TODO,
                "WORK_ITEMS_FP_CRED": CRED_CAL,
            },
            os.path.join(workdir, "ui-cal-%s.log" % profile),
            health_path="/api/v1/status",
            timeout_s=900,
        )
        if not record("ui-cal-ready-" + profile, c_bk is not None, "back=%d" % c_back, prepared=True):
            return

        env_drv = dict(os.environ)
        if profile == "vue":
            env_drv["PLAYWRIGHT_MODULE"] = vb.find_playwright_module()
            cmd = [
                "node", os.path.join(TODO_REPO, "tests", "basic", "ui_cal_wi_drive.mjs"),
                "http://127.0.0.1:%d/" % c_front,
                "http://127.0.0.1:%d/" % t_front,
                policy_path,
            ]
        else:
            cmd = [
                sys.executable, "-u", os.path.join(TODO_REPO, "tests", "basic", "vm_cal_wi_drive.py"),
                "http://127.0.0.1:%d/mcp" % c_mcp,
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
            record("cal-wi-driver-" + profile, False, "exited rc=%d without SUMMARY" % r.returncode)
    finally:
        if c_proc is not None:
            vb.stop_run(c_proc, c_log, c_back, backend_pid=c_bk)
        if t_proc is not None:
            vb.stop_run(t_proc, t_log, t_back, backend_pid=t_bk)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["vue", "vm"], default=None)
    ap.add_argument("--api-only", action="store_true")
    ap.add_argument("--ui-only", action="store_true")
    args = ap.parse_args()

    workdir = tempfile.mkdtemp(prefix="cal-wi-verify-")
    print("workdir: " + workdir, flush=True)

    if args.ui_only:
        if not args.profile:
            print("FATAL: --ui-only needs --profile vue|vm")
            sys.exit(1)
        ui_battery(workdir, args.profile)
    else:
        api_battery(workdir)
        if not args.api_only and args.profile:
            ui_battery(workdir, args.profile)

    failed = [r for r in results if not r["ok"]]
    measured = [t for t in timings if t["seconds"] is not None and not t["prepared"]]
    slow = [t for t in measured if t["seconds"] > 10.0]
    if measured:
        print("\n---- per-case timing (measured cases, seconds) ----", flush=True)
        for t in measured:
            print("  %-42s %6.3f" % (t["step"], t["seconds"]), flush=True)
        print("  measured=%d max=%.3f over-10s=%d"
              % (len(measured), max(t["seconds"] for t in measured), len(slow)), flush=True)
    print("\n==== verify_calendar_work_items summary: %d passed, %d failed ====" % (len(results) - len(failed), len(failed)))
    for r in failed:
        print("  FAILED: " + r["step"] + (" — " + r["detail"] if r["detail"] else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

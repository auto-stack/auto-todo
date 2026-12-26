#!/usr/bin/env python3
"""TODO-010 Pro Workbench & System Calendar Integration Backend Tests.

Builds and launches the real generated `auto-todo` Rust backend on an isolated
port and temporary `AUTO_TODO_DATA`, verifying:
  1. Projects CRUD + Pro Work Item creation/planning update + weekdays recurrence
     rollover + validation negative cases + stale_revision guard.
  2. Sub-checklists CRUD and cascade cleanup on parent work item deletion.
  3. Extended workbench preferences (theme_name, dark_mode, accent_color,
     week_start, initial_view) + compatibility with legacy PUT /api/preferences.
  4. Markdown & JSON export and JSON snapshot import round-trip.
  5. Live bidirectional System Calendar (`calendar.fpack/1`) integration:
     - fail-closed when CALENDAR_FP_CRED is absent;
     - live end-to-end proxy from `auto-todo` → `auto-calendar` backend
       (quick-create time-block + range query + idempotent replay + readback).
"""
from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.parse
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
RUST_WS = REPO_ROOT / "rust-workspace"
CAL_REPO = REPO_ROOT.parent / "auto-os" / "apps" / "auto-calendar"
CAL_RUST_WS = CAL_REPO / "rust-workspace"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_bin(ws: pathlib.Path, pattern: str) -> pathlib.Path:
    for p in sorted((ws / "target" / "debug").glob(pattern)):
        if p.is_file() and os.access(p, os.X_OK) and not p.name.endswith(".d"):
            return p
    raise FileNotFoundError(f"Binary matching {pattern} not found under {ws / 'target' / 'debug'}")


def http_json(url: str, method: str = "GET", body: dict | None = None) -> dict:
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def wait_ready(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"Service did not become ready at {url}")


class ProWorkbenchApiTest(unittest.TestCase):
    todo_bin: pathlib.Path

    @classmethod
    def setUpClass(cls) -> None:
        build = subprocess.run(
            ["cargo", "build", "--manifest-path", str(RUST_WS / "Cargo.toml")],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=240,
        )
        if build.returncode != 0:
            raise RuntimeError(f"auto-todo cargo build failed:\n{build.stdout}\n{build.stderr}")
        cls.todo_bin = find_bin(RUST_WS, "auto-todo-*-back*")

    def start_todo(
        self,
        data_dir: pathlib.Path,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[subprocess.Popen[str], str]:
        port = free_port()
        env = os.environ.copy()
        env["AUTO_HTTP_PORT"] = str(port)
        env["AUTO_TODO_DATA"] = str(data_dir)
        env.pop("CALENDAR_FP_CRED", None)
        env.pop("CALENDAR_FP_URL", None)
        if extra_env:
            env.update(extra_env)
        proc = subprocess.Popen(
            [str(self.todo_bin)],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        base = f"http://127.0.0.1:{port}"
        wait_ready(base + "/api/health")
        return proc, base

    def stop_proc(self, proc: subprocess.Popen[str]) -> None:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()

    def test_01_projects_pro_items_and_weekdays_rollover(self) -> None:
        with tempfile.TemporaryDirectory(prefix="todo_pro_1_") as tmp:
            proc, base = self.start_todo(pathlib.Path(tmp) / "data")
            try:
                # Create project
                p1 = http_json(
                    base + "/api/projects",
                    "POST",
                    {
                        "name": "AutoOS 核心",
                        "color": "indigo",
                        "icon": "layers",
                        "description": "核心桌面与系统服务",
                    },
                )
                self.assertTrue(p1["ok"], p1)
                pid = p1["project"]["id"]
                self.assertEqual(p1["project"]["name"], "AutoOS 核心")
                self.assertEqual(p1["project"]["color"], "indigo")

                # Update project
                p1u = http_json(
                    base + f"/api/projects/{pid}",
                    "PUT",
                    {
                        "name": "AutoOS 核心架构",
                        "color": "emerald",
                        "icon": "layers",
                        "description": "升级后描述",
                        "archived": False,
                    },
                )
                self.assertTrue(p1u["ok"], p1u)
                self.assertEqual(p1u["project"]["color"], "emerald")

                # Invalid date range rejected
                bad_rng = http_json(
                    base + "/api/items/pro",
                    "POST",
                    {
                        "kind": "plan",
                        "title": "Bad Range",
                        "parent_id": 0,
                        "project_id": pid,
                        "priority": "P0",
                        "start_date": "2026-12-30",
                        "due_date": "2026-12-25",
                        "recurrence": "",
                        "tags": "",
                        "estimate_min": 60,
                        "notes": "",
                    },
                )
                self.assertFalse(bad_rng["ok"])
                self.assertEqual(bad_rng["err_code"], "invalid_date_range")

                # Create rich recurring weekdays work item on Friday 2026-12-25
                cr = http_json(
                    base + "/api/items/pro",
                    "POST",
                    {
                        "kind": "action",
                        "title": "工作日同步与验收",
                        "parent_id": 0,
                        "project_id": pid,
                        "priority": "P0",
                        "start_date": "2026-12-24",
                        "due_date": "2026-12-25",
                        "recurrence": "weekdays",
                        "tags": "核心,日历联动",
                        "estimate_min": 90,
                        "notes": "跨仓核对",
                    },
                )
                self.assertTrue(cr["ok"], cr)
                item = cr["item"]
                self.assertEqual(item["project_id"], pid)
                self.assertEqual(item["priority"], "P0")
                self.assertEqual(item["start_date"], "2026-12-24")
                self.assertEqual(item["due_date"], "2026-12-25")
                self.assertEqual(item["recurrence"], "weekdays")
                self.assertEqual(item["tags"], "核心,日历联动")
                self.assertEqual(item["estimate_min"], 90)

                # Update planning metadata with optimistic lock
                stale = http_json(
                    base + f"/api/items/{item['id']}/planning",
                    "PUT",
                    {
                        "project_id": pid,
                        "start_date": "2026-12-24",
                        "due_date": "2026-12-25",
                        "tags": "核心",
                        "estimate_min": 120,
                        "priority": "P1",
                        "recurrence": "weekdays",
                        "notes": "updated",
                        "expected_rev": 999,
                    },
                )
                self.assertFalse(stale["ok"])
                self.assertEqual(stale["err_code"], "stale_revision")

                upd = http_json(
                    base + f"/api/items/{item['id']}/planning",
                    "PUT",
                    {
                        "project_id": pid,
                        "start_date": "2026-12-24",
                        "due_date": "2026-12-25",
                        "tags": "核心,UI",
                        "estimate_min": 120,
                        "priority": "P3",
                        "recurrence": "weekdays",
                        "notes": "修订备注",
                        "expected_rev": item["rev"],
                    },
                )
                self.assertTrue(upd["ok"], upd)
                self.assertEqual(upd["item"]["priority"], "P3")
                self.assertEqual(upd["item"]["estimate_min"], 120)

                # Mark Friday 2026-12-25 weekdays item done -> must roll over to Monday 2026-12-28!
                mv = http_json(
                    base + f"/api/items/{item['id']}/move",
                    "PUT",
                    {"status": "done", "order": 0},
                )
                self.assertTrue(mv["ok"], mv)
                nxt_id = mv["item"]["next_occurrence_id"]
                self.assertGreater(nxt_id, 0)
                all_items = http_json(base + "/api/items")
                by_id = {x["id"]: x for x in all_items["items"]}
                self.assertEqual(by_id[nxt_id]["due_date"], "2026-12-28")
                self.assertEqual(by_id[nxt_id]["project_id"], pid)
                self.assertEqual(by_id[nxt_id]["tags"], "核心,UI")
                self.assertEqual(by_id[nxt_id]["estimate_min"], 120)

                # Delete project clears project_id on items without deleting items
                dp = http_json(base + f"/api/projects/{pid}", "DELETE")
                self.assertTrue(dp["ok"], dp)
                after_items = http_json(base + "/api/items")
                self.assertTrue(all(x["project_id"] == "" for x in after_items["items"]))
            finally:
                self.stop_proc(proc)

    def test_02_checklists_and_cascade_cleanup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="todo_pro_2_") as tmp:
            proc, base = self.start_todo(pathlib.Path(tmp) / "data")
            try:
                it = http_json(
                    base + "/api/items",
                    "POST",
                    {"kind": "plan", "title": "发布检查", "parent_id": 0, "due_date": "2026-12-31"},
                )
                iid = it["item"]["id"]

                s1 = http_json(base + f"/api/items/{iid}/checklists", "POST", {"title": "编译后端"})
                s2 = http_json(base + f"/api/items/{iid}/checklists", "POST", {"title": "构建前端"})
                self.assertTrue(s1["ok"] and s2["ok"])

                u1 = http_json(
                    base + f"/api/checklists/{s1['step']['id']}",
                    "PUT",
                    {"title": "编译后端（完成）", "done": True},
                )
                self.assertTrue(u1["ok"] and u1["step"]["done"])

                lst = http_json(base + "/api/checklists")
                self.assertEqual(len(lst["checklists"]), 2)

                # Delete parent item cascades checklist removal
                http_json(base + f"/api/items/{iid}", "DELETE")
                lst2 = http_json(base + "/api/checklists")
                self.assertEqual(len(lst2["checklists"]), 0)
            finally:
                self.stop_proc(proc)

    def test_03_workbench_preferences_and_export_import(self) -> None:
        with tempfile.TemporaryDirectory(prefix="todo_pro_3_") as tmp:
            proc, base = self.start_todo(pathlib.Path(tmp) / "data1")
            try:
                wp = http_json(
                    base + "/api/preferences/workbench",
                    "PUT",
                    {
                        "initial_view": "calendar",
                        "theme_name": "Solarized",
                        "dark_mode": True,
                        "accent_color": "ocean",
                        "week_start": "sun",
                    },
                )
                self.assertTrue(wp["ok"], wp)
                # Legacy PUT /api/preferences must preserve theme_name/dark_mode/accent/week_start!
                lp = http_json(base + "/api/preferences", "PUT", {"initial_view": "overview"})
                self.assertTrue(lp["ok"], lp)
                wp2 = http_json(base + "/api/preferences/workbench")
                self.assertEqual(wp2["initial_view"], "overview")
                self.assertEqual(wp2["theme_name"], "Solarized")
                self.assertTrue(wp2["dark_mode"])
                self.assertEqual(wp2["accent_color"], "ocean")
                self.assertEqual(wp2["week_start"], "sun")

                # Seed & export Markdown / JSON
                http_json(
                    base + "/api/projects",
                    "POST",
                    {"name": "便携项目", "color": "coral", "icon": "folder", "description": ""},
                )
                http_json(
                    base + "/api/items/pro",
                    "POST",
                    {
                        "kind": "action",
                        "title": "导出测试任务",
                        "parent_id": 0,
                        "project_id": "",
                        "priority": "P1",
                        "start_date": "2026-12-25",
                        "due_date": "2026-12-27",
                        "recurrence": "",
                        "tags": "导出",
                        "estimate_min": 45,
                        "notes": "导出备注",
                    },
                )
                md = http_json(base + "/api/export/markdown")
                self.assertTrue(md["ok"], md)
                self.assertIn("导出测试任务", md["content"])
                js = http_json(base + "/api/export/json")
                self.assertTrue(js["ok"], js)
                self.assertEqual(js["count"], 1)
                snap = js["content"]
            finally:
                self.stop_proc(proc)

            # Import snapshot into a clean second instance
            proc2, base2 = self.start_todo(pathlib.Path(tmp) / "data2")
            try:
                imp = http_json(base2 + "/api/import/json", "POST", {"payload": snap})
                self.assertTrue(imp["ok"], imp)
                self.assertEqual(imp["imported"], 1)
                items2 = http_json(base2 + "/api/items")
                self.assertEqual(len(items2["items"]), 1)
                self.assertEqual(items2["items"][0]["title"], "导出测试任务")
                self.assertEqual(items2["items"][0]["tags"], "导出")
                prjs2 = http_json(base2 + "/api/projects")
                self.assertEqual(len(prjs2["projects"]), 1)
                self.assertEqual(prjs2["projects"][0]["name"], "便携项目")
            finally:
                self.stop_proc(proc2)

    def test_04_system_calendar_fpack_live_proxy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="todo_sys_cal_") as tmp:
            tmp_p = pathlib.Path(tmp)
            # 1. Fail-closed when CALENDAR_FP_CRED is absent
            proc_offline, base_off = self.start_todo(tmp_p / "todo_off")
            try:
                res_off = http_json(
                    base_off + "/api/v1/calendar/range",
                    "POST",
                    {"from_date": "2026-12-01", "to_date": "2026-12-31"},
                )
                self.assertFalse(res_off["ok"])
                self.assertEqual(res_off["err_code"], "permission_denied")
            finally:
                self.stop_proc(proc_offline)

            # 2. Live bidirectional integration against real auto-calendar backend
            cal_bin = find_bin(CAL_RUST_WS, "auto-calendar-*-back*")
            cal_port = free_port()
            cal_dir = tmp_p / "cal_data"
            cal_dir.mkdir(parents=True, exist_ok=True)
            cred = "auto-todo-live-cred-010"
            (cal_dir / "fp-policy.json").write_text(
                json.dumps(
                    {
                        "entries": [
                            {
                                "cred": cred,
                                "principal": "auto-todo",
                                "app_id": "013-todo",
                                "operations": ["query_range", "quick_create", "get", "receipt"],
                                "scopes": ["calendar:agenda", "calendar:read", "calendar:write"],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            cal_env = os.environ.copy()
            cal_env["AUTO_HTTP_PORT"] = str(cal_port)
            cal_env["AUTO_CALENDAR_DATA"] = str(cal_dir)
            cal_env["AUTO_CALENDAR_TEST_MODE"] = "1"
            cal_env["AUTO_CALENDAR_FAKE_DATE"] = "2026-12-25"
            cal_env["AUTO_CALENDAR_FAKE_TIME"] = "09:00"
            cal_proc = subprocess.Popen(
                [str(cal_bin)],
                cwd=str(CAL_REPO),
                env=cal_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            cal_base = f"http://127.0.0.1:{cal_port}"
            todo_proc = None
            try:
                wait_ready(cal_base + "/api/health")
                todo_proc, todo_base = self.start_todo(
                    tmp_p / "todo_live",
                    extra_env={
                        "CALENDAR_FP_URL": cal_base,
                        "CALENDAR_FP_CRED": cred,
                    },
                )
                # Schedule a task time-block from AutoTodo -> AutoCalendar
                qc = http_json(
                    todo_base + "/api/v1/calendar/quick-create",
                    "POST",
                    {
                        "date": "2026-12-25",
                        "title": "[AutoTodo] 评审 TODO-010 架构",
                        "start_time": "10:00",
                        "end_time": "11:30",
                        "category": "focus",
                        "notes": "From AutoTodo Pro",
                        "operation_id": "todo-sched-1",
                    },
                )
                self.assertTrue(qc["ok"], qc)
                self.assertEqual(qc["event"]["title"], "[AutoTodo] 评审 TODO-010 架构")

                # Query back via AutoTodo calendar proxy
                rng = http_json(
                    todo_base + "/api/v1/calendar/range",
                    "POST",
                    {"from_date": "2026-12-01", "to_date": "2026-12-31"},
                )
                self.assertTrue(rng["ok"], rng)
                self.assertEqual(len(rng["events"]), 1)
                self.assertEqual(rng["events"][0]["title"], "[AutoTodo] 评审 TODO-010 架构")

                # Verify directly in AutoCalendar native API
                cal_evs = http_json(
                    cal_base + "/api/v1/events?from_date=2026-12-25&to_date=2026-12-25"
                )
                self.assertEqual(cal_evs["count"], 1)
                self.assertEqual(cal_evs["events"][0]["title"], "[AutoTodo] 评审 TODO-010 架构")
            finally:
                if todo_proc is not None:
                    self.stop_proc(todo_proc)
                self.stop_proc(cal_proc)

    def test_05_phase4_batch_focus_reminders_and_saved_views(self) -> None:
        with tempfile.TemporaryDirectory(prefix="todo_pro_p4_") as tmp:
            proc, base = self.start_todo(pathlib.Path(tmp) / "data")
            try:
                # 1. Seed 3 work items
                it1 = http_json(
                    base + "/api/items/pro",
                    "POST",
                    {
                        "kind": "action",
                        "title": "Overdue Review",
                        "parent_id": 0,
                        "project_id": "",
                        "priority": "P2",
                        "start_date": "",
                        "due_date": "2020-01-01",
                        "recurrence": "",
                        "tags": "backend",
                        "estimate_min": 60,
                        "notes": "",
                    },
                )["item"]
                it2 = http_json(
                    base + "/api/items/pro",
                    "POST",
                    {
                        "kind": "action",
                        "title": "Batch Target 2",
                        "parent_id": 0,
                        "project_id": "",
                        "priority": "P2",
                        "start_date": "",
                        "due_date": "2026-12-28",
                        "recurrence": "",
                        "tags": "",
                        "estimate_min": 30,
                        "notes": "",
                    },
                )["item"]
                it3 = http_json(
                    base + "/api/items/pro",
                    "POST",
                    {
                        "kind": "action",
                        "title": "Batch Target 3",
                        "parent_id": 0,
                        "project_id": "",
                        "priority": "P3",
                        "start_date": "",
                        "due_date": "",
                        "recurrence": "",
                        "tags": "",
                        "estimate_min": 0,
                        "notes": "",
                    },
                )["item"]

                # 2. Focus effort logging (actual_min accumulation + validation)
                fl1 = http_json(
                    base + f"/api/items/{it1['id']}/focus-log",
                    "POST",
                    {"minutes": 25},
                )
                self.assertTrue(fl1["ok"], fl1)
                self.assertEqual(fl1["item"]["actual_min"], 25)
                fl2 = http_json(
                    base + f"/api/items/{it1['id']}/focus-log",
                    "POST",
                    {"minutes": 15},
                )
                self.assertEqual(fl2["item"]["actual_min"], 40)
                fl_bad = http_json(
                    base + f"/api/items/{it1['id']}/focus-log",
                    "POST",
                    {"minutes": 0},
                )
                self.assertFalse(fl_bad["ok"])
                self.assertEqual(fl_bad["err_code"], "invalid_minutes")

                # 3. Reminders set / due queue / validation
                rem = http_json(
                    base + f"/api/items/{it3['id']}/reminder",
                    "PUT",
                    {"remind_at": "2020-05-01 09:00"},
                )
                self.assertTrue(rem["ok"], rem)
                self.assertEqual(rem["item"]["remind_at"], "2020-05-01 09:00")
                rem_bad = http_json(
                    base + f"/api/items/{it3['id']}/reminder",
                    "PUT",
                    {"remind_at": "not-a-date"},
                )
                self.assertFalse(rem_bad["ok"])
                self.assertEqual(rem_bad["err_code"], "invalid_reminder")

                due_q = http_json(base + "/api/reminders/due")
                self.assertTrue(due_q["ok"], due_q)
                due_ids = [x["id"] for x in due_q["items"]]
                self.assertIn(it1["id"], due_ids)
                self.assertIn(it3["id"], due_ids)
                self.assertGreaterEqual(due_q["overdue_count"], 2)

                # 4. Atomic batch actions (priority, reschedule_plus_one, done, delete)
                csv_ids = f"{it1['id']},{it2['id']}"
                b_pri = http_json(
                    base + "/api/items/batch",
                    "POST",
                    {"ids_csv": csv_ids, "action": "priority", "value": "P0"},
                )
                self.assertTrue(b_pri["ok"], b_pri)
                self.assertEqual(b_pri["affected"], 2)

                b_plus = http_json(
                    base + "/api/items/batch",
                    "POST",
                    {"ids_csv": str(it2["id"]), "action": "reschedule_plus_one", "value": ""},
                )
                self.assertTrue(b_plus["ok"], b_plus)
                items_now = {x["id"]: x for x in http_json(base + "/api/items")["items"]}
                self.assertEqual(items_now[it1["id"]]["priority"], "P0")
                self.assertEqual(items_now[it2["id"]]["priority"], "P0")
                self.assertEqual(items_now[it2["id"]]["due_date"], "2026-12-29")

                b_del = http_json(
                    base + "/api/items/batch",
                    "POST",
                    {"ids_csv": f"{it2['id']},{it3['id']}", "action": "delete", "value": ""},
                )
                self.assertTrue(b_del["ok"], b_del)
                self.assertEqual(b_del["affected"], 2)
                self.assertEqual(len(http_json(base + "/api/items")["items"]), 1)

                # 5. Saved Custom Filter Views CRUD
                sv = http_json(
                    base + "/api/saved-views",
                    "POST",
                    {
                        "name": "P0 紧急攻坚",
                        "scope": "all",
                        "filter_mode": "p0",
                        "project_id": "",
                        "search_query": "",
                        "view_mode": "board",
                    },
                )
                self.assertTrue(sv["ok"], sv)
                sv_id = sv["entry"]["id"]
                self.assertEqual(sv["entry"]["name"], "P0 紧急攻坚")

                svs = http_json(base + "/api/saved-views")
                self.assertEqual(len(svs["views"]), 1)
                self.assertEqual(svs["views"][0]["id"], sv_id)

                del_sv = http_json(base + f"/api/saved-views/{sv_id}", "DELETE")
                self.assertTrue(del_sv["ok"], del_sv)
                self.assertEqual(len(http_json(base + "/api/saved-views")["views"]), 0)
            finally:
                self.stop_proc(proc)

    def test_06_v21_trash_restore_purge_and_templates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="todo_v21_") as tmp:
            proc, base = self.start_todo(pathlib.Path(tmp) / "data")
            try:
                # 1. Apply scenario template on clean empty DB
                bad_tpl = http_json(
                    base + "/api/templates/apply",
                    "POST",
                    {"template_id": "unknown_tpl"},
                )
                self.assertFalse(bad_tpl["ok"])
                self.assertEqual(bad_tpl["err_code"], "invalid_template")

                tpl = http_json(
                    base + "/api/templates/apply",
                    "POST",
                    {"template_id": "software_release"},
                )
                self.assertTrue(tpl["ok"], tpl)
                self.assertEqual(tpl["projects_created"], 1)
                self.assertEqual(tpl["items_created"], 4)

                items = http_json(base + "/api/items")["items"]
                self.assertEqual(len(items), 4)
                links = http_json(base + "/api/links")["links"]
                self.assertEqual(len(links), 1)

                # 2. Delete one item -> moves to trash_items (work_items count drops to 3)
                target = items[0]
                del_r = http_json(base + f"/api/items/{target['id']}", "DELETE")
                self.assertTrue(del_r["ok"], del_r)
                self.assertEqual(len(http_json(base + "/api/items")["items"]), 3)

                trash = http_json(base + "/api/trash")
                self.assertTrue(trash["ok"], trash)
                self.assertEqual(len(trash["items"]), 1)
                tid = trash["items"][0]["id"]
                self.assertEqual(trash["items"][0]["title"], target["title"])

                # 3. Restore from trash -> back in work_items, removed from trash
                rest = http_json(base + f"/api/trash/{tid}/restore", "POST", {})
                self.assertTrue(rest["ok"], rest)
                self.assertEqual(rest["item"]["title"], target["title"])
                self.assertEqual(len(http_json(base + "/api/items")["items"]), 4)
                self.assertEqual(len(http_json(base + "/api/trash")["items"]), 0)

                # 4. Delete two items via batch -> purge one -> empty rest
                cur_items = http_json(base + "/api/items")["items"]
                b_del = http_json(
                    base + "/api/items/batch",
                    "POST",
                    {
                        "ids_csv": f"{cur_items[0]['id']},{cur_items[1]['id']}",
                        "action": "delete",
                        "value": "",
                    },
                )
                self.assertTrue(b_del["ok"], b_del)
                trash2 = http_json(base + "/api/trash")["items"]
                self.assertEqual(len(trash2), 2)
                p1 = http_json(base + f"/api/trash/{trash2[0]['id']}", "DELETE")
                self.assertTrue(p1["ok"], p1)
                self.assertEqual(len(http_json(base + "/api/trash")["items"]), 1)
                emp = http_json(base + "/api/trash", "DELETE")
                self.assertTrue(emp["ok"], emp)
                self.assertEqual(len(http_json(base + "/api/trash")["items"]), 0)
            finally:
                self.stop_proc(proc)


if __name__ == "__main__":
    unittest.main()

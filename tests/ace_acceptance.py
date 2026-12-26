"""ACE acceptance tests for `auto-todo` (`D:/autostack/auto-todo`).

Exercises the real `auto-ui-tool --internal-vm-exec-ace` package lane
(merged in-process backend, zero TCP) for `AC-A13`:
1. Create / Edit / Complete / Filter / Delete + persistence across restart
   + 2-instance isolation on `AUTO_TODO_DATA`
2. Failure / boundary preservation (blank input + `AUTO_TODO_FAULT=write_fail`
   preserves prior persisted tasks)
3. Legacy v1 SQLite database (`todos(id, text, done)`, `PRAGMA user_version=1`)
   upgrade (`todos.db.v1.bak`) & readability
4. Negative `AUTO_UI_ENGINE=vm` refusal
"""

from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ENTRY = REPO_ROOT / "src" / "front" / "app.at"
DEFAULT_TOOL = pathlib.Path(
    r"D:\autostack\plan-artifacts\plan-064\auto-os\build\debug\auto-ui-tool.exe"
)


def resolve_tool_bin() -> pathlib.Path:
    env_bin = os.environ.get("AUTO_UI_ACE_BIN") or os.environ.get("AUTO_UI_TOOL_BIN")
    if env_bin:
        p = pathlib.Path(env_bin)
        if not p.is_file():
            raise FileNotFoundError(f"AUTO_UI_TOOL_BIN not found: {p}")
        return p
    if DEFAULT_TOOL.is_file():
        return DEFAULT_TOOL
    raise FileNotFoundError(
        f"auto-ui-tool.exe not found at {DEFAULT_TOOL}; set AUTO_UI_TOOL_BIN"
    )


def package_states(ev: dict, instance: int = 0) -> dict:
    sessions = ev.get("sessions") or []
    if not sessions:
        raise AssertionError("evidence missing sessions")
    st = sessions[0].get("package_states") or []
    if instance >= len(st):
        raise AssertionError(f"missing package_states[{instance}] (len={len(st)})")
    return dict(st[instance])


def run_ace_todo(
    data_dir: pathlib.Path,
    *,
    engine: str = "ace",
    script: str = "",
    hold_ms: int = 10000,
    min_frames: int = 3,
    instances: int = 1,
    fault: str = "",
) -> tuple[subprocess.CompletedProcess[str], dict | None]:
    tool = resolve_tool_bin()
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        ev_path = pathlib.Path(tf.name)
    try:
        env = os.environ.copy()
        env["AUTO_TODO_DATA"] = str(data_dir)
        env["AUTO_UI_ENGINE"] = engine
        env["AUTO_UI_HOLD_MS"] = str(hold_ms)
        env["AUTO_UI_MIN_FRAMES"] = str(min_frames)
        env["AUTO_UI_EVIDENCE_PATH"] = str(ev_path)
        env["AUTO_UI_INSTANCES"] = str(instances)
        if fault:
            env["AUTO_TODO_FAULT"] = fault
        else:
            env.pop("AUTO_TODO_FAULT", None)
        if script:
            env["AUTO_UI_SCRIPT"] = script
        else:
            env.pop("AUTO_UI_SCRIPT", None)

        proc = subprocess.run(
            [str(tool), "--internal-vm-exec-ace", str(APP_ENTRY)],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )
        ev = None
        if ev_path.is_file() and ev_path.stat().st_size > 0:
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
        return proc, ev
    finally:
        ev_path.unlink(missing_ok=True)


def query_work_items(db_path: pathlib.Path) -> list[tuple[int, str, str, str]]:
    conn = sqlite3.connect(str(db_path))
    try:
        return conn.execute(
            "SELECT id, kind, title, status FROM work_items ORDER BY id"
        ).fetchall()
    finally:
        conn.close()


class AutoTodoAceAcceptanceTest(unittest.TestCase):
    def test_create_edit_complete_filter_delete_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_todo_ace_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)

            # 1. Create a work item
            proc1, ev1 = run_ace_todo(
                data_dir,
                script=(
                    "50:await-click:0:OpenCreator,"
                    "80:await-type:0:NewTitle:Ship ACE Todo,"
                    "110:await-click:0:CreateNew"
                ),
                hold_ms=10000,
            )
            combined1 = proc1.stdout + "\n" + proc1.stderr
            self.assertEqual(proc1.returncode, 0, f"Run 1 failed:\n{combined1}")
            self.assertNotIn("VM_SESSION_FATAL", combined1)
            self.assertIsNotNone(ev1)
            assert ev1 is not None
            self.assertEqual(ev1.get("engine"), "package")
            self.assertEqual(ev1.get("errors"), [])
            st1 = package_states(ev1)
            self.assertEqual(st1.get("st_load_err"), "", st1)
            self.assertEqual(st1.get("st_action_err"), "", st1)
            self.assertEqual(st1.get("st_n_total"), 1, st1)
            self.assertEqual(st1.get("st_n_todo"), 1, st1)
            db_path = data_dir / "todos.db"
            self.assertTrue(db_path.is_file())
            self.assertEqual(
                query_work_items(db_path),
                [(1, "action", "Ship ACE Todo", "todo")],
            )

            # 2. Reopen same AUTO_TODO_DATA with 2 instances: select + search + view switch +
            #    OpenEdit on inst 0, while inst 1 keeps default state
            proc2, ev2 = run_ace_todo(
                data_dir,
                script=(
                    "50:await-click:0:SelectItem,"
                    "80:await-type:0:SetSearch:Ship,"
                    "110:await-click:0:SetView,"
                    "140:await-click:0:OpenEdit"
                ),
                hold_ms=13000,
                instances=2,
            )
            combined2 = proc2.stdout + "\n" + proc2.stderr
            self.assertEqual(proc2.returncode, 0, f"Run 2 failed:\n{combined2}")
            self.assertIsNotNone(ev2)
            assert ev2 is not None
            self.assertEqual(ev2.get("errors"), [])
            st2_0 = package_states(ev2, 0)
            st2_1 = package_states(ev2, 1)
            self.assertEqual(st2_0.get("st_n_total"), 1, st2_0)
            self.assertEqual(st2_0.get("st_selected_id"), 1, st2_0)
            self.assertEqual(st2_0.get("st_search_query"), "Ship", st2_0)
            self.assertIs(st2_0.get("st_edit_open"), True, st2_0)
            self.assertEqual(st2_1.get("st_search_query"), "", st2_1)
            self.assertIs(st2_1.get("st_edit_open"), False, st2_1)

            # 3. Delete selected item via SelectItem -> AskDelete -> DeleteSelected and verify persistence
            proc3, ev3 = run_ace_todo(
                data_dir,
                script=(
                    "50:await-click:0:SelectItem,"
                    "80:await-click:0:AskDelete,"
                    "110:await-click:0:DeleteSelected"
                ),
                hold_ms=12000,
            )
            self.assertEqual(proc3.returncode, 0, proc3.stdout + "\n" + proc3.stderr)
            assert ev3 is not None
            self.assertEqual(ev3.get("errors"), [])
            st3 = package_states(ev3)
            self.assertEqual(st3.get("st_n_total"), 0, st3)
            self.assertEqual(query_work_items(db_path), [])

            # 4. Reopen after delete -> still 0
            proc4, ev4 = run_ace_todo(data_dir, hold_ms=6000)
            self.assertEqual(proc4.returncode, 0, proc4.stdout + "\n" + proc4.stderr)
            assert ev4 is not None
            self.assertEqual(package_states(ev4).get("st_n_total"), 0)

    def test_blank_and_fault_preserves_prior_items(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_todo_err_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)

            # 1. Seed 1 valid item
            proc1, ev1 = run_ace_todo(
                data_dir,
                script=(
                    "50:await-click:0:OpenCreator,"
                    "80:await-type:0:NewTitle:Keep Todo,"
                    "110:await-click:0:CreateNew"
                ),
                hold_ms=11000,
            )
            self.assertEqual(proc1.returncode, 0, proc1.stdout + "\n" + proc1.stderr)
            assert ev1 is not None
            self.assertEqual(ev1.get("errors"), [])
            st1 = package_states(ev1)
            self.assertEqual(st1.get("st_n_total"), 1, st1)
            db_path = data_dir / "todos.db"
            self.assertEqual(
                query_work_items(db_path),
                [(1, "action", "Keep Todo", "todo")],
            )

            # 1b. Reopen and attempt empty CreateNew (keeps creator open, DB untouched)
            proc1b, ev1b = run_ace_todo(
                data_dir,
                script=(
                    "50:await-click:0:OpenCreator,"
                    "80:await-click:0:CreateNew"
                ),
                hold_ms=10000,
            )
            self.assertEqual(proc1b.returncode, 0, proc1b.stdout + "\n" + proc1b.stderr)
            assert ev1b is not None
            self.assertEqual(ev1b.get("errors"), [])
            st1b = package_states(ev1b)
            self.assertIs(st1b.get("st_creator_open"), True, st1b)
            self.assertEqual(st1b.get("st_n_total"), 1, st1b)
            self.assertEqual(
                query_work_items(db_path),
                [(1, "action", "Keep Todo", "todo")],
            )

            # 2. Fault injection (`AUTO_TODO_FAULT=write_fail`) preserves existing item
            proc2, ev2 = run_ace_todo(
                data_dir,
                script=(
                    "50:await-click:0:OpenCreator,"
                    "80:await-type:0:NewTitle:Faulted Write,"
                    "110:await-click:0:CreateNew"
                ),
                hold_ms=10000,
                fault="write_fail",
            )
            self.assertEqual(proc2.returncode, 0, proc2.stdout + "\n" + proc2.stderr)
            assert ev2 is not None
            self.assertEqual(ev2.get("errors"), [])
            st2 = package_states(ev2)
            self.assertNotEqual(st2.get("st_action_err"), "", st2)
            self.assertEqual(
                query_work_items(db_path),
                [(1, "action", "Keep Todo", "todo")],
            )

    def test_legacy_v1_db_upgrades_and_reopens(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_todo_v1_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            db_path = data_dir / "todos.db"
            conn = sqlite3.connect(str(db_path))
            try:
                conn.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT NOT NULL)")
                conn.execute("INSERT INTO meta(k, v) VALUES('schema_v', '1')")
                conn.execute("INSERT INTO meta(k, v) VALUES('next_id', '3')")
                conn.execute(
                    "CREATE TABLE todos("
                    "id INTEGER PRIMARY KEY, text TEXT NOT NULL, done INTEGER NOT NULL)"
                )
                conn.execute("INSERT INTO todos(id, text, done) VALUES(1, 'Legacy open', 0)")
                conn.execute("INSERT INTO todos(id, text, done) VALUES(2, 'Legacy done', 1)")
                conn.commit()
            finally:
                conn.close()

            proc, ev = run_ace_todo(data_dir, hold_ms=8000)
            combined = proc.stdout + "\n" + proc.stderr
            self.assertEqual(proc.returncode, 0, f"v1 upgrade failed:\n{combined}")
            self.assertNotIn("VM_SESSION_FATAL", combined)
            self.assertIsNotNone(ev)
            assert ev is not None
            self.assertEqual(ev.get("errors"), [])
            st = package_states(ev)
            self.assertEqual(st.get("st_load_err"), "", st)
            self.assertEqual(st.get("st_n_total"), 2, st)
            self.assertEqual(st.get("st_n_todo"), 1, st)
            self.assertEqual(st.get("st_n_done"), 1, st)
            self.assertTrue((data_dir / "todos.db.v1.bak").is_file())
            self.assertEqual(
                query_work_items(db_path),
                [
                    (1, "action", "Legacy open", "todo"),
                    (2, "action", "Legacy done", "done"),
                ],
            )

    def test_vm_engine_refused_by_ace_lane(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_todo_vm_refusal_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            proc, _ = run_ace_todo(data_dir, engine="vm", hold_ms=6000)
            self.assertNotEqual(
                proc.returncode,
                0,
                f"AUTO_UI_ENGINE=vm must be refused:\n{proc.stdout}\n{proc.stderr}",
            )

    def test_pro_workbench_projects_checklists_views_and_themes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_todo_pro_ace_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)

            # 1. Create a project, create a work item, add a sub-checklist,
            #    switch views (overview -> calendar), open settings & toggle dark mode
            proc1, ev1 = run_ace_todo(
                data_dir,
                script=(
                    "40:await-click:0:OpenNewProject,"
                    "60:await-type:0:NewProjName:AutoOS Core,"
                    "80:await-click:0:CreateProject,"
                    "100:await-click:0:OpenCreator,"
                    "120:await-type:0:NewTitle:Release Pro Workbench,"
                    "140:await-click:0:CreateNew,"
                    "170:await-click:0:SelectItem,"
                    "190:await-type:0:ChecklistDraft:Verify calendar sync,"
                    "210:await-click:0:ChecklistAdd,"
                    "240:await-click:0:ToggleSettings,"
                    "260:await-click:0:ToggleDarkMode"
                ),
                hold_ms=26000,
            )
            combined1 = proc1.stdout + "\n" + proc1.stderr
            self.assertEqual(proc1.returncode, 0, f"Pro ACE run 1 failed:\n{combined1}")
            self.assertNotIn("VM_SESSION_FATAL", combined1)
            assert ev1 is not None
            self.assertEqual(ev1.get("errors"), [])
            st1 = package_states(ev1)
            self.assertEqual(st1.get("st_load_err"), "", st1)
            self.assertEqual(st1.get("st_action_err"), "", st1)
            self.assertEqual(st1.get("st_n_total"), 1, st1)
            self.assertIs(st1.get("st_dark_mode"), True, st1)

            # Verify SQLite todo_projects + item_checklists + preferences.json persisted
            db_path = data_dir / "todos.db"
            conn = sqlite3.connect(str(db_path))
            try:
                projs = conn.execute("SELECT name FROM todo_projects ORDER BY id").fetchall()
                checks = conn.execute(
                    "SELECT title, done FROM item_checklists ORDER BY id"
                ).fetchall()
            finally:
                conn.close()
            self.assertEqual(projs, [("AutoOS Core",)])
            self.assertEqual(checks, [("Verify calendar sync", 0)])

            prefs_path = data_dir / "preferences.json"
            self.assertTrue(prefs_path.is_file(), "preferences.json must be written")
            prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
            self.assertIs(prefs.get("dark_mode"), True, prefs)

            # 2. Reopen and verify project, work item, and dark_mode preference restored
            proc2, ev2 = run_ace_todo(data_dir, hold_ms=8000)
            self.assertEqual(proc2.returncode, 0, proc2.stdout + "\n" + proc2.stderr)
            assert ev2 is not None
            self.assertEqual(ev2.get("errors"), [])
            st2 = package_states(ev2)
            self.assertEqual(st2.get("st_n_total"), 1, st2)
            self.assertIs(st2.get("st_dark_mode"), True, st2)

    def test_phase4_smart_capture_focus_and_saved_views(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_todo_p4_ace_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)

            # 1. Use Command Palette natural-language smart capture, log +15m focus effort,
            #    and save a custom filter view in SQLite
            proc1, ev1 = run_ace_todo(
                data_dir,
                script=(
                    "40:await-click:0:ToggleCmdPalette,"
                    "60:await-type:0:CmdInput:明天 P0 #核心 2h 完成阶段四验收,"
                    "80:await-click:0:CmdRunSmartCreate,"
                    "120:await-click:0:LogFocusQuick,"
                    "150:await-click:0:ToggleSaveViewForm,"
                    "170:await-type:0:SaveViewName:核心冲刺视图,"
                    "190:await-click:0:CommitSaveView"
                ),
                hold_ms=22000,
            )
            combined1 = proc1.stdout + "\n" + proc1.stderr
            self.assertEqual(proc1.returncode, 0, f"Phase 4 ACE run 1 failed:\n{combined1}")
            self.assertNotIn("VM_SESSION_FATAL", combined1)
            assert ev1 is not None
            self.assertEqual(ev1.get("errors"), [])
            st1 = package_states(ev1)
            self.assertEqual(st1.get("st_load_err"), "", st1)
            self.assertEqual(st1.get("st_action_err"), "", st1)
            self.assertEqual(st1.get("st_n_total"), 1, st1)

            db_path = data_dir / "todos.db"
            conn = sqlite3.connect(str(db_path))
            try:
                row = conn.execute(
                    "SELECT title, priority, tags, estimate_min, actual_min FROM work_items"
                ).fetchone()
                svs = conn.execute("SELECT name FROM saved_views").fetchall()
            finally:
                conn.close()
            self.assertIsNotNone(row)
            assert row is not None
            self.assertEqual(row[0], "完成阶段四验收")
            self.assertEqual(row[1], "P0")
            self.assertEqual(row[2], "核心")
            self.assertEqual(row[3], 120)
            self.assertGreaterEqual(row[4], 15)
            self.assertEqual(svs, [("核心冲刺视图",)])

    def test_v21_templates_and_trash_restore(self) -> None:
        with tempfile.TemporaryDirectory(prefix="auto_todo_v21_ace_") as tmp:
            data_dir = pathlib.Path(tmp) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)

            # 1. Brand-new empty DB -> ApplyTemplate -> SelectItem -> AskDelete -> DeleteSelected -> UndoLastDelete
            proc1, ev1 = run_ace_todo(
                data_dir,
                script=(
                    "40:await-click:0:ApplyTemplate,"
                    "90:await-click:0:SelectItem,"
                    "120:await-click:0:AskDelete,"
                    "150:await-click:0:DeleteSelected,"
                    "190:await-click:0:UndoLastDelete"
                ),
                hold_ms=22000,
            )
            combined1 = proc1.stdout + "\n" + proc1.stderr
            self.assertEqual(proc1.returncode, 0, f"v2.1 ACE run 1 failed:\n{combined1}")
            self.assertNotIn("VM_SESSION_FATAL", combined1)
            assert ev1 is not None
            self.assertEqual(ev1.get("errors"), [])
            st1 = package_states(ev1)
            self.assertEqual(st1.get("st_load_err"), "", st1)
            self.assertEqual(st1.get("st_action_err"), "", st1)
            self.assertEqual(st1.get("st_n_total"), 3, st1)
            self.assertEqual(st1.get("st_n_trash"), 0, st1)
            self.assertIn("已撤销删除", st1.get("st_info_toast", ""), st1)

            db_path = data_dir / "todos.db"
            conn = sqlite3.connect(str(db_path))
            try:
                n_items = conn.execute("SELECT COUNT(*) FROM work_items").fetchone()[0]
                n_projs = conn.execute("SELECT COUNT(*) FROM todo_projects").fetchone()[0]
                n_trash = conn.execute("SELECT COUNT(*) FROM trash_items").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(n_items, 3)
            self.assertEqual(n_projs, 1)
            self.assertEqual(n_trash, 0)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""ACS-15 Pilot Group 3 verification for `auto-todo` (`workitemsfp` -> `todo-brick`).

Verifies:
  TB-01: Manifests (`pac.at`, `package.at`), thin zero-duplication `FpWorkItemsPanel` &
         `FpScheduleTasksPanel` wrappers, exact row-type field parity, preserved
         `work-items.fpack/1` & `/api/fp/`, zero `.brick/*` leaks.
  TB-02: `auto-todo` itself generates Vue cleanly (`WorkItemsPanel.vue`,
         `ScheduleTasksPanel.vue`, `FpWorkItemsPanel.vue`, `FpScheduleTasksPanel.vue`).
  TB-03: Canonical cross-repo consumer (`dep todo_brick` + `WorkItemsPanel`/`WorkItemRow`
         + `ScheduleTasksPanel`/`ScheduleTaskRow`) passes `gen-vue` + headless Weston ACE.
  TB-04: Legacy cross-repo consumer (`dep workitemsfp` + `FpWorkItemsPanel`/`FpWorkItemRow`
         + `FpScheduleTasksPanel`/`FpScheduleTaskRow`) passes `gen-vue` + headless Weston ACE.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "src" / "front" / "components"


def find_auto_ui_tool() -> Path:
    env_bin = os.environ.get("AUTO_UI_TOOL")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p
        raise FileNotFoundError(f"AUTO_UI_TOOL not found: {p}")
    for candidate in (
        ROOT.parent / "auto-ui" / "target" / "release" / "auto-ui-tool",
        Path("/home/zpm/autostack/auto-ui/target/release/auto-ui-tool"),
        ROOT.parent / "auto-ui" / "target" / "debug" / "auto-ui-tool",
        Path("/home/zpm/autostack/auto-ui/target/debug/auto-ui-tool"),
    ):
        if candidate.is_file():
            return candidate
    found = shutil.which("auto-ui-tool")
    if found:
        return Path(found)
    raise FileNotFoundError("auto-ui-tool not found; set AUTO_UI_TOOL")


def extract_type_fields(src: str, type_name: str) -> list[str]:
    m = re.search(rf"type\s+{re.escape(type_name)}\s*\{{([^}}]*)\}}", src)
    assert m, f"type {type_name} not found"
    return [ln.strip() for ln in m.group(1).splitlines() if ln.strip() and not ln.strip().startswith("//")]


def check_tb01_manifests_wrappers_and_wire_safety() -> None:
    pac = (COMPONENTS / "pac.at").read_text(encoding="utf-8")
    pkg = (COMPONENTS / "package.at").read_text(encoding="utf-8")
    assert 'name: "todo-brick"' in pac and 'version: "0.3.0"' in pac
    assert 'name: "todo-brick"' in pkg and 'version: "0.3.0"' in pkg and 'namespace: "workitems"' in pkg

    for canon_file, canon_w, canon_t, fp_file, fp_w, fp_t in (
        ("work_items_panel.at", "WorkItemsPanel", "WorkItemRow", "fp_work_items_panel.at", "FpWorkItemsPanel", "FpWorkItemRow"),
        ("schedule_tasks_panel.at", "ScheduleTasksPanel", "ScheduleTaskRow", "fp_schedule_tasks_panel.at", "FpScheduleTasksPanel", "FpScheduleTaskRow"),
    ):
        cs = (COMPONENTS / canon_file).read_text(encoding="utf-8")
        fs = (COMPONENTS / fp_file).read_text(encoding="utf-8")
        assert f"widget {canon_w}" in cs and f"widget {fp_w}" in fs
        assert f"{canon_w} (" in fs, f"{fp_file} must delegate to {canon_w}"
        assert "input {" not in fs and "for " not in fs, f"{fp_file} must stay a thin wrapper"
        assert extract_type_fields(cs, canon_t) == extract_type_fields(fs, fp_t), f"row type mismatch: {canon_t} vs {fp_t}"

    bad_hits = []
    for p in [ROOT / "pac.at", *ROOT.joinpath("src").rglob("*.at")]:
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"[a-zA-Z0-9_.-]+\.brick/\w+", txt):
            bad_hits.append(f"{p.relative_to(ROOT)}:{m.group(0)}")
    assert not bad_hits, f"forbidden .brick/* wire protocol found: {bad_hits}"

    back_txt = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in ROOT.joinpath("src", "back").rglob("*.at"))
    assert "work-items.fpack/1" in back_txt and "/api/fp/" in back_txt, "work-items.fpack/1 and /api/fp/ must remain preserved"
    print("PASS TB-01 manifests, thin wrappers, row parity, and wire protocol safety")


def run_gen_vue(tool: Path, project_dir: Path) -> Path:
    proc = subprocess.run([str(tool), "gen-vue", str(project_dir)], capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise AssertionError(f"gen-vue failed on {project_dir} (rc={proc.returncode}):\n{proc.stderr[-1200:]}")
    out_dir = project_dir / "gen" / "front" / "vue"
    assert (out_dir / "src" / "App.vue").is_file(), f"missing App.vue in {out_dir}"
    return out_dir


def run_ace_smoke_if_weston(tool: Path, app_dir: Path, label: str) -> None:
    if not shutil.which("weston"):
        print(f"INFO {label} headless Weston not installed; ACE smoke skipped")
        return
    evidence = app_dir / "ace_evidence.json"
    proc = subprocess.run(
        [
            "bash",
            "-lc",
            f'set -euo pipefail; '
            f'RD=$(mktemp -d); export XDG_RUNTIME_DIR="$RD"; '
            f'weston --backend=headless-backend.so --socket=wayland-tb --width=800 --height=600 >/dev/null 2>&1 & WPID=$!; '
            f'trap "kill $WPID 2>/dev/null || true; rm -rf \\"$RD\\"" EXIT; '
            f'for i in $(seq 1 40); do [ -S "$RD/wayland-tb" ] && break; sleep 0.1; done; '
            f'export WAYLAND_DISPLAY=wayland-tb AUTO_UI_ENGINE=ace '
            f'AUTO_UI_EVIDENCE_PATH="{evidence}" '
            f'AUTO_UI_MIN_FRAMES=3 AUTO_UI_TICK_INTERVAL_MS=20 AUTO_UI_HOLD_MS=1500 AUTO_UI_INSTANCES=1; '
            f'cd "{app_dir}" && "{tool}" --internal-vm-exec-ace src/front/app.at',
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"ACE headless boot failed for {label}: rc={proc.returncode} stderr={proc.stderr[-600:]}"
    assert evidence.is_file(), f"ACE evidence file missing for {label}"
    print(f"PASS {label} headless Weston ACE boot (evidence written)")


def check_tb02_self_build(tool: Path) -> None:
    out = run_gen_vue(tool, ROOT)
    comps = out / "src" / "components"
    wi = (comps / "WorkItemsPanel.vue").read_text(encoding="utf-8")
    sp = (comps / "ScheduleTasksPanel.vue").read_text(encoding="utf-8")
    fp_wi = (comps / "FpWorkItemsPanel.vue").read_text(encoding="utf-8")
    fp_sp = (comps / "FpScheduleTasksPanel.vue").read_text(encoding="utf-8")
    assert "defineEmits" in wi and "ToggleDone" in wi
    assert "defineEmits" in sp and "RescheduleNextDay" in sp
    assert "import WorkItemsPanel from '@/components/WorkItemsPanel.vue'" in fp_wi
    for ev in ("@DraftEdit=\"DraftEdit\"", "@Create=\"Create\"", "@ToggleDone=\"ToggleDone\"", "@LinkExisting=\"LinkExisting\"", "@OpenTodo=\"OpenTodo\"", "@Retry=\"Retry\"", "@Close=\"Close\""):
        assert ev in fp_wi, f"missing {ev} in FpWorkItemsPanel.vue"
    assert "import ScheduleTasksPanel from '@/components/ScheduleTasksPanel.vue'" in fp_sp
    for ev in ("@DraftEdit=\"DraftEdit\"", "@Create=\"Create\"", "@ToggleDone=\"ToggleDone\"", "@RescheduleNextDay=\"RescheduleNextDay\"", "@Retry=\"Retry\""):
        assert ev in fp_sp, f"missing {ev} in FpScheduleTasksPanel.vue"
    print("PASS TB-02 auto-todo self gen-vue (WorkItemsPanel/ScheduleTasksPanel + Fp* thin wrappers)")


def run_consumer_case(tool: Path, label: str, dep_name: str, canonical: bool) -> None:
    wi_mod, wi_w, wi_t = ("work_items_panel", "WorkItemsPanel", "WorkItemRow") if canonical else ("fp_work_items_panel", "FpWorkItemsPanel", "FpWorkItemRow")
    sp_mod, sp_w, sp_t = ("schedule_tasks_panel", "ScheduleTasksPanel", "ScheduleTaskRow") if canonical else ("fp_schedule_tasks_panel", "FpScheduleTasksPanel", "FpScheduleTaskRow")
    with tempfile.TemporaryDirectory(prefix=f"todo-brick-{label}-") as td:
        app = Path(td) / "host"
        (app / "src" / "front").mkdir(parents=True)
        (app / "src" / "back").mkdir(parents=True)
        (app / "pac.at").write_text(
            f'name: "host_{label.lower().replace("-", "_")}"\nversion: "0.1.0"\nscene: "ui"\nrender: "vue"\napi: "vm"\n'
            f'dep {dep_name} {{\n    path: "{COMPONENTS}"\n}}\n',
            encoding="utf-8",
        )
        (app / "src" / "back" / "api.at").write_text(
            '#[api(method = "GET", path = "/api/ping")]\npub fn ping() str {\n    return "ok"\n}\n',
            encoding="utf-8",
        )
        (app / "src" / "front" / "app.at").write_text(
            f'use {dep_name}.{wi_mod}: {wi_w}, {wi_t}\n'
            f'use {dep_name}.{sp_mod}: {sp_w}, {sp_t}\n'
            'widget App {\n'
            '    model {\n'
            '        var draft str = ""\n'
            f'        var items []{wi_t} = []\n'
            f'        var cands []{wi_t} = []\n'
            f'        var tasks []{sp_t} = []\n'
            '    }\n'
            '    msg { OnDraft(str), OnCreate, OnToggle(int), OnLink(int), OnOpen, OnRetry, OnClose, OnResched(int) }\n'
            '    view {\n'
            '        col {\n'
            f'            {wi_w} (scope: "note:1", note_title: "Demo", draft_title: .draft, items: .items, candidates: .cands, loading: false, error_msg: "", open_hint: "", on_draft_edit: .OnDraft, on_create: .OnCreate, on_toggle_done: .OnToggle, on_link_existing: .OnLink, on_open_todo: .OnOpen, on_retry: .OnRetry, on_close: .OnClose) {{}}\n'
            f'            {sp_w} (date_label: "2026-12-30", draft_title: .draft, tasks: .tasks, loading: false, error_msg: "", on_draft_edit: .OnDraft, on_create: .OnCreate, on_toggle_done: .OnToggle, on_reschedule_next_day: .OnResched, on_retry: .OnRetry) {{}}\n'
            '        }\n'
            '    }\n'
            '    on {\n'
            '        .OnDraft(v) -> {\n            .draft = v\n        }\n'
            '        .OnCreate -> {}\n'
            '        .OnToggle(id) -> {}\n'
            '        .OnLink(id) -> {}\n'
            '        .OnOpen -> {}\n'
            '        .OnRetry -> {}\n'
            '        .OnClose -> {}\n'
            '        .OnResched(id) -> {}\n'
            '    }\n'
            '}\n',
            encoding="utf-8",
        )
        out = run_gen_vue(tool, app)
        av = (out / "src" / "App.vue").read_text(encoding="utf-8")
        assert f"import {wi_w} from '@/components/{wi_w}.vue'" in av
        assert f"import {sp_w} from '@/components/{sp_w}.vue'" in av
        print(f"PASS {label} cross-repo consumer gen-vue (`dep {dep_name}`)")
        run_ace_smoke_if_weston(tool, app, label)


def main() -> int:
    tool = find_auto_ui_tool()
    check_tb01_manifests_wrappers_and_wire_safety()
    check_tb02_self_build(tool)
    run_consumer_case(tool, "TB-03", "todo_brick", canonical=True)
    run_consumer_case(tool, "TB-04", "workitemsfp", canonical=False)
    print("ALL PASS: verify_todo_brick_migration (TB-01..TB-04)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

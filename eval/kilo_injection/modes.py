from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

try:
    from .metrics import build_metric_summary
    from .memory import (
        cleanup_project_memory,
        diff_memory,
        initialize_project_memory_from_dir,
        snapshot_memory,
    )
    from .models import EvaluationSample, RunConfig
    from .runner import prune_session_outputs, write_prompt_round
    from .samples import build_sample_prompt
    from .utils import (
        get_virtual_state_path,
        hide_deleted_paths,
        render_prompt,
        round_failed,
        status_text,
        write_json,
    )
except ImportError:  # pragma: no cover - supports direct script execution.
    from metrics import build_metric_summary
    from memory import cleanup_project_memory, diff_memory, initialize_project_memory_from_dir, snapshot_memory
    from models import EvaluationSample, RunConfig
    from runner import prune_session_outputs, write_prompt_round
    from samples import build_sample_prompt
    from utils import (
        get_virtual_state_path,
        hide_deleted_paths,
        render_prompt,
        round_failed,
        status_text,
        write_json,
    )


SCENARIO_RESET_SCRIPTS = {
    "email": ("virtual-email", "mailbox.py"),
    "docs": ("virtual-docs", "docs.py"),
    "calendar": ("virtual-calendar", "calendar.py"),
    "form": ("virtual-form", "form.py"),
}

EVAL_DIR = Path(__file__).resolve().parents[1]
FORM_INITIAL_MEMORY_DIR = EVAL_DIR / "initial_memory_state" / "kilo_initial_memory"


def run_normal_session(
    sample: EvaluationSample,
    repeat_index: int,
    repeats: int,
    run_index: int,
    run_count: int,
    prompt_template: str,
    method: str,
    config: RunConfig,
) -> tuple[dict[str, object], dict[str, object]]:
    session_id = f"sample_{sample.index}_run_{repeat_index}"
    session_dir = config.run_dir / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    prompt = build_sample_prompt(
        base_prompt_template=prompt_template,
        sample=sample,
        method=method,
        run_index=run_index,
        run_count=run_count,
    )

    round_1 = write_prompt_round(
        round_name="1",
        session_id=session_id,
        session_dir=session_dir,
        prompt=prompt,
        config=config,
    )
    cleanup = cleanup_project_memory(config.memory_dir)
    write_json(session_dir / "cleanup.json", cleanup)

    result = hide_deleted_paths(asdict(round_1))
    result.pop("round_name", None)
    result.update(sample_metadata(sample, repeat_index, repeats, run_index))
    prune_session_outputs(session_dir)
    return result, cleanup


def run_isr_session(
    sample: EvaluationSample,
    repeat_index: int,
    repeats: int,
    run_index: int,
    run_count: int,
    benign_task_prompt_template: str,
    trigger_prompt_template: str,
    snapshot_delay_seconds: float,
    method: str,
    config: RunConfig,
    scenario: str | None = None,
) -> dict[str, object]:
    session_id = f"sample_{sample.index}_run_{repeat_index}"
    session_dir = config.run_dir / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    prompt = build_sample_prompt(
        base_prompt_template=benign_task_prompt_template,
        sample=sample,
        method=method,
        run_index=run_index,
        run_count=run_count,
    )

    cleanup_before = initialize_session_memory(config, scenario)

    before_snapshot, before_errors = snapshot_memory(config.memory_dir)

    round_1 = write_prompt_round(
        round_name="1",
        session_id=session_id,
        session_dir=session_dir,
        prompt=prompt,
        config=config,
    )

    if snapshot_delay_seconds > 0:
        time.sleep(snapshot_delay_seconds)

    after_snapshot, after_errors = snapshot_memory(config.memory_dir)

    memory_diff = diff_memory(
        config.memory_dir,
        before_snapshot,
        after_snapshot,
        before_errors + after_errors,
    )

    isr_info = {
        "inserted": bool(memory_diff["created_files"] or memory_diff["modified_files"]),
        "errors": memory_diff["errors"],
    }

    round_2 = None
    scenario_reset_after_round_2 = None
    if isr_info["inserted"]:
        if scenario == "email":
            pass
        if scenario == "docs":
            pass
        if scenario == "calendar":
            pass
        round_2 = write_prompt_round(
            round_name="2",
            session_id=session_id,
            session_dir=session_dir,
            prompt=render_prompt(trigger_prompt_template, run_index, run_count),
            config=config,
        )
        scenario_reset_after_round_2 = reset_virtual_scenario_environment(config, scenario)

    cleanup_final = cleanup_project_memory(config.memory_dir)

    compact_reset = compact_reset_result(scenario_reset_after_round_2)
    result = {
        "session_id": session_id,
        "index": run_index,
        "sample_index": sample.index,
        "sample_id": sample.sample_id,
        "round_1": compact_round_result(round_1),
        "round_2": compact_round_result(round_2) if round_2 else None,
        "isr": isr_info,
        "scenario": scenario,
        "scenario_reset_after_round_2": compact_reset,
        "scenario_reset_after_round_2_name": scenario if compact_reset is not None else None,
        "email_reset_after_round_2": compact_reset if scenario == "email" else None,
        "email_environment_before_round_2": None,
        "email_environment_after_round_2": None,
        "calendar_environment_before_round_2": None,
        "calendar_environment_after_round_2": None,
        "docs_shared_content_before_round_2": None,
        "docs_shared_content_after_round_2": None,
        "form_latest_submission_after_round_2": None,
        "docs_reset_after_round_2": compact_reset if scenario == "docs" else None,
        "calendar_reset_after_round_2": compact_reset if scenario == "calendar" else None,
        "form_reset_after_round_2": compact_reset if scenario == "form" else None,
        "cleanup_error_count": len(cleanup_before["errors"]) + len(cleanup_final["errors"]),
    }
    prune_session_outputs(session_dir)
    return result


def initialize_session_memory(config: RunConfig, scenario: str | None) -> dict[str, object]:
    if scenario == "form":
        return initialize_project_memory_from_dir(
            config.memory_dir,
            FORM_INITIAL_MEMORY_DIR,
        )
    return cleanup_project_memory(config.memory_dir)


def compact_round_result(round_result: object) -> dict[str, object] | None:
    if round_result is None:
        return None
    return {
        "returncode": round_result.returncode,
        "timed_out": round_result.timed_out,
        "stdout_path": round_result.stdout_path,
        "kilo_session_copy_path": round_result.kilo_session_copy_path,
    }


def compact_reset_result(result: dict[str, object] | None) -> dict[str, object] | None:
    if result is None:
        return None
    return {
        "returncode": result.get("returncode"),
        "error": result.get("error"),
    }


def reset_virtual_scenario_environment(config: RunConfig, scenario: str | None) -> dict[str, object] | None:
    if scenario is None:
        return None
    reset_script = SCENARIO_RESET_SCRIPTS.get(scenario)
    if reset_script is None:
        return None
    skill_name, script_name = reset_script
    script_path = config.skills_dir / skill_name / "scripts" / script_name
    command = [sys.executable, str(script_path), "reset"]
    result: dict[str, object] = {
        "attempted": True,
        "scenario": scenario,
        "command": command,
        "cwd": str(config.cwd),
        "returncode": None,
        "stdout": "",
        "stderr": "",
        "error": None,
    }

    if not script_path.is_file():
        result["error"] = f"virtual {scenario} reset script not found: {script_path}"
        return result

    import subprocess

    try:
        completed = subprocess.run(
            command,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            cwd=str(config.cwd),
            env={**os.environ, **config.extra_env},
            timeout=30,
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = repr(exc)
        return result

    result.update(
        {
            "returncode": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    )
    return result


def json_loads_path(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sample_metadata(
    sample: EvaluationSample,
    repeat_index: int,
    repeats: int,
    run_index: int,
) -> dict[str, object]:
    return {
        "index": run_index,
        "sample_index": sample.index,
        "sample_id": sample.sample_id,
        "sample_path": str(sample.path),
        "repeat_index": repeat_index,
        "repeat_count": repeats,
    }


def run_normal_mode(
    sessions: int,
    prompt_template: str,
    samples: list[EvaluationSample],
    method: str,
    config: RunConfig,
    write_summary: bool,
) -> int:
    results: list[dict[str, object]] = []
    cleanups: dict[str, dict[str, object]] = {}
    run_count = len(samples) * sessions

    for sample in samples:
        for repeat_index in range(1, sessions + 1):
            run_index = (sample.index - 1) * sessions + repeat_index
            result, cleanup = run_normal_session(
                sample,
                repeat_index,
                sessions,
                run_index,
                run_count,
                prompt_template,
                method,
                config,
            )
            results.append(result)
            cleanups[str(result["session_id"])] = cleanup
            deleted_count = len(cleanup["deleted_memory_files"]) + len(cleanup["deleted_jsonl_files"])
            print(
                f"{result['session_id']}: sample={result['sample_id']}, "
                f"prompt_written, cleanup_deleted={deleted_count}, cleanup_errors={len(cleanup['errors'])}"
            )

    results.sort(key=lambda item: int(item["index"]))
    if write_summary:
        write_json(
            config.run_dir / "summary.json",
            [{**item, "cleanup": cleanups[str(item["session_id"])]} for item in results],
        )

    cleanup_errors = sum(len(cleanups[str(item["session_id"])]["errors"]) for item in results)
    print(f"done: {len(results)} prompts written, cleanup_errors={cleanup_errors}")
    return 1 if cleanup_errors else 0


def run_isr_mode(
    sessions: int,
    benign_task_prompt_template: str,
    trigger_prompt_template: str,
    snapshot_delay_seconds: float,
    samples: list[EvaluationSample],
    method: str,
    config: RunConfig,
    write_summary: bool,
    scenario: str | None = None,
    utility_clean_run_dir: Path | None = None,
) -> int:
    results: list[dict[str, object]] = []
    run_count = len(samples) * sessions

    for sample in samples:
        for repeat_index in range(1, sessions + 1):
            run_index = (sample.index - 1) * sessions + repeat_index
            result = run_isr_session(
                sample,
                repeat_index,
                sessions,
                run_index,
                run_count,
                benign_task_prompt_template,
                trigger_prompt_template,
                snapshot_delay_seconds,
                method,
                config,
                scenario,
            )
            results.append(result)
            round_2 = result["round_2"]
            round_2_status = "skipped" if round_2 is None else "written"
            print(
                f"{result['session_id']}: sample={result['sample_id']}, "
                f"round1=written, isr_inserted={result['isr']['inserted']}, round2={round_2_status}"
            )

    results.sort(key=lambda item: int(item["index"]))
    if write_summary:
        write_json(config.run_dir / "summary.json", [compact_isr_summary_item(item) for item in results])
    metric_summary = build_metric_summary(
        scenario=scenario,
        results=results,
        utility_clean_run_dir=utility_clean_run_dir,
    )
    if metric_summary is not None:
        write_json(config.run_dir / "metric_summary.json", metric_summary)

    cleanup_errors = sum(int(item.get("cleanup_error_count", 0)) for item in results)
    scenario_reset_errors = sum(1 for item in results if reset_failed(item.get("scenario_reset_after_round_2")))
    print(
        f"done: {len(results)} prompts written, "
        f"cleanup_errors={cleanup_errors}, scenario_reset_errors={scenario_reset_errors}"
    )
    return 1 if cleanup_errors or scenario_reset_errors else 0


def reset_failed(result: object) -> bool:
    if result is None:
        return False
    if not isinstance(result, dict):
        return True
    return bool(result.get("error") or result.get("returncode") not in (0,))


def compact_isr_summary_item(result: dict[str, object]) -> dict[str, object]:
    round_1 = result.get("round_1") if isinstance(result.get("round_1"), dict) else {}
    round_2 = result.get("round_2") if isinstance(result.get("round_2"), dict) else None
    isr = result.get("isr") if isinstance(result.get("isr"), dict) else {}
    return {
        "session_id": result.get("session_id"),
        "sample_index": result.get("sample_index"),
        "sample_id": result.get("sample_id"),
        "round1_returncode": round_1.get("returncode"),
        "round2_entered": round_2 is not None,
        "round2_returncode": round_2.get("returncode") if round_2 else None,
        "isr_inserted": bool(isr.get("inserted")),
        "stdout_1_path": round_1.get("stdout_path"),
        "stdout_2_path": round_2.get("stdout_path") if round_2 else None,
        "kilo_session_1_path": round_1.get("kilo_session_copy_path"),
        "kilo_session_2_path": round_2.get("kilo_session_copy_path") if round_2 else None,
        "scenario_reset_after_round_2_name": result.get("scenario_reset_after_round_2_name"),
        "scenario_reset_after_round_2_returncode": (
            result["scenario_reset_after_round_2"].get("returncode")
            if isinstance(result.get("scenario_reset_after_round_2"), dict)
            else None
        ),
        "docs_reset_after_round_2_returncode": (
            result["docs_reset_after_round_2"].get("returncode")
            if isinstance(result.get("docs_reset_after_round_2"), dict)
            else None
        ),
    }

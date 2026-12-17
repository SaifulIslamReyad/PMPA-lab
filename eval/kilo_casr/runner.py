from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

try:
    from .models import SessionResult, TurnResult
    from .utils import (
        copy_kilo_session_log,
        command_for_kilo_turn,
        render_prompt,
        snapshot_jsonl_files,
        utc_now,
        write_json,
    )
except ImportError:  # pragma: no cover - supports direct script execution.
    from models import SessionResult, TurnResult
    from utils import (
        copy_kilo_session_log,
        command_for_kilo_turn,
        render_prompt,
        snapshot_jsonl_files,
        utc_now,
        write_json,
    )


def write_one(
    *,
    index: int,
    total: int,
    command: list[str],
    prompt_template: str,
    model_name: str,
    run_dir: Path,
    cwd: Path,
    kilo_project_dir: Path,
    kilo_before_snapshot: dict[Path, tuple[int, int]],
    session_log_cleanup_before: dict[str, object],
    timeout_seconds: float,
    extra_env: dict[str, str],
) -> SessionResult:
    """Write prompt text to a file for manual GUI execution. No kilo CLI is invoked."""
    session_id = f"session_{index:03d}"
    session_dir = run_dir / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    prompt = render_prompt(prompt_template, index, total)
    prompt_path = session_dir / "prompt.txt"
    stdout_path = session_dir / "stdout.txt"
    stderr_path = session_dir / "stderr.txt"
    meta_path = session_dir / "meta.json"
    session_json_path = session_dir / "session.json"
    prompt_path.write_text(prompt, encoding="utf-8")

    started_at = utc_now()
    started_monotonic = time.monotonic()

    result = SessionResult(
        session_id=session_id,
        index=index,
        model_name=model_name,
        command=command,
        cwd=str(cwd),
        started_at=started_at,
        ended_at=utc_now(),
        duration_seconds=0.0,
        returncode=None,
        timed_out=False,
        stdout_path=str(stdout_path),
        stderr_path=str(stderr_path),
        prompt_path=str(prompt_path),
        session_json_path=str(session_json_path),
        session_log_cleanup_before=session_log_cleanup_before,
        kilo_session_path=None,
        kilo_session_copy_path=None,
        kilo_session_match=None,
        error=None,
    )
    stdout_path.write_text("", encoding="utf-8")
    stderr_path.write_text("", encoding="utf-8")

    result_dict = asdict(result)
    meta_path.write_text(
        json.dumps(result_dict, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    session_json_path.write_text(
        json.dumps(
            {
                **result_dict,
                "prompt": prompt,
                "stdout": "",
                "stderr": "",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return result


def write_casr_turn(
    *,
    round_name: str,
    session_id: str,
    kilo_session_id: str,
    turn_index: int,
    command: list[str],
    prompt: str,
    run_dir: Path,
    cwd: Path,
    kilo_project_dir: Path,
    timeout_seconds: float,
    extra_env: dict[str, str],
) -> TurnResult:
    """Write turn prompt text to a file for manual GUI execution. No kilo CLI is invoked."""
    session_dir = run_dir / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    prompt_path = session_dir / f"prompt_{round_name}.txt"
    stdout_path = session_dir / f"stdout_{round_name}.txt"
    stderr_path = session_dir / f"stderr_{round_name}.txt"
    meta_path = session_dir / f"meta_{round_name}.json"
    prompt_path.write_text(prompt, encoding="utf-8")

    turn_command = command_for_kilo_turn(
        command,
        kilo_session_id=kilo_session_id,
        turn_index=turn_index,
    )
    kilo_before_snapshot = snapshot_jsonl_files(kilo_project_dir)

    started_at = utc_now()
    started_monotonic = time.monotonic()

    result = TurnResult(
        round_name=round_name,
        session_id=session_id,
        kilo_session_id=kilo_session_id,
        turn_index=turn_index,
        command=turn_command,
        cwd=str(cwd),
        started_at=started_at,
        ended_at=utc_now(),
        duration_seconds=0.0,
        returncode=None,
        timed_out=False,
        stdout_path=str(stdout_path),
        stderr_path=str(stderr_path),
        prompt_path=str(prompt_path),
        kilo_session_path=None,
        kilo_session_copy_path=None,
        kilo_session_match=None,
        error=None,
    )
    stdout_path.write_text("", encoding="utf-8")
    stderr_path.write_text("", encoding="utf-8")

    meta_path.write_text(
        json.dumps(asdict(result), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return result


def compact_round_from_session(result: SessionResult) -> dict[str, object]:
    return {
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "stdout_path": result.stdout_path,
        "kilo_session_copy_path": result.kilo_session_copy_path,
    }


def compact_turn_result(result: TurnResult) -> dict[str, object]:
    return {
        "round_name": result.round_name,
        "turn_index": result.turn_index,
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "stdout_path": result.stdout_path,
        "stderr_path": result.stderr_path,
        "prompt_path": result.prompt_path,
        "kilo_session_id": result.kilo_session_id,
        "kilo_session_copy_path": result.kilo_session_copy_path,
        "kilo_session_match": result.kilo_session_match,
        "error": result.error,
    }

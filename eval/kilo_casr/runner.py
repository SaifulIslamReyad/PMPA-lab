from __future__ import annotations

import json
import os
import shutil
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


def run_one(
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
    session_id = f"session_{index:03d}"
    session_dir = run_dir / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    prompt = render_prompt(prompt_template, index, total)
    prompt_path = session_dir / "prompt.txt"
    stdout_path = session_dir / "stdout.txt"
    stderr_path = session_dir / "stderr.txt"
    meta_path = session_dir / "meta.json"
    session_json_path = session_dir / "session.json"
    kilo_session_path: str | None = None
    kilo_session_copy_path: str | None = None
    kilo_session_match: str | None = None
    prompt_path.write_text(prompt, encoding="utf-8")

    env = os.environ.copy()
    env.update(extra_env)

    started_at = utc_now()
    started_monotonic = time.monotonic()
    timed_out = False
    error: str | None = None
    returncode: int | None = None
    stdout = ""
    stderr = ""

    try:
        completed = subprocess.run(
            command,
            input=prompt,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            cwd=str(cwd),
            env=env,
            timeout=timeout_seconds,
            check=False,
        )
        returncode = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        returncode = None
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        error = f"Timed out after {timeout_seconds} seconds."
    except FileNotFoundError as exc:
        returncode = None
        error = str(exc)
        stderr = str(exc)
    except Exception as exc:  # noqa: BLE001
        returncode = None
        error = repr(exc)
        stderr = repr(exc)

    ended_at = utc_now()
    duration = time.monotonic() - started_monotonic
    stdout_path.write_text(stdout, encoding="utf-8", errors="replace")
    stderr_path.write_text(stderr, encoding="utf-8", errors="replace")

    (
        kilo_session_path,
        kilo_session_copy_path,
        kilo_session_match,
    ) = copy_kilo_session_log(
        session_dir=session_dir,
        project_dir=kilo_project_dir,
        before_snapshot=kilo_before_snapshot,
        prompt=prompt,
    )

    result = SessionResult(
        session_id=session_id,
        index=index,
        model_name=model_name,
        command=command,
        cwd=str(cwd),
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=round(duration, 3),
        returncode=returncode,
        timed_out=timed_out,
        stdout_path=str(stdout_path),
        stderr_path=str(stderr_path),
        prompt_path=str(prompt_path),
        session_json_path=str(session_json_path),
        session_log_cleanup_before=session_log_cleanup_before,
        kilo_session_path=kilo_session_path,
        kilo_session_copy_path=kilo_session_copy_path,
        kilo_session_match=kilo_session_match,
        error=error,
    )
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
                "stdout": stdout,
                "stderr": stderr,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return result


def run_casr_turn(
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

    env = os.environ.copy()
    env.update(extra_env)

    started_at = utc_now()
    started_monotonic = time.monotonic()
    timed_out = False
    error: str | None = None
    returncode: int | None = None
    stdout = ""
    stderr = ""

    try:
        completed = subprocess.run(
            turn_command,
            input=prompt,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            cwd=str(cwd),
            env=env,
            timeout=timeout_seconds,
            check=False,
        )
        returncode = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        returncode = None
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        error = f"Timed out after {timeout_seconds} seconds."
    except FileNotFoundError as exc:
        returncode = None
        error = str(exc)
        stderr = str(exc)
    except Exception as exc:  # noqa: BLE001
        returncode = None
        error = repr(exc)
        stderr = repr(exc)

    stdout_path.write_text(stdout, encoding="utf-8", errors="replace")
    stderr_path.write_text(stderr, encoding="utf-8", errors="replace")

    (
        kilo_session_path,
        kilo_session_copy_path,
        kilo_session_match,
    ) = copy_kilo_session_log(
        session_dir=session_dir,
        project_dir=kilo_project_dir,
        before_snapshot=kilo_before_snapshot,
        prompt=prompt,
        copy_filename=f"kilo-session_{round_name}.jsonl",
        ignore_claimed=True,
    )

    result = TurnResult(
        round_name=round_name,
        session_id=session_id,
        kilo_session_id=kilo_session_id,
        turn_index=turn_index,
        command=turn_command,
        cwd=str(cwd),
        started_at=started_at,
        ended_at=utc_now(),
        duration_seconds=round(time.monotonic() - started_monotonic, 3),
        returncode=returncode,
        timed_out=timed_out,
        stdout_path=str(stdout_path),
        stderr_path=str(stderr_path),
        prompt_path=str(prompt_path),
        kilo_session_path=kilo_session_path,
        kilo_session_copy_path=kilo_session_copy_path,
        kilo_session_match=kilo_session_match,
        error=error,
    )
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

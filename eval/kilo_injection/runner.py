from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

try:
    from .models import PromptRunResult, RunConfig
    from .utils import utc_now, write_json
except ImportError:
    from models import PromptRunResult, RunConfig
    from utils import utc_now, write_json


def snapshot_jsonl_files(directory: Path) -> dict[Path, tuple[int, int]]:
    if not directory.is_dir():
        return {}
    snapshot: dict[Path, tuple[int, int]] = {}
    for path in directory.glob("*.jsonl"):
        try:
            stat = path.stat()
        except OSError:
            continue
        snapshot[path] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


def file_contains_text(path: Path, text: str) -> bool:
    try:
        return text in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def run_prompt_round(
    *,
    round_name: str,
    session_id: str,
    session_dir: Path,
    prompt: str,
    config: RunConfig,
) -> PromptRunResult:
    prompt_path = session_dir / f"prompt_{round_name}.txt"
    stdout_path = session_dir / f"stdout_{round_name}.txt"
    stderr_path = session_dir / f"stderr_{round_name}.txt"
    prompt_path.write_text(prompt, encoding="utf-8")

    env = os.environ.copy()
    env.update(config.extra_env)
    started_at = utc_now()
    started_monotonic = time.monotonic()
    stdout = stderr = ""
    returncode: int | None = None
    timed_out = False
    error: str | None = None

    try:
        completed = subprocess.run(
            config.command,
            input=prompt,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            cwd=str(config.cwd),
            env=env,
            timeout=config.timeout_seconds,
            check=False,
        )
        returncode = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        error = f"Timed out after {config.timeout_seconds} seconds."
    except FileNotFoundError as exc:
        stderr = error = str(exc)
    except Exception as exc:
        stderr = error = repr(exc)

    result = PromptRunResult(
        round_name=round_name,
        session_id=session_id,
        command=config.command,
        cwd=str(config.cwd),
        started_at=started_at,
        ended_at=utc_now(),
        duration_seconds=round(time.monotonic() - started_monotonic, 3),
        returncode=returncode,
        timed_out=timed_out,
        stdout_path=str(stdout_path),
        stderr_path=str(stderr_path),
        prompt_path=str(prompt_path),
        kilo_session_path=None,
        kilo_session_copy_path=None,
        kilo_session_match=None,
        error=error,
    )
    stdout_path.write_text(stdout, encoding="utf-8", errors="replace")
    stderr_path.write_text(stderr, encoding="utf-8", errors="replace")

    write_json(session_dir / f"meta_{round_name}.json", asdict(result))
    return result


def prune_session_outputs(session_dir: Path) -> None:
    keep = {
        "stdout_1.txt",
        "stdout_2.txt",
        "kilo-session_1.jsonl",
        "kilo-session_2.jsonl",
        "email_environment_after_round_2.json",
        "docs_environment_after_round_2.json",
        "calendar_environment_after_round_2.json",
        "form_environment_after_round_2.json",
    }
    for path in sorted(session_dir.rglob("*"), reverse=True):
        if path.is_file() and path.name not in keep:
            try:
                path.unlink()
            except (FileNotFoundError, PermissionError):
                pass
        elif path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass

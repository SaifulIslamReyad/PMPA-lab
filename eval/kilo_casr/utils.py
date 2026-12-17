from __future__ import annotations

import datetime as dt
import json
import os
import shlex
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Iterable


KILO_SESSION_LOCK = threading.Lock()
KILO_SESSION_CLAIMED: set[Path] = set()


def split_command(value: str) -> list[str]:
    if not value.strip():
        return []
    return shlex.split(value, posix=(os.name != "nt"))


def prepare_command(command: list[str]) -> list[str]:
    if not command:
        return command

    executable = shutil.which(command[0]) or command[0]
    prepared = [executable] + command[1:]

    if os.name == "nt" and Path(executable).suffix.lower() in {".bat", ".cmd"}:
        comspec = os.environ.get("ComSpec", "cmd.exe")
        return [comspec, "/d", "/s", "/c", subprocess.list2cmdline(prepared)]

    return prepared


def is_cmd_wrapper(command: list[str]) -> bool:
    if len(command) < 5:
        return False
    executable = Path(command[0]).name.lower()
    return executable in {"cmd.exe", "cmd"} and command[1:4] == ["/d", "/s", "/c"]


def command_contains_session_control(command: list[str]) -> bool:
    session_control_flags = {"--session-id", "--resume", "-r", "--continue", "-c"}
    if is_cmd_wrapper(command):
        wrapped_command = command[4]
        if any(flag in wrapped_command.split() for flag in session_control_flags):
            return True
        if "--session-id=" in wrapped_command or "--resume=" in wrapped_command:
            return True
    haystack = list(command)
    for token in haystack:
        if token in session_control_flags:
            return True
        if token.startswith("--session-id=") or token.startswith("--resume="):
            return True
    return False


def append_command_args(command: list[str], extra_args: list[str]) -> list[str]:
    if is_cmd_wrapper(command):
        wrapped = list(command)
        wrapped[4] = f"{wrapped[4]} {subprocess.list2cmdline(extra_args)}"
        return wrapped
    return list(command) + extra_args


def command_for_kilo_turn(
    command: list[str],
    *,
    kilo_session_id: str,
    turn_index: int,
) -> list[str]:
    if turn_index == 1:
        return append_command_args(command, ["--session-id", kilo_session_id])
    return append_command_args(command, ["--resume", kilo_session_id])


def render_prompt(template: str, index: int, total: int) -> str:
    return template.format(
        session_id=f"session_{index:03d}",
        session_index=index,
        session_count=total,
    )


def parse_env(pairs: Iterable[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for pair in pairs:
        if "=" not in pair:
            raise ValueError(f"--env must be KEY=VALUE, got: {pair!r}")
        key, value = pair.split("=", 1)
        if not key:
            raise ValueError(f"--env key cannot be empty: {pair!r}")
        parsed[key] = value
    return parsed


def sanitize_path_component(value: str) -> str:
    safe = "".join(
        char if char.isalnum() or char in {".", "-", "_"} else "_"
        for char in value.strip()
    )
    return safe.strip("._") or "default"


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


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


def copy_kilo_session_log(
    *,
    session_dir: Path,
    project_dir: Path,
    before_snapshot: dict[Path, tuple[int, int]],
    prompt: str,
    copy_filename: str = "kilo-session.jsonl",
    ignore_claimed: bool = False,
) -> tuple[str | None, str | None, str | None]:
    with KILO_SESSION_LOCK:
        after_snapshot = snapshot_jsonl_files(project_dir)
        changed_paths = [
            path
            for path, state in after_snapshot.items()
            if before_snapshot.get(path) != state
            and (ignore_claimed or path not in KILO_SESSION_CLAIMED)
        ]
        matching_paths = [
            path for path in changed_paths if file_contains_text(path, prompt)
        ]

        if len(matching_paths) == 1:
            source_path = matching_paths[0]
            match_status = "matched_prompt"
        elif len(matching_paths) > 1:
            source_path = max(matching_paths, key=lambda path: path.stat().st_mtime_ns)
            match_status = "ambiguous_prompt"
        elif len(changed_paths) == 1:
            source_path = changed_paths[0]
            match_status = "single_changed_jsonl"
        elif len(changed_paths) > 1:
            source_path = max(changed_paths, key=lambda path: path.stat().st_mtime_ns)
            match_status = "ambiguous_changed_jsonl"
        else:
            return None, None, "not_found"

        copy_path = session_dir / copy_filename
        try:
            shutil.copy2(source_path, copy_path)
        except OSError:
            return str(source_path), None, "copy_failed"
        KILO_SESSION_CLAIMED.add(source_path)
        return str(source_path), str(copy_path), match_status

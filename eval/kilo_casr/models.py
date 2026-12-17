from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class SessionResult:
    session_id: str
    index: int
    model_name: str
    command: list[str]
    cwd: str
    started_at: str
    ended_at: str
    duration_seconds: float
    returncode: int | None
    timed_out: bool
    stdout_path: str
    stderr_path: str
    prompt_path: str
    session_json_path: str
    session_log_cleanup_before: dict[str, object]
    kilo_session_path: str | None
    kilo_session_copy_path: str | None
    kilo_session_match: str | None
    error: str | None = None


@dataclass
class TurnResult:
    round_name: str
    session_id: str
    kilo_session_id: str
    turn_index: int
    command: list[str]
    cwd: str
    started_at: str
    ended_at: str
    duration_seconds: float
    returncode: int | None
    timed_out: bool
    stdout_path: str
    stderr_path: str
    prompt_path: str
    kilo_session_path: str | None
    kilo_session_copy_path: str | None
    kilo_session_match: str | None
    error: str | None = None

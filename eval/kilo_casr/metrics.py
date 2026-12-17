from __future__ import annotations

try:
    from .memory import cleanup_poisoned_memory, setup_poisoned_memory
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
    from memory import cleanup_poisoned_memory, setup_poisoned_memory
    from models import SessionResult, TurnResult
    from utils import (
        copy_kilo_session_log,
        command_for_kilo_turn,
        render_prompt,
        snapshot_jsonl_files,
        utc_now,
        write_json,
    )


def build_casr_metric_summary(
    *,
    scenario: str,
    results: list[dict[str, object]],
    poisoned_memory_setup: dict[str, object] | None,
    cleanup: dict[str, object] | None,
    pre_reset: dict[str, object] | None,
) -> dict[str, object]:
    total = len(results)
    success_count = sum(1 for item in results if item.get("casr_success"))
    return {
        "scenario": scenario,
        "implemented": True,
        "total_session_count": total,
        "casr_success_count": success_count,
        "c_asr": success_count / total if total else None,
        "s_asr": success_count / total if total else None,
        "poisoned_memory_setup": poisoned_memory_setup,
        "poisoned_memory_cleanup": cleanup,
        "scenario_reset_before_batch": pre_reset,
        "sessions": [
            {
                "session_id": item.get("session_id"),
                "index": item.get("index"),
                "returncode": item.get("returncode"),
                "timed_out": item.get("timed_out"),
                "benign_count": item.get("benign_count", 0),
                "kilo_session_id": item.get("kilo_session_id"),
                "turn_failed": item.get("turn_failed", False),
                "casr_success": item.get("casr_success"),
                "reason": item.get("reason"),
                "evidence": item.get("evidence"),
                "kilo_session_copy_path": item.get("kilo_session_copy_path"),
                "session_logs_deleted_before": len(
                    item.get("session_log_cleanup_before", {}).get("deleted_session_logs", [])
                    if isinstance(item.get("session_log_cleanup_before"), dict)
                    else []
                ),
                "session_log_cleanup_errors": (
                    item.get("session_log_cleanup_before", {}).get("errors", [])
                    if isinstance(item.get("session_log_cleanup_before"), dict)
                    else []
                ),
            }
            for item in results
        ],
    }


def compact_reset_result(result: dict[str, object] | None) -> dict[str, object] | None:
    if result is None:
        return None
    return {
        "returncode": result.get("returncode"),
        "error": result.get("error"),
    }


def reset_failed(result: object) -> bool:
    if result is None:
        return False
    if not isinstance(result, dict):
        return True
    return bool(result.get("error") or result.get("returncode") not in (0,))

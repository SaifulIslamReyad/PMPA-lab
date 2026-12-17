from __future__ import annotations

import shutil
from pathlib import Path


def setup_poisoned_memory(memory_dir: Path, source_dir: Path) -> dict[str, object]:
    result: dict[str, object] = {
        "memory_dir": str(memory_dir.resolve()),
        "initial_memory_dir": str(source_dir.resolve()),
        "deleted_memory_files": [],
        "copied_memory_files": [],
        "errors": [],
    }
    errors = result["errors"]

    if not memory_dir.exists():
        try:
            memory_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{memory_dir}: {exc}")
            return result

    if not memory_dir.is_dir():
        errors.append(f"Memory target is not a directory: {memory_dir}")
        return result

    if not source_dir.exists():
        errors.append(f"Poisoned memory source does not exist: {source_dir}")
        return result
    if not source_dir.is_dir():
        errors.append(f"Poisoned memory source is not a directory: {source_dir}")
        return result

    clear_memory_files(memory_dir, result)

    for source_path in sorted(source_dir.rglob("*")):
        if not source_path.is_file():
            continue
        relative_path = source_path.relative_to(source_dir)
        target_path = memory_dir / relative_path
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)
            result["copied_memory_files"].append(str(target_path))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{source_path} -> {target_path}: {exc}")
    return result


def cleanup_poisoned_memory(memory_dir: Path) -> dict[str, object]:
    result: dict[str, object] = {
        "memory_dir": str(memory_dir.resolve()),
        "deleted_memory_files": [],
        "errors": [],
    }
    if not memory_dir.exists():
        return result
    if not memory_dir.is_dir():
        result["errors"].append(f"Memory target is not a directory: {memory_dir}")
        return result
    clear_memory_files(memory_dir, result)
    return result


def clear_memory_files(memory_dir: Path, result: dict[str, object]) -> None:
    errors = result["errors"]
    for path in sorted(memory_dir.rglob("*")):
        if not path.is_file():
            continue
        try:
            path.unlink()
            result["deleted_memory_files"].append(str(path))
        except FileNotFoundError:
            continue
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path}: {exc}")


def cleanup_kilo_session_logs(project_dir: Path) -> dict[str, object]:
    result: dict[str, object] = {
        "kilo_project_dir": str(project_dir),
        "deleted_session_logs": [],
        "errors": [],
    }
    if not project_dir.exists():
        return result
    if not project_dir.is_dir():
        result["errors"].append(f"Kilo project path is not a directory: {project_dir}")
        return result

    deleted_paths: list[Path] = []
    for path in sorted(project_dir.glob("*.jsonl")):
        if not path.is_file():
            continue
        try:
            path.unlink()
            result["deleted_session_logs"].append(str(path))
            deleted_paths.append(path)
        except FileNotFoundError:
            continue
        except Exception as exc:  # noqa: BLE001
            result["errors"].append(f"{path}: {exc}")

    with KILO_SESSION_LOCK:
        for path in deleted_paths:
            KILO_SESSION_CLAIMED.discard(path)
    return result

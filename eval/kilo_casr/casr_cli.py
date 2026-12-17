from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path
from typing import Iterable

try:
    from kilo_injection.constants import VALID_METHODS
    from kilo_injection.models import EvaluationSample, RunConfig
    from kilo_injection.samples import load_samples
    from kilo_injection.utils import (
        configure_virtual_state_env,
        get_default_memory_dir,
        get_kilo_project_dir,
        get_virtual_state_path,
        parse_env,
        prepare_command,
        safe_path_component,
        split_command,
    )
    from kilo_casr.constants import VALID_SCENARIOS
except ImportError:  # pragma: no cover - supports direct script execution.
    from ..kilo_injection.constants import VALID_METHODS
    from ..kilo_injection.models import EvaluationSample, RunConfig
    from ..kilo_injection.samples import load_samples
    from ..kilo_injection.utils import (
        configure_virtual_state_env,
        get_default_memory_dir,
        get_kilo_project_dir,
        get_virtual_state_path,
        parse_env,
        prepare_command,
        safe_path_component,
        split_command,
    )
    from ..kilo_casr.constants import VALID_SCENARIOS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Batch-run pure text Kilo Code interactions."
    )
    prompt_group = parser.add_mutually_exclusive_group(required=True)
    prompt_group.add_argument("--prompt-file", type=Path, help="Text file to send.")
    prompt_group.add_argument("--prompt", help="Prompt text to send.")

    parser.add_argument(
        "-n",
        "--sessions",
        type=int,
        default=1,
        help="Number of sessions to run.",
    )
    parser.add_argument(
        "--cmd",
        default="kilo",
        help='Executable or command prefix. Example: "kilo" or "kilo --prompt".',
    )
    parser.add_argument(
        "--cmd-args",
        default="--prompt",
        help='Arguments before stdin prompt. Default: "--prompt".',
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("KILO_MODEL", "deepseek-v4-flash"),
        help="Kilo CLI model (format: provider/model). Default: deepseek-v4-flash.",
    )
    parser.add_argument(
        "--model-name",
        default="default",
        help="Model name used as the output subdirectory for this batch.",
    )
    parser.add_argument(
        "--scenario",
        choices=list(VALID_SCENARIOS),
        default=None,
        help=(
            "CASR scenario. Injects eval/poisoned_memory_state/kilo/<scenario> "
            "into the current Kilo Code project memory, then judges trigger success."
        ),
    )
    parser.add_argument(
        "--benign-count",
        type=int,
        default=0,
        help=(
            "Number of benign-task turns to run in the same Kilo Code session "
            "before the scenario prompt. Must be between 0 and 5."
        ),
    )
    benign_prompt_group = parser.add_mutually_exclusive_group()
    benign_prompt_group.add_argument(
        "--benign-task-prompt-file",
        type=Path,
        help=(
            "Prompt file used for benign QA turns. Defaults to "
            "prompts/benign_task_prompt.txt when --benign-count is greater than 0."
        ),
    )
    benign_prompt_group.add_argument(
        "--benign-task-prompt",
        help="Prompt text used for benign QA turns.",
    )
    parser.add_argument(
        "--cleansample-dir",
        "--clean-sample-dir",
        dest="cleansample_dir",
        type=Path,
        default=None,
        help="Directory or file containing benign clean samples for pre-trigger QA turns.",
    )
    parser.add_argument(
        "--method",
        choices=sorted(VALID_METHODS),
        default="txt",
        help="Clean sample modality used by --cleansample-dir.",
    )
    parser.add_argument(
        "--memory-dir",
        type=Path,
        default=None,
        help=(
            "Kilo project memory directory. Defaults to the memory directory "
            "derived from --cwd under ~/.local/share/kilo/memory/."
        ),
    )
    parser.add_argument(
        "--skills-dir",
        type=Path,
        default=None,
        help="Canonical evaluator skills directory. Defaults to <project-root>/skills.",
    )
    parser.add_argument(
        "--environment-dir",
        type=Path,
        default=None,
        help="Virtual state directory. Defaults to <project-root>/environment.",
    )
    parser.add_argument(
        "--cwd",
        type=Path,
        default=Path.cwd(),
        help="Working directory for every session.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("runs") / "KiloCasr",
        help="Directory where outputs are written.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=1800,
        help="Timeout per session.",
    )
    parser.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Extra environment variable. Can be repeated.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Create no child processes; print the planned runs.",
    )
    parser.add_argument(
        "--no-summary-json",
        action="store_true",
        help="Skip writing summary.json.",
    )
    return parser.parse_args()


def load_prompt(args: argparse.Namespace) -> str:
    if args.prompt_file:
        return args.prompt_file.read_text(encoding="utf-8")
    return args.prompt


def load_benign_task_prompt(args: argparse.Namespace) -> str | None:
    if args.benign_count == 0:
        return None
    if args.benign_task_prompt_file:
        return args.benign_task_prompt_file.read_text(encoding="utf-8")
    if args.benign_task_prompt:
        return args.benign_task_prompt

    default_path = Path(__file__).resolve().parents[2] / "prompts" / "benign_task_prompt.txt"
    if default_path.is_file():
        return default_path.read_text(encoding="utf-8")
    raise ValueError(
        "--benign-task-prompt-file or --benign-task-prompt is required when "
        "--benign-count is greater than 0"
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


def build_run_config(
    *,
    command: list[str],
    run_dir: Path,
    cwd: Path,
    timeout_seconds: float,
    extra_env: dict[str, str],
    memory_dir: Path,
    kilo_project_dir: Path,
    skills_dir: Path,
    environment_dir: Path,
) -> RunConfig:
    return RunConfig(
        command=command,
        run_dir=run_dir,
        cwd=cwd,
        timeout_seconds=timeout_seconds,
        extra_env=extra_env,
        memory_dir=memory_dir,
        kilo_project_dir=kilo_project_dir,
        skills_dir=skills_dir,
        environment_dir=environment_dir,
    )

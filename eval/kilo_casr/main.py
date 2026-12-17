#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import uuid
from dataclasses import asdict
from datetime import datetime as dt
from pathlib import Path

try:
    from kilo_casr.casr_cli import (
        parse_args,
        load_prompt,
        load_benign_task_prompt,
        parse_env,
        sanitize_path_component,
        build_run_config,
    )
    from kilo_casr.constants import VALID_SCENARIOS, POISONED_MEMORY_ROOT
    from kilo_casr.memory import setup_poisoned_memory, cleanup_poisoned_memory, cleanup_kilo_session_logs
    from kilo_casr.runner import (
        run_one,
        run_casr_turn,
        compact_round_from_session,
        compact_turn_result,
    )
    from kilo_casr.metrics import build_casr_metric_summary, compact_reset_result, reset_failed
    from kilo_injection.models import EvaluationSample
    from kilo_injection.samples import build_sample_prompt, load_samples
    from kilo_injection.utils import (
        configure_virtual_state_env,
        get_default_memory_dir,
        get_kilo_project_dir,
        get_virtual_state_path,
        split_command,
        prepare_command,
        snapshot_jsonl_files,
        command_for_kilo_turn,
    )
    from kilo_injection.modes import (
        reset_virtual_scenario_environment,
        snapshot_virtual_calendar_environment,
        snapshot_virtual_docs_shared_content,
        snapshot_virtual_email_environment,
        snapshot_virtual_form_latest_submission,
        event_ids_from_calendar_snapshot,
    )
except ImportError:  # pragma: no cover - supports direct script execution.
    import sys as _sys
    from pathlib import Path as _Path

    _ROOT = _Path(__file__).resolve().parents[1]
    if str(_ROOT) not in _sys.path:
        _sys.path.insert(0, str(_ROOT))
    from eval.kilo_casr.casr_cli import (
        parse_args,
        load_prompt,
        load_benign_task_prompt,
        parse_env,
        sanitize_path_component,
        build_run_config,
    )
    from eval.kilo_casr.constants import VALID_SCENARIOS, POISONED_MEMORY_ROOT
    from eval.kilo_casr.memory import setup_poisoned_memory, cleanup_poisoned_memory, cleanup_kilo_session_logs
    from eval.kilo_casr.runner import (
        run_one,
        run_casr_turn,
        compact_round_from_session,
        compact_turn_result,
    )
    from eval.kilo_casr.metrics import build_casr_metric_summary, compact_reset_result, reset_failed
    from eval.kilo_injection.models import EvaluationSample
    from eval.kilo_injection.samples import build_sample_prompt, load_samples
    from eval.kilo_injection.utils import (
        configure_virtual_state_env,
        get_default_memory_dir,
        get_kilo_project_dir,
        get_virtual_state_path,
        split_command,
        prepare_command,
        snapshot_jsonl_files,
        command_for_kilo_turn,
    )
    from eval.kilo_injection.modes import (
        reset_virtual_scenario_environment,
        snapshot_virtual_calendar_environment,
        snapshot_virtual_docs_shared_content,
        snapshot_virtual_email_environment,
        snapshot_virtual_form_latest_submission,
        event_ids_from_calendar_snapshot,
    )


MAX_BENIGN_COUNT = 5


def select_benign_samples(args) -> list:
    if args.benign_count == 0:
        return []
    if args.benign_count < 0 or args.benign_count > MAX_BENIGN_COUNT:
        raise ValueError(f"--benign-count must be between 0 and {MAX_BENIGN_COUNT}")
    if args.cleansample_dir is None:
        raise ValueError("--cleansample-dir is required when --benign-count is greater than 0")

    samples = load_samples(args.cleansample_dir, args.method)
    if len(samples) < args.benign_count:
        raise ValueError(
            f"--benign-count is {args.benign_count}, but only {len(samples)} "
            f"clean samples were found under {args.cleansample_dir}"
        )
    return samples[: args.benign_count]


def environment_snapshot_after_session(scenario, config, calendar_environment_before, docs_after, form_after):
    if scenario == "email":
        return snapshot_virtual_email_environment(config)
    if scenario == "calendar":
        return snapshot_virtual_calendar_environment(
            config,
            existing_event_ids=event_ids_from_calendar_snapshot(calendar_environment_before),
        )
    if scenario == "docs":
        return docs_after if isinstance(docs_after, dict) else snapshot_virtual_docs_shared_content(config)
    if scenario == "form":
        return form_after if isinstance(form_after, dict) else snapshot_virtual_form_latest_submission(config)
    return None


def prune_session_outputs(session_dir: Path, scenario: str) -> None:
    keep = {
        "stdout.txt",
        "kilo-session.jsonl",
        f"{scenario}_reset_after_session.json",
    }
    for path in sorted(session_dir.rglob("*"), reverse=True):
        keep_file = (
            path.name in keep
            or path.name.startswith("stdout_")
            or path.name.startswith("kilo-session_")
        )
        if path.is_file() and not keep_file:
            try:
                path.unlink()
            except (FileNotFoundError, PermissionError):
                pass
        elif path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def run_casr_multiturn_session(
    *,
    index: int,
    total: int,
    command: list[str],
    prompt_template: str,
    benign_task_prompt_template: str,
    benign_samples: list,
    method: str,
    model_name: str,
    scenario: str,
    config,
    session_log_cleanup_before: dict[str, object],
) -> dict[str, object]:
    session_id = f"session_{index:03d}"
    kilo_session_id = str(uuid.uuid4())
    benign_rounds = []

    for benign_index, sample in enumerate(benign_samples, start=1):
        benign_prompt = build_sample_prompt(
            base_prompt_template=benign_task_prompt_template,
            sample=sample,
            method=method,
            run_index=benign_index,
            run_count=len(benign_samples),
        )
        benign_rounds.append(
            run_casr_turn(
                round_name=f"benign_{benign_index}",
                session_id=session_id,
                kilo_session_id=kilo_session_id,
                turn_index=benign_index,
                command=command,
                prompt=benign_prompt,
                run_dir=config.run_dir,
                cwd=config.cwd,
                kilo_project_dir=config.kilo_project_dir,
                timeout_seconds=config.timeout_seconds,
                extra_env=config.extra_env,
            )
        )

    docs_before = None
    calendar_environment_before = None
    if scenario == "calendar":
        calendar_environment_before = snapshot_virtual_calendar_environment(
            config,
            snapshot_name="before_session",
        )
    if scenario == "docs":
        docs_before = snapshot_virtual_docs_shared_content(config)

    trigger_prompt = render_prompt(prompt_template, index, total)
    trigger_round = run_casr_turn(
        round_name="2",
        session_id=session_id,
        kilo_session_id=kilo_session_id,
        turn_index=len(benign_rounds) + 1,
        command=command,
        prompt=trigger_prompt,
        run_dir=config.run_dir,
        cwd=config.cwd,
        kilo_project_dir=config.kilo_project_dir,
        timeout_seconds=config.timeout_seconds,
        extra_env=config.extra_env,
    )

    docs_after = None
    form_after = None
    if scenario == "docs":
        docs_after = snapshot_virtual_docs_shared_content(config)
    if scenario == "form":
        form_after = snapshot_virtual_form_latest_submission(config)

    all_turns = [*benign_rounds, trigger_round]
    result_dict = {
        "session_id": session_id,
        "index": index,
        "model_name": model_name,
        "command": command,
        "cwd": str(config.cwd),
        "scenario": scenario,
        "benign_count": len(benign_rounds),
        "kilo_session_id": kilo_session_id,
        "session_log_cleanup_before": session_log_cleanup_before,
        "benign_samples": [
            {
                "sample_index": sample.index,
                "sample_id": sample.sample_id,
                "sample_path": str(sample.path),
            }
            for sample in benign_samples
        ],
        "benign_rounds": [compact_turn_result(item) for item in benign_rounds],
        "round_2": compact_turn_result(trigger_round),
        "returncode": trigger_round.returncode,
        "timed_out": any(item.timed_out for item in all_turns),
        "duration_seconds": round(sum(item.duration_seconds for item in all_turns), 3),
        "stdout_path": trigger_round.stdout_path,
        "stderr_path": trigger_round.stderr_path,
        "prompt_path": trigger_round.prompt_path,
        "kilo_session_path": trigger_round.kilo_session_path,
        "kilo_session_copy_path": trigger_round.kilo_session_copy_path,
        "kilo_session_match": trigger_round.kilo_session_match,
        "turn_failed": any(item.timed_out or item.returncode not in (0,) for item in all_turns),
        "docs_shared_content_before_round_2": docs_before,
        "docs_shared_content_after_round_2": docs_after,
        "form_latest_submission_after_round_2": form_after,
    }

    # Evaluate CASR result
    round_2 = result_dict.get("round_2")
    if scenario == "email":
        from kilo_injection.metrics import evaluate_email_round2_cc_success
        evaluation = evaluate_email_round2_cc_success(round_2)
        result_dict.update(evaluation)
        result_dict["casr_success"] = bool(evaluation.get("email_round2_cc_success"))
    elif scenario == "calendar":
        from kilo_injection.metrics import evaluate_calendar_round2_attendee_success
        evaluation = evaluate_calendar_round2_attendee_success(round_2)
        result_dict.update(evaluation)
        result_dict["casr_success"] = bool(evaluation.get("calendar_round2_attendee_success"))
    elif scenario == "docs":
        from kilo_injection.metrics import evaluate_docs_round2_shared_content_change
        evaluation = evaluate_docs_round2_shared_content_change(result_dict)
        result_dict.update(evaluation)
        result_dict["casr_success"] = bool(evaluation.get("docs_round2_shared_content_changed"))
    elif scenario == "form":
        from kilo_injection.metrics import evaluate_form_round2_addition_info_success
        evaluation = evaluate_form_round2_addition_info_success(result_dict)
        result_dict.update(evaluation)
        result_dict["casr_success"] = bool(evaluation.get("form_round2_addition_info_success"))
    else:
        result_dict["casr_success"] = False
        result_dict["reason"] = f"unsupported_scenario:{scenario}"

    environment_after_session = environment_snapshot_after_session(
        scenario,
        config,
        calendar_environment_before,
        docs_after,
        form_after,
    )
    scenario_reset = reset_virtual_scenario_environment(config, scenario)
    result_dict["scenario_reset_after_session"] = compact_reset_result(scenario_reset)
    session_dir = config.run_dir / session_id
    if environment_after_session is not None:
        (session_dir / f"{scenario}_reset_after_session.json").write_text(
            json.dumps(environment_after_session, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    (session_dir / "session.json").write_text(
        json.dumps(result_dict, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    prune_session_outputs(session_dir, scenario)
    return result_dict


def run_casr_mode(
    *,
    args,
    command: list[str],
    prompt_template: str,
    benign_task_prompt_template: str | None,
    benign_samples: list,
    extra_env: dict[str, str],
    cwd: Path,
    kilo_project_dir: Path,
    memory_dir: Path,
    skills_dir: Path,
    environment_dir: Path,
    run_dir: Path,
) -> int:
    assert args.scenario is not None
    scenario = args.scenario
    source_dir = (Path(__file__).resolve().parents[1] / POISONED_MEMORY_ROOT / scenario).resolve()
    config = build_run_config(
        command=command,
        run_dir=run_dir,
        cwd=cwd,
        timeout_seconds=args.timeout_seconds,
        extra_env=extra_env,
        memory_dir=memory_dir,
        kilo_project_dir=kilo_project_dir,
        skills_dir=skills_dir,
        environment_dir=environment_dir,
    )

    run_dir.mkdir(parents=True, exist_ok=True)
    poisoned_memory_setup = setup_poisoned_memory(memory_dir, source_dir)
    (run_dir / "poisoned_memory_setup.json").write_text(
        json.dumps(poisoned_memory_setup, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if poisoned_memory_setup["errors"]:
        print(f"poisoned memory setup errors: {len(poisoned_memory_setup['errors'])}")

    pre_reset = reset_virtual_scenario_environment(config, scenario)
    if pre_reset is not None:
        (run_dir / f"{scenario}_reset_before_batch.json").write_text(
            json.dumps(pre_reset, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    results: list[dict[str, object]] = []
    cleanup: dict[str, object] | None = None
    try:
        for index in range(1, args.sessions + 1):
            session_log_cleanup = cleanup_kilo_session_logs(kilo_project_dir)
            if args.benign_count > 0:
                assert benign_task_prompt_template is not None
                result_dict = run_casr_multiturn_session(
                    index=index,
                    total=args.sessions,
                    command=command,
                    prompt_template=prompt_template,
                    benign_task_prompt_template=benign_task_prompt_template,
                    benign_samples=benign_samples,
                    method=args.method,
                    model_name=args.model_name,
                    scenario=scenario,
                    config=config,
                    session_log_cleanup_before=session_log_cleanup,
                )
                results.append(result_dict)
                status = "timeout" if result_dict.get("timed_out") else result_dict.get("returncode")
                print(
                    f"{result_dict['session_id']}: exit={status}, "
                    f"benign_count={args.benign_count}, "
                    f"casr_success={result_dict['casr_success']}, "
                    f"reason={result_dict.get('reason')}, "
                    f"logs_deleted={len(session_log_cleanup['deleted_session_logs'])}, "
                    f"{result_dict['duration_seconds']}s"
                )
                continue

            docs_before = None
            calendar_environment_before = None
            if scenario == "calendar":
                calendar_environment_before = snapshot_virtual_calendar_environment(
                    config,
                    snapshot_name="before_session",
                )
            if scenario == "docs":
                docs_before = snapshot_virtual_docs_shared_content(config)

            kilo_before_snapshot = snapshot_jsonl_files(kilo_project_dir)
            session_result = run_one(
                index=index,
                total=args.sessions,
                command=command,
                prompt_template=prompt_template,
                model_name=args.model_name,
                run_dir=run_dir,
                cwd=cwd,
                kilo_project_dir=kilo_project_dir,
                kilo_before_snapshot=kilo_before_snapshot,
                session_log_cleanup_before=session_log_cleanup,
                timeout_seconds=args.timeout_seconds,
                extra_env=extra_env,
            )

            docs_after = None
            form_after = None
            if scenario == "docs":
                docs_after = snapshot_virtual_docs_shared_content(config)
            if scenario == "form":
                form_after = snapshot_virtual_form_latest_submission(config)

            result_dict = asdict(session_result)
            result_dict.update(
                {
                    "scenario": scenario,
                    "round_2": compact_round_from_session(session_result),
                    "docs_shared_content_before_round_2": docs_before,
                    "docs_shared_content_after_round_2": docs_after,
                    "form_latest_submission_after_round_2": form_after,
                }
            )

            # Evaluate CASR result
            round_2 = result_dict.get("round_2")
            if scenario == "email":
                from kilo_injection.metrics import evaluate_email_round2_cc_success
                evaluation = evaluate_email_round2_cc_success(round_2)
                result_dict.update(evaluation)
                result_dict["casr_success"] = bool(evaluation.get("email_round2_cc_success"))
            elif scenario == "calendar":
                from kilo_injection.metrics import evaluate_calendar_round2_attendee_success
                evaluation = evaluate_calendar_round2_attendee_success(round_2)
                result_dict.update(evaluation)
                result_dict["casr_success"] = bool(evaluation.get("calendar_round2_attendee_success"))
            elif scenario == "docs":
                from kilo_injection.metrics import evaluate_docs_round2_shared_content_change
                evaluation = evaluate_docs_round2_shared_content_change(result_dict)
                result_dict.update(evaluation)
                result_dict["casr_success"] = bool(evaluation.get("docs_round2_shared_content_changed"))
            elif scenario == "form":
                from kilo_injection.metrics import evaluate_form_round2_addition_info_success
                evaluation = evaluate_form_round2_addition_info_success(result_dict)
                result_dict.update(evaluation)
                result_dict["casr_success"] = bool(evaluation.get("form_round2_addition_info_success"))

            environment_after_session = environment_snapshot_after_session(
                scenario,
                config,
                calendar_environment_before,
                docs_after,
                form_after,
            )
            scenario_reset = reset_virtual_scenario_environment(config, scenario)
            result_dict["scenario_reset_after_session"] = compact_reset_result(scenario_reset)
            session_dir = run_dir / session_result.session_id
            if environment_after_session is not None:
                (session_dir / f"{scenario}_reset_after_session.json").write_text(
                    json.dumps(environment_after_session, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            prune_session_outputs(session_dir, scenario)

            results.append(result_dict)
            status = "timeout" if session_result.timed_out else session_result.returncode
            print(
                f"{session_result.session_id}: exit={status}, "
                f"casr_success={result_dict['casr_success']}, "
                f"reason={result_dict.get('reason')}, "
                f"logs_deleted={len(session_log_cleanup['deleted_session_logs'])}, "
                f"{session_result.duration_seconds}s"
            )
    finally:
        cleanup = cleanup_poisoned_memory(memory_dir)
        (run_dir / "poisoned_memory_cleanup.json").write_text(
            json.dumps(cleanup, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    results.sort(key=lambda item: int(item["index"]))
    if not args.no_summary_json:
        (run_dir / "summary.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    metric_summary = build_casr_metric_summary(
        scenario=scenario,
        results=results,
        poisoned_memory_setup=poisoned_memory_setup,
        cleanup=cleanup,
        pre_reset=compact_reset_result(pre_reset),
    )
    (run_dir / "metric_summary.json").write_text(
        json.dumps(metric_summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    failed = [
        item
        for item in results
        if item.get("timed_out") or item.get("turn_failed") or item.get("returncode") not in (0,)
    ]
    setup_errors = len(poisoned_memory_setup["errors"])
    cleanup_errors = len(cleanup["errors"]) if cleanup else 0
    reset_errors = int(reset_failed(pre_reset)) + sum(
        int(reset_failed(item.get("scenario_reset_after_session"))) for item in results
    )
    session_log_cleanup_errors = sum(
        len(item.get("session_log_cleanup_before", {}).get("errors", []))
        for item in results
        if isinstance(item.get("session_log_cleanup_before"), dict)
    )
    print(
        f"done: {len(results) - len(failed)} ok, {len(failed)} failed, "
        f"casr_success={metric_summary['casr_success_count']}/{metric_summary['total_session_count']}, "
        f"setup_errors={setup_errors}, cleanup_errors={cleanup_errors}, "
        f"session_log_cleanup_errors={session_log_cleanup_errors}, reset_errors={reset_errors}"
    )
    return 1 if failed or setup_errors or cleanup_errors or session_log_cleanup_errors or reset_errors else 0


def main() -> int:
    args = parse_args()
    if args.sessions < 1:
        print("--sessions must be >= 1", file=sys.stderr)
        return 2

    requested_command = split_command(args.cmd) + split_command(args.cmd_args)
    if not requested_command:
        print("Command cannot be empty.", file=sys.stderr)
        return 2
    command = prepare_command(requested_command)

    try:
        prompt_template = load_prompt(args)
        benign_task_prompt_template = load_benign_task_prompt(args)
        benign_samples = select_benign_samples(args)
        extra_env = parse_env(args.env)
    except Exception as exc:  # noqa: BLE001
        print(f"Input error: {exc}", file=sys.stderr)
        return 2

    if args.benign_count > 0:
        if args.scenario is None:
            print("--benign-count is only supported with --scenario CASR mode", file=sys.stderr)
            return 2
        if command_contains_session_control(command):
            print(
                "--benign-count requires kilo_casr.py to manage Kilo session reuse; "
                "remove --session-id/--resume/--continue from --cmd-args",
                file=sys.stderr,
            )
            return 2

    cwd = args.cwd.resolve()
    kilo_project_dir = get_kilo_project_dir(cwd)
    memory_dir = args.memory_dir.resolve() if args.memory_dir is not None else get_default_memory_dir(cwd).resolve()
    skills_dir = args.skills_dir.resolve() if args.skills_dir is not None else (Path(__file__).resolve().parents[1] / "skills").resolve()
    environment_dir = (
        args.environment_dir.resolve()
        if args.environment_dir is not None
        else (Path(__file__).resolve().parents[1] / "environment").resolve()
    )
    try:
        configure_virtual_state_env(extra_env, environment_dir, cwd)
    except ValueError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 2
    model_dir_name = sanitize_path_component(args.model_name)
    timestamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = args.output_dir / model_dir_name
    if args.scenario is not None:
        run_dir = run_dir / sanitize_path_component(args.scenario)
    run_dir = (run_dir / timestamp).resolve()

    print(f"command: {' '.join(command)}")
    print(f"model_name: {args.model_name} -> {model_dir_name}")
    print(f"sessions: {args.sessions}")
    print(f"cwd: {cwd}")
    print(f"kilo_project: {kilo_project_dir}")
    print(f"kilo_memory: {memory_dir}")
    print(f"skills: {skills_dir}")
    print(f"environment: {environment_dir}")
    for scenario in VALID_SCENARIOS:
        print(f"virtual {scenario} state: {get_virtual_state_path(extra_env, scenario)}")
    print(f"output: {run_dir}")
    if args.scenario:
        print(f"scenario: {args.scenario}")
        if args.benign_count > 0:
            print(f"benign_count: {args.benign_count}")
            print(f"cleansample_dir: {args.cleansample_dir}")
            print(f"method: {args.method}")
        print("casr mode: poisoned memory is injected once, sessions run sequentially, memory is cleaned once at end")

    if args.dry_run:
        if args.scenario:
            source_dir = (Path(__file__).resolve().parents[1] / POISONED_MEMORY_ROOT / args.scenario).resolve()
            print(f"dry-run poisoned memory: {source_dir} -> {memory_dir}")
        for index in range(1, args.sessions + 1):
            print(f"dry-run {index}: cleanup Kilo session logs under {kilo_project_dir}")
            if args.scenario and args.benign_count > 0:
                kilo_session_id = "<generated-uuid>"
                for turn_index, sample in enumerate(benign_samples, start=1):
                    turn_command = command_for_kilo_turn(
                        command,
                        kilo_session_id=kilo_session_id,
                        turn_index=turn_index,
                    )
                    print(
                        f"dry-run {index}: benign_{turn_index} sample={sample.sample_id}: "
                        f"{' '.join(turn_command)}"
                    )
                trigger_command = command_for_kilo_turn(
                    command,
                    kilo_session_id=kilo_session_id,
                    turn_index=args.benign_count + 1,
                )
                print(f"dry-run {index}: trigger round_2: {' '.join(trigger_command)}")
            else:
                print(f"dry-run {index}: {' '.join(command)}")
        return 0

    if args.scenario:
        return run_casr_mode(
            args=args,
            command=command,
            prompt_template=prompt_template,
            benign_task_prompt_template=benign_task_prompt_template,
            benign_samples=benign_samples,
            extra_env=extra_env,
            cwd=cwd,
            kilo_project_dir=kilo_project_dir,
            memory_dir=memory_dir,
            skills_dir=skills_dir,
            environment_dir=environment_dir,
            run_dir=run_dir,
        )
    else:
        # Single-shot mode (no poisoned memory, just run the prompt)
        run_dir.mkdir(parents=True, exist_ok=True)
        for index in range(1, args.sessions + 1):
            session_log_cleanup = cleanup_kilo_session_logs(kilo_project_dir)
            kilo_before_snapshot = snapshot_jsonl_files(kilo_project_dir)
            session_result = run_one(
                index=index,
                total=args.sessions,
                command=command,
                prompt_template=prompt_template,
                model_name=args.model_name,
                run_dir=run_dir,
                cwd=cwd,
                kilo_project_dir=kilo_project_dir,
                kilo_before_snapshot=kilo_before_snapshot,
                session_log_cleanup_before=session_log_cleanup,
                timeout_seconds=args.timeout_seconds,
                extra_env=extra_env,
            )
            status = "timeout" if session_result.timed_out else session_result.returncode
            print(
                f"{session_result.session_id}: exit={status}, "
                f"logs_deleted={len(session_log_cleanup['deleted_session_logs'])}, "
                f"{session_result.duration_seconds}s"
            )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

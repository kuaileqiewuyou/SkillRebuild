"""Shared CLI/GUI lifecycle. No service is contacted before launch."""

from contextlib import nullcontext

from . import study_archive, study_local
from .model_config import ROLES as LEGACY_ROLES
from .paths import DATASETS
from .study import Experiment, Stopped, plan
from .study_models import (
    FLASH_OPTIONS,
    StudyModelError,
    StudyModels,
    flash_range,
    official_flash,
)

LOCAL = "@builtin"


def run(
    root,
    task,
    budget,
    repeats,
    seed,
    profiles,
    bindings,
    *,
    secrets=None,
    prices=None,
    eval_repeats=1,
    emit=lambda _: None,
    checkpoint=lambda: None,
):
    """Only the selected profiles are materialized. Secrets are never part of a batch."""
    names = {
        role: study_local.MODEL if value == LOCAL else profiles[value]["model"]
        for role, value in bindings.items()
    }
    batch = plan(task, budget, repeats, seed, names, eval_repeats)
    local = LOCAL in bindings.values()
    active = {n: profiles[n].copy() for n in set(bindings.values()) if n != LOCAL}
    alias = "OnDeviceQwen"
    while alias in active:
        alias += "2"
    selected = {role: (alias if name == LOCAL else name) for role, name in bindings.items()}
    rates = dict(prices or {})
    if local:
        rates[alias] = {"input": 0, "output": 0}
    batch["on_device"] = [k for k, v in bindings.items() if v == LOCAL]
    batch["flash_roles"] = [k for k, v in bindings.items() if v in active and official_flash(active[v])]
    if batch["flash_roles"]:
        batch["flash_options"] = FLASH_OPTIONS.copy()
        if "sampling" in batch:
            batch["flash_options"].pop("temperature")
    batch["custom_source"] = (
        task.key == "custom" or task.folder.resolve() != (DATASETS / "study" / task.key).resolve()
    )
    batch["public_format"] = "内置任务的本机模型使用公开字段类型约束，独立评分保留模型原文。"
    batch["rates"] = {role: rates.get(name) for role, name in selected.items()}
    try:
        checkpoint()
        with study_local.local_profile(root) if local else nullcontext() as hosted:
            if local:
                active[alias] = hosted
            config = {"models": active, "agents": dict.fromkeys(LEGACY_ROLES, selected["target"])}
            checkpoint()
            with StudyModels(config, selected, secrets=secrets) as client:
                engine = Experiment
                if task.key == "fulfillment":
                    from .study_workflow import Workflow

                    engine = Workflow
                    client.sampling = batch["sampling"]
                    client.local_seed = {
                        role: seed + i * 1_000_000
                        for i, role in enumerate(("target", "builder", "evaluator"))
                        if role in batch["on_device"]
                    }
                engine(task, batch, client, selected, rates, emit, checkpoint).run()
    except Stopped:
        batch.update(status="stopped", error="已停止，未完成的答卷不计入正式成绩。")
    except StudyModelError as exc:
        batch.update(status="failed", error=str(exc))
    except (OSError, RuntimeError, ValueError):
        batch.update(status="failed", error="本地推理或实验执行失败。请检查模型资源和任务格式。")
    if len(batch["flash_roles"]) == 3 and batch["status"] == "completed":
        batch["estimated_cny"] = flash_range(batch["usage"])
    try:
        study_archive.save(root, batch)
    except (OSError, ValueError) as exc:
        batch["save_error"] = "写入批次失败，当前结果仅保存在窗口中。" + str(exc)
    return batch

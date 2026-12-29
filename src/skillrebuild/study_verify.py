"""用原始题库复算已归档的答卷和决策。只做本地一致性检查，不调用模型或执行产物。"""

from collections import Counter
from pathlib import Path
from statistics import mean

from . import study_archive
from .study import ARMS, MAIN, REF, _matches, _seal, schedule, summarize
from .study_input import load_task


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _files(folder, trial, names=(MAIN, REF)):
    files = trial["files"]
    _check(set(files) == set(names) and _seal(files) == trial["digest"], "封存文件指纹不一致。")
    for path in (folder, folder / "references", *(folder / name for name in names)):
        _check(not path.is_symlink() and path.resolve() == path, "封存路径发生重定向。")
    for name in names:
        path = folder / name
        data = files[name].encode("utf-8")
        _check(
            path.is_file() and path.stat().st_size == len(data) and path.read_bytes() == data,
            f"封存文件与批次快照不一致，涉及 {name}。",
        )


def _comparison(cmp, previous, keep, questions, version):
    a, b = cmp["candidates"]
    _check(
        all(set(f) == {MAIN, REF} and all(isinstance(v, str) for v in f.values()) for f in (a, b)),
        "候选文件结构不完整。",
    )
    _check(
        a[keep] == b[keep] and (previous is None or a == previous),
        "逐文件验证时其他文件被改动，或候选未沿用上一步。",
    )
    evidence = cmp["evidence"]
    _check([item["question"] for item in evidence] == questions, "开发样例与题序不一致。")
    scores = [0, 0]
    for item in evidence:
        left, right = item["answers"]
        for index, text in enumerate((left, right)):
            _check(isinstance(text, str) and isinstance(item["target"], str), "比较答卷缺失。")
            scores[index] += _matches(item["target"], text)
    # 1.4 以前即使文件相同也按两次模型答复的得分选版。
    chosen = 0 if version == "1.4" and a == b else int(scores[1] > scores[0])
    _check(cmp["scores"] == scores and cmp["selected"] == chosen, "候选比较分数或采用结果不符。")
    return (a, b)[chosen]


def _grade(task, question, answer):
    marks = task.grade(question, answer["text"])
    _check(
        isinstance(answer["text"], str)
        and answer["checks"] == marks
        and all(type(v) is bool for v in answer["checks"].values()),
        "留出答卷的逐项评分不符。",
    )
    return marks


def _trial(task, trial, budget, folder, version):
    _files(folder, trial)
    questions = task.test()
    rows = trial["rows"]
    _check([r["question"] for r in rows] == questions, "留出题或题序与独立题库不符。")
    for row in rows:
        for arm in ARMS:
            _grade(task, row["question"], row[arm])
    part = budget // 6
    dev = task.dev(trial["seed"])[:budget]
    latest = None
    for i, (hold, comparison, point, score) in enumerate(
        zip((REF, MAIN, REF), trial["comparisons"], trial["checkpoints"], trial["points"], strict=True)
    ):
        calls = budget - (2 - i) * part
        latest = _comparison(comparison, latest, hold, dev[calls - part : calls], version)
        _check(point["files"] == latest and point["digest"] == _seal(latest), "中间版本或指纹不符。")
        marks = [_grade(task, q, a) for q, a in zip(questions, point["answers"], strict=True)]
        _check(
            point["calls"] == score["calls"] == calls
            and score["sr"] == mean(all(m.values()) for m in marks)
            and score["u"] == mean(mean(m.values()) for m in marks),
            "观测点调用数或评分不符。",
        )
    _check(
        trial["files"] == latest and trial["checkpoints"][-1]["answers"] == [r["rebuilt"] for r in rows],
        "最终文件或答卷与最后一次观测不符。",
    )


def _workflow_trial(task, trial, batch, folder):
    from . import fulfillment, study_metrics
    from .study_workflow import ORDER, selection

    _files(folder, trial, fulfillment.FILES)
    budget = batch["budget"]
    cfg = batch["allocation"]
    observations = trial["observations"]
    _check(
        [o["question"] for o in observations] == task.dev(trial["seed"])[:budget]
        and all(isinstance(o["target"], str) for o in observations),
        "开发题记录与题库不符。",
    )
    previous = None
    pos = cfg["infer"]
    for i, (name, comparison, snapshot, count) in enumerate(
        zip(ORDER, trial["comparisons"], trial["checkpoints"], (cfg["select"], *cfg["refine"]), strict=True)
    ):
        variants = comparison["candidates"]
        size = cfg["versions"] if i else cfg["plans"]
        _check(
            len(variants) == size and (previous is None or variants[0] == previous), "候选数量或沿用版本不符。"
        )
        for files in variants:
            _check(
                set(files) == set(fulfillment.FILES)
                and all(isinstance(v, str) and v for v in files.values())
                and all(files[k] == variants[0][k] for k in files if k != name),
                "修改了非目标文件。",
            )
        evidence = comparison["evidence"]
        _check(len(evidence) == count, "开发比较样本数有误。")
        for item, obs in zip(evidence, observations[pos : pos + count], strict=True):
            _check(
                item["question"] == obs["question"]
                and item["target"] == obs["target"]
                and len(item["answers"]) == size
                and all(isinstance(a, str) for a in item["answers"]),
                "比较证据不符。",
            )
        scores, idx = selection(evidence, size)
        _check(comparison["scores"] == scores and comparison["selected"] == idx, "候选决策与开发证据不符。")
        previous = variants[idx]
        pos += count
        _check(
            snapshot["calls"] == pos and snapshot["files"] == previous and snapshot["digest"] == _seal(previous),
            "候选快照有误。",
        )
    _check(pos == budget and trial["files"] == previous, "封存版本不符。")
    expected = [(q, fulfillment.category(q), i) for i in range(1, batch["eval_repeats"] + 1) for q in task.test()]
    rows = trial["rows"]
    _check(
        [(r["question"], r["category"], r["repeat"]) for r in rows] == expected, "留出任务或评测重复次数不符。"
    )
    for row in rows:
        for key in ARMS:
            answer = row[key]
            action = fulfillment.execute(row["question"], answer["action"])
            _check(
                _seal(action["state"]) == _seal(answer["state"]) and action["checks"] == answer["behavior"],
                "中间行为或执行状态不符。",
            )
            _grade(task, row["question"], answer)
    _check(trial["points"] == [{"calls": budget, **study_metrics.point(rows)}], "重建评测观测点不符。")


def _events(batch):
    # 校验回放采用的快照。比较与候选提案均有 files，靠比较名称区分。
    expected = []
    prefixes = set()
    for trial in batch["trials"]:
        stages = (1, 2, 2, 2) if batch["task"] == "fulfillment" else (1, 2, 2)
        for stage, comparison, point in zip(stages, trial["comparisons"], trial["checkpoints"], strict=True):
            prefix = comparison["name"] + " · "
            prefixes.add(prefix)
            expected.append((trial["index"], stage, point["calls"], point["files"], prefix))
        expected.append((trial["index"], 3, trial["target_calls"], trial["files"], ""))
    actual = [e for e in batch["events"] if e["stage"] == 3 or e["title"].startswith(tuple(prefixes))]
    _check(len(actual) == len(expected), "候选比较或封存事件缺失、重复。")
    for event, (index, stage, calls, files, prefix) in zip(actual, expected, strict=True):
        _check(
            type(event["trial"]) is int
            and type(event["stage"]) is int
            and type(event["calls"]) is int
            and (event["trial"], event["stage"], event["calls"]) == (index, stage, calls)
            and event["title"].startswith(prefix)
            and event.get("files") == files,
            "封存事件与已存文件不符。" if stage == 3 else "候选比较事件与已选版本不符。",
        )


def verify(root, ref, folder=None) -> str:
    """验证可重算的记录与落盘文件，不证明模型响应的来源。"""
    try:
        batch = study_archive.load(root, ref)
        _check(batch["status"] == "completed", "只可复核已完成的批次。")
        task = load_task(batch["task"], folder, pilot=batch.get("method_version") == "2.0")
        _check(task.fingerprint == batch["fingerprint"], "原始技能或题库指纹已变更，请选择实验使用的版本。")
        budget, repeats = batch["budget"], batch["repeats"]
        v2 = task.key == "fulfillment"
        ev = batch["eval_repeats"] if v2 else 1
        per_trial = schedule(budget, 1, task.test_count, task.key, ev)
        _check(
            budget <= task.dev_count
            and batch["expected"] == schedule(budget, repeats, task.test_count, task.key, ev),
            "批次调用预算不符。",
        )
        actual = Counter((u["trial"], u["role"]) for u in batch["usage"])
        expected = {(i, role): n for i in range(1, repeats + 1) for role, n in per_trial.items()}
        _check(actual == expected, "角色的实际调用次数与计划不符。")
        if v2:
            from . import study_metrics
            from .study import plan

            planned = plan(task, budget, repeats, batch["seed"], batch["models"], ev)
            _check(
                all(planned[k] == batch[k] for k in ("allocation", "test_count", "sampling", "condition")),
                "实验设计参数不符。",
            )
            usage = batch["usage"]
            cutoff = (per_trial["target"] + per_trial["builder"]) * repeats
            _check(
                batch["attempts"] == len(usage)
                and all((u["role"] == "evaluator") == (i >= cutoff) for i, u in enumerate(usage)),
                "留出评测与开发的时间顺序有误。",
            )
            seals = [e["requests"] for e in batch["events"] if e["stage"] == 3]
            _check(
                seals == [(per_trial["target"] + per_trial["builder"]) * i for i in range(1, repeats + 1)],
                "封存时点与开发预算不符。",
            )
        base = Path(root).resolve() / "技能实验" / ref
        for number, trial in enumerate(batch["trials"], 1):
            _check(
                trial["index"] == number
                and trial["seed"] == batch["seed"] + number - 1
                and trial["target_calls"] == budget,
                "试次、题序或目标调用次数不符。",
            )
            if v2:
                _workflow_trial(task, trial, batch, base / f"第{number}次")
            else:
                _trial(task, trial, budget, base / f"第{number}次", batch.get("method_version"))
        _events(batch)
        rows = [r for trial in batch["trials"] for r in trial["rows"]]
        if v2:
            _check(
                batch["summary"] == study_metrics.summarize(rows)
                and batch["by_task"] == study_metrics.by_task(rows)
                and batch["intervals"] == study_metrics.intervals(rows, batch["seed"]),
                "宏平均、分任务成绩或区间有误。",
            )
        else:
            _check(batch["summary"] == summarize(rows), "三组成绩或相对恢复率汇总不符。")
    except (OSError, KeyError, TypeError, IndexError, OverflowError, RuntimeError, AttributeError) as exc:
        raise ValueError("归档不完整或文件不可读，无法复核。") from exc
    if v2:
        return f"复核通过。{repeats} 次重建、{task.test_count} 道独立留出题、每题 {ev} 次评测的操作流水、判分、任务宏平均和区间一致。未调用模型。"
    return f"复核通过。{repeats} 次实验的任务指纹、封存文件、调用计数、候选比较和留出评分一致。未调用模型。"

"""仓配履约报告。使用已封存的答卷和检查结果，不重新调用模型。"""

import json
from html import escape

from . import study_metrics

_GROUPS = {"plain": "无技能", "rebuilt": "重建技能", "original": "原始技能"}


def _details(batch):
    for number, run in enumerate(batch["trials"], 1):
        for index, row in enumerate(run.get("rows", []), 1):
            for arm, title in _GROUPS.items():
                if arm not in row:
                    continue
                answer = row[arm]
                marks = answer["behavior"]
                yield (
                    number,
                    run["seed"],
                    index,
                    row["category"],
                    row["repeat"],
                    row["question"],
                    title,
                    answer["action"],
                    json.dumps(answer["state"], ensure_ascii=False),
                    sum(marks.values()),
                    len(marks),
                    json.dumps(marks, ensure_ascii=False),
                    int(all(answer["checks"].values())),
                )


def _tasks(batch):
    if batch["status"] != "completed":
        return
    tasks = {}
    for run in batch["trials"]:
        for row in run["rows"]:
            tasks.setdefault(row["category"], []).append(row)
    for name, scores in batch["by_task"].items():
        rows = tasks[name]
        unique = len({r["question"] for r in rows})
        for arm, title in _GROUPS.items():
            yield (
                name,
                title,
                unique,
                *study_metrics.counts(rows, arm),
                scores[arm]["sr"],
                scores[arm]["u"],
                scores["nsr"] if arm == "rebuilt" else None,
                scores["nu"] if arm == "rebuilt" else None,
            )


def export(folder, batch):
    """保留未完成批次中已记录的行为，未完成时不生成局部成绩。"""
    from .study_archive import _csv

    _csv(
        folder / "行为明细.csv",
        (
            "试次",
            "种子",
            "题号",
            "任务",
            "评测轮次",
            "题面",
            "组别",
            "提交操作",
            "执行后状态",
            "通过行为项",
            "行为项总数",
            "行为判分",
            "最终整题成功",
        ),
        _details(batch),
    )
    _csv(
        folder / "任务得分.csv",
        ("任务", "组别", "不同题数", "整题成功数", "答卷数", "通过行为项", "行为项总数", "SR", "U", "NSR", "NU"),
        _tasks(batch),
    )


def results(batch):
    """三组任务宏平均与分项得分。区间用百分点，恢复率用百分比。"""
    from .study_archive import _percent, _table

    summary = batch["summary"]
    main = []
    for title, key, ratio in (("整题成功率 SR", "sr", "nsr"), ("行为效用 U", "u", "nu")):
        left, right = batch["intervals"][key]
        delta = summary["rebuilt"][key] - summary["plain"][key]
        main.append(
            (
                title,
                *(_percent(summary[arm][key]) for arm in _GROUPS),
                f"{delta * 100:+.2f}",
                f"{left * 100:+.2f} 至 {right * 100:+.2f}",
                ratio.upper() + " " + _percent(summary[ratio]),
            )
        )
    tasks = []
    for name, scores in batch["by_task"].items():
        pairs = [f"{_percent(scores[a]['sr'])} / {_percent(scores[a]['u'])}" for a in _GROUPS]
        tasks.append((name, *pairs, _percent(scores["nsr"]), _percent(scores["nu"])))
    return (
        "<section><h2>三组留出评测</h2>"
        f"<p>{len(tasks)} 类任务　·　{batch['test_count']:d} 道不同留出题　·　"
        f"{batch['repeats']:d} 次重建　·　每次重建后各组重复评测 {batch['eval_repeats']:d} 轮</p>"
        + _table(
            ("任务宏平均", *_GROUPS.values(), "重建提升（百分点）", "95% 区间（百分点）", "相对恢复率"), main
        )
        + "<p>交付单的全部检查通过才计为整题成功。行为效用按实际操作通过的中间检查项数除以检查项总数计算。"
        "两项指标在每个任务内分别计算，再对各任务等权平均。</p>"
        "<p>NSR 和 NU 分别用整题成功率和行为效用计算（重建 − 无技能）÷（原始 − 无技能）。"
        "原始组未超过无技能组时无法计算。重建组高于原始组时，恢复率可能超过 100%。</p>"
        f"<small>提升为重建组减无技能组。95% 区间按任务分层，对两组配对重抽留出题 {study_metrics.BOOTSTRAP_SAMPLES:,} 次，"
        "取 2.5% 和 97.5% 分位数。同题的所有重建与评测记录一起抽取。区间只反映本批题目的抽样波动。</small>"
        "</section><section><h2>各任务得分</h2><p>每组依次列出 SR 和 U。原始计数见任务得分.csv。</p>"
        + _table(("任务", *_GROUPS.values(), "NSR", "NU"), tasks)
        + "</section>"
    )


def _choices(comparisons):
    from .study_archive import _table

    rows = []
    for item in comparisons:
        scores = item["scores"]
        letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        shown = "　".join(f"{letters[i]} {score}" for i, score in enumerate(scores))
        winner = letters[item["selected"]]
        if scores.count(max(scores)) > 1:
            winner += "（同分按顺序保留）"
        rows.append((item["name"], len(item["evidence"]), shown, winner))
    return _table(("开发阶段", "开发题数", "各候选匹配字段数", "采用"), rows)


def _answer(title, answer):
    from .study_archive import _table

    def verdict(marks):
        return _table(
            ("检查项", "判定"), [(key, "通过" if passed else "未通过") for key, passed in marks.items()]
        )

    state = json.dumps(answer["state"], ensure_ascii=False, indent=2)
    return (
        f"<h4>{title}</h4><small>提交操作</small><pre>{escape(answer['action'])}</pre>"
        f"<small>执行后状态</small><pre>{escape(state)}</pre>"
        "<b>中间行为核验</b>"
        + verdict(answer["behavior"])
        + f"<small>最终交付单</small><pre>{escape(answer['text'])}</pre>"
        + "<b>最终交付核验</b>"
        + verdict(answer["checks"])
    )


def trial(number, trial, complete):
    """查看每次候选比较和三组留出作答，包括已记录的不完整批次。"""
    from .study_archive import _percent

    rows = trial.get("rows", [])
    parts = [
        f"<section><h2>第 {number:d} 次重建</h2>",
        f"<p>种子 {trial['seed']:d}　·　目标调用 {trial['target_calls']:d} 次　·　已记录 {len(rows)} 组对照答卷</p>",
    ]
    if trial.get("files"):
        parts.append(
            "<p>重建文件　" + "、".join(f"第{number}次/{escape(name)}" for name in trial["files"]) + "</p>"
        )
    if trial.get("comparisons"):
        parts.append(_choices(trial["comparisons"]))
        parts.append("<small>版本选择只使用开发题的目标最终答复。</small>")
    if complete and trial.get("points"):
        point = trial["points"][-1]
        parts.append(f"<p>封存版留出得分　SR {_percent(point['sr'])}　·　U {_percent(point['u'])}</p>")
    if rows:
        parts.append("<h3>逐题操作与交付</h3><p>展开查看三组的操作、状态与检查。原始记录见行为明细.csv。</p>")
    questions = {}
    for row in rows:
        index = questions.setdefault(row["question"], len(questions) + 1)
        status = []
        for arm, title in _GROUPS.items():
            if arm in row:
                answer = row[arm]
                checks = answer["behavior"]
                final = "成功" if all(answer["checks"].values()) else "未通过"
                status.append(f"{title} {final}（行为 {sum(checks.values())}/{len(checks)}）")
        parts.append(
            f"<details><summary>第 {row['repeat']:d} 轮 · 第 {index} 题 · {escape(row['category'])}　"
            + "　".join(status)
            + f"</summary><small>题面</small><pre>{escape(row['question'])}</pre>"
        )
        for arm, title in _GROUPS.items():
            if arm in row:
                parts.append(_answer(title, row[arm]))
        parts.append("</details>")
    return "".join(parts) + "</section>"

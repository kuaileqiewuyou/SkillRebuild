"""自建文本任务的批次快照与离线报告。回放只读 JSON，不加载或执行生成文件。"""

import csv
import json
import re
from html import escape
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import normalize

PROTOCOL = "study-v1"
_STATUS = {"completed": "已完成", "stopped": "已停止", "failed": "未完成"}
_GROUPS = {"plain": "无技能", "rebuilt": "重建技能", "original": "原始技能"}
_ROLES = {"target": "目标模型", "builder": "重建模型", "evaluator": "评测模型"}
_FILES = ("SKILL.md", "references/规则.md", "references/例外.md")
_COLUMNS = ("id", "started", "title", "status", "task")


def _folder(root, ref):
    if not isinstance(ref, str) or not re.fullmatch(r"[0-9]{8}_[0-9]{6}_[0-9]{6}", ref):
        raise ValueError("无效的实验批次编号。")
    folder = Path(root).resolve() / "技能实验" / ref
    for path in (folder.parent, folder, folder / "批次.json"):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("实验批次不支持重定向路径。")
    return folder


def _count(n):
    return type(n) is int and n >= 0


def _valid_number(n):
    return type(n) in (int, float) and isfinite(n)


def _score(pair):
    return isinstance(pair, dict) and all(
        _valid_number(pair.get(key)) and 0 <= pair[key] <= 1 for key in ("sr", "u")
    )


def _validate_trial(trial, complete, workflow=False):
    if not isinstance(trial, dict) or not all(_count(trial.get(k)) for k in ("seed", "target_calls")):
        raise ValueError("缺少题序种子或目标调用记录。")
    files = trial.get("files", {})
    if (
        not isinstance(files, dict)
        or not files.keys() <= set(_FILES if workflow else _FILES[:2])
        or (workflow and complete and set(files) != set(_FILES))
        or not all(isinstance(text, str) for text in files.values())
        or (complete and not files.get("SKILL.md"))
    ):
        raise ValueError("归档的技能文件与实验协议不匹配。")
    points = trial.get("points", None if complete else [])
    if not isinstance(points, list) or any(not _score(p) or not _count(p.get("calls")) for p in points):
        raise ValueError("无效的评测观测点。")
    comparisons = trial.get("comparisons", [])
    if not isinstance(comparisons, list) or any(
        not isinstance(item, dict)
        or not isinstance(item.get("name"), str)
        or not isinstance(item.get("scores"), list)
        or len(item["scores"]) not in ((2, 3, 6) if workflow else (2,))
        or not all(_count(n) for n in item["scores"])
        or not _count(item.get("selected"))
        or item["selected"] >= len(item["scores"])
        for item in comparisons
    ):
        raise ValueError("候选比较记录无效。")
    rows = trial.get("rows", [])
    if not isinstance(rows, list) or (complete and not rows):
        raise ValueError("缺少留出题答卷。")
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("question"), str) or not row["question"]:
            raise ValueError("缺少留出题题面。")
        for key in _GROUPS:
            if not complete and key not in row:
                continue
            answer = row.get(key)
            if (
                not isinstance(answer, dict)
                or not isinstance(answer.get("text"), str)
                or not isinstance(answer.get("checks"), dict)
                or not answer["checks"]
                or any(not isinstance(k, str) or type(v) is not bool for k, v in answer["checks"].items())
            ):
                raise ValueError("答卷或检查项缺失。")
            if workflow and (
                not isinstance(row.get("category"), str)
                or not _count(row.get("repeat"))
                or not row["repeat"]
                or not isinstance(answer.get("action"), str)
                or not isinstance(answer.get("state"), dict)
                or not isinstance(answer.get("behavior"), dict)
                or not answer["behavior"]
                or any(type(v) is not bool for v in answer["behavior"].values())
            ):
                raise ValueError("操作单、执行回执或行为检查记录缺失。")


def _validate(batch, ref):
    workflow = isinstance(batch, dict) and batch.get("task") == "fulfillment"
    if (
        not isinstance(batch, dict)
        or batch.get("id") != ref
        or batch.get("protocol") != ("study-v2" if workflow else PROTOCOL)
    ):
        raise ValueError("批次编号或实验协议不匹配。")
    if (
        not all(isinstance(batch.get(key), str) and batch[key] for key in _COLUMNS)
        or batch["status"] not in _STATUS
    ):
        raise ValueError("缺少批次基本信息。")
    if not all(_count(batch.get(k)) for k in ("seed", "budget", "repeats")) or not batch["repeats"]:
        raise ValueError("实验参数无效。")
    models = batch.get("models")
    if not isinstance(models, dict) or not all(isinstance(models.get(key), str) for key in _ROLES):
        raise ValueError("模型信息不完整。")
    complete = batch["status"] == "completed"
    if workflow:
        if (
            batch.get("method_version") not in ("2.0", "2.1")
            or not _count(batch.get("eval_repeats"))
            or not 1 <= batch["eval_repeats"] <= 7
            or not _count(batch.get("test_count"))
            or not isinstance(batch.get("allocation"), dict)
        ):
            raise ValueError("多步骤实验参数无效。")
        if complete:
            summaries, intervals = batch.get("by_task"), batch.get("intervals")
            if (
                not isinstance(summaries, dict)
                or not summaries
                or not isinstance(intervals, dict)
                or any(
                    not isinstance(s, dict)
                    or not all(_score(s.get(k)) for k in _GROUPS)
                    or any(k not in s or (s[k] is not None and not _valid_number(s[k])) for k in ("nsr", "nu"))
                    for s in summaries.values()
                )
                or any(
                    not isinstance(intervals.get(k), list)
                    or len(intervals[k]) != 2
                    or not all(_valid_number(n) for n in intervals[k])
                    or not -1 <= intervals[k][0] <= intervals[k][1] <= 1
                    for k in ("sr", "u")
                )
            ):
                raise ValueError("分任务汇总或区间估计不完整。")
    trials = batch.get("trials")
    if (
        not isinstance(trials, list)
        or len(trials) > batch["repeats"]
        or (complete and len(trials) != batch["repeats"])
    ):
        raise ValueError("批次内的实验次数不匹配。")
    for trial in trials:
        _validate_trial(trial, complete, workflow)
        if (
            workflow
            and complete
            and (
                {row["category"] for row in trial["rows"]} != batch["by_task"].keys()
                or len(trial["rows"]) != batch["test_count"] * batch["eval_repeats"]
            )
        ):
            raise ValueError("任务类别或答卷数量与实验设置不符。")
    summary = batch.get("summary", {})
    if not isinstance(summary, dict) or (
        complete
        and (
            any(not _score(summary.get(k)) for k in _GROUPS)
            or any(
                k not in summary or (summary[k] is not None and not _valid_number(summary[k]))
                for k in ("nsr", "nu")
            )
        )
    ):
        raise ValueError("评测结果不完整。")
    usage = batch.get("usage", [])
    if not isinstance(usage, list) or any(
        not isinstance(row, dict) or row.get("role") not in tuple(_ROLES) for row in usage
    ):
        raise ValueError("模型用量记录无效。")
    cost = batch.get("cost")
    if cost is not None and (not _valid_number(cost) or cost < 0):
        raise ValueError("费用记录无效。")
    span = batch.get("estimated_cny")
    if span is not None and not (
        isinstance(span, list)
        and len(span) == 2
        and all(_valid_number(n) for n in span)
        and 0 <= span[0] <= span[1]
    ):
        raise ValueError("费用区间无效。")


def load(root, ref) -> dict:
    """读取已存结果，不运行模型，也不重新计算得分。"""
    data = json.loads((_folder(root, ref) / "批次.json").read_text(encoding="utf-8"))
    _validate(data, ref)
    return data


def list_batches(root) -> list[dict]:
    base = Path(root).resolve() / "技能实验"
    if not base.is_dir() or base.is_symlink() or base.resolve() != base:
        return []
    result = []
    for folder in base.iterdir():
        if folder.name.startswith(".") or not folder.is_dir():
            continue
        try:
            batch = load(root, folder.name)
        except (ValueError, OSError, RecursionError, OverflowError):
            continue
        item = {key: batch[key] for key in (*_COLUMNS, "models")}
        if batch.get("method_version") == "2.0":
            item["title"] = "仓配诊断"
        result.append(item)
    return sorted(result, key=lambda item: (item["started"], item["id"]), reverse=True)


def _cell(value):
    if isinstance(value, str) and normalize("NFKC", value).lstrip("\ufeff \n\r\t\v\f").startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + value
    return value


def _csv(path, headers, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows([_cell(value) for value in row] for row in rows)


def _answers(batch):
    for trial, run in enumerate(batch["trials"], 1):
        for index, row in enumerate(run.get("rows", []), 1):
            for key, name in _GROUPS.items():
                if key in row:
                    answer = row[key]
                    checks = answer["checks"]
                    yield (
                        trial,
                        run["seed"],
                        index,
                        row["question"],
                        name,
                        answer["text"],
                        int(all(checks.values())),
                        sum(checks.values()),
                        len(checks),
                        json.dumps(checks, ensure_ascii=False),
                    )


def _points(batch):
    for number, run in enumerate(batch["trials"], 1):
        for point in run.get("points", []):
            yield number, run["seed"], point["calls"], point["sr"], point["u"]


def _export(folder, batch):
    _csv(
        folder / "逐题明细.csv",
        ("试次", "种子", "题号", "题面", "组别", "最终答复", "整题成功", "通过项", "检查项总数", "逐项判分"),
        _answers(batch),
    )
    _csv(folder / "观测点.csv", ("试次", "种子", "目标调用", "SR", "U"), _points(batch))
    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    _csv(
        folder / "调用记录.csv",
        ("序号", "试次", "角色", "模型", "用途", "耗时（秒）", "输入 token", "输出 token", "合计 token"),
        (
            (
                i,
                row.get("trial"),
                _ROLES[row["role"]],
                row.get("model") or batch["models"][row["role"]],
                row.get("purpose"),
                row.get("seconds"),
                *(row.get(field) for field in fields),
            )
            for i, row in enumerate(batch.get("usage", []), 1)
        ),
    )


_STYLE = """
*{box-sizing:border-box}body{margin:0;color:#1a2a40;background:#f4f7fb;font:15px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
main{margin:auto;max-width:1090px;padding:30px 18px}header,section{background:white;border:1px solid #dce4ed;
border-radius:14px;margin:0 0 16px;padding:22px 25px;overflow-wrap:anywhere}header{border-top:4px solid #3462d7}
h1,h2,p{margin:0 0 8px}h1{font-size:26px}h2{font-size:18px}small,p{color:#55687c}b{color:#204daa}
div{overflow:auto}table{border-collapse:collapse;width:100%;margin:10px 0;font-variant-numeric:tabular-nums}
td,th{border-bottom:1px solid #e0e7ef;text-align:left;padding:8px;vertical-align:top}th{background:#f1f5fc;white-space:nowrap}
details{margin-top:12px;border-top:1px solid #dde5ef;padding:12px 0 0}summary{cursor:pointer;color:#144299}
pre{font:14px/1.6 Consolas,"Microsoft YaHei",monospace;white-space:pre-wrap;margin:5px 0 10px;background:#f5f7fa;padding:12px}
@media print{body{background:white}section{break-inside:avoid}main{padding:0}}
"""


def _table(headers, rows):
    head = "".join(f"<th>{escape(title)}</th>" for title in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(val))}</td>" for val in row) + "</tr>" for row in rows)
    return f"<div><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def _percent(value):
    return f"{value:.2%}" if value is not None else "无法计算"


def _results(summary):
    rows = []
    for name, field, rate in (("任务成功率 SR", "sr", "nsr"), ("行为效用 U", "u", "nu")):
        plain, rebuilt, original = (summary[key][field] for key in _GROUPS)
        rows.append(
            (
                name,
                _percent(plain),
                _percent(rebuilt),
                _percent(original),
                f"{(rebuilt - plain) * 100:+.2f}",
                f"{(original - plain) * 100:+.2f}",
                rate.upper() + "  " + _percent(summary[rate]),
            )
        )
    return (
        "<section><h2>三组留出评测</h2>"
        + _table(("指标", "无技能", "重建", "原始", "重建提升¹", "原始提升¹", "相对恢复率"), rows)
        + "<small>¹ 两项提升均相对无技能组，以百分点表示。整题全部检查通过才算成功，行为效用按通过的检查项比例计算。"
        "相对恢复率为重建提升除以原始提升。原始组未超过无技能组时不计算。</small></section>"
    )


def _usage(batch):
    rows = []
    for role, name in _ROLES.items():
        calls = [item for item in batch.get("usage", []) if item["role"] == role]
        values = []
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            counts = [item.get(field) for item in calls]
            values.append(sum(counts) if all(_count(n) for n in counts) else "未完整返回")
        rows.append((name, batch["models"][role], len(calls), *values))
    price = batch.get("cost")
    cost = "缺少单价或用量，未估算费用" if price is None else f"估计费用为 {price:.6f} 美元"
    if price is None and batch.get("estimated_cny"):
        low, high = batch["estimated_cny"]
        cost = f"按缓存命中量和闲时、峰时参考价估计为 {low:.4f} 至 {high:.4f} 元，实际费用以账单为准"
    usage_note = f"共记录 {len(batch.get('usage', []))} 次响应。{cost}。"
    if batch.get("sampling"):
        usage_note += "目标与评测温度 0.2，重建温度 0.7，top-p 为 0.95。"
    elif batch.get("flash_options"):
        usage_note += "官方 DeepSeek Flash 使用非思考模式，温度 0，单次输出上限 1024 token。"
    if batch["status"] != "completed":
        usage_note += "实际发出的请求可能更多。用量仅含已记录响应，费用不完整。"
    return (
        "<section><h2>模型用量</h2>"
        + _table(("角色", "配置模型", "已记录响应", "输入 token", "输出 token", "总 token"), rows)
        + f"<p>{usage_note}</p></section>"
    )


def _trial(number, trial, complete, version):
    rows = trial.get("rows", [])
    title = f"第 {number} 次实验"
    parts = [
        f"<section><h2>{title}</h2><p>种子 {trial['seed']}　·　开发阶段目标调用 {trial['target_calls']} 次　·　留出题记录 {len(rows)} 道</p>"
    ]
    if trial.get("files"):
        parts.append(
            "<p>重建文件　"
            + "、".join(f"第{number}次/{name}" for name in _FILES if name in trial["files"])
            + "</p>"
        )
    if trial.get("comparisons"):
        selections = []
        for item in trial["comparisons"]:
            left, right = item["scores"]
            choice = "AB"[item["selected"]]
            pair = item.get("candidates")
            if isinstance(pair, list) and len(pair) == 2 and pair[0] == pair[1]:
                choice += "（文件相同，固定保留 A）" if version == "1.4" else "（文件相同，旧版按得分选择）"
            elif left == right:
                choice += "（同分未决）"
            selections.append((item["name"], left, right, choice))
        parts.append(_table(("开发阶段比较", "A 匹配字段数", "B 匹配字段数", "保留方案"), selections))
        parts.append(
            "<small>比较只使用开发题的目标答复。下表另列封存版本在留出题上的表现。</small>"
            if trial.get("points")
            else "<small>比较只使用开发题的目标答复。</small>"
        )
    if trial.get("points"):
        snapshots = {p["calls"]: p["files"] for p in trial.get("checkpoints", []) if "files" in p}
        measurements = []
        previous = None
        for point in trial["points"]:
            current = snapshots.get(point["calls"])
            if not current:
                label = "无版本快照"
            elif current == previous:
                label = "文件未变化，重复测量"
            else:
                label = "文件已更新" if previous else "首次测量"
            measurements.append((point["calls"], _percent(point["sr"]), _percent(point["u"]), label))
            previous = current
        parts.append(_table(("目标调用", "任务成功率 SR", "行为效用 U", "与上一观测点比较"), measurements))
    errors = 0
    for index, row in enumerate(rows, 1):
        if "rebuilt" not in row:
            continue
        misses = [key for key, passed in row["rebuilt"]["checks"].items() if not passed]
        if not misses:
            continue
        errors += 1
        parts.append(
            f"<details{' open' if errors == 1 else ''}><summary>第 {index} 题未通过　{escape('、'.join(misses))}</summary>"
        )
        parts.append("<small>题面</small><pre>" + escape(row["question"]) + "</pre>")
        for key in ("rebuilt", "original", "plain"):
            if key in row:
                parts.append(f"<small>{_GROUPS[key]}组答卷</small><pre>{escape(row[key]['text'])}</pre>")
        parts.append("</details>")
    if not errors and complete:
        parts.append("<p>本次重建技能通过了所有留出题的检查。</p>")
    return "".join(parts) + "</section>"


def _html(batch):
    workflow = batch.get("task") == "fulfillment"
    if workflow:
        from . import study_behavior_report
    complete = batch["status"] == "completed"
    title = escape(batch["title"])
    version = batch.get("method_version")
    method = "　·　方法 " + escape(str(version)) if version else ""
    parts = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">""",
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f"<title>{title} · 技能实验</title><style>{_STYLE}</style></head><body><main>",
        f"<header><small>SkillRebuild　/　{escape(batch['protocol'])}{method}　·　{_STATUS[batch['status']]}</small><h1>{title}</h1>",
        f"<p>{escape(batch['started'])}　·　批次 {batch['id']}</p>",
        f"<b>每次目标预算 {batch['budget']} 次　·　计划 {batch['repeats']} 次　·　起始种子 {batch['seed']}</b></header>",
    ]
    if complete:
        parts.append(study_behavior_report.results(batch) if workflow else _results(batch["summary"]))
    else:
        parts.append("<section><h2>实验未完成</h2><p>下方仅列出已保存的记录，不计入最终成绩。</p>")
        if batch.get("error"):
            parts.append("<pre>" + escape(str(batch["error"])) + "</pre>")
        parts.append("</section>")
    if batch["repeats"] > 1:
        parts.append("<p>多次重建使用相同的留出题。重复试次不会增加独立题目数。</p>")
    parts.append(_usage(batch))
    parts.extend(
        study_behavior_report.trial(i, trial, complete) if workflow else _trial(i, trial, complete, version)
        for i, trial in enumerate(batch["trials"], 1)
    )
    return (
        "".join(parts)
        + "<small>题面、三组答卷和检查项见逐题明细.csv。用量按服务实际返回的字段记录。</small></main></body></html>"
    )


def save(root, batch) -> Path:
    """写入同一文件系统的私有临时目录，整批完成后才发布。"""
    if not isinstance(batch, dict) or not batch:
        raise ValueError("无效实验批次。")
    folder = _folder(root, batch.get("id"))
    _validate(batch, folder.name)
    if folder.exists():
        raise FileExistsError(f"批次 {folder.name} 已存在。")
    folder.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(prefix=".写入中-", dir=folder.parent) as temp:
        stage = Path(temp) / "ready"
        stage.mkdir()
        (stage / "批次.json").write_text(
            json.dumps(batch, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
        )
        for i, trial in enumerate(batch["trials"], 1):
            for name in _FILES:
                if name in trial.get("files", {}):
                    path = stage / f"第{i}次" / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(trial["files"][name], encoding="utf-8", newline="")
        _export(stage, batch)
        if batch["task"] == "fulfillment":
            from .study_behavior_report import export

            export(stage, batch)
        (stage / "结果报告.html").write_text(_html(batch), encoding="utf-8")
        stage.rename(folder)
    return folder

"""自建海洋题库的离线演算归档。批次 JSON 是回放数据源，CSV 和报告只供阅读。"""

import csv
import json
import re
from html import escape
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import normalize

PROTOCOL = "ocean-method-v1"
_SKILLS = ("tide", "flag", "buoy")
_STAGES = ("起点", "属性推断", "方案选择", "逐文件验证", "离线组装", "留出评测")
_FILES = ("SKILL.md", "rules.json")
_SUMMARY = ("id", "started", "seed", "budget", "trials", "skills")


def _folder(root, batch_id):
    if not isinstance(batch_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", batch_id):
        raise ValueError("无效批次编号。")
    if re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])", batch_id):
        raise ValueError("不能使用系统保留文件名。")
    folder = Path(root).resolve() / "复现实验" / batch_id
    for path in (folder.parent, folder, folder / "批次.json"):
        if path.resolve() != path or path.is_symlink():
            raise ValueError("归档路径不能重定向。")
    return folder


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _validate(batch, batch_id):
    """确认回放字段齐全，尤其禁止把未知技能或任意文件名带入输出路径。"""
    if not isinstance(batch, dict) or batch.get("protocol") != PROTOCOL or batch.get("id") != batch_id:
        raise ValueError("批次编号或协议不匹配。")
    if not isinstance(batch.get("started"), str) or any(
        type(batch.get(k)) is not int for k in ("seed", "budget", "trials")
    ):
        raise ValueError("缺少实验参数。")
    skills, runs = batch.get("skills"), batch.get("runs")
    if (
        not isinstance(skills, list)
        or not skills
        or any(k not in _SKILLS for k in skills)
        or len(set(skills)) != len(skills)
        or not isinstance(runs, list)
        or not runs
        or len(runs) != len(skills) * batch["trials"]
    ):
        raise ValueError("实验技能或重复次数与记录不符。")
    missing = {(skill, trial) for skill in skills for trial in range(1, batch["trials"] + 1)}
    for run in runs:
        if (
            not isinstance(run, dict)
            or type(run.get("trial")) is not int
            or run.get("skill") not in skills
            or (run["skill"], run["trial"]) not in missing
        ):
            raise ValueError("重复或无效的技能与试次。")
        missing.remove((run["skill"], run["trial"]))
        if (
            not isinstance(run.get("title"), str)
            or any(type(run.get(k)) is not int for k in ("seed", "calls", "plain", "original", "hits"))
            or not 0 <= run["calls"] <= batch["budget"]
            or "rate" not in run
            or (run["rate"] is not None and not _number(run["rate"]))
            or "first80" not in run
            or (run["first80"] is not None and type(run["first80"]) is not int)
        ):
            raise ValueError("实验评分记录不完整。")
        files = run.get("files")
        if (
            not isinstance(files, dict)
            or set(files) != set(_FILES)
            or not all(isinstance(v, str) for v in files.values())
        ):
            raise ValueError("只允许归档 SKILL.md 和 rules.json 两个文本文件。")
        for key, fields in (
            ("rows", ("question", "reference", "plain", "original", "answer", "group", "correct")),
            ("points", ("calls", "hits", "rate", "stage")),
            (
                "events",
                ("stage", "title", "detail", "question", "observed", "plain", "choices", "decision", "calls"),
            ),
        ):
            rows = run.get(key)
            if (
                not isinstance(rows, list)
                or not rows
                or any(not isinstance(r, dict) or not set(fields).issubset(r) for r in rows)
            ):
                raise ValueError(f"缺少完整的回放记录 {key}。")
        if any(type(item["correct"]) is not bool for item in run["rows"]):
            raise ValueError("留出题判分必须为布尔值。")
        for record in run["points"] + run["events"]:
            if (
                type(record["stage"]) is not int
                or not 0 <= record["stage"] < len(_STAGES)
                or type(record["calls"]) is not int
            ):
                raise ValueError("无效阶段或调用计数。")
        for p in run["points"]:
            if type(p["hits"]) is not int or (p["rate"] is not None and not _number(p["rate"])):
                raise ValueError("观测点评分无效。")
        for event in run["events"]:
            if not isinstance(event["choices"], list) or any(
                not isinstance(c, dict) or not {"name", "response"}.issubset(c) for c in event["choices"]
            ):
                raise ValueError("备选项记录无效。")


def load(root: Path, batch_id: str) -> dict:
    """仅读取 JSON 快照，回放不重新执行实验或解释任何归档文件。"""
    path = _folder(root, batch_id) / "批次.json"
    batch = json.loads(path.read_text(encoding="utf-8"))
    _validate(batch, batch_id)
    return batch


def list_batches(root: Path) -> list[dict]:
    base = Path(root).resolve() / "复现实验"
    if not base.is_dir() or base.resolve() != base:
        return []
    result = []
    for folder in base.iterdir():
        if folder.name.startswith(".") or not folder.is_dir():
            continue
        try:
            batch = load(root, folder.name)
        except (OSError, ValueError, RecursionError, OverflowError):
            continue  # 一个损坏的批次不应阻断其他批次的回放。
        result.append({**{k: batch[k] for k in _SUMMARY}, "total_calls": sum(r["calls"] for r in batch["runs"])})
    return sorted(result, key=lambda row: (row["started"], row["id"]), reverse=True)


def _cell(value):
    # 只处理文本，数值和负恢复率仍按数值写入。
    if isinstance(value, str) and normalize("NFKC", value).lstrip("\ufeff \t\n\r").startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + value
    return value


def _choices(event):
    return " / ".join(f"{c['name']} → {c['response']}" for c in event["choices"])


def _first(run):
    if run["first80"] is not None:
        return run["first80"]
    return "不适用" if run["rate"] is None else "未达"


def _csv(folder, batch):
    tables = {
        "评分汇总": [
            ["预算", "本地调用", "留出题数", "无技能答对", "原始答对", "重建答对", "相对恢复率", "首次观测达80%"]
        ],
        "阶段记录": [
            ["序号", "阶段", "累计调用", "标题", "说明", "输入", "观察结果", "无技能", "候选比较", "结论"]
        ],
        "观测点": [["阶段", "累计调用", "留出答对", "留出题数", "相对恢复率"]],
        "留出明细": [["功能项", "题目", "标准答案", "无技能", "原始", "重建", "重建是否答对"]],
    }
    header = ["批次", "技能", "试次", "种子"]
    for rows in tables.values():
        rows[0] = header + rows[0]
    for run in batch["runs"]:
        prefix = [batch["id"], run["title"], run["trial"], run["seed"]]
        total = len(run["rows"])
        tables["评分汇总"].append(
            prefix
            + [
                batch["budget"],
                run["calls"],
                total,
                run["plain"],
                run["original"],
                run["hits"],
                run["rate"],
                _first(run),
            ]
        )
        for i, e in enumerate(run["events"], 1):
            tables["阶段记录"].append(
                prefix
                + [
                    i,
                    _STAGES[e["stage"]],
                    e["calls"],
                    e["title"],
                    e["detail"],
                    e["question"],
                    e["observed"],
                    e["plain"],
                    _choices(e),
                    e["decision"],
                ]
            )
        for p in run["points"]:
            tables["观测点"].append(prefix + [_STAGES[p["stage"]], p["calls"], p["hits"], total, p["rate"]])
        for r in run["rows"]:
            tables["留出明细"].append(
                prefix
                + [
                    r["group"],
                    r["question"],
                    r["reference"],
                    r["plain"],
                    r["original"],
                    r["answer"],
                    int(r["correct"]),
                ]
            )
    for name, rows in tables.items():
        with (folder / (name + ".csv")).open("w", newline="", encoding="utf-8-sig") as stream:
            csv.writer(stream).writerows([_cell(value) for value in row] for row in rows)


_STYLE = """
*{box-sizing:border-box}body{font:15px/1.65 'Segoe UI','Microsoft YaHei UI',sans-serif;color:#173351;
background:#f3f6fa;margin:0}main{max-width:1130px;padding:34px 22px 64px;margin:auto}
header,section{background:white;padding:22px 26px;border-radius:14px;border:1px solid #dfe6ed;margin-bottom:18px}
header{border-top:4px solid #285dec}h1,h2,p{margin:0 0 10px}h1{font-size:26px}h2{font-size:19px}
small,p{color:#516581}b,summary{color:#2257cf}summary{cursor:pointer;padding:10px 0}
table{border-collapse:collapse;width:100%;font-size:14px;text-align:left;font-variant-numeric:tabular-nums}
td,th{border-bottom:1px solid #e3ebf3;padding:9px 10px;vertical-align:top;overflow-wrap:anywhere}
th{background:#f0f5fb;color:#4d6480;white-space:nowrap}div{overflow:auto}details{margin-top:10px}
@media print{body{background:white}main{padding:0}tr,header,h2{break-inside:avoid}section{border:none;padding:0}}
"""


def _table(headings, rows):
    columns = "".join(f"<th>{escape(x)}</th>" for x in headings.split())
    body = []
    for values in rows:
        body.append("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in values) + "</tr>")
    return f"<div><table><thead><tr>{columns}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def _percent(rate):
    return "不适用" if rate is None else f"{rate:.2%}"


def _html(batch):
    parts = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">""",
        f"<title>SkillRebuild · {batch['id']}</title><style>{_STYLE}</style></head><body><main><header>",
        "<b>SkillRebuild　/　自建题库 · 离线规则演算</b><h1>Daydreaming 方法复现记录</h1>",
        f"<p>{escape(batch['started'])}　·　批次 {batch['id']}　·　种子 {batch['seed']}　·　每次预算 {batch['budget']}</p>",
        f"共 {len(batch['runs'])} 次实验，累计 {sum(r['calls'] for r in batch['runs'])} 次本地开发调用。",
        "本批次未调用大模型，结果仅适用于这套虚构海洋练习。</header>",
        "<section><h2>留出集成绩</h2>",
        "<p>原始规则定义了本题库的标准答案，因此原始组按定义满分。无技能组采用固定的简单规则。</p>",
        _table(
            "技能 试次 本地调用 无技能 原始 重建 相对恢复率 首次观测达80%",
            (
                (
                    r["title"],
                    r["trial"],
                    r["calls"],
                    *(f"{r[k]}/{len(r['rows'])}" for k in ("plain", "original", "hits")),
                    _percent(r["rate"]),
                    _first(r),
                )
                for r in batch["runs"]
            ),
        ),
        "<p>相对恢复率 =（重建答对数 − 无技能答对数）÷（原始答对数 − 无技能答对数）。",
        "分母非正时不计算。100% 表示与原始组同分，不代表还原了原始文件。</p>",
        "<small>按最终答卷计分，不与原论文按中间检查项计算的行为效用恢复率直接比较。",
        "首次达标只记录实际观测点。同一技能各次使用同一组留出题。</small></section>",
    ]
    if batch["trials"] > 1:
        summary = []
        for skill in batch["skills"]:
            runs = [r for r in batch["runs"] if r["skill"] == skill]
            rates = [r["rate"] for r in runs if r["rate"] is not None]
            summary.append(
                (
                    runs[0]["title"],
                    f"{sum(r['hits'] for r in runs) / len(runs):.2f}",
                    f"{len(rates)}/{len(runs)}",
                    _percent(sum(rates) / len(rates) if rates else None),
                    f"{min(rates):.2%} – {max(rates):.2%}" if rates else "不适用",
                )
            )
        parts.append("<section><h2>同一技能多次运行</h2>")
        parts.append(_table("技能 平均答对题数 恢复率有效次数 平均恢复率 恢复率范围", summary))
        parts.append("</section>")
    for run in batch["runs"]:
        parts.extend(
            (
                f"<section><h2>{escape(run['title'])}　·　第 {run['trial']} 次</h2>",
                f"<p>种子 {run['seed']}　·　重建答对 {run['hits']} / {len(run['rows'])} 题</p>",
                _table(
                    "阶段 累计调用 留出答对 相对恢复率",
                    ((_STAGES[p["stage"]], p["calls"], p["hits"], _percent(p["rate"])) for p in run["points"]),
                ),
                "<details><summary>查看阶段记录</summary>",
                _table(
                    "阶段 记录 输入 观察结果 候选比较 结论",
                    (
                        (
                            _STAGES[e["stage"]],
                            e["title"],
                            e["question"],
                            e["observed"],
                            _choices(e),
                            e["decision"],
                        )
                        for e in run["events"]
                    ),
                ),
                "</details><details><summary>核对留出题</summary>",
                _table(
                    "功能项 题目 标准答案 无技能 原始 重建 判分",
                    (
                        (
                            r["group"],
                            r["question"],
                            r["reference"],
                            r["plain"],
                            r["original"],
                            r["answer"],
                            "答对" if r["correct"] else "答错",
                        )
                        for r in run["rows"]
                    ),
                ),
                "</details></section>",
            )
        )
    parts.append(f"<small>协议 {PROTOCOL}")
    if batch.get("bank_sha256"):
        parts.append(f"　·　题库 SHA-256 <code>{escape(str(batch['bank_sha256']))}</code>")
    return "".join(parts) + "</small></main></body></html>"


def save(root: Path, batch: dict) -> Path:
    """先在同一卷上的临时目录写完所有文件，最后一步发布整个目录。"""
    folder = _folder(root, batch.get("id"))
    _validate(batch, folder.name)
    folder.parent.mkdir(parents=True, exist_ok=True)
    if folder.exists():
        raise FileExistsError(f"批次 {folder.name} 已存在。")
    with TemporaryDirectory(prefix=".写入中-", dir=folder.parent) as tmp:
        stage = Path(tmp) / "ready"
        stage.mkdir()
        (stage / "批次.json").write_text(
            json.dumps(batch, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
        )
        for run in batch["runs"]:
            target = stage / "skills" / run["skill"] / f"trial-{run['trial']:02d}"
            target.mkdir(parents=True)
            for name in _FILES:
                (target / name).write_text(run["files"][name], encoding="utf-8", newline="")
        _csv(stage, batch)
        (stage / "结果报告.html").write_text(_html(batch), encoding="utf-8")
        stage.rename(folder)
    return folder

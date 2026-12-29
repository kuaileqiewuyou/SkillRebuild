"""从本地批次目录读取桌面端历史与均值，不依赖浏览器或实验引擎。"""

import csv
from dataclasses import dataclass
from datetime import datetime
import json
import math
from pathlib import Path
import re
from statistics import mean


_TITLES = {"offline": "规则模拟", "pilot": "模型试跑", "full": "完整实验"}
_SKILLS = {"tide": "潮位分区", "flag": "旗语译码", "buoy": "浮标统计"}
_READ_ERRORS = (OSError, ValueError, KeyError, TypeError, csv.Error, RecursionError)


@dataclass(frozen=True)
class Batch:
    folder: Path
    mode: str
    created: datetime
    report: Path | None
    seed: int | None
    budget: int | None
    interval: int | None
    complete: bool
    calls: int | None
    protocol: str = ""
    only_skill: str | None = None

    @property
    def title(self) -> str:
        return "单项实验" if self.only_skill else _TITLES[self.mode]

    @property
    def display_title(self) -> str:
        if self.mode == "offline":
            return self.title
        version = re.fullmatch(r"ocean-notes-(v[0-9]+)", self.protocol)
        if self.only_skill:
            return f"单项 · {_SKILLS[self.only_skill]}"
        return f"{self.title} {version[1] if version else '旧格式'}"

    @property
    def limit(self) -> int | None:
        # 试跑每组固定两次，续跑匹配仍须保留创建时的原始 budget。
        return 2 if self.mode == "pilot" else self.budget


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("表格行列数不符")
            yield row


def _report(path):
    return path if path.is_file() and not path.is_symlink() else None


def _model_calls(folder, complete):
    try:
        if complete and (folder / "模型用量.csv").is_file():
            return sum(1 for _ in _rows(folder / "模型用量.csv"))
        log = folder / "逐次调用.jsonl"
        if not complete and not log.exists():
            return 0
        with log.open("rb") as stream:
            return sum(1 for line in stream if line.strip())
    except _READ_ERRORS:
        return None


def _read_batch(folder, created, offline):
    if offline:
        rows = list(_rows(folder / "汇总.csv"))
        if not rows:
            return None
        counts = [int(row["开发调用次数"]) for row in rows]
        return Batch(
            folder,
            "offline",
            created,
            _report(folder / "实验报告.html"),
            int(rows[0]["种子"]),
            counts[0],
            1,
            True,
            sum(counts),
        )

    complete = not (folder / "未完成.json").exists()
    meta = folder / ("实验参数.json" if complete else "未完成.json")
    metadata = json.loads(meta.read_text(encoding="utf-8-sig"))
    plan = metadata["plan"]
    only = plan.get("only_skill")
    if (
        type(plan["pilot"]) is not bool
        or (only is not None and (plan["pilot"] or only not in _SKILLS))
        or type(plan["seed"]) is not int
        or any(type(plan[k]) is not int or not 1 <= plan[k] <= 12 for k in ("budget", "interval"))
    ):
        return None
    return Batch(
        folder,
        "pilot" if plan["pilot"] else "full",
        created,
        _report(folder / "模型评测报告.html") if complete else None,
        plan["seed"],
        plan["budget"],
        plan["interval"],
        complete,
        _model_calls(folder, complete),
        str(metadata.get("protocol", "")),
        only,
    )


def scan(root: Path) -> list[Batch]:
    """只认两个运行目录下的原始时间戳，忽略暂存目录与损坏的批次元数据。"""
    batches = []
    for source in ("实验结果", "模型结果"):
        directory = root / source
        if directory.is_symlink():
            continue
        for folder in directory.glob("*"):
            if not re.fullmatch(r"[0-9]{8}_[0-9]{6}_[0-9]{6}", folder.name):
                continue
            try:
                if folder.is_symlink() or not folder.is_dir():
                    continue
                created = datetime.strptime(folder.name, "%Y%m%d_%H%M%S_%f")
                batch = _read_batch(folder, created, source == "实验结果")
                if batch:
                    batches.append(batch)
            except _READ_ERRORS:
                continue
    return sorted(batches, key=lambda b: b.created, reverse=True)


def _recovery(hits, base, target):
    return (hits - base) / (target - base) if target > base else None


def _rate(row, offline):
    if offline:
        # 离线表中的百分数已舍入，先按原始答对数还原再求均值。
        return _recovery(int(row["最终答对"]), int(row["默认答对"]), int(row["原始技能答对"]))
    raw = row["相对恢复率"].strip()
    if raw in ("", "不适用"):
        return None
    value = float(raw)
    return value if math.isfinite(value) else None


def summarize(batch: Batch) -> list[tuple[str, float | None, float | None]]:
    """按技能返回逐轮更新、历史复查均值，与报告一致地仅纳入可定义的恢复率。"""
    if not batch.complete:
        return []
    offline = batch.mode == "offline"
    path = batch.folder / ("汇总.csv" if offline else "评分汇总.csv")
    methods = ("逐轮更新", "历史复查") if offline else ("basic", "review")
    groups = {}
    try:
        for row in _rows(path):
            role = row["方法" if offline else "角色"]
            if role not in methods:
                continue
            skill = row["技能"] if offline else _SKILLS[row["技能"]]
            values = groups.setdefault(skill, ([], []))
            rate = _rate(row, offline)
            if rate is not None:
                values[methods.index(role)].append(rate)
        return [(k, mean(a) if a else None, mean(b) if b else None) for k, (a, b) in groups.items()]
    except _READ_ERRORS:
        return []


def _offline_hits(batch):
    methods = {"逐轮更新": "basic", "历史复查": "review"}
    hits, finals = {}, {}
    for row in _rows(batch.folder / "汇总.csv"):
        skill, trial = row["技能"], int(row["重复序号"])
        for role, field in (("plain", "默认答对"), ("original", "原始技能答对")):
            count = int(row[field])
            if hits.setdefault((skill, trial, role, 0), count) != count:
                raise ValueError("同题序的参照分不一致")
        key = skill, trial, methods[row["方法"]], batch.limit
        if key in finals or int(row["开发调用次数"]) != batch.limit:
            raise ValueError("汇总重复或预算不一致")
        finals[key] = int(row["最终答对"])
    for row in _rows(batch.folder / "逐轮记录.csv"):
        key = row["技能"], int(row["重复序号"]), methods[row["方法"]], int(row["累计调用"])
        if key in hits:
            raise ValueError("重复观测点")
        hits[key] = int(row["留出答对"])
    if finals != {k: v for k, v in hits.items() if k[-1] == batch.limit}:
        raise ValueError("逐轮记录与汇总不符")
    return hits


def _model_hits(batch):
    # 用题目文本去重，防止同一批次缺行又重复行时仍凑足题数。
    answers = {}
    for row in _rows(batch.folder / "逐题结果.csv"):
        key = _SKILLS[row["技能"]], int(row["重复序号"]), row["角色"], int(row["观测点"])
        group = answers.setdefault(key, {})
        question = row["题目"]
        if not question or question in group or row["匹配"] not in ("0", "1"):
            raise ValueError("留出题重复或结果无效")
        group[question] = int(row["匹配"])
    hits = {}
    for key, group in answers.items():
        skill, trial, _, _ = key
        reference = answers[skill, trial, "original", 0]
        if group.keys() != reference.keys() or len(group) != (6 if batch.mode == "pilot" else 24):
            raise ValueError("留出题集合不完整或不一致")
        hits[key] = sum(group.values())
    return hits


def curves(batch: Batch) -> dict[str, list[tuple[int, float | None, float | None]]]:
    """每个观测点先按题序算恢复率，再对有效题序求均值。缺少观测时不画推测的连线。"""
    if not batch.complete or not batch.limit or not 1 <= batch.limit <= 12 or not batch.interval:
        return {}
    try:
        pilot = batch.mode == "pilot"
        selected = "tide" if pilot else batch.only_skill
        skills = [_SKILLS[selected]] if selected else list(_SKILLS.values())
        trials = (1,) if pilot else (1, 2, 3)
        points = [*range(0, batch.limit, batch.interval), batch.limit]
        hits = _offline_hits(batch) if batch.mode == "offline" else _model_hits(batch)
        expected = len(skills) * len(trials) * (2 + 2 * len(points))
        if len(hits) != expected or any(not 0 <= v <= (6 if pilot else 24) for v in hits.values()):
            return {}
        result = {}
        for skill in skills:
            series = []
            for point in points:
                values = ([], [])
                for trial in trials:
                    base = hits[skill, trial, "plain", 0]
                    target = hits[skill, trial, "original", 0]
                    for role, rates in zip(("basic", "review"), values):
                        rate = _recovery(hits[skill, trial, role, point], base, target)
                        if rate is not None:
                            rates.append(rate)
                basic, review = values
                series.append((point, mean(basic) if basic else None, mean(review) if review else None))
            result[skill] = series
        return result
    except _READ_ERRORS:
        return {}

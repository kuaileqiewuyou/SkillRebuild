"""Daydreaming §6.1.1 的任务宏平均。每类为一个任务，最终交付和中间行为独立计分。"""

from fractions import Fraction
from random import Random
from statistics import mean, quantiles

ARMS = ("plain", "rebuilt", "original")
BOOTSTRAP_SAMPLES = 2000


def _groups(rows, field):
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("评测应至少包含一份答卷。")
    groups = {}
    for row in rows:
        name = row.get(field) if isinstance(row, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"答卷缺少有效的 {field}。")
        repeat = row.get("repeat", 1)
        if type(repeat) is not int or repeat < 1:
            raise ValueError("评测重复序号应从 1 开始。")
        groups.setdefault(name, []).append(row)
    return groups


def _checks(answer, field):
    marks = answer.get(field) if isinstance(answer, dict) else None
    if (
        not isinstance(marks, dict)
        or not marks
        or any(
            not isinstance(key, str) or not key.strip() or type(value) is not bool for key, value in marks.items()
        )
    ):
        raise ValueError(f"{field} 应为非空的布尔检查表。")
    return marks.values()


def _totals(rows, arm):
    correct = passed = total = 0
    for row in rows:
        answer = row.get(arm)
        correct += all(_checks(answer, "checks"))
        behavior = _checks(answer, "behavior")
        passed += sum(behavior)
        total += len(behavior)
    return correct, len(rows), passed, total


def counts(rows, arm) -> tuple[int, int, int, int]:
    """整题答对数、答卷数、行为通过项数、行为总项数。全局原始计数不用于任务宏平均。"""
    if arm not in ARMS:
        raise ValueError("未知实验组。")
    _groups(rows, "category")
    return _totals(rows, arm)


def _macro(groups, arm):
    # 用精确分数比较分母，避免等效的两组得分因浮点舍入产生极大的恢复率。
    totals = [_totals(group, arm) for group in groups]
    return {
        "sr": mean(Fraction(hits, n) for hits, n, _, _ in totals),
        "u": mean(Fraction(passed, total) for _, _, passed, total in totals),
    }


def _report(groups):
    scores = {arm: _macro(groups, arm) for arm in ARMS}
    result = {arm: {k: float(v) for k, v in values.items()} for arm, values in scores.items()}
    for metric, label in (("sr", "nsr"), ("u", "nu")):
        base = scores["plain"][metric]
        gap = scores["original"][metric] - base
        result[label] = float((scores["rebuilt"][metric] - base) / gap) if gap > 0 else None
    return result


def summarize(rows) -> dict:
    """先按任务等权汇总 SR 和 U，再归一化。原始组无提升的指标不报告恢复率。"""
    return _report(_groups(rows, "category").values())


def by_task(rows) -> dict[str, dict]:
    """每个任务单独计算三组分数与恢复率。"""
    return {name: _report([group]) for name, group in _groups(rows, "category").items()}


def point(rows) -> dict[str, float]:
    """中间版本仅需重建组的交付与行为判分。"""
    scores = _macro(_groups(rows, "category").values(), "rebuilt")
    return {key: float(value) for key, value in scores.items()}


def _sample_delta(rng, clusters):
    # 每次抽到一道题，就同时带入两组在该题上的全部重建轮次与评测重复。
    sample = rng.choices(clusters, k=len(clusters))
    hits, n, passed, total, base_hits, base_n, base_passed, base_total = map(sum, zip(*sample, strict=True))
    return hits / n - base_hits / base_n, passed / total - base_passed / base_total


def intervals(rows, seed=42) -> dict[str, list[float]]:
    """按任务分层、题目聚类的配对 bootstrap，估计重建组减无技能组的 95% 百分位区间。

    返回比例差，0.1 代表提高 10 个百分点。区间仅描述在现有任务和已训练版本下，
    重采样留出题带来的不确定性，不能反映更换任务或重新训练的全部波动。
    """
    if type(seed) is not int or seed < 0:
        raise ValueError("区间估计的种子应为非负整数。")
    rng = Random(seed)
    strata = []
    for _, task in sorted(_groups(rows, "category").items()):
        questions = _groups(task, "question")
        strata.append(
            [_totals(group, "rebuilt") + _totals(group, "plain") for _, group in sorted(questions.items())]
        )
    draws = {"sr": [], "u": []}
    for _ in range(BOOTSTRAP_SAMPLES):
        sr = utility = 0.0
        for clusters in strata:
            d_sr, d_u = _sample_delta(rng, clusters)
            sr += d_sr
            utility += d_u
        draws["sr"].append(sr / len(strata))
        draws["u"].append(utility / len(strata))
    result = {}
    for metric, values in draws.items():
        cuts = quantiles(values, n=40, method="inclusive")
        result[metric] = [cuts[0], cuts[-1]]
    return result

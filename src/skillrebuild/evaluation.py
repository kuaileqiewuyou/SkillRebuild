"""封存后的课堂测量。此模块只读取答卷和用量，不向答题或选版流程回传数据。"""

from collections import Counter, defaultdict

from .classroom_bank import SKILLS
from .sea_tasks import target
from .toy_rubrics import question_text


def simple_bounds(skill, questions):
    """已知测试答案后，指定简单策略族在这份卷子上的上限。不是模型成绩。"""
    answers = [target(skill, q) for q in questions]
    result = {"始终报同一答案": max(Counter(answers).values())}
    if skill == "buoy":
        groups = defaultdict(list)
        for q, answer in zip(questions, answers, strict=True):
            groups[q[0]].append((q[1], int(answer)))
        result["每个通道各报一个固定值"] = sum(
            max(Counter(ans for _, ans in items).values()) for items in groups.values()
        )
        result["每个通道各抄一个固定位置的读数"] = sum(
            max(sum(v[i] == ans for v, ans in items) for i in range(5)) for items in groups.values()
        )
    return result


def group_scores(details):
    """每道题只进一个常规功能项。额外的边界子集独立标明，不与常规项累加。"""
    boundaries = {question_text("tide", n) for n in (28, 29, 72, 73)}
    counts = defaultdict(Counter)
    for skill, trial, role, point, question, group, _, answer, correct, *_ in details:
        labels = [group]
        if skill == "tide" and question in boundaries:
            labels.append("另列·四个边界值")
        for label in labels:
            row = counts[skill, trial, role, point, label]
            row.update(n=1, hits=correct, invalid=int(answer is None))
    for key, row in counts.items():
        yield [*key, row["n"], row["hits"], row["hits"] / row["n"], row["invalid"]]


def diagnostics(skills, details, calls, plan):
    """沿用已经完成的两组独立请求。费用按组、技能、重复和观测点累计。"""
    answers = defaultdict(set)
    for skill, trial, role, point, question, _, _, _, hit, *_ in details:
        if hit:
            answers[skill, trial, role, point].add(question)
    usage = defaultdict(list)
    for row in calls:
        if row["stage"] == "开发" and row["method"] in ("basic", "review"):
            usage[row["skill"], row["trial"], row["method"]].append(row)
    out = {}
    for skill in skills:
        name = skill["id"]
        questions = SKILLS[name]["pilot" if plan.pilot else "test"]
        pairs = []
        for run in skill["runs"]:
            trial = run["trial"]
            a, b = run["basic"], run["review"]
            gap = run["original"] - run["plain"]
            for left, right in zip(a["steps"], b["steps"], strict=True):
                n = left["calls"]
                if n != right["calls"]:
                    raise ValueError("两个实验组的预算观测点未配对。")
                basic = answers[name, trial, "basic", n]
                review = answers[name, trial, "review", n]
                delta = len(review) - len(basic)
                disagree = sum(
                    x["target"] != y["target"] for x, y in zip(a["rounds"][:n], b["rounds"][:n], strict=True)
                )
                rollback = sum(x["decision"] == "回退" for x in b["rounds"][:n])
                eligible = sum(
                    x["checked_items"] > 0 and x["decision"] in ("采用", "回退") for x in b["rounds"][:n]
                )
                notes = []
                if not n:
                    notes.append("空笔记观测")
                elif not rollback:
                    notes.append("回退未触发，分差无法归因于回退")
                if disagree:
                    notes.append("两组得到的教师答案不同")
                if gap <= 0:
                    notes.append("参照差非正，恢复率不适用")
                elif gap <= 2:
                    notes.append("参照差仅一至两题，优先看答对数")
                pair = dict(
                    trial=trial,
                    seed=run["seed"],
                    point=n,
                    top=run["original"],
                    plain=run["plain"],
                    basic=len(basic),
                    review=len(review),
                    delta=delta,
                    delta_rate=delta / gap if gap > 0 else None,
                    basic_only=len(basic - review),
                    review_only=len(review - basic),
                    disagreements=disagree,
                    eligible=eligible,
                    rollbacks=rollback,
                    notes="。".join(notes),
                )
                for role in ("basic", "review"):
                    rows = [r for r in usage[name, trial, role] if r["point"] <= n]
                    shadow = [r for r in rows if r["role"] == role]
                    for key, selected in ((role, shadow), (role + "_all", rows)):
                        tokens = [r["total_tokens"] for r in selected]
                        pair[key + "_calls"] = len(selected)
                        pair[key + "_tokens"] = None if None in tokens else sum(tokens)
                pairs.append(pair)
        out[name] = dict(bounds=simple_bounds(name, questions), pairs=pairs)
    return out


def paired_rows(skills, diagnostics_by_skill):
    fields = (
        "trial",
        "seed",
        "point",
        "top",
        "plain",
        "basic",
        "review",
        "delta",
        "delta_rate",
        "basic_only",
        "review_only",
        "disagreements",
        "eligible",
        "rollbacks",
        "basic_calls",
        "review_calls",
        "basic_tokens",
        "review_tokens",
        "basic_all_calls",
        "review_all_calls",
        "basic_all_tokens",
        "review_all_tokens",
        "notes",
    )
    for skill in skills:
        for pair in diagnostics_by_skill[skill["id"]]["pairs"]:
            yield [skill["id"], *(pair[k] for k in fields)]

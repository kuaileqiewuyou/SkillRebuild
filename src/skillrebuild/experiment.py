"""离线对照实验：先封存全部状态，再让评分器读取留出题。"""

from dataclasses import dataclass
from random import Random

from langchain_core.runnables import RunnableLambda, RunnableParallel
from langsmith import tracing_context

from .sea_tasks import SKILLS, baseline, describe, target
from .shadow import Example, Shadow

TRIALS = 3
METHODS = ("逐轮更新", "历史复查")
BUDGET_MAX = 12


@dataclass(frozen=True)
class Snapshot:
    model: Shadow
    log: dict


def change_rule(model, sample, history, review):
    """记录旧题退化；只有历史复查组使用这个信息决定是否接受本轮修改。"""
    candidate, note = model.propose(sample)
    passed = [old for old in history if model.passes(old)]
    regression_count = sum(not candidate.passes(old) for old in passed)
    if candidate == model:
        decision = "保持"
    elif review and regression_count:
        decision = "撤回"
        candidate = model
        note += f" 这会使 {regression_count} 道已答对的旧题出错，保留上一版。"
    else:
        decision = "更新"
    return candidate, {
        "decision": decision,
        "note": note,
        "old_passes": len(passed),
        "regressed": 0 if decision == "撤回" else regression_count,
        "avoided": regression_count if decision == "撤回" else 0,
    }


def develop(skill, questions, review):
    """每轮只提交一道固定的虚构题目。两条分支互不读取对方的规则。"""
    model = Shadow(skill)
    history = []
    snapshots = [Snapshot(model, {"calls": 0, "rules": model.summary()})]
    target_agent = RunnableLambda(lambda q: target(skill, q), name="本地目标")
    for calls, question in enumerate(questions, 1):
        shadow_agent = RunnableLambda(
            lambda q: model.predict(q, baseline(skill, q)), name="本地影子"
        )
        pair = RunnableParallel(target=target_agent, shadow=shadow_agent).invoke(question)
        sample = Example(question, baseline(skill, question), pair["target"])
        model, update = change_rule(model, sample, history, review)
        history.append(sample)
        snapshots.append(Snapshot(model, {
            "calls": calls,
            "question": describe(skill, question),
            "target": sample.answer,
            "before": pair["shadow"],
            "after": model.predict(question, sample.default),
            "rules": model.summary(),
            **update,
        }))
    return snapshots


def relative_recovery(hits, default_hits, target_hits):
    gap = target_hits - default_hits
    return (hits - default_hits) / gap if gap > 0 else None


def score_run(snapshots, tests, default_hits):
    """留出题按原始技能的输出逐题判分。原始技能是本练习的答案源。"""
    steps = []
    first80 = None
    for snapshot in snapshots:
        answers = [snapshot.model.predict(ex.question, ex.default) for ex in tests]
        hits = sum(answer == ex.answer for answer, ex in zip(answers, tests))
        rate = relative_recovery(hits, default_hits, len(tests))
        steps.append({**snapshot.log, "hits": hits, "rate": rate, "answers": answers})
        if first80 is None and rate is not None and rate >= 0.8:
            first80 = snapshot.log["calls"]
    total_passes = sum(step.get("old_passes", 0) for step in steps)
    losses = sum(step.get("regressed", 0) for step in steps)
    return {
        "steps": steps,
        "first80": first80,
        "lost": losses,
        "checks": total_passes,
        "regression_rate": losses / total_passes if total_passes else None,
    }


def run_experiment(seed=42, budget=BUDGET_MAX):
    if not 1 <= budget <= BUDGET_MAX:
        raise ValueError(f"每组调用预算须在 1 至 {BUDGET_MAX} 之间")
    frozen = {}
    with tracing_context(enabled=False):
        for skill, config in SKILLS.items():
            dev = config["dev"]
            if len(set(dev)) < budget or len(set(dev)) != len(dev):
                raise ValueError(f"{skill} 开发题不足或存在重复")
            frozen[skill] = []
            for trial in range(TRIALS):
                order = list(dev)
                Random(seed + trial).shuffle(order)
                # 两组独立从空规则开始，用完全相同的题目与顺序。
                frozen[skill].append([
                    develop(skill, order[:budget], review=False),
                    develop(skill, order[:budget], review=True),
                ])

    skills = []
    for skill, config in SKILLS.items():
        holdout = config["test"]
        if not holdout or set(holdout).intersection(config["dev"]) or len(set(holdout)) != len(holdout):
            raise ValueError(f"{skill} 留出题为空、重复或与开发题重叠")
        tests = [Example(q, baseline(skill, q), target(skill, q)) for q in holdout]
        default_hits = sum(ex.default == ex.answer for ex in tests)
        trials = [
            [score_run(states, tests, default_hits) for states in pair]
            for pair in frozen[skill]
        ]
        skills.append({
            "id": skill,
            "title": config["title"],
            "description": config["description"],
            "base": default_hits,
            "total": len(tests),
            "tests": [
                {"question": describe(skill, ex.question), "target": ex.answer, "base": ex.default}
                for ex in tests
            ],
            "trials": trials,
        })
    return {
        "seed": seed, "budget": budget, "methods": METHODS, "trials": TRIALS,
        "development_calls": len(skills) * TRIALS * len(METHODS) * budget,
        "evaluation_calls": sum(skill["total"] for skill in skills),
        "skills": skills,
    }

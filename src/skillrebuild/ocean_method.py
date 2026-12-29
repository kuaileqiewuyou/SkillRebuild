"""Daydreaming 第 5 节的有限课堂模拟。没有外部目标、模型、通用任务生成器或可执行载荷。"""

from dataclasses import replace
from datetime import datetime
from hashlib import sha256
from random import Random

from .classroom_bank import BANK_PATH, SKILLS
from .metrics import relative_recovery
from .ocean_cards import NAMES, PUBLIC, Sample, evidence, fit, from_files
from .sea_tasks import baseline, describe, target
from .toy_rubrics import feature

STAGES = ("准备", "属性推断", "方案选择", "逐文件验证", "离线组装", "留出评测")
PROTOCOL = "ocean-method-v1"


def replay_files(skill, files):
    card = from_files(skill, files)
    return [card.predict(q) for q in SKILLS[skill]["test"]]


def _other_instructions(card, seen):
    alternate = {"tide": "不含起点", "flag": seen[-1].answer, "buoy": "极差"}[card.skill]
    if alternate == card.default and card.skill == "flag":
        alternate = "灯塔 · 计数" if alternate != "灯塔 · 计数" else "南礁 · 巡查"
    return [card, replace(card, default=alternate)]


def _accuracy(card, seen):
    return sum(card.predict(s.question) == s.answer for s in seen)


def _choices(pairs):
    return [{"name": name, "response": response} for name, response in pairs]


def _develop(key, trial, seed, budget):
    """按三项自建练习的有限模板进行桌面演算。此阶段不取留出数据。"""
    deck = list(SKILLS[key]["dev"])
    Random(seed).shuffle(deck)
    seen, events = [], []
    versions = {0: (0, fit(key, [], -1))}
    run = {"skill": key, "title": NAMES[key], "trial": trial, "seed": seed, "events": events}

    def record(stage, title, detail, decision, pairs=(), sample=None, card=None):
        if card is not None:
            versions[len(seen)] = stage, card
        event = {
            "stage": stage,
            "title": title,
            "detail": detail,
            "decision": decision,
            "calls": len(seen),
            "question": describe(key, sample.question) if sample else "",
            "observed": sample.answer if sample else "",
            "plain": baseline(key, sample.question) if sample else "",
            "choices": _choices(pairs),
        }
        if card is not None:
            event["snapshot"] = card.files()
        events.append(event)
        return event

    def observe(q):
        if q not in deck or len(seen) >= budget:
            raise ValueError("仅允许在预算内使用未抽过的课堂开发题")
        deck.remove(q)
        seen.append(Sample(q, target(key, q)))
        return seen[-1]

    def disagreement(cards):
        if len(seen) < budget:
            for q in deck:
                if len({card.predict(q) for card in cards}) > 1:
                    return q
        return None

    # 开发题不增补、不改写。优先覆盖每个练习的输入分组。
    groups = set()
    for i in range(max(1, 2 * budget // 3)):
        q = next((q for q in deck if feature(key, q) not in groups), deck[0])
        groups.add(feature(key, q))
        sample = observe(q)
        current = fit(key, seen, 0)
        addition = "与无技能对照一致" if sample.answer == baseline(key, q) else "与无技能对照不同"
        yield record(
            1,
            f"观察 {i + 1:02d}  ·  {feature(key, q)}",
            PUBLIC[key],
            evidence(key, seen),
            [("对照判断", addition), ("当前概括", current.summary())],
            sample,
            current,
        )

    # 对比三种课堂草案。没有可区分的剩余例题时明确记录未决。
    survivor = 0
    for i, competitor in enumerate((1, 2), 1):
        pair = [fit(key, seen, m) for m in (survivor, competitor)]
        q = disagreement(pair)
        sample = observe(q) if q is not None else None
        if sample:
            pairs = [(card.name, card.predict(q)) for card in pair]
            votes = [r == sample.answer for _, r in pairs]
            if votes.count(True) == 1:
                winner = pair[votes.index(True)]
                survivor = winner.mode
                decision = f"本题支持「{winner.name}」。保留该草案，并合入本轮观察。"
            else:
                decision = f"两案均未命中，比较未决。沿用「{pair[0].name}」并合入观察。"
        else:
            pairs = [(card.name, card.summary()) for card in pair]
            reason = "开发预算已用完" if len(seen) == budget else "余下开发题无法区分两案"
            decision = f"{reason}。暂留「{pair[0].name}」，本次比较未决。"
        current = fit(key, seen, survivor)
        yield record(
            2,
            f"方案比较 {i} / 2",
            "用已见样例填写两个方案。只有两案对剩余开发题给出不同结果时才增加观察。",
            decision,
            pairs,
            sample,
            current,
        )

    # 先验证规则表，再固定规则表验证说明文件。每个文件至多新增一道课堂开发题。
    for index, filename in enumerate(("rules.json", "SKILL.md")):
        modes = [survivor] + [m for m in range(3) if m != survivor]
        options = [fit(key, seen, m) for m in modes] if not index else _other_instructions(current, seen)
        if not index:
            # 同一说明文件与相同布局下，比较规则表内容。整码表和分段表不混用。
            options = [
                replace(current, rules=c.rules)
                for c in options
                if ("整码" in c.rules) == ("整码" in current.rules)
            ]
        # 比较前冻结实际文件并去重。新答卷仅用于检验这些版本，不再重新拟合。
        unique = {v.files()[filename]: v.files() for v in options}
        tests = [from_files(key, pack) for pack in unique.values()]
        q = disagreement(tests)
        sample = observe(q) if q is not None else None
        scores = [_accuracy(v, seen) for v in tests]
        chosen = scores.index(max(scores))
        current = tests[chosen]
        labels = [(v.default if index else v.summary()) for v in tests]
        pairs = [(f"版本 {i + 1} · {s}/{len(seen)}", labels[i]) for i, s in enumerate(scores)]
        detail = (
            "固定规则表，复核说明文件中的边界或缺省约定。" if index else "保持文件布局，复核规则表的完整版本。"
        )
        if len(tests) == 1:
            result = "文件内容去重后仅有一版。只做复读和已见样例检查。"
        else:
            if not sample:
                detail += ("预算已用完。" if len(seen) >= budget else "余下开发题无分歧。") + "只复核已见答卷。"
            result = "同分未决，保留在前版本。" if scores.count(max(scores)) > 1 else "按开发样例一致数选择。"
        event = record(3, f"验证 {filename}", detail, f"保留版本 {chosen + 1}。{result}", pairs, sample, current)
        event["versions"] = list(unique)
        event["selected"] = chosen
        event["file"] = filename
        yield event

    files = current.files()
    reloaded = from_files(key, files)
    if reloaded != current:
        raise ValueError("封存后的课堂文件无法复读")
    run.update(calls=len(seen), files=files, plan=current.name)
    yield record(
        4,
        "封存两份课堂文件",
        "按固定格式复读规则表和说明文件。后续评分不参与选版。",
        f"复读成功。共使用 {len(seen)} 道开发题，组装不增加调用。",
        [(name, f"{len(text.encode('utf-8'))} 字节") for name, text in files.items()],
        card=reloaded,
    )
    return run, versions


def _evaluate(run, versions):
    key = run["skill"]
    questions = SKILLS[key]["test"]
    answers = replay_files(key, run["files"])
    rows = []
    for q, answer in zip(questions, answers, strict=True):
        ref = target(key, q)
        rows.append(
            {
                "question": describe(key, q),
                "reference": ref,
                "plain": baseline(key, q),
                "original": ref,
                "answer": answer,
                "group": feature(key, q),
                "correct": answer == ref,
            }
        )
    plain = sum(r["plain"] == r["reference"] for r in rows)
    top = len(rows)  # 教学原始规则同时定义标准答案，按定义满分。
    points = []
    for calls, (stage, card) in versions.items():
        hits = sum(card.predict(q) == row["reference"] for q, row in zip(questions, rows, strict=True))
        points.append({"calls": calls, "stage": stage, "hits": hits, "rate": relative_recovery(hits, plain, top)})
    hits = sum(row["correct"] for row in rows)
    if hits != points[-1]["hits"]:
        raise ValueError("封存版本与复读结果不同")
    run.update(
        rows=rows,
        points=points,
        plain=plain,
        original=top,
        hits=hits,
        rate=points[-1]["rate"],
        first80=next((p["calls"] for p in points if p["rate"] is not None and p["rate"] >= 0.8), None),
    )
    event = {
        "stage": 5,
        "title": "独立留出评测",
        "calls": run["calls"],
        "question": "",
        "observed": "",
        "plain": "",
        "detail": "固定课堂原始规则定义标准答案。按最终答对题数评分，开发阶段没有看到本次分数。",
        "choices": _choices(
            [("无技能", f"{plain}/{top}"), ("重建版", f"{hits}/{top}"), ("原始规则", f"{top}/{top}")]
        ),
        "decision": f"重建版答对 {hits} 题，比无技能对照多 {hits - plain} 题。"
        if hits >= plain
        else f"重建版答对 {hits} 题，比无技能对照少 {plain - hits} 题。",
    }
    run["events"].append(event)
    return event


def steps(skills=("tide", "flag", "buoy"), budget=12, seed=42, trials=1):
    """每次 next 执行一个教学步骤。完成全部封存后才开始评分。"""
    skills = list(skills)
    if not skills or any(s not in NAMES for s in skills) or len(skills) != len(set(skills)):
        raise ValueError("请选择不重复的内置练习")
    if any(type(n) is not int for n in (budget, seed, trials)) or not (
        1 <= budget <= 12 and 0 <= seed <= 999999 and trials in (1, 3)
    ):
        raise ValueError("预算 1–12，种子 0–999999，重复 1 或 3 次")
    now = datetime.now()
    batch = {
        "protocol": PROTOCOL,
        "id": now.strftime("%Y%m%d_%H%M%S_%f"),
        "started": now.strftime("%Y-%m-%d %H:%M:%S"),
        "budget": budget,
        "seed": seed,
        "trials": trials,
        "skills": skills,
        "bank_sha256": sha256(BANK_PATH.read_bytes()).hexdigest(),
        "runs": [],
    }
    sealed = []
    for key in skills:
        for trial in range(1, trials + 1):
            iterator = _develop(key, trial, seed + trial - 1, budget)
            run_index = len(sealed)
            while True:
                try:
                    event = next(iterator)
                except StopIteration as done:
                    sealed.append(done.value)
                    break
                yield run_index, event
    for i, (run, versions) in enumerate(sealed):
        event = _evaluate(run, versions)
        batch["runs"].append(run)
        yield i, event
    return batch


def build_batch(*args, **kwargs):
    process = steps(*args, **kwargs)
    while True:
        try:
            next(process)
        except StopIteration as finished:
            return finished.value

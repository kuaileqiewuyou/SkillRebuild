"""对话中的成绩说明。只读已封存批次，不重新运行实验。"""

from statistics import mean

_GUIDE = "相对恢复率 =（重建答对数 − 无技能答对数）÷（原始答对数 − 无技能答对数）。"
_NO_GAP = "原始成绩没有超过无技能对照，无法计算相对恢复率。"


def _number(n):
    return f"{n:.2f}".rstrip("0").rstrip(".")


def _percent(rate):
    return f"{_number(rate * 100)}%" if rate is not None else "不适用"


def _name(run):
    return f"{run['title']}第 {run['trial']} 次"


def _summary(runs):
    groups = {}
    for run in runs:
        groups.setdefault(run["skill"], []).append(run)
    lines = []
    scores = {}
    for group in groups.values():
        first = group[0]
        hits = [r["hits"] for r in group]
        rates = [r["rate"] for r in group if r["rate"] is not None]
        total = len(first["rows"])
        title = first["title"]
        scores[title] = mean(hits) / total
        if len(group) == 1:
            delta = first["hits"] - first["plain"]
            gain = (
                f"比无技能对照{'多' if delta > 0 else '少'}答对 {abs(delta)} 题" if delta else "与无技能对照持平"
            )
            lines.append(
                f"{_name(first)}答对了 {hits[0]}/{total} 题，{gain}。相对恢复率为 {_percent(first['rate'])}。"
            )
        else:
            spread = f"{min(hits)}–{max(hits)} 题" if min(hits) != max(hits) else "每次相同"
            rate = _percent(mean(rates)) if rates else "不适用"
            if 0 < len(rates) < len(group):
                rate += f"（{len(rates)} 次有效）"
            lines.append(
                f"{title} {len(hits)} 次平均答对 {_number(mean(hits))}/{total}（{spread}），平均相对恢复率{rate}。"
            )
    if len(groups) > 1:
        best = max(scores.values())
        winners = [name for name, score in scores.items() if score == best]
        if len(winners) == len(scores):
            lines.insert(0, f"各项的平均答对率相同，均为 {_percent(best)}。")
        else:
            lines.insert(0, f"{'和'.join(winners)}的平均答对率最高，达到 {_percent(best)}。")
    if len(groups) < len(runs):
        lines.append("同一技能各次复用同一套留出题，按次取平均。")
    return "\n".join(lines)


def _mistakes(runs):
    counts = {}
    examples = {}
    for run in runs:
        for row in run["rows"]:
            if not row["correct"]:
                name = run["title"]
                counts[name] = counts.get(name, 0) + 1
                examples.setdefault(name, {}).setdefault(row["question"], (run, row))
    if not counts:
        return "这次选中的留出题全部答对了。" if len(runs) > 1 else f"{_name(runs[0])}的留出题全部答对了。"
    if len(runs) == 1:
        lead = f"{_name(runs[0])}共错 {sum(counts.values())} 题。"
    else:
        detail = "、".join(f"{title} {count} 次" for title, count in counts.items())
        lead = f"留出题共答错 {sum(counts.values())} 次，其中{detail}。"
    # 每个有错题的技能先展示一例，重复题只展示第一次出错的试次。
    lines = [lead]
    for group in examples.values():
        for run, row in list(group.values())[: 1 if len(examples) > 1 else 3]:
            source = f"{_name(run)}，" if len(runs) > 1 else ""
            lines.append(
                f"{source}{row['question']}，答了「{row['answer']}」，正确答案是「{row['reference']}」。"
            )
    return "\n".join(lines)


def _process(runs):
    calls = sum(r["calls"] for r in runs)
    events = [e for run in runs for e in run["events"]]
    comparisons = sum(e["stage"] == 2 for e in events)
    checks = sum(e["stage"] == 3 for e in events)
    unresolved = sum("未决" in e["decision"] for e in events)
    if len(runs) == 1:
        run = runs[0]
        result = f"{_name(run)}保留了「{run['plan']}」方案。" if run.get("plan") else f"{_name(run)}已完成。"
    else:
        result = f"已完成 {len(runs)} 次本地实验。"
    return (
        f"{result}共用 {calls} 次本地开发调用。\n"
        f"从答卷归纳属性后，比较了 {comparisons} 轮方案，复核了 {checks} 份文件。"
        f"其中 {unresolved} 次比较未决。文件全部封存后才评测留出题。"
    )


def _files(runs):
    count = sum(len(r["files"]) for r in runs)
    label = _name(runs[0]) if len(runs) == 1 else f"{len(runs)} 次实验"
    return f"{label}共封存了 {count} 份文件。每次的 SKILL.md 记录使用说明，rules.json 保存规则表。"


def _guide(runs):
    run = runs[0]
    if run["original"] <= run["plain"]:
        return f"{_GUIDE}\n{_name(run)}的{_NO_GAP}"
    return (
        f"{_GUIDE}\n以{_name(run)}为例，"
        f"（{run['hits']} − {run['plain']}）÷（{run['original']} − {run['plain']}）"
        f"= {_percent(run['rate'])}。这里按整题计分，不能与论文的行为效用恢复率直接比较。"
    )


_ANSWERS = {"summary": _summary, "mistakes": _mistakes, "process": _process, "files": _files, "guide": _guide}


def answer(batch, kind: str, skill=None, trial=None) -> str:
    """支持按技能和试次查看一个批次；重复试次使用同一套留出题。"""
    runs = (batch or {}).get("runs", [])
    if not runs:
        if kind == "guide":
            return _GUIDE + "需要原始成绩高于无技能对照。运行一次实验就能看到具体计算。"
        return "还没有可查看的结果。可以先试试「跑一次潮位分区」。"
    if skill not in (None, "all"):
        selected = [r for r in runs if r["skill"] == skill]
        if not selected:
            titles = "、".join(dict.fromkeys(r["title"] for r in runs))
            return f"这个批次没有该技能的记录。可查看{titles}。"
        runs = selected
    if trial is not None:
        selected = [r for r in runs if r["trial"] == trial]
        if not selected:
            available = "、".join(str(i) for i in sorted({r["trial"] for r in runs}))
            return f"没有第 {trial} 次的记录。可查看第 {available} 次。"
        runs = selected
    if kind not in _ANSWERS:
        return "可以查看成绩、错题、过程、文件，或询问恢复率怎么算。"
    return _ANSWERS[kind](runs)

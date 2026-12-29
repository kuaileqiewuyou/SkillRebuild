"""自建海洋练习的有限个手写假设。所有文件均为数据，没有脚本或模型入口。"""

import json
from dataclasses import dataclass
from typing import NamedTuple

from .sea_tasks import baseline
from .shadow import OPERATIONS

# 每个学科的模板仅在开发样例未约束的部分有分歧。
PLANS = {
    "tide": ("区间中点", "中位区较宽", "中位区较窄"),
    "flag": ("分段查表", "整码查表", "沿用首例"),
    "buoy": ("缺省中位数", "缺省最小值", "缺省最大值"),
}
NAMES = {"tide": "潮位分区", "flag": "旗语译码", "buoy": "浮标统计"}
PUBLIC = {
    "tide": "假定三个等级随整数读数递增。用已观察的低、中、高位约束两个分界。",
    "flag": "假定地点与作业可拆分，另保留按整条旗语记忆的解释。",
    "buoy": "逐通道检查中位数、最小值、最大值、极差四种预设统计量。",
}


class Sample(NamedTuple):
    question: object
    answer: str


def _ranges(samples):
    lows = [q for q, a in samples if a == "低位"]
    mids = [q for q, a in samples if a == "中位"]
    highs = [q for q, a in samples if a == "高位"]
    # 在 0..99 上枚举可行分界的两个整数区间。无证据时允许缺省中位。
    low = (max(lows, default=-1) + 1, min(mids + highs, default=100))
    high = (max(mids + lows, default=-1) + 1, min(highs, default=100))
    return low, high


def _partitions(samples, plan):
    (a, b), (c, d) = _ranges(samples)
    first, second = ((a + b) // 2, (c + d + 1) // 2)
    if plan == 1:
        first, second = a, d
    elif plan == 2:
        first, second = b, c
        if first > second:
            first = second = (b + c) // 2
    return {"中位起点": first, "高位起点": second}


def _symbols(samples, plan):
    if plan == 1:
        return {"整码": dict(samples)}
    places, actions = {}, {}
    for (letter, digit), answer in samples:
        places[letter], actions[digit] = answer.split(" · ")
    return {"地点": places, "作业": actions}


def _operators(samples, plan):
    result = {}
    for code in "ABCD":
        group = [(xs, ans) for (ch, xs), ans in samples if ch == code]
        if group:
            options = [name for name, op in OPERATIONS.items() if all(str(op(xs)) == ans for xs, ans in group)]
            if options:
                result[code] = options[plan % len(options)]
    return {"通道": result}


@dataclass(frozen=True)
class Card:
    skill: str
    mode: int
    rules: dict
    default: str

    @property
    def name(self):
        return "无技能" if self.mode < 0 else PLANS[self.skill][self.mode]

    def predict(self, question):
        if self.mode < 0:
            return baseline(self.skill, question)
        r = self.rules
        if self.skill == "tide":
            offset = int(self.default == "不含起点")
            if question < r["中位起点"] + offset:
                return "低位"
            return "高位" if question >= r["高位起点"] + offset else "中位"
        if self.skill == "flag":
            if "整码" in r:
                return r["整码"].get(question, self.default)
            place, job = self.default.split(" · ")
            return r["地点"].get(question[0], place) + " · " + r["作业"].get(question[1], job)
        channel, values = question
        return str(OPERATIONS[r["通道"].get(channel, self.default)](values))

    def summary(self):
        if self.mode < 0:
            return "使用无技能对照。"
        r = self.rules
        if self.skill == "tide":
            return f"中位从 {r['中位起点']} 开始，高位从 {r['高位起点']} 开始"
        if self.skill == "flag":
            if "整码" in r:
                return f"记住 {len(r['整码'])} 个完整旗语"
            return f"地点 {len(r['地点'])}/6，作业 {len(r['作业'])}/6"
        return "、".join(f"{ch} {op}" for ch, op in r["通道"].items()) or "通道尚未观察"

    def files(self):
        data = json.dumps(
            {"课程": self.skill, "方案": self.mode, "规则": self.rules},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        header = (
            f"---\nname: ocean-{self.skill}\ndescription: 自建海洋课堂的{NAMES[self.skill]}练习\n---\n\n"
            f"# {NAMES[self.skill]}\n\n本地课堂练习 · {self.name}\n\n"
        )
        task = {
            "tide": "依次比较高位和中位起点。超过起点则归入相应等级，否则归低位。相等时按下文的边界约定处理。",
            "flag": "按整码查询，缺失时用默认答复。"
            if self.mode == 1
            else "按首字母查地点、末位查作业。缺项沿用默认答复的对应部分，用间隔号拼接。",
            "buoy": "按通道选择统计量，对五个读数计算结果。未列出的通道使用默认统计量。",
        }[self.skill]
        key = "边界约定" if self.skill == "tide" else "默认值"
        return {
            "rules.json": data + "\n",
            "SKILL.md": header + "读取同目录的 rules.json。" + task + "\n\n" + key + " " + self.default + "\n",
        }


def from_files(skill, files):
    """只解释本练习生成的静态数据，不执行正文。"""
    data = json.loads(files["rules.json"])
    mode = data["方案"]
    if skill not in NAMES or data["课程"] != skill or type(mode) is not int or mode not in range(3):
        raise ValueError("课堂规则与技能不匹配")
    key = "边界约定" if skill == "tide" else "默认值"
    default = files["SKILL.md"].rstrip().split("\n" + key + " ")[-1]
    card = Card(skill, mode, data["规则"], default)
    if files != card.files() or not default:
        raise ValueError("课堂文件格式无效或版本不一致")
    return card


def fit(skill, samples, mode):
    if mode < 0:
        return Card(skill, -1, {}, "")
    if skill == "tide":
        return Card(skill, mode, _partitions(samples, mode), "含起点")
    if skill == "flag":
        fallback = samples[0].answer if mode == 2 and samples else baseline("flag", "A1")
        return Card(skill, mode, _symbols(samples, mode), fallback)
    return Card(skill, mode, _operators(samples, mode), ("中位数", "最小值", "最大值")[mode])


def evidence(skill, samples):
    if skill == "tide":
        (a, b), (c, d) = _ranges(samples)
        return f"中位起点可在 {a}–{b}，高位起点可在 {c}–{d}。仍须满足前者不高于后者。"
    if skill == "flag":
        letter, digit = samples[-1].question
        place, job = samples[-1].answer.split(" · ")
        return f"本例支持 {letter} 对应{place}、{digit} 对应{job}。分段解释还需用其他组合核对。"
    code = samples[-1].question[0]
    names = [key for key, op in OPERATIONS.items() if all(str(op(v)) == a for (c, v), a in samples if c == code)]
    return f"通道 {code} 的已见答卷符合{'、'.join(names) or '预设之外的统计方式'}。"

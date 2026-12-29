"""本地演示用的虚构海洋题库。分区标准、旗语与浮标读数均为模拟数据。"""

import json

from .paths import DATASETS


def load_bank(path):
    """还原可哈希的题目，供题目去重和开发集、留出集隔离检查使用。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    for skill, task in data["skills"].items():
        for partition in ("dev", "test"):
            questions = task[partition]
            if skill == "buoy":
                questions = ((channel, tuple(values)) for channel, values in questions)
            task[partition] = tuple(questions)
    return data["skills"], data["sites"], data["actions"]


SKILLS, _SITES, _ACTIONS = load_bank(DATASETS / "sea_tasks.json")


def describe(skill: str, question) -> str:
    """把题目转换成展示文本。"""
    if skill == "tide":
        return f"潮位读数 {question}"
    if skill == "flag":
        return f"旗语 {question}"
    if skill == "buoy":
        channel, readings = question
        return f"通道 {channel} ｜ " + "、".join(map(str, readings))
    raise ValueError(f"未知技能 {skill}")


def target(skill: str, question) -> str:
    """原始技能的本地参考输出。"""
    if skill == "tide":
        if question < 29:
            return "低位"
        return "中位" if question < 73 else "高位"
    if skill == "flag":
        letter, digit = question
        return f"{_SITES[letter]} · {_ACTIONS[digit]}"
    if skill == "buoy":
        channel, readings = question
        values = sorted(readings)
        return str({
            "A": values[0],
            "B": values[-1],
            "C": values[2],
            "D": values[-1] - values[0],
        }[channel])
    raise ValueError(f"未知技能 {skill}")


def baseline(skill: str, question) -> str:
    """无专用规则时的固定对照。"""
    if skill == "tide":
        return "中位"
    if skill == "flag":
        return "东湾 · 采样"
    if skill == "buoy":
        return str(sorted(question[1])[2])
    raise ValueError(f"未知技能 {skill}")

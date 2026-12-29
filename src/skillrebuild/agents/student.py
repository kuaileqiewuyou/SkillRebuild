"""有各自短期答题记录与持久笔记的两个独立学员实例。"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field

from ..classroom_bank import SKILLS
from ..toy_rubrics import choices, question_text
from .notes import Draft


@dataclass(slots=True)
class ShadowAgent:
    skill: str
    answer: Callable = field(repr=False)
    write: Callable = field(repr=False)
    note: str = field(default="", init=False)
    examples: list = field(default_factory=list, init=False)
    snapshots: dict = field(default_factory=lambda: {0: ""}, init=False)
    _candidate: Draft | None = field(default=None, init=False)

    def attempt(self, questions):
        if not questions or any(q not in SKILLS[self.skill]["dev"] for q in questions):
            raise ValueError("学员只能用本练习的开发题学习。")
        return self.answer(questions, self.note, "保留版复测")

    def learn(self, question, teacher_choice, own_choice, *, correction=()):
        if self._candidate is not None:
            raise ValueError("请先结束上一轮。")
        if question not in SKILLS[self.skill]["dev"]:
            raise ValueError("开发阶段不接收留出题。")
        options = choices(self.skill, question)
        if teacher_choice not in options or (own_choice is not None and own_choice not in options):
            raise ValueError("课堂反馈必须是本题允许的选项或整数。")
        # 订正仅可引用本组已做的旧例题和课堂错因。禁止导入任意文本。
        lesson = {"练习": SKILLS[self.skill]["title"], "当前笔记": self.note, "已学例题": self.examples}
        if correction:
            permitted = {
                "tide": {"潮位等级偏高", "潮位等级偏低"},
                "flag": {"地点错误", "作业错误", "地点与作业均错误"},
                "buoy": {"统计值偏大", "统计值偏小"},
            }
            if any(
                type(i) is not int or not 1 <= i <= len(self.examples) or reason not in permitted[self.skill]
                for i, reason in correction
            ):
                raise ValueError("只可订正已做过的本组课堂例题。")
            lesson["上轮回退后需订正的旧例题"] = [
                {"例题序号": i, "错误类型": reason} for i, reason in correction
            ]
        self.examples.append(
            {
                "题面": question_text(self.skill, question),
                "教师作答": teacher_choice,
                "我的作答": own_choice,
            }
        )
        self._candidate = self.write(json.dumps(lesson, ensure_ascii=False, separators=(",", ":")))
        return self._candidate

    def rehearse(self, questions):
        if not self._candidate or self._candidate.error:
            raise ValueError("本轮没有有效候选。")
        if any(q not in SKILLS[self.skill]["dev"] for q in questions):
            raise ValueError("开发阶段不接收留出题。")
        return self.answer(questions, self._candidate.skill, "候选复核")

    def finish(self, accepted, point, checkpoint):
        if not self._candidate:
            raise ValueError("缺少本轮撰写结果。")
        if accepted:
            if self._candidate.error or not self._candidate.skill:
                raise ValueError("不能采用无效候选。")
            self.note = self._candidate.skill
        if checkpoint:
            self.snapshots[point] = self.note
        self._candidate = None

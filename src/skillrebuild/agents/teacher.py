"""原始技能角色只接收课堂题目。它不持有学员的笔记或答卷。"""

from dataclasses import dataclass, field
from typing import Callable

from ..toy_rubrics import manual


@dataclass(frozen=True, slots=True)
class TargetAgent:
    skill: str
    answer: Callable = field(repr=False)
    _lesson: str = field(init=False, repr=False)

    def __post_init__(self):
        object.__setattr__(self, "_lesson", manual(self.skill))

    def respond(self, questions, purpose):
        # 答卷为固定选项的文本，服务元数据、教师讲义和内部状态均不传给学员。
        return self.answer(questions, self._lesson, purpose)

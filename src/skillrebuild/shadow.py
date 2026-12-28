"""三个固定练习的影子规则。这里只接收题目、默认答案和已观察到的结果。"""

from dataclasses import dataclass, field, replace
from statistics import median

Question = int | str | tuple[str, tuple[int, ...]]


def spread(values):
    return max(values) - min(values)


OPERATIONS = {"中位数": median, "最小值": min, "最大值": max, "极差": spread}


@dataclass(frozen=True)
class Example:
    question: Question
    default: str
    answer: str


@dataclass(frozen=True)
class Shadow:
    skill: str
    rules: dict[str, int | str] = field(default_factory=dict)

    def predict(self, question, default):
        if self.skill == "tide":
            if not self.rules:
                return default
            # 每个已出现的类别只有一个代表值。等距时固定选较小的代表值。
            return min(
                self.rules,
                key=lambda label: (abs(question - self.rules[label]), self.rules[label]),
            )
        if self.skill == "flag":
            place, action = default.split(" · ")
            return " · ".join((
                self.rules.get(question[0], place),
                self.rules.get(question[1], action),
            ))
        if self.skill == "buoy":
            channel, values = question
            if channel not in self.rules:
                return default
            return str(OPERATIONS[self.rules[channel]](values))
        raise ValueError(f"未知练习 {self.skill}")

    def propose(self, sample):
        """只对题库中三种玩具题的有限规则做更新，已有快照不参与原地修改。"""
        q, answer = sample.question, sample.answer
        revised = self.rules.copy()
        if self.skill == "tide":
            revised[answer] = q
            note = f"将 {q} 作为“{answer}”的代表值，按最近的代表值分区。"
        elif self.skill == "flag":
            place, action = answer.split(" · ")
            revised[q[0]] = place
            revised[q[1]] = action
            note = f"记录两段旗语的含义，{q[0]} 对应{place}，{q[1]} 对应{action}。"
        elif self.skill == "buoy":
            if self.predict(q, sample.default) == answer:
                return self, "当前统计方式已经答对本题。"
            channel, values = q
            matches = [name for name, op in OPERATIONS.items() if str(op(values)) == answer]
            if not matches:
                return self, "四种预设统计方式都无法解释本题。"
            revised[channel] = matches[0]
            note = f"{channel} 通道尝试使用{matches[0]}。"
            if len(matches) > 1:
                note += f"本题有 {len(matches)} 种算法符合，按固定顺序选择。"
        else:
            raise ValueError(f"未知练习 {self.skill}")
        if revised == self.rules:
            return self, "本次观察与已有规则一致。"
        return replace(self, rules=revised), note

    def passes(self, example):
        return self.predict(example.question, example.default) == example.answer

    def summary(self):
        if not self.rules:
            return "尚未更新，使用默认答案。"
        if self.skill == "tide":
            pairs = sorted(self.rules.items(), key=lambda item: item[1])
            return "最近代表值：" + "，".join(f"{label} {v}" for label, v in pairs)
        pairs = sorted(self.rules.items(), key=lambda item: (item[0].isdigit(), item[0]))
        return "，".join(f"{key} → {value}" for key, value in pairs)

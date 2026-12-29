"""模型课堂独立题库。旧版规则演示仍从原始题库取题。"""

from .paths import DATASETS
from .sea_tasks import load_bank, target

BANK_PATH = DATASETS / "classroom_v3.json"
SKILLS, _sites, _actions = load_bank(BANK_PATH)
# 调试报告可以反复查看和修改配置，绝不展示正式留出题。
SKILLS["tide"]["pilot"] = (4, 20, 37, 62, 83, 94)


def validate_bank(skills):
    """启动时检查固定题库，含同一批浮标读数的重新排序。"""
    if tuple(skills) != ("tide", "flag", "buoy"):
        raise ValueError("课堂只支持三项内置练习。")
    for name, task in skills.items():
        dev, test = task["dev"], task["test"]
        if (len(dev), len(test)) != (12, 24):
            raise ValueError(f"{name} 的开发题和留出题数量异常。")
        questions = dev + test
        if name == "tide":
            questions += task["pilot"]
            if any(type(q) is not int or not 0 <= q <= 99 for q in questions):
                raise ValueError("潮位读数须为 0 至 99 的整数。")
        if name == "buoy":
            if any(
                c not in ("A", "B", "C", "D")
                or len(v) != 5
                or any(type(x) is not int or not 1 <= x <= 99 for x in v)
                or len(set(v)) != 5
                for c, v in questions
            ):
                raise ValueError("浮标题须含合法通道和五个互异的正整数读数。")
            questions = [tuple(sorted(v)) for _, v in questions]
        if len(set(questions)) != len(questions):
            raise ValueError(f"{name} 发现重复题或跨集合近似改写。")
        if name == "flag":
            if set(questions) != {a + b for a in "ABCDEF" for b in "123456"}:
                raise ValueError("旗语题应恰好覆盖全部 36 个组合。")
            if any(target(name, q) != f"{_sites[q[0]]} · {_actions[q[1]]}" for q in questions):
                raise ValueError("旗语表与独立评分规则不一致。")


validate_bank(SKILLS)

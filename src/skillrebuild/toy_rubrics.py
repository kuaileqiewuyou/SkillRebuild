"""海洋课堂固定选择题。说明卡用于答题，功能项和错误标签仅用于记录。"""

from .sea_tasks import SKILLS, _ACTIONS, _SITES
from .shadow import OPERATIONS, Question, Shadow


_BANDS = ("低位", "中位", "高位")
# 地点和作业为公开候选词，不按原卡的旗语编码排列。所有旗语题共用同一份清单。
_PLACES = ("北港", "灯塔", "东湾", "南礁", "沙洲", "西堤")
_WORK = ("采样", "测温", "计数", "记录", "拍照", "巡查")
_FLAG_OPTIONS = tuple(
    f"{place} · {action}"
    for place in _PLACES
    for action in _WORK
)


def _index(skill: str, q: Question) -> int:
    """仅接受题库原有输入。开发题不需要访问留出题。"""
    if skill not in SKILLS:
        raise ValueError("未知练习")
    for split in ("dev", "test"):
        items = SKILLS[skill][split]
        if q in items:
            return items.index(q)
    raise ValueError("题目不在固定练习中")


def choices(skill: str, q: Question) -> tuple[str, ...]:
    """返回稳定、不依赖标准答案排列的选项。"""
    _index(skill, q)
    if skill == "tide":
        return _BANDS
    if skill == "flag":
        return _FLAG_OPTIONS
    values = {op(q[1]) for op in OPERATIONS.values()}
    return tuple(str(value) for value in sorted(values))


def question_text(skill: str, q: Question) -> str:
    """同一输入始终对应同一种措辞，不在两个集合之间复制改写题。"""
    i = _index(skill, q)
    if skill == "tide":
        return (
            f"测站的潮位读数为 {q}，应归入哪个区间？",
            f"潮位记录单上填了 {q}，请选择相应的潮位等级。",
            f"仪表显示潮位为 {q}。本次观测应标记为哪个等级？",
        )[i % 3]
    if skill == "flag":
        return (
            f"值班员收到旗语 {q}，应去哪里执行哪项作业？",
            f"请把信号 {q} 译成作业地点与作业内容。",
            f"巡测船升起了 {q} 这组信号旗。它指定了哪个地点和哪项任务？",
        )[(i + i // 6) % 3]
    channel, readings = q
    values = "、".join(map(str, readings))
    return (
        f"浮标 {channel} 通道依次读出 {values}。该通道应上报哪个统计值？",
        f"通道 {channel} 的五次测量结果为 {values}，请选择应填入报表的数值。",
        f"一组浮标读数为 {values}，来自 {channel} 通道。汇总时应记录哪个数值？",
    )[i % 3]


def manual(skill: str) -> str:
    """原始技能组使用的完整课堂说明卡。"""
    if skill == "tide":
        return "潮位读数小于 29 为低位，大于等于 29 且小于 73 为中位，大于等于 73 为高位。"
    if skill == "flag":
        sites = "，".join(f"{k} 表示{v}" for k, v in _SITES.items())
        actions = "，".join(f"{k} 表示{v}" for k, v in _ACTIONS.items())
        return f"首字母指定地点，{sites}。末位数字指定作业，{actions}。"
    if skill == "buoy":
        return (
            "对本题的五个读数，A 通道报最小值，B 通道报最大值，"
            "C 通道报中位数（从小到大排序后的第三个数），D 通道报极差（最大值减最小值）。"
        )
    raise ValueError("未知练习")


def learner_card(model: Shadow) -> str:
    """仅将当前有限规则写成说明卡，不读取原卡和题目答案。"""
    rules = model.rules
    if not rules:
        return ""
    if model.skill == "tide":
        if any(label not in _BANDS or type(v) is not int or not 0 <= v <= 99
               for label, v in rules.items()):
            raise ValueError("无效的潮位代表值")
        pairs = sorted(rules.items(), key=lambda pair: pair[1])
        points = "，".join(f"{label}代表值为 {v}" for label, v in pairs)
        return (
            f"当前记录中，{points}。将读数与各代表值相减并取绝对值，"
            "选差值最小的代表值对应的等级。差值相等时选代表值较小的等级。"
        )
    if model.skill == "flag":
        if any(not isinstance(k, str) or len(k) != 1 or k not in "ABCDEF123456"
               for k in rules):
            raise ValueError("无效的旗语编码")
        for k, v in rules.items():
            options = _WORK if k.isdigit() else _PLACES
            if v not in options:
                raise ValueError("无效的旗语含义")
        keys = sorted(rules, key=lambda k: (k.isdigit(), k))
        pairs = "，".join(f"{k} 表示{rules[k]}" for k in keys)
        return (
            f"首字母表示地点，末位数字表示作业。当前记录中，{pairs}。"
            "未记录的地点默认选东湾，未记录的作业默认选采样。"
        )
    if model.skill == "buoy":
        if any(k not in ("A", "B", "C", "D") or op not in OPERATIONS
               for k, op in rules.items()):
            raise ValueError("无效的通道统计方式")
        pairs = "，".join(f"{k} 通道报{rules[k]}" for k in sorted(rules))
        return f"对五次读数，{pairs}。未记录的通道默认报中位数。"
    raise ValueError("未知练习")


def feature(skill: str, q: Question) -> str:
    """只按输入属性分组。潮位用等宽区间，与判级阈值无关。"""
    _index(skill, q)
    if skill == "tide":
        start = (q // 25) * 25
        return f"读数 {start}–{start + 24}"
    if skill == "flag":
        return f"首字母 {q[0]} 的旗语"
    return f"通道 {q[0]} 的统计"


def failure(skill: str, q: Question, observed: str | None, expected: str) -> str:
    """对解码后的选项文本做归类，不要求传入任何原始模型文本。"""
    if observed not in choices(skill, q):
        return "输出格式错误"
    if observed == expected:
        return ""
    if skill == "tide":
        return "潮位等级偏高" if _BANDS.index(observed) > _BANDS.index(expected) else "潮位等级偏低"
    if skill == "flag":
        site, action = observed.split(" · ")
        correct_site, correct_action = expected.split(" · ")
        if site == correct_site:
            return "作业错误"
        if action == correct_action:
            return "地点错误"
        return "地点与作业均错误"
    return "统计值偏大" if int(observed) > int(expected) else "统计值偏小"

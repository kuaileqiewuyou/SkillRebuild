"""海洋课堂固定选择题。说明卡用于答题，功能项和错误标签仅用于记录。"""

from .paths import DATASETS
from .sea_tasks import SKILLS


Question = int | str | tuple[str, tuple[int, ...]]
_TEACHER_FILES = {
    "tide": "teacher/tide/SKILL.md",
    "flag": "teacher/flag/SKILL.md",
    "buoy": "teacher/buoy/SKILL.md",
}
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
    # 四个备选数值对所有通道相同，不使用通道编码决定答案。
    readings = sorted(q[1])
    values = {readings[0], readings[-1], readings[2], readings[-1] - readings[0]}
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
    """只向目标角色提供对应课堂素材的正文，元数据不参与答题。"""
    if skill not in _TEACHER_FILES:
        raise ValueError("未知练习")
    try:
        path = DATASETS.resolve() / _TEACHER_FILES[skill]
        if path.resolve() != path:
            raise ValueError("教学材料路径不可重定向")
        source = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"无法读取 {skill} 教学材料，请检查 SKILL.md。") from exc
    meta, _, body = source.partition("\n---\n")
    if not meta.startswith("---\n") or f"name: {skill}" not in meta.splitlines() or not body.strip():
        raise ValueError(f"{skill} 教学材料的元数据或正文无效。")
    return body.strip()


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

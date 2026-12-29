"""三套自建文本任务。公开题面只含输入和答卷格式，评分依据独立于模型与 Skill 文本。"""

import json
from itertools import product
from random import Random

TASKS = {"clean": "数据清洗", "report": "实验报告生成", "table": "表格数据分析"}

# 只公开作答接口。三组使用相同题面、字段定义和评分尺度。
_BRIEFS = {
    "clean": "清洗一条仓库登记记录，规范货号、库位和登记数量，并标记处理状态。"
    "字段为「货号」「库位」「数量」「状态」，数量为整数，其余为字符串。",
    "report": "根据批次、项目、测试件数、通过件数和备注生成实验简报。"
    "字段为「标题」「摘要」「结论」「建议」，均为字符串。",
    "table": "分析由四行订单组成的表格，计算东、西两区净量及总量，指出领先地区。"
    "字段为「东区净量」「西区净量」「合计」「领先」，前三项为整数，最后一项为字符串。",
}


def public_brief(key: str) -> str:
    """各模型共用的任务说明，不含操作规则或示范答案。"""
    if key not in TASKS:
        raise ValueError("未知任务")
    return _BRIEFS[key] + "只返回含上述四个字段的 JSON 对象，不附解释或代码块。"


def _inventory():
    # 留出题的货号、登记值与库位组合均未出现在开发集中。
    dev = []
    quantities = (
        "",
        "NA",
        "—",
        "-2",
        "-1件",
        "0",
        "1件",
        "3",
        "9件",
        "12",
        "21件",
        "37",
        "49件",
        "50",
        "51件",
        "72",
    )
    for i, (location, count, prefix) in enumerate(product(("东库", "西库", "北库"), quantities, "ab")):
        dev.append((f" {prefix}-{i + 1:02d} ", location, count))
    test = [
        (" c-02 ", "北库", ""),
        (" d-17 ", "西库", "-3件"),
        (" e-08 ", "东库", "0件"),
        (" f-23 ", "西库", "14件"),
        (" g-31 ", "北库", "50件"),
        (" h-16 ", "东库", "65"),
    ]
    return [
        [{"货号": item, "库位": area, "登记数量": count} for item, area, count in rows] for rows in (dev, test)
    ]


def _experiments():
    dev = []
    for i, (item, total, profile) in enumerate(product(("耐磨", "冲击", "承重", "耐热"), (4, 6, 8), range(8))):
        dev.append((f"P{i + 1:02d}", item, total, total - profile % 4, "无" if profile < 4 else "设备异常"))
    test = [
        ("R09", "耐磨", 5, 5, "无"),
        ("R14", "冲击", 7, 6, "无"),
        ("R26", "承重", 5, 3, "无"),
        ("R38", "耐热", 9, 6, "无"),
        ("R51", "耐磨", 7, 7, "设备异常"),
        ("R67", "冲击", 9, 8, "设备异常"),
    ]
    return [
        [
            {"批次": batch, "项目": item, "测试件数": total, "通过件数": passed, "备注": note}
            for batch, item, total, passed, note in rows
        ]
        for rows in (dev, test)
    ]


def _orders():
    patterns = (
        ("退回", "售出"),
        ("售出", "退回"),
        ("退回", "取消"),
        ("取消", "退回"),
        ("售出", "取消"),
        ("取消", "售出"),
    )
    dev = [
        (east, west, 2, move_east, 3, move_west)
        for east, west, (move_east, move_west) in product((1, 3, 5, 7), (2, 4, 6, 8), patterns)
    ]
    test = [
        (6, 3, 1, "退回", 2, "售出"),
        (4, 5, 2, "售出", 1, "退回"),
        (2, 7, 3, "退回", 4, "取消"),
        (6, 3, 4, "取消", 5, "退回"),
        (4, 9, 3, "售出", 2, "取消"),
        (8, 5, 5, "取消", 4, "售出"),
    ]
    return [
        [
            [
                {"区域": "东区", "业务": "售出", "件数": east},
                {"区域": "西区", "业务": "售出", "件数": west},
                {"区域": "东区", "业务": move_east, "件数": a},
                {"区域": "西区", "业务": move_west, "件数": b},
            ]
            for east, west, a, move_east, b, move_west in rows
        ]
        for rows in (dev, test)
    ]


# 题库先固定再洗牌，改变种子不会把留出题混入开发集。
_BANKS = {
    key: {
        split: tuple(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in rows)
        for split, rows in zip(("dev", "test"), groups, strict=True)
    }
    for key, groups in (("clean", _inventory()), ("report", _experiments()), ("table", _orders()))
}


def cases(key: str, seed: int, split: str) -> list[str]:
    """开发题随种子洗牌。留出题只在封存后评测，跨组及试次完全相同。"""
    if key not in TASKS or split not in ("dev", "test"):
        raise ValueError("未知任务或题集")
    if type(seed) is not int:
        raise ValueError("题序种子必须为整数")
    rows = list(_BANKS[key][split])
    if split == "dev":
        Random(seed).shuffle(rows)
    return rows


def _clean(record):
    code = record["货号"].strip().replace("-", "").upper()
    location = {"东库": "D2", "西库": "X7", "北库": "B4"}[record["库位"]]
    value = record["登记数量"]
    if value in ("", "NA", "—"):
        count, status = 0, "补录"
    else:
        number = int(value.removesuffix("件"))
        count = min(50, max(0, number))
        status = "正常" if number == count else "复核"
    return {"货号": code, "库位": location, "数量": count, "状态": status}


def _report(record):
    total, passed = record["测试件数"], record["通过件数"]
    if record["备注"] == "设备异常":
        conclusion, action = "无效", "校准设备"
    elif passed == total:
        conclusion, action = "通过", "归档"
    elif passed == total - 1:
        conclusion, action = "待定", "复测"
    else:
        conclusion, action = "未通过", "返工"
    return {
        "标题": f"{record['批次']}-{record['项目']}测试",
        "摘要": f"通过{passed}/{total}件",
        "结论": conclusion,
        "建议": action,
    }


def _table(rows):
    totals = {"东区": 0, "西区": 0}
    for row in rows:
        totals[row["区域"]] += row["件数"] * {"售出": 1, "退回": -1, "取消": 0}[row["业务"]]
    east, west = totals["东区"], totals["西区"]
    leader = "持平" if east == west else "东区" if east > west else "西区"
    return {"东区净量": east, "西区净量": west, "合计": east + west, "领先": leader}


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("答卷字段重复")
    return data


def grade(key: str, question: str, response: str) -> dict[str, bool]:
    """仅返回四个功能检查结果。字段乱序不影响评分，错型、错值逐项计错。"""
    if key not in TASKS or not any(question in bank for bank in _BANKS[key].values()):
        raise ValueError("题目不属于所选任务")
    expected = {"clean": _clean, "report": _report, "table": _table}[key](json.loads(question))
    failed = dict.fromkeys(expected, False)
    if not isinstance(response, str):
        return failed
    try:
        actual = json.loads(response, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return failed
    if not isinstance(actual, dict) or actual.keys() != expected.keys():
        return failed
    return {k: type(actual[k]) is type(v) and actual[k] == v for k, v in expected.items()}

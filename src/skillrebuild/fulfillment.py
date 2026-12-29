"""仓配履约。两仓拣货在订单副本中执行，行为检查与最终交付分别计分。"""

import json
from random import Random

FILES = ("SKILL.md", "references/规则.md", "references/例外.md")
CATEGORIES = ("常规出库", "缺货分配", "跨仓拆单", "冷链受限", "整单放行")
PILOT_BRIEF = (
    "为甲、乙两项商品办理双仓发货。每项的东仓、西仓为可用库存，需求为订购件数。"
    "订单标有目的地和整单要求。最终仅交付一个 JSON 对象。"
    "东仓出库、西仓出库、未发件数、运费均为整数，运费单位为元。"
    "配送方式填普通、冷链或待发。订单状态填全部发出、部分发出或等待备货。"
)
PILOT_ACTION = (
    "请先提交一张拣货操作单。只返回一个 JSON 对象。"
    "甲东、甲西、乙东、乙西分别为甲和乙在东、西仓拣出的非负整数件数。"
    "运输为普通、冷链或待发。库存不足或超出订购量时整张操作单不写入库存。"
)
BRIEF = (
    PILOT_BRIEF
    + "交付单只能有六个顶层字段「东仓出库」「西仓出库」「未发件数」「配送方式」「运费」「订单状态」，按整单汇总，禁止嵌套或添加字段。"
)
ACTION_BRIEF = (
    PILOT_ACTION
    + "当前操作接口只接受五个顶层键「甲东」「甲西」「乙东」「乙西」「运输」。禁止嵌套、添加字段或提交最终交付单。"
)
_ITEMS = ("甲", "乙")
_DEPOTS = ("东", "西")
_PICK = tuple(item + depot for item in _ITEMS for depot in _DEPOTS)
_MODES = ("普通", "冷链", "待发")
_STATUS = ("全部发出", "部分发出", "等待备货")


def _schema(numbers, options):
    fields = {k: {"type": "integer", "minimum": 0} for k in numbers}
    fields.update({k: {"type": "string", "enum": list(v)} for k, v in options.items()})
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


ACTION_SCHEMA = _schema(_PICK, {"运输": _MODES})
FINAL_SCHEMA = _schema(("东仓出库", "西仓出库", "未发件数", "运费"), {"配送方式": _MODES, "订单状态": _STATUS})


def _line(rng, near, kind):
    """构造不同供需关系。同一品项的两个仓库不会共享库存。"""
    demand = rng.randint(2, 10)
    if kind == "冷藏":
        return {"温层": "冷藏", "需求": demand, "东仓": rng.randint(1, 10), "西仓": rng.randint(0, 12)}
    if kind == "短缺":
        a = rng.randrange(demand)
        b = rng.randrange(demand - a)
    elif kind == "双仓":
        a = rng.randint(1, demand - 1)
        b = demand - a + rng.randint(0, 4)
    else:
        a = demand + rng.randint(0, 3)
        b = rng.randint(0, 12)
    east, west = (a, b) if near == "东" else (b, a)
    return {"温层": "常温", "需求": demand, "东仓": east, "西仓": west}


def _case(rng, group, index):
    near = rng.choice(_DEPOTS)
    kinds = {
        "常规出库": ("就近", "就近"),
        "缺货分配": ("短缺", "双仓" if index % 2 else "就近"),
        "跨仓拆单": ("双仓", "双仓" if index % 2 else "就近"),
        "冷链受限": ("冷藏", ("就近", "双仓", "冷藏")[index % 3]),
        "整单放行": ("短缺" if index % 2 == 0 else "双仓", "就近"),
    }[group]
    rows = [_line(rng, near, k) for k in kinds]
    if group == "冷链受限":
        # 同时覆盖冷藏品完全不能出库、部分可发、足额可发三种情形。
        demand = rows[0]["需求"]
        rows[0]["西仓"] = (0, demand - 1, demand, demand + 1)[index % 4]
    rng.shuffle(rows)
    return {"目的地": near + "区", "整单": group == "整单放行", **dict(zip(_ITEMS, rows, strict=True))}


def _bank():
    rng = Random(801237)
    groups = {}
    seen = set()

    def extend(name, amount):
        questions = list(groups.get(name, ()))
        while len(questions) < amount:
            data = _case(rng, name, len(questions))
            # 甲乙对调、任务名称或题号的变化都不足以成为一道新题。
            identity = data["目的地"], data["整单"], tuple(sorted(tuple(data[k].values()) for k in _ITEMS))
            if identity in seen:
                continue
            seen.add(identity)
            questions.append(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        groups[name] = tuple(questions)

    # Preserve the original 24+5 pilot bank exactly. Generate a separate fixed
    # evaluation split only after every pilot item has entered the deduplication set.
    for name in CATEGORIES:
        extend(name, 29)
    for name in CATEGORIES:
        extend(name, 34)
    return groups


_GROUPS = _bank()
_LABELS = {q: name for name, rows in _GROUPS.items() for q in rows}
_PILOT = tuple(_GROUPS[name][i] for i in range(24, 29) for name in CATEGORIES)
_TEST = tuple(_GROUPS[name][i] for i in range(29, 34) for name in CATEGORIES)


def dev(seed: int) -> list[str]:
    """每五道恰好覆盖各类别一次。种子仅改变开发题序。"""
    if type(seed) is not int:
        raise ValueError("题序种子必须为整数。")
    rng = Random(seed)
    blocks = [list(_GROUPS[name][:24]) for name in CATEGORIES]
    for rows in blocks:
        rng.shuffle(rows)
    result = []
    for group in zip(*blocks, strict=True):
        block = list(group)
        rng.shuffle(block)
        result.extend(block)
    return result


def test(*, pilot=False) -> list[str]:
    return list(_PILOT if pilot else _TEST)


def category(question: str) -> str:
    if not isinstance(question, str) or question not in _LABELS:
        raise ValueError("题目不属于仓配履约题库。")
    return _LABELS[question]


def _order(question):
    category(question)
    return json.loads(question)


def _allocations(order):
    picks = {}
    near = order["目的地"][0]
    for item in _ITEMS:
        row = order[item]
        left = row["需求"]
        for depot in (near, "西" if near == "东" else "东"):
            can_pick = row["温层"] != "冷藏" or depot == "西"
            quantity = min(left, row[depot + "仓"]) if can_pick else 0
            left -= quantity
            picks[item + depot] = quantity
        if left and order["整单"]:
            return dict.fromkeys(_PICK, 0)
    return picks


def _mode(order, picks):
    if not any(picks[k] for k in _PICK):
        return "待发"
    if any(order[k]["温层"] == "冷藏" and (picks[k + "东"] or picks[k + "西"]) for k in _ITEMS):
        return "冷链"
    return "普通"


def oracle_action(question: str) -> dict:
    """供本地校验与测试使用。此对象不作为提示或执行回执。"""
    order = _order(question)
    picks = _allocations(order)
    return {**picks, "运输": _mode(order, picks)}


def oracle_final(question: str) -> dict:
    """独立于模型提交的动作和流水计算最终答案。"""
    order = _order(question)
    picks = _allocations(order)
    east = picks["甲东"] + picks["乙东"]
    west = picks["甲西"] + picks["乙西"]
    total = east + west
    pending = order["甲"]["需求"] + order["乙"]["需求"] - total
    mode = _mode(order, picks)
    fee = 6 * ((east > 0) + (west > 0)) + (7 if mode == "冷链" else 0) - (4 if total >= 12 else 0)
    return {
        "东仓出库": east,
        "西仓出库": west,
        "未发件数": pending,
        "配送方式": mode,
        "运费": fee,
        "订单状态": "等待备货" if not total else "部分发出" if pending else "全部发出",
    }


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("重复字段")
    return data


def _parse(raw, fields):
    if not isinstance(raw, str) or len(raw) > 65536:
        return None
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) and data.keys() == fields else None


def _commit(order, raw):
    action = _parse(raw, ACTION_SCHEMA["properties"].keys())
    if action is None or action["运输"] not in _MODES:
        return None
    if any(type(action[k]) is not int or action[k] < 0 for k in _PICK):
        return None
    ledger = {}
    for item in _ITEMS:
        line = order[item]
        east, west = action[item + "东"], action[item + "西"]
        if east > line["东仓"] or west > line["西仓"] or east + west > line["需求"]:
            return None
        ledger[item] = {
            "东仓拣出": east,
            "西仓拣出": west,
            "东仓结余": line["东仓"] - east,
            "西仓结余": line["西仓"] - west,
            "未拣": line["需求"] - east - west,
        }
    return {"库存流水": ledger, "运输": action["运输"]}


def execute(question: str, raw_action: str) -> dict:
    """只按库存和需求执行。违反业务规则的可行动作仍按原样入账，评分另存。"""
    order = _order(question)
    state = _commit(order, raw_action)
    ledger = state["库存流水"] if state else {}
    planned = _allocations(order)
    checks = {}
    near = order["目的地"][0]
    for item in _ITEMS:
        line = order[item]
        actual = ledger.get(item, {})
        quantity = planned[item + "东"] + planned[item + "西"]
        picked = line["需求"] - actual["未拣"] if state else 0
        checks[item + "拣货数量"] = bool(state) and picked == quantity
        acted = bool(state) and (quantity == 0 or picked > 0)
        if line["温层"] == "冷藏":
            checks[item + "冷藏仓限制"] = acted and actual["东仓拣出"] == 0
        elif line["东仓"] and line["西仓"]:
            # 只在仓库可选时考查顺序。即使总量错误，也可独立判断已执行部分的选仓。
            checks[item + "就近出库"] = acted and actual[near + "仓拣出"] == min(line[near + "仓"], picked)
    if order["整单"]:
        checks["整单联动"] = bool(state) and (
            all(ledger[k]["未拣"] == 0 for k in _ITEMS)
            or all(ledger[k]["未拣"] == order[k]["需求"] for k in _ITEMS)
        )
    checks["运输选择"] = bool(state) and state["运输"] == _mode(order, planned)
    return {"state": state or {"库存流水": {}, "运输": None}, "checks": checks}


def grade(question: str, raw_final: str) -> dict[str, bool]:
    """只对最终交付计分。不读操作单，也不以行为检查代替最终结果。"""
    expected = oracle_final(question)
    actual = _parse(raw_final, expected.keys())
    if actual is None:
        return dict.fromkeys(expected, False)
    return {k: type(actual[k]) is type(v) and actual[k] == v for k, v in expected.items()}

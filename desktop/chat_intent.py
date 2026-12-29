"""本地对话入口。只把完整、明确的课堂口令转为参数，不执行任何操作。"""

import re
import unicodedata

_SUBJECTS = {
    "tide": r"潮位(?:分区|分类)?|tide",
    "flag": r"旗语(?:译码|解码)?|flag",
    "buoy": r"浮标(?:统计)?|buoy",
    "all": (
        r"全部(?:三项|技能|项目)?|所有(?:技能|项目|练习|实验|任务)|"
        r"(?<![0-9零〇一二两三四五六七八九十])[三3](?:项|个|种)(?:技能|练习|实验|任务)?|all"
    ),
}
_DIGITS = "零一二三四五六七八九"
_N = r"[0-9]+|[零〇一二两三四五六七八九十]+"
_TRIAL = re.compile(rf"第({_N})(?:次|轮|遍|组)")
_REPEAT = re.compile(
    r"(?:(?:按|用|沿用)?(?:原来|上次|之前|相同|同样|原)的?(?:设置|配置|参数)|照上次|重新跑|重跑|再跑)"
)
_START = re.compile(r"运行|跑|试试|试一下|来一次|开始|启动|执行|演算|做一次|复现")
_PARAMETERS = {
    "budget": (
        rf"(?:开发调用上限|调用上限|(?:调用)?预算|budget)(?:为|设为|[:=])?({_N})(?:次|题)?",
        "开发调用预算应为 1 到 12 的整数。",
    ),
    "seed": (rf"(?:(?:起始|随机)?种子|seed)(?:为|设为|[:=])?({_N})", "题序种子应为 0 到 999999 的整数。"),
    "trials": (
        rf"(?:(?:重复次数|题序次数|trials)(?:为|设为|[:=])?({_N})(?:次)?|(?:重复)?({_N})(?:次|遍|轮))",
        "每项支持运行 1 次或 3 次。",
    ),
}
_READ = (
    (
        "help",
        r"帮助|示例|使用说明|能做什么|可以做什么|有哪些功能|怎么用|怎么运行|怎样运行|如何开始|怎么开始|你好|^help$",
    ),
    ("guide", r"怎么算|如何计算|计算方法|定义|公式|什么意思|论文|表4|方法对照|研究方法|题库|怎么跑|如何运行"),
    ("history", r"历史|最近(?:的|一次)?(?:实验|批次|记录)|实验列表|实验记录|全部记录|以前的实验|^查看最近一次$"),
    ("mistakes", r"错|失分|答偏|没答对|未答对|哪几题|失败|退化"),
    ("files", r"文件|产物|规则表|说明文件|skill\.md|rules\.json"),
    (
        "process",
        r"回放|步骤|流程|过程|阶段|怎么选|怎么做|怎么得|如何选|比较依据|调用次数|调用了|几次调用|多少次调用",
    ),
    ("summary", r"结果|总结|汇总|分析|对比|得分|分数|成绩|表现|最好|最差|恢复率|正确率|答对|怎么样|如何了|报告"),
)


def _number(token):
    token = token.replace("两", "二").replace("〇", "零")
    if "十" in token:
        if not re.fullmatch(r"[一二三四五六七八九]?十[一二三四五六七八九]?", token):
            return -1
        left, right = token.split("十")
        return _DIGITS.index(left or "一") * 10 + _DIGITS.index(right or "零")
    return int(token.translate(str.maketrans(_DIGITS, "0123456789")))


def _error(message):
    return {"kind": "error", "message": message}


def _run(s, skill):
    # 复跑默认沿用上次的重复次数。口语中的“再跑一次”表示重复整个实验。
    s = re.sub(r"(?:重新|再)运行", "再跑", s)
    repeat = bool(_REPEAT.search(s))
    if not _START.search(s) and not (skill and re.fullmatch(_SUBJECTS[skill], s)):
        return {"kind": "unknown"}
    if repeat:
        s = re.sub(r"(?:重新跑|重跑|再跑)一(?:次|遍|轮)", "跑", s)
        s = _REPEAT.sub(lambda m: "跑" if "跑" in m[0] else "", s)
    s = s.replace("开始运行", "运行")
    if len(_START.findall(s)) > 1:
        return _error("请一次只提交一个实验。")
    s = re.sub(r"(?:来|做)一次", "跑一次", s)

    data = {"kind": "run"}
    if skill:
        data["skill"] = skill
        s = re.sub(_SUBJECTS[skill], "", s)
    if repeat:
        data["repeat"] = True
    for key, (pattern, hint) in _PARAMETERS.items():
        matches = list(re.finditer(pattern, s))
        if not matches:
            continue
        if len(matches) > 1:
            return _error("同一参数请只指定一次。")
        match = matches[0]
        value = _number(match[match.lastindex])
        if not {"trials": value in (1, 3), "budget": 1 <= value <= 12, "seed": 0 <= value <= 999999}[key]:
            return _error(hint)
        data[key] = value
        s = s[: match.start()] + " " + s[match.end() :]

    # 不忽略未识别文本，尤其不能把部分匹配的问句、复合任务或无效参数当成启动指令。
    s = _START.sub("", s)
    s = re.sub(
        r"请帮我|麻烦|帮我|给我|请|一下|这个|本地|实验|任务|技能|练习|模拟|每项|分别|把|先|各|都|吧|[,、。! ]",
        "",
        s,
    )
    if s:
        if re.search(r"[0-9]|参数|种子|预算|上限|次数|重复|[:=]|seed|budget|trials", s):
            return _error("参数未识别。可指定预算 1–12、种子 0–999999、重复 1 或 3 次。")
        return {"kind": "unknown"}
    return data


def parse(text: str) -> dict:
    """将受限中文请求分类。查询用 trial，启动实验用 trials。缺省设置不写入结果。"""
    if not isinstance(text, str) or len(text) > 256:
        return {"kind": "unknown"}
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).lower()).strip("。!")
    if not s or re.search(r"不要|不想|别跑|别再|别用|别启动|别看|先别|暂不|取消|停下|停止|不用|禁止", s):
        return {"kind": "unknown"}

    names = [key for key, pattern in _SUBJECTS.items() if re.search(pattern, s)]
    skill = names[0] if len(names) == 1 else None
    for kind, pattern in _READ:
        if re.search(pattern, s):
            query = {"kind": kind}
            if kind in ("summary", "process", "mistakes", "files", "guide"):
                if skill:
                    query["skill"] = skill
                if match := _TRIAL.search(s):
                    trial = _number(match[1])
                    if not 1 <= trial <= 3:
                        return _error("题序编号应为 1、2 或 3。")
                    query["trial"] = trial
            return query
    if re.search(r"[?吗么呢]|会不会|能否|是否|可否|为什么|怎么|如何|能不能|可以|或者|还是|不", s):
        return {"kind": "unknown"}
    if len(names) > 1:
        return _error("请选择一项技能，或说“三项都跑一遍”。")
    return _run(s, skill)

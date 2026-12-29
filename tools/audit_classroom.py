"""离线复算固定海洋课堂题库。默认向标准输出打印 Markdown，--write 更新项目内验收记录。"""

import argparse
import hashlib
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from skillrebuild.classroom_bank import BANK_PATH, SKILLS
from skillrebuild.evaluation import simple_bounds
from skillrebuild.quiz_model import make_sheet
from skillrebuild.sea_tasks import SKILLS as LEGACY
from skillrebuild.sea_tasks import target
from skillrebuild.toy_rubrics import question_text


def require(condition, message):
    if not condition:
        raise ValueError(message)


def numbers(items):
    return "、".join(map(str, items))


def legacy_buoy():
    positions = {"A": 0, "B": -1, "C": 1, "D": -2}
    rows = []
    misses = []
    for part, label in (("dev", "开发"), ("test", "留出")):
        questions = LEGACY["buoy"][part]
        hits = Counter()
        for i, (ch, xs) in enumerate(questions, 1):
            # 旧版先把四种统计量去重再升序排列，因此也可能只有三个选项。
            options = sorted({min(xs), max(xs), sorted(xs)[2], max(xs) - min(xs)})
            guess = options[positions[ch]]
            answer = int(target("buoy", (ch, xs)))
            if guess == answer:
                hits[ch] += 1
            elif part == "test":
                misses.append(f"第 {i} 题（{ch} 通道）的选项为 {numbers(options)}，按位置选到 {guess}，正确值为 {answer}。")
        total = sum(hits.values())
        require(total == {"dev": 9, "test": 23}[part], "旧题库的位置策略得分已改变。")
        counts = " | ".join(str(hits[c]) for c in positions)
        rows.append(f"| {label} | {counts} | {total}/{len(questions)} | {total / len(questions):.1%} |")
    return [
        "## 旧浮标题为什么能猜对 23 道",
        "",
        "旧版将最小值、最大值、中位数和极差去重后按升序列为选项。"
        "只看通道和选项顺序，A 选第一项，B 选最后一项，C 选第二项，D 选倒数第二项。"
        "下表按旧题库原顺序复算，各通道列是答对题数。",
        "",
        "| 集合 | A | B | C | D | 合计 | 正确率 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        *rows,
        "",
        "留出题仅错一题。" + misses[0],
        "",
        "这是检查旧题后构造的反例。它说明选项顺序可能掩盖计算错误，无法据此认定模型实际采用了这一策略。",
    ]


def check_sheets(questions):
    """检查真实组卷函数输出的题面和数值域，不创建模型会话。"""
    domain = tuple(map(str, range(1, 100)))
    for size in (1, 6):
        for start in range(0, len(questions), size):
            batch = questions[start:start + size]
            text, domains = make_sheet("buoy", batch, "")
            lines = text.splitlines()
            require(domains == [domain] * len(batch), "浮标答案域应为整数 1 至 99。")
            require(len(lines) == len(batch) + 4 and "数值填空" in lines[2]
                    and "选项" not in text and not re.search(r"\b\d+\.\d+", text), "浮标题面出现备选值或多余内容。")
            for i, q in enumerate(batch, 1):
                item = question_text("buoy", q)
                require(lines[i + 2] == f"第{i}题  {item}", "浮标题面与题库不符。")
                require(tuple(map(int, re.findall(r"\d+", item))) == q[1], "浮标题面应只列出原始五个读数。")


def new_buoy():
    bank = SKILLS["buoy"]
    for part in ("dev", "test"):
        check_sheets(bank[part])
    test = bank["test"]
    xs = [q[1] for q in test]
    answers = [int(target("buoy", q)) for q in test]

    def hits(calc):
        return sum(calc(values) == ans for values, ans in zip(xs, answers, strict=True))

    positions = [hits(lambda values: values[j]) for j in range(5)]
    same_rule = [hits(f) for f in (min, max, lambda v: sorted(v)[2], lambda v: max(v) - min(v))]
    bounds = simple_bounds("buoy", test)
    bounds["全部题抄同一位置的读数"] = max(positions)
    bounds["全部题只用同一种统计量"] = max(same_rule)
    require(max(positions) <= 4 and max(same_rule) <= 6, "浮标题存在明显的位置或统计量偏差。")
    require(len(set(answers)) == len(test), "留出题存在重复的浮标答案。")
    rows = [f"| {label} | {n}/{len(test)} | {n / len(test):.1%} |" for label, n in bounds.items()]
    return [
        "## 新浮标题能排除哪些简单解释",
        "",
        "使用平台的 `make_sheet` 分别按单题和每组六题生成全部 12 道开发题、24 道留出题。"
        "逐题核对通过，每道题只列出通道和五个原始读数，没有候选菜单。平台在本地将填写值限定为 1 至 99 的整数。",
        "",
        "下表按留出题标准答案，事后为每一类策略挑选得分最高的固定参数。"
        "上限只对这份试卷和该行列明的策略成立，不能用作所有猜测方法的上限。",
        "",
        "| 固定策略 | 最多答对 | 正确率上限 |",
        "| --- | ---: | ---: |",
        *rows,
        "",
        f"按题面顺序固定抄第 1 至第 5 个读数，分别答对 {numbers(positions)} 题。"
        f"忽略通道，始终取最小值、最大值、中位数或极差，分别答对 {numbers(same_rule)} 题。"
        "按通道固定时允许 A、B、C、D 各自选一个值或位置，选定后在该通道内不变。",
    ]


def tide():
    dev, test, pilot = (SKILLS["tide"][p] for p in ("dev", "test", "pilot"))
    require(len(set(pilot)) == len(pilot) == 6 and set(pilot).isdisjoint(dev + test), "试跑题未隔离。")
    boundary = (28, 29, 72, 73)
    require(set(boundary) <= set(test), "缺少关键潮位边界题。")

    def errors(qs, low, high):
        return [q for q in qs if ("低位" if q < low else "中位" if q < high else "高位") != target("tide", q)]

    pairs = [(a, b) for a, b in combinations(range(100), 2) if not errors(dev, a, b)]
    exact = [pair for pair in pairs if not errors(boundary, *pair)]
    require(len(pairs) == 9 and exact == [(29, 73)], "相容的潮位分界或边界题区分能力已改变。")
    rows = []
    for a, b in pairs:
        wrong = errors(boundary, a, b)
        rows.append(f"| {a} | {b} | {numbers(wrong) or '无'} | {len(test) - len(errors(test, a, b))}/{len(test)} |")
    return [
        "## 潮位的四道边界题能区分什么",
        "",
        "假定规则以两个递增整数为分界，读数小于第一分界为低位，达到第二分界为高位，其余为中位。"
        "枚举 0 至 99 内所有分界组合，共 9 组能答对全部开发题。四道边界题属于留出集，不能用于选版。",
        "",
        "| 第一分界 | 第二分界 | 答错的边界读数 | 全部留出题答对数 |",
        "| ---: | ---: | --- | ---: |",
        *rows,
        "",
        "即使答对 23 道留出题，也可能把某个分界错判一格。四道边界题能区分上述九组假设，"
        "对任意其他规则或模型内部实现不作推断。",
        "",
        f"试跑评分另用 {numbers(pilot)} 共六道潮位题，与开发题和正式留出题均无重叠。",
    ]


def flag():
    dev, test = (SKILLS["flag"][p] for p in ("dev", "test"))
    all_codes = {ch + d for ch in "ABCDEF" for d in "123456"}
    require(set(dev).isdisjoint(test) and set(dev + test) == all_codes, "旗语拆分异常。")
    rows = []
    for name, qs in (("开发", dev), ("留出", test)):
        counts = [Counter(q[i] for q in qs) for i in (0, 1)]
        require(all(set(c.values()) == {len(qs) // 6} for c in counts), "旗语的前缀或后缀不均衡。")
        groups = " | ".join(numbers(c[key] for key in sorted(c)) for c in counts)
        rows.append(f"| {name} | {len(qs)} | {groups} |")
    return [
        "## 旗语评估已见符号的新组合",
        "",
        "| 集合 | 组合数 | A 至 F 各出现次数 | 1 至 6 各出现次数 |",
        "| --- | ---: | --- | --- |",
        *rows,
        "",
        "两个集合互斥，合计覆盖全部 36 个组合。留出题的字母和数字都在开发题出现过，"
        "只能检验重新组合这些符号的表现，不能说明模型能解释新符号。",
    ]


def report():
    header = [
        "# 海洋课堂题库离线验收",
        "",
        "**本报告只检查题库和组卷，不包含真实模型实验。** 旧卷与新卷的题目及答题方式均有变化，"
        "两卷得分不可用于推断模型能力提高或下降。下列正确率均按答对题数计算，未作恢复率归一化。",
    ]
    footer = [
        "## 如何复核",
        "",
        "在项目根目录运行 `python -B tools/audit_classroom.py` 打印本报告。添加 `--write` 可更新本文件。"
        "脚本只使用本地项目及已有依赖，不读取模型密钥，不调用模型。",
        "",
        f"新版题库 `datasets/classroom_v3.json` 的文件 SHA-256 为 `{hashlib.sha256(BANK_PATH.read_bytes()).hexdigest()}`。"
        "六道试跑题另在 `src/skillrebuild/classroom_bank.py` 定义，不计入该摘要。",
    ]
    sections = (header, legacy_buoy(), new_buoy(), tide(), flag(), footer)
    return "\n\n".join("\n".join(section) for section in sections) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="更新 docs/题库验收.md")
    if parser.parse_args().write:
        (ROOT / "docs" / "题库验收.md").write_text(report(), encoding="utf-8", newline="\n")
    else:
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        sys.stdout.write(report())

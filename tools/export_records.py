"""离线导出已完成批次。例：python -B tools/export_records.py 模型结果/20270101_120000_000001 M001"""
import argparse
from collections import defaultdict
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import re
import unicodedata


ROLES = {"original": "原始技能", "plain": "无技能", "basic": "逐轮更新", "review": "历史复查"}
SKILLS = {"tide": "潮位分区", "flag": "旗语译码", "buoy": "浮标统计"}
TOKEN_FIELDS = ("输入Token", "输出Token", "总Token")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(s, maximum=None):
    require(isinstance(s, str) and re.fullmatch(r"[0-9]+", s), "缺少必要数值或含非整数。")
    n = int(s)
    require(maximum is None or n <= maximum, "数据超出允许范围。")
    return n


def safe(value):
    """不允许制表符、换行、隐形前缀或电子表格公式。"""
    text = str(value)
    normalized = unicodedata.normalize("NFKC", text)
    require(not any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in normalized)
            and not normalized.lstrip().startswith(("=", "+", "-", "@", "'", '"')),
            "发现公式前缀或不安全字符，已取消导出。")
    return text


def source(folder, name):
    path = folder / name
    require(path.is_file() and not path.is_symlink() and path.stat().st_size, f"{name} 不存在、为空或为链接。")
    return path


def rows(folder, name):
    with source(folder, name).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        require(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames), f"{name} 表头异常。")
        for row in reader:
            require(None not in row and None not in row.values(), f"{name} 第 {reader.line_num} 行列数不符。")
            yield row


def settings(folder, batch):
    require(not (folder / "未完成.json").exists(), "批次尚未完成。")
    require(re.fullmatch(r"[0-9]{8}_[0-9]{6}_[0-9]{6}", folder.name), "批次目录名必须为原始时间戳。")
    date = datetime.strptime(folder.name, "%Y%m%d_%H%M%S_%f").date().isoformat()
    params = json.loads(source(folder, "实验参数.json").read_text(encoding="utf-8-sig"))
    html = source(folder, "模型评测报告.html").read_text(encoding="utf-8-sig")
    tag = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    require(tag, "无法确认报告模式。")
    data = json.loads(tag.group(1))
    plan, agents = params["plan"], params["agents"]
    pilot = plan["pilot"]
    only = plan.get("only_skill")
    require(only is None or (not pilot and isinstance(only, str) and only in SKILLS),
            "实验技能范围异常。")
    expected_mode = "试跑" if pilot else ("单项实验" if only else "完整实验")
    require(type(pilot) is bool and data["mode"] == expected_mode,
            "拒收协议自测、模式不明或与参数不符的批次。")
    require(set(agents) == set(ROLES), "配置缺少四个角色。")
    # 只有明确记录过服务默认值的批次才可省略参数，旧批次仍须保留实际设置。
    service_default = "generation_parameters" in params or "generation_parameters" in data
    if service_default:
        require(params.get("generation_parameters") == data.get("generation_parameters") == "service_default",
                "报告与批次的生成参数标记不符或模式未知。")
    for p in agents.values():
        require(isinstance(p, dict) and isinstance(p.get("model"), str) and safe(p["model"]).strip(),
                "模型名称不完整。")
        if service_default:
            require("temperature" not in p and "max_tokens" not in p, "服务默认标记与角色的显式参数冲突。")
        else:
            require(type(p.get("temperature")) in (float, int) and math.isfinite(p["temperature"])
                    and type(p.get("max_tokens")) is int and p["max_tokens"] > 0, "模型参数不完整。")
    require(data["models"] == {role: agents[role]["model"] for role in ROLES}, "模型名称与报告不符。")
    require(all(type(plan[k]) is int for k in ("seed", "interval", "budget"))
            and 1 <= plan["interval"] <= 12 and 1 <= plan["budget"] <= 12, "实验参数异常。")
    budget = 2 if pilot else plan["budget"]
    points = [*range(0, budget, plan["interval"]), budget]
    seeds = [plan["seed"] + i for i in range(1 if pilot else 3)]
    skills = ["tide"] if pilot else ([only] if only else list(SKILLS))
    require([item["id"] for item in data["skills"]] == skills, "报告与实验参数中的技能范围不同。")
    total = 6 if pilot else 24
    require(data["trials"] == len(seeds) and data["checkpoints"] == points and data["budget"] == budget,
            "报告题序、预算或观测点与参数不符。")

    def describe(field):
        if service_default and field in {"temperature", "max_tokens"}:
            return "服务默认"
        values = [str(agents[r][field]) for r in ROLES]
        if len(set(values)) == 1:
            return values[0]
        return "、".join(f"{ROLES[r]} {v}" for r, v in zip(ROLES, values))

    model = describe("model")
    if not data["comparable"] or any(agents[r] != agents["original"] for r in ROLES):
        model = "异构 · " + model
    config = [batch, "模型试跑" if pilot else "模型实测", date, "、".join(SKILLS[s] for s in skills),
              model, describe("temperature"), describe("max_tokens"), budget, total, len(seeds),
              "/".join(map(str, seeds)), "/".join(map(str, points)), "", folder.name]
    return config, skills, seeds, points, total, data["usage"]


def scores(folder, batch, skills, seeds, points, total):
    expected = [(s, i, role) for s in skills for i in range(1, len(seeds)+1) for role in ROLES]
    index = {}
    for row in rows(folder, "评分汇总.csv"):
        trial = integer(row["重复序号"])
        key = row["技能"], trial, row["角色"]
        require(key in expected and key not in index, "评分汇总有重复或未知的技能、题序或角色。")
        require(row["题序种子"] == str(seeds[trial-1]) and integer(row["总题数"]) == total,
                "评分汇总的种子或留出题数与计划不符。")
        index[key] = (integer(row["答对"], total), row)
    require(set(index) == set(expected), "评分汇总不完整，每项技能的每次重复均须包含四组。")
    result = []
    for skill, trial, role in expected:
        if role not in ("basic", "review"):
            continue
        top = index[skill, trial, "original"][0]
        plain = index[skill, trial, "plain"][0]
        hits, row = index[skill, trial, role]
        calls = integer(row["开发目标调用"])
        checks = integer(row["通过项复查数"])
        lost = integer(row["退化数"], checks)
        cost = row["首次达80%的目标调用"]
        valid = cost == "未达" or cost in map(str, points)
        require(calls == points[-1] and (valid if top > plain else cost == "不适用"),
                "开发预算或首次达标记录异常。")
        result.append([batch, SKILLS[skill], trial, seeds[trial-1], ROLES[role], total, top,
                       plain, hits, calls, cost, checks, lost])
    return result


def usage(folder, batch, skills, seeds, summary):
    totals = defaultdict(list)
    for i, row in enumerate(rows(folder, "模型用量.csv"), 1):
        require(integer(row["请求序号"]) == i and row["技能"] in skills
                and 1 <= integer(row["重复序号"]) <= len(seeds), "模型用量缺行或技能、题序有误。")
        vals = [integer(row[k]) if row[k] else None for k in TOKEN_FIELDS]
        totals[row["阶段"], row["调用角色"]].append(vals)
    expected = [(stage, role) for stage in ("开发", "留出评分") for role in ROLES
                if (stage, role) != ("开发", "plain")]
    lookup = {(s["stage"], s["role"]): s for s in summary}
    require(len(summary) == len(expected) and set(lookup) == set(totals) == set(expected),
            "模型用量缺少角色、阶段或报告汇总。")
    output = []
    for stage, role in expected:
        records = totals[stage, role]
        missing = sum(None in v for v in records)
        ref = lookup[stage, role]
        require(len(records) == ref["calls"] and missing == ref["missing"], "模型请求数或用量缺失数与报告不符。")
        sums = []
        for field, column in zip(("prompt_tokens", "completion_tokens", "total_tokens"), zip(*records)):
            amount = sum(v for v in column if v is not None)
            require(amount == ref[field], "模型用量合计与报告不符。")
            sums.append("" if None in column else amount)
        output.append([batch, stage, ROLES[role], len(records), *sums, missing])
    return output


def export(folder, batch):
    require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", batch),
            "批次短名须以英文字母开头，仅含字母、数字、横线或下划线，最长 32 位。")
    require(folder.is_dir() and not folder.is_symlink(), "批次目录不存在或为链接。")
    out = folder / ("表格追加_" + batch)
    require(not out.exists() and not out.is_symlink(), "已存在同名导出目录，拒绝覆盖。")
    config, skills, seeds, points, total, summary = settings(folder, batch)
    files = {
        "01实验配置.tsv": [config],
        "02实验结果.tsv": scores(folder, batch, skills, seeds, points, total),
        "03资源消耗.tsv": usage(folder, batch, skills, seeds, summary),
    }
    payload = {name: "".join("\t".join(map(safe, row)) + "\r\n" for row in lines)
               for name, lines in files.items()}
    out.mkdir(exist_ok=False)
    for name, content in payload.items():
        with (out / name).open("x", encoding="utf-8-sig", newline="") as stream:
            stream.write(content)
    print(f"已导出至 {out}。按文件顺序复制到对应工作表首个空白数据行的 A 列。")
    for name, lines in files.items():
        print(f"{name}　{len(lines)} 行 × {len(lines[0])} 列，无表头。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="将已完成模型实验导出为三份无表头的追加数据，仅读取本地文件。")
    parser.add_argument("folder", type=Path, help="模型结果中的原始时间戳目录")
    parser.add_argument("batch", help="表格中的新批次编号，例如 M001")
    args = parser.parse_args()
    try:
        export(args.folder, args.batch)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        parser.error(f"无法导出，请核对批次文件。{exc}")

"""保存每次成功请求的选项号和用量。断点重放逐次核对请求，禁止跨实验混用。"""
import csv
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
from pathlib import Path

from .model_config import comparable, profiles
from .paths import ROOT, TEMPLATES
from .quiz_model import INSTRUCTION, ModelError

OUTPUT = ROOT / "模型结果"
TOKENS = ("prompt_tokens", "completion_tokens", "total_tokens")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def identify(plan, config):
    return digest([asdict(plan), profiles(config), INSTRUCTION, "ocean-v1"])


def begin(plan, config, resume=False):
    fingerprint = identify(plan, config)
    if resume:
        if OUTPUT.exists():
            for path in sorted(OUTPUT.glob("*/未完成.json"), reverse=True):
                if json.loads(path.read_text(encoding="utf-8"))["id"] == fingerprint:
                    return path.parent
        raise ValueError("没有与当前配置和实验参数一致的未完成批次。")
    folder = OUTPUT / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    folder.mkdir(parents=True)
    summary = {"id": fingerprint, "plan": asdict(plan),
               "agents": {k: {key: p[key] for key in ("model","temperature","max_tokens","timeout")}
                          for k,p in profiles(config).items()}}
    (folder/"未完成.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return folder


class Recorder:
    def __init__(self, client, folder, upper, quiet=False):
        self.client, self.path = client, folder / "逐次调用.jsonl"
        self.upper, self.quiet = upper, quiet
        self.rows = []
        self.pos = 0
        if self.path.exists():
            self.rows = [json.loads(row) for row in self.path.read_text(encoding="utf-8").splitlines()]
            if not quiet:
                print(f"找到 {len(self.rows)} 次已完成请求，将逐条验证后沿用。")

    def ask(self, meta, sheet, sizes):
        key = digest([meta, sheet, sizes])
        if self.pos < len(self.rows):
            row = self.rows[self.pos]
            if (row["id"] != key or len(row["ids"]) != len(sizes)
                    or any(x is not None and (type(x) is not int or not 1 <= x <= n)
                           for x,n in zip(row["ids"], sizes))):
                raise ValueError("断点与本次请求不匹配，请检查配置和脚本版本。")
        else:
            if self.pos >= self.upper:
                raise ValueError("调用量已达预估上限。")
            reply = self.client.answer(meta["role"], sheet, sizes)
            row = {**meta, "id": key, "ids": reply.ids, **reply.usage, "returned_model": reply.returned_model}
            # 若原始开发题无法解析，保留实际已发请求的计费证据，避免重复请求。
            with self.path.open("a", encoding="utf-8") as fp:
                fp.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.rows.append(row)
            if not self.quiet and (self.pos % 10 == 0 or self.upper < 30):
                print(f"已完成 {self.pos+1} 次，上限 {self.upper}  ·  {meta['stage']}  "
                      f"{meta['skill']}  第 {meta['trial']} 次", flush=True)
        self.pos += 1
        return row["ids"]

    def summary(self):
        groups = {}
        for r in self.rows:
            key = (r["role"], r["stage"])
            stats = groups.setdefault(key, dict(role=r["role"],stage=r["stage"],calls=0,missing=0,
                                                prompt_tokens=0,completion_tokens=0,total_tokens=0))
            stats["calls"] += 1
            stats["missing"] += int(any(r[k] is None for k in TOKENS))
            for k in TOKENS:
                if r[k] is not None:
                    stats[k] += r[k]
        return list(groups.values())


def write_table(folder, title, columns, rows):
    with (folder/(title+".csv")).open("w", encoding="utf-8-sig", newline="") as file:
        out = csv.writer(file)
        out.writerow(columns.split())
        for row in rows:
            out.writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(("=", "+", "-", "@")) else x
                          for x in row])


def report(folder, study, skills, config, *, fixture=False):
    rec, plan = study.transport, study.plan
    if rec.pos != len(rec.rows):
        raise ValueError("当前实验与断点长度不同，未生成混合报告。")
    loaded = {row["returned_model"] for row in rec.rows if row["returned_model"]}
    data = dict(mode="协议自测" if fixture else ("试跑" if plan.pilot else "完整实验"),
                comparable=comparable(config) and len(loaded) <= 1,
                models={role:p["model"] for role,p in profiles(config).items()},
                budget=plan.limit, checkpoints=plan.points, trials=plan.trials, skills=skills, usage=rec.summary())
    data["invalid_test"] = sum(r[7] is None for r in study.details)
    data["invalid_dev"] = sum(r["ids"].count(None) for r in rec.rows if r["stage"] == "开发")
    write_table(folder, "评分汇总",
        "技能 重复序号 题序种子 角色 总题数 答对 相对恢复率 首次达80%的目标调用 开发目标调用 通过项复查数 退化数 退化率", study.totals)
    write_table(folder, "逐题结果",
        "技能 重复序号 角色 观测点 题目 功能项 标准答案 模型作答 匹配 失败类型 无技能组每次都答对", study.details)
    write_table(folder, "开发记录",
        "技能 重复序号 方法 目标调用 开发题 目标输出 修改前 候选 决策后 决策 说明 通过项 总项数 失败类型 旧通过项 候选退化 候选修复 候选净增题数 实际退化 说明卡",
        study.devrows)
    write_table(folder, "功能项",
        "技能 重复序号 方法 目标调用 功能项 题数 通过题数 全部通过 失败类型 候选退化 候选修复 实际退化", study.features)
    fields = ["skill","trial","method","role","stage","point","purpose","returned_model",*TOKENS]
    write_table(folder, "模型用量",
        "请求序号 技能 重复序号 所属组 调用角色 阶段 观测点 用途 服务返回模型 输入Token 输出Token 总Token 无效选项数",
        ([i]+[r[k] for k in fields]+[r["ids"].count(None)] for i,r in enumerate(rec.rows,1)))
    template = (TEMPLATES / "model_report.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    path = folder / "模型评测报告.html"
    path.write_text(template.replace("__MODEL_RESULTS__", payload), encoding="utf-8")
    if (folder/"未完成.json").exists():
        (folder/"未完成.json").rename(folder/"实验参数.json")
    return path

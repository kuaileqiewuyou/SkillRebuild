"""保存选择题、学习笔记和用量。断点重放逐次核对请求，禁止跨实验混用。"""

import csv
from dataclasses import asdict
from datetime import datetime
import hashlib
import json

from .model_config import comparable, profiles, local_endpoints
from .paths import ROOT, TEMPLATES, DATASETS
from .agents.notes import Draft, WRITING, SCHEMA
from .quiz_model import INSTRUCTION
from .toy_rubrics import manual
from .sea_tasks import SKILLS

OUTPUT = ROOT / "模型结果"
TOKENS = ("prompt_tokens", "completion_tokens", "total_tokens")


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def identify(plan, config):
    return digest(
        [
            asdict(plan),
            profiles(config),
            INSTRUCTION,
            WRITING,
            SCHEMA,
            (DATASETS / "sea_tasks.json").read_text(encoding="utf-8"),
            [manual(s) for s in plan.skills],
        ]
    )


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
    summary = {
        "id": fingerprint,
        "plan": asdict(plan),
        "protocol": SCHEMA,
        "local_endpoints": local_endpoints(config),
        "agents": {
            k: {key: p[key] for key in ("model", "temperature", "max_tokens", "timeout")}
            for k, p in profiles(config).items()
        },
    }
    (folder / "未完成.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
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
        return self._record(meta, sheet, sizes)["ids"]

    def write(self, meta, lesson):
        if (
            meta["stage"] != "开发"
            or meta["role"] not in ("basic", "review")
            or meta["role"] != meta["method"]
        ):
            raise ValueError("仅开发阶段的当前学员可撰写本组笔记。")
        record = self._record(meta, lesson, None)
        return Draft(**record["draft"])

    def _record(self, meta, sheet, sizes):
        writing = sizes is None
        key = digest([SCHEMA, meta, sheet, sizes])
        if self.pos < len(self.rows):
            row = self.rows[self.pos]
            if row["id"] != key or any(row.get(k) != v for k, v in meta.items()):
                raise ValueError("断点与本次请求不匹配，请检查配置和脚本版本。")
            if writing:
                data = row.get("draft")
                if (
                    not isinstance(data, dict)
                    or row.get("draft_digest") != digest([key, data])
                    or set(data) != {"skill", "analysis", "error"}
                    or not all(isinstance(v, str) for v in data.values())
                ):
                    raise ValueError("本轮学习笔记断点不完整。")
                parsed = Draft(**data)
                if parsed.error:
                    if parsed.skill or parsed.analysis:
                        raise ValueError("错误记录不应含有候选。")
                elif (
                    Draft.parse(json.dumps({"analysis": parsed.analysis, "skill": parsed.skill})) != parsed
                ):
                    raise ValueError("候选笔记格式错误。")
            elif len(row["ids"]) != len(sizes) or any(
                x is not None and (type(x) is not int or not 1 <= x <= n) for x, n in zip(row["ids"], sizes)
            ):
                raise ValueError("断点与本次请求不匹配，请检查配置和脚本版本。")
        else:
            if self.pos >= self.upper:
                raise ValueError("调用量已达预估上限。")
            reply = (
                self.client.write(meta["role"], sheet)
                if writing
                else self.client.answer(meta["role"], sheet, sizes)
            )
            row = {
                **meta,
                "id": key,
                "ids": reply.ids,
                **reply.usage,
                "returned_model": reply.returned_model,
            }
            if writing:
                row["draft"] = asdict(reply.draft)
                row["draft_digest"] = digest([key, row["draft"]])
            # 若原始开发题无法解析，保留实际已发请求的计费证据，避免重复请求。
            with self.path.open("a", encoding="utf-8") as fp:
                fp.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.rows.append(row)
            if not self.quiet and (self.pos % 10 == 0 or self.upper < 30):
                print(
                    f"已完成 {self.pos + 1} 次，上限 {self.upper}  ·  {meta['stage']}  "
                    f"{meta['skill']}  第 {meta['trial']} 次",
                    flush=True,
                )
        self.pos += 1
        return row

    def snapshot(self, skill, trial, role, point, item):
        """逐轮封存与实际推理相同的正文。输出路径完全由程序指定。"""
        if (
            skill not in SKILLS
            or role not in ("basic", "review")
            or trial not in range(1, 4)
            or point not in range(1, 13)
        ):
            raise ValueError("不支持的课堂版本。")
        root = self.path.parent.resolve()
        folder = root / "skills" / skill / role / f"trial-{trial:02d}" / f"round-{point:02d}"

        def store(path, body):
            if path.resolve() != path:
                raise ValueError("版本文件不得重定向。")
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if path.read_text(encoding="utf-8") != body:
                    raise ValueError("已封存的版本与重放结果不同，请核对批次文件。")
                return
            with path.open("x", encoding="utf-8", newline="\n") as fp:
                fp.write(body)

        for kind in ("candidate", "retained"):
            if item[kind]:
                doc = (
                    f"---\nname: ocean-{skill}-{role}\ndescription: {SKILLS[skill]['title']}课堂学习笔记。\n---\n\n"
                    + item[kind]
                    + "\n"
                )
                store(folder / kind / "SKILL.md", doc)
        store(folder / "decision.json", json.dumps(item, ensure_ascii=False, indent=2) + "\n")

    def summary(self):
        groups = {}
        for r in self.rows:
            key = (r["role"], r["stage"])
            stats = groups.setdefault(
                key,
                dict(
                    role=r["role"],
                    stage=r["stage"],
                    calls=0,
                    missing=0,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                ),
            )
            stats["calls"] += 1
            stats["missing"] += int(any(r[k] is None for k in TOKENS))
            for k in TOKENS:
                if r[k] is not None:
                    stats[k] += r[k]
        return list(groups.values())


def write_table(folder, title, columns, rows):
    with (folder / (title + ".csv")).open("w", encoding="utf-8-sig", newline="") as file:
        out = csv.writer(file)
        out.writerow(columns.split())
        for row in rows:
            out.writerow(
                [
                    "'" + x if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")) else x
                    for x in row
                ]
            )


def report(folder, study, skills, config, *, fixture=False):
    rec, plan = study.transport, study.plan
    if rec.pos != len(rec.rows):
        raise ValueError("当前实验与断点长度不同，未生成混合报告。")
    loaded = {row["returned_model"] for row in rec.rows if row["returned_model"]}
    data = dict(
        mode="协议自测" if fixture else ("试跑" if plan.pilot else "完整实验"),
        comparable=comparable(config) and len(loaded) <= 1,
        local_endpoints=local_endpoints(config),
        models={role: p["model"] for role, p in profiles(config).items()},
        budget=plan.limit,
        checkpoints=plan.points,
        trials=plan.trials,
        skills=skills,
        usage=rec.summary(),
    )
    data["protocol"] = SCHEMA
    data["writes"] = sum("draft" in r for r in rec.rows)
    data["write_errors"] = sum(bool(r.get("draft", {}).get("error")) for r in rec.rows)
    data["invalid_test"] = sum(r[7] is None for r in study.details)
    data["invalid_dev"] = sum(r["ids"].count(None) for r in rec.rows if r["stage"] == "开发")
    write_table(
        folder,
        "评分汇总",
        "技能 重复序号 题序种子 角色 总题数 答对 相对恢复率 首次达80%的目标调用 开发目标调用 通过项复查数 退化数 退化率",
        study.totals,
    )
    write_table(
        folder,
        "逐题结果",
        "技能 重复序号 角色 观测点 题目 功能项 标准答案 模型作答 匹配 失败类型 无技能组每次都答对",
        study.details,
    )
    write_table(
        folder,
        "开发记录",
        "技能 重复序号 方法 目标调用 开发题 目标输出 修改前 候选 决策后 决策 说明 通过项 总项数 失败类型 旧通过项 候选退化 候选修复 候选净增题数 实际退化 说明卡",
        study.devrows,
    )
    write_table(
        folder,
        "功能项",
        "技能 重复序号 方法 目标调用 功能项 题数 通过题数 全部通过 失败类型 候选退化 候选修复 实际退化",
        study.features,
    )
    write_table(
        folder,
        "Skill版本",
        "技能 重复序号 方法 目标调用 差异说明 候选Skill 决策 保留Skill 失败类型 决策依据",
        study.versions,
    )
    fields = ["skill", "trial", "method", "role", "stage", "point", "purpose", "returned_model", *TOKENS]
    write_table(
        folder,
        "模型用量",
        "请求序号 技能 重复序号 所属组 调用角色 阶段 观测点 用途 服务返回模型 输入Token 输出Token 总Token 无效选项数",
        ([i] + [r[k] for k in fields] + [r["ids"].count(None)] for i, r in enumerate(rec.rows, 1)),
    )
    template = (TEMPLATES / "model_report.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    path = folder / "模型评测报告.html"
    path.write_text(template.replace("__MODEL_RESULTS__", payload), encoding="utf-8")
    if (folder / "未完成.json").exists():
        (folder / "未完成.json").rename(folder / "实验参数.json")
    return path

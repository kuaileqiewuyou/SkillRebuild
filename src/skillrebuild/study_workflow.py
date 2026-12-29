"""仓配履约实验。开发期仅使用自建开发题与目标最终答卷，评测器独立执行操作。"""

import json
from random import Random

from . import fulfillment as task_bank
from . import study_metrics
from .study import (
    ANSWER,
    ARMS,
    MAIN,
    REF,
    Experiment,
    _examples,
    _matches,
    _seal,
    _text,
)

EXCEPTIONS = "references/例外.md"
ORDER = (MAIN, REF, EXCEPTIONS, MAIN)
STRATEGIES = (
    "按明细顺序依次处理",
    "先分例外和正常订单",
    "按仓库分别计算再合并",
    "先明确运输条件再处理各行",
    "列条件表，标明优先级",
    "先检查能否整单履约，然后按可发量决策",
)


def arm_order(seed, repeat, index):
    # Balance service order across repeats without changing any group's prompt.
    keys = list(ARMS)
    Random(seed + index * 10007).shuffle(keys)
    offset = (repeat - 1) % len(keys)
    return keys[offset:] + keys[:offset]


def selection(evidence, size):
    scores = [sum(_matches(entry["target"], entry["answers"][i]) for entry in evidence) for i in range(size)]
    return scores, scores.index(max(scores))


class Workflow(Experiment):
    def answer(self, role, question, files, purpose):
        instruction = (
            ANSWER
            + ("\n业务资料\n" + _text(files) if files else "")
            + "\n本步交付接口优先于资料中的格式说明。\n"
            + self.task.brief
        )
        return self.ask(role, instruction, question, purpose)

    def draft(self, prompt, purpose):
        return super().draft(
            "说明应适用于先提交拣货操作单、再汇总为交付单的两步流程。把业务规则与输出格式分开。\n" + prompt,
            purpose,
        )

    def develop(self):
        trial = self.trial
        design = self.batch["allocation"]
        budget = self.batch["budget"]
        deck = iter(self.task.dev(trial["seed"])[:budget])
        samples = []
        trial["observations"] = []

        def observe(stage):
            question = next(deck)
            final = self.answer("target", question, self.task.files, "取得开发答复")
            samples.append((question, final))
            trial["observations"].append({"question": question, "target": final})
            self.event(stage, f"开发题 {len(samples)} / {budget}", f"输入  {question}\n最终答复  {final}")
            return question, final

        self.event(0, "读取开发题", f"题序种子 {trial['seed']}。仅使用公开题面和开发答复。")
        notes = ""
        for start in range(0, design["infer"], 4):
            chunk = [observe(0) for _ in range(min(4, design["infer"] - start))]
            notes = self.draft(
                "在已有记录基础上整理本组订单的出库分配、配送、运费、例外和未决边界。"
                "\n已有记录\n" + notes + "\n新样例\n" + _examples(chunk),
                "归纳属性",
            )
            self.event(0, "更新属性记录", notes)
        context = notes + "\n开发样例\n" + _examples(samples)
        common = {
            REF: self.draft("仅写常规分配、路由和计算规则。\n" + context, "编写规则表"),
            EXCEPTIONS: self.draft("仅写边界与例外，具体说明判断顺序和优先级。\n" + context, "编写例外表"),
        }
        options = []
        for index, method in enumerate(STRATEGIES[: design["plans"]]):
            name = f"生成方案 {chr(65 + index)}"
            main = self.draft(
                "为仓配履约编写主文件，" + method + "。\n" + context + "\n配套表\n" + _text(common), name
            )
            options.append({MAIN: main, **common})
            self.event(1, name, main, options[-1])

        def select(stage, variants, amount, name):
            evidence = []
            for _ in range(amount):
                question, final = observe(stage)
                replies = [
                    self.answer("builder", question, files, f"对照候选 {chr(i + 65)}")
                    for i, files in enumerate(variants)
                ]
                evidence.append({"question": question, "target": final, "answers": replies})
            scores, winner = selection(evidence, len(variants))
            chosen = variants[winner].copy()
            trial["comparisons"].append(
                {"name": name, "candidates": variants, "scores": scores, "selected": winner, "evidence": evidence}
            )
            trial["checkpoints"].append({"calls": len(samples), "files": chosen, "digest": _seal(chosen)})
            tie = "（同分，顺序优先）" if scores.count(max(scores)) > 1 else ""
            detail = "匹配字段数  " + "    ".join(f"{chr(i + 65)} {n}" for i, n in enumerate(scores))
            detail += "\n" + "\n\n".join(
                "开发题  "
                + e["question"]
                + "\n目标  "
                + e["target"]
                + "\n"
                + "\n".join(f"{chr(i + 65)}  {s}" for i, s in enumerate(e["answers"]))
                for e in evidence
            )
            self.event(stage, f"{name} · 保留 {chr(65 + winner)}{tie}", detail, chosen)
            return chosen

        files = select(1, options, design["select"], "比较整体方案")
        for name, n in zip(ORDER[1:], design["refine"], strict=True):
            variants = [files]
            for index in range(1, design["versions"]):
                emphasis = "优先修正与开发答复不符的规则。" if index == 1 else "核对边界和分支优先级，减少歧义。"
                prompt = (
                    f"仅改写 {name} 的正文。{emphasis}\n已选文件\n"
                    + _text(files)
                    + "\n最近观察\n"
                    + _examples(samples)
                )
                proposal = self.draft(prompt, "修订 " + name)
                variants.append({**files, name: proposal})
                self.event(2, f"候选 {chr(65 + index)} · {name}", proposal, variants[-1])
            files = select(2, variants, n, "复核 " + name)
        trial["files"] = files.copy()
        trial["digest"] = _seal(files)
        self.event(3, "封存三份文件", f"第 {trial['index']} 次重建已完成。文件指纹 {trial['digest'][:16]}", files)

    def solve(self, question, files, label):
        # First materialize a real operation in the simulator. Only its state, never
        # the verifier result or any reference solution, may reach the final call.
        skill = "\n可用技能\n" + _text(files) if files else ""
        instruction = ANSWER + skill + "\n本步操作接口优先于资料中的格式说明。\n" + task_bank.ACTION_BRIEF
        schema = task_bank.ACTION_SCHEMA if "evaluator" in self.batch.get("on_device", []) else None
        raw = self.ask(
            "evaluator",
            instruction,
            question + "\n现在只提交甲东、甲西、乙东、乙西、运输五项，按平铺的 JSON 对象返回。",
            label + " · 提交操作",
            schema,
        )
        applied = task_bank.execute(question, raw)
        state = json.dumps(applied["state"], ensure_ascii=False, separators=(",", ":"))
        prompt = "订单\n" + question + "\n已执行操作产生的库存和配送记录\n" + state + "\n据此生成最终交付单。"
        final = self.answer("evaluator", prompt, files, label + " · 交付结果")
        return {
            "action": raw,
            "state": applied["state"],
            "behavior": applied["checks"],
            "text": final,
            "checks": self.task.grade(question, final),
        }

    def evaluate(self):
        trial = self.trial
        if _seal(trial["files"]) != trial["digest"]:
            raise ValueError("封存文件发生变化。")
        materials = {"plain": {}, "original": self.task.files, "rebuilt": trial["files"]}
        labels = {"plain": "无技能", "original": "原始", "rebuilt": "重建"}
        questions = self.task.test()
        total = self.batch["eval_repeats"]
        self.event(
            4, "独立留出评测", f"每组 {len(questions)} 道题，每题 {total} 次，每次先执行操作，再提交交付单。"
        )
        for repeat in range(1, total + 1):
            for i, question in enumerate(questions, 1):
                row = {"question": question, "category": task_bank.category(question), "repeat": repeat}
                for key in arm_order(trial["seed"], repeat, i):
                    row[key] = self.solve(question, materials[key], labels[key])
                trial["rows"].append(row)
                details = []
                for key, title in labels.items():
                    a = row[key]
                    details.append(
                        f"{title}组   整题{'成功' if all(a['checks'].values()) else '未通过'}"
                        f"   行为 {sum(a['behavior'].values())}/{len(a['behavior'])}"
                    )
                self.event(
                    4, f"第 {repeat}/{total} 轮 · {row['category']} {i}/{len(questions)}", "\n".join(details)
                )
        trial["points"].append({"calls": trial["target_calls"], **study_metrics.point(trial["rows"])})

    def finish(self, rows):
        self.batch.update(
            summary=study_metrics.summarize(rows),
            by_task=study_metrics.by_task(rows),
            intervals=study_metrics.intervals(rows, seed=self.batch["seed"]),
        )

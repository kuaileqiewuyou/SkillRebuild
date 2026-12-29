"""桌面端工作线程调用的实验入口，不依赖图形界面。"""

from copy import deepcopy
import json
import os
from pathlib import Path

for key in ("LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGSMITH_TRACING_V2"):
    os.environ[key] = "false"

from langsmith import tracing_context

from skillrebuild import model_outputs
from skillrebuild.agents.notes import SCHEMA
from skillrebuild.classroom_bank import SKILLS
from skillrebuild.model_outputs import Recorder, begin, report
from skillrebuild.model_study import BATCH, Plan, Study
from skillrebuild.quiz_model import Classroom, ModelError
from skillrebuild.toy_rubrics import question_text


class Cancelled(Exception):
    """当前请求已结束，不再发起后续请求。"""


def _stop_if_requested(cancelled):
    if cancelled():
        raise Cancelled("已停止实验。")


class _LiveRecorder(Recorder):
    def __init__(self, client, folder, upper, progress, cancelled, activity=None):
        super().__init__(client, folder, upper, quiet=True)
        self.progress = progress
        self.cancelled = cancelled
        self.reused = len(self.rows)
        self.activity = activity

    def start(self, action, skill, trial, method, role, point, *, requests=1, **details):
        """发出当前步骤的公开信息。多批次评分仅在全部复用时标记为重放。"""
        _stop_if_requested(self.cancelled)
        context = dict(skill=skill, trial=trial, method=method, role=role, point=point,
                       replay=self.pos + requests <= self.reused)
        self.activity(dict(kind=action + "_start", **context, **details))
        return context

    def write(self, meta, lesson):
        if self.activity is None:
            return super().write(meta, lesson)
        context = self.start("write", meta["skill"], meta["trial"], meta["method"], meta["role"], meta["point"])
        draft = super().write(meta, lesson)
        self.activity(dict(kind="write_done", **context, analysis=draft.analysis,
                           candidate=draft.skill, error=draft.error))
        return draft

    def snapshot(self, skill, trial, role, point, item):
        super().snapshot(skill, trial, role, point, item)
        if self.activity is not None:
            # 等版本成功封存再更新界面。观察者拿到副本，不能改动评分和报告的数据。
            self.activity(dict(kind="decision", skill=skill, trial=trial, method=role, role=role,
                               point=point, replay=self.pos <= self.reused, item=deepcopy(item)))

    def _record(self, meta, sheet, sizes):
        _stop_if_requested(self.cancelled)
        replay = self.pos < self.reused
        # 底层先核对断点或落盘，再更新进度，停止时可保留刚收到的答卷。
        record = super()._record(meta, sheet, sizes)
        title = SKILLS[meta["skill"]]["title"]
        stage = "核对断点" if replay else meta["stage"]
        self.progress(
            self.pos, self.upper, f"{title} · 第 {meta['trial']} 次 · {stage} · {meta['purpose']}"
        )
        return record


class _LiveStudy(Study):
    """沿用实验引擎的答题与评分，只向界面转发学习题和已解析的答卷。"""

    def ask(self, role, questions, card, label):
        if self.stage != "开发":
            return super().ask(role, questions, card, label)
        action = {"开发题": "target", "保留版复测": "attempt", "候选复核": "test"}[label]
        details = {"question": question_text(self.skill, questions[-1])} if action == "target" else {}
        context = self.transport.start(action, self.skill, self.trial, self.method, role, self.point, **details)
        answers = super().ask(role, questions, card, label)
        # 影子两次重做的卷子包含往轮旧题，最后一项才是本轮题目。
        self.transport.activity(dict(kind=action + "_done", **context, answer=answers[-1]))
        return answers

    def score(self, role, questions, card, point):
        total = len(questions)
        context = self.transport.start("score", self.skill, self.trial, role, role, point,
                                       requests=(total + BATCH - 1) // BATCH, total=total)
        hits = super().score(role, questions, card, point)
        self.transport.activity(dict(kind="score_done", **context, total=total, hits=hits))
        return hits


def _check(client, config, progress, cancelled):
    selected = {}
    for role, name in config["agents"].items():
        selected.setdefault(name, role)
    total = len(selected)
    failures = []
    progress(0, total, "正在检查模型连接")
    for index, (name, role) in enumerate(selected.items(), 1):
        _stop_if_requested(cancelled)
        try:
            reply = client.check(role)
            if reply.ids != [2]:
                raise ModelError("已连接，但未按要求作答，请检查模型与输出设置。")
            status = f"{name} 检查通过"
        except ModelError as exc:
            status = f"{name} 检查失败。{exc}"
            failures.append(status)
        progress(index, total, status)
    _stop_if_requested(cancelled)
    if failures:
        raise ModelError("\n".join(failures))
    return None, f"{total} 个模型配置均已通过连接检查。"


def run_job(mode, config, secrets, seed, budget, interval, resume, progress, cancelled,
            activity=None, only_skill=None):
    """返回 (HTML 报告路径或 None, 结果摘要)。请求上限可能高于实际用量。"""
    if mode not in ("check", "pilot", "full"):
        raise ValueError("请选择有效的实验模式。")
    _stop_if_requested(cancelled)
    with tracing_context(enabled=False):
        client = Classroom(config, secrets)
        try:
            if mode == "check":
                return _check(client, config, progress, cancelled)

            plan = Plan(mode == "pilot", seed, budget, interval, only_skill)
            progress(0, plan.upper, "正在查找断点" if resume else "正在准备实验")
            _stop_if_requested(cancelled)
            if isinstance(resume, Path):
                # 桌面端选择具体批次，同参数的其他断点不应被误续跑。
                folder = resume
                marker = folder / "未完成.json"
                if (
                    folder.parent != model_outputs.OUTPUT
                    or folder.is_symlink()
                    or not marker.is_file()
                    or marker.is_symlink()
                    or (folder / "逐次调用.jsonl").is_symlink()
                ):
                    raise ValueError("此断点已失效或与当前模型配置不一致，未调用模型。")
                saved = json.loads(marker.read_text(encoding="utf-8"))
                if not isinstance(saved, dict) or saved.get("protocol") != SCHEMA:
                    raise ValueError("实验协议不同，请新建批次。旧结果仍可查看，未调用模型。")
                if saved.get("id") != model_outputs.identify(plan, config):
                    raise ValueError("此断点与当前模型配置或实验参数不一致，未调用模型。")
            else:
                folder = begin(plan, config, resume)
            rec = _LiveRecorder(client, folder, plan.upper, progress, cancelled, activity)
            study = _LiveStudy(plan, rec) if activity is not None else Study(plan, rec)
            skills = study.run()
            _stop_if_requested(cancelled)
            path = report(folder, study, skills, config)
            message = f"实验完成，本次发送 {rec.pos - rec.reused} 次请求"
            runs = [run for skill in skills for run in skill["runs"]]
            rollbacks = sum(run["review"]["rollbacks"] for run in runs)
            disagreements = sum(run["teacher_disagreements"] for run in runs)
            message += f"，复查组回退 {rollbacks} 次，目标对同题作答不一致 {disagreements} 次"
            invalid = sum(bool(r.get("draft", {}).get("error")) for r in rec.rows)
            if invalid:
                message += f"，{invalid} 次撰写无效，请查看 Skill 版本"
            if rec.reused:
                message += f"，复用 {rec.reused} 条已有记录"
            return path, message + "。"
        finally:
            client.close()

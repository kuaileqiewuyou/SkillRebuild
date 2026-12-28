"""桌面端工作线程调用的实验入口，不依赖图形界面。"""

from pathlib import Path
import json

# run_lab 在导入实验引擎前关闭跟踪，桌面端沿用同样的设置。
from skillrebuild import run_lab
from langsmith import tracing_context

from skillrebuild import model_outputs
from skillrebuild.model_outputs import Recorder, begin, report
from skillrebuild.model_study import Plan, Study
from skillrebuild.quiz_model import Classroom, ModelError
from skillrebuild.sea_tasks import SKILLS


class Cancelled(Exception):
    """当前请求已结束，不再发起后续请求。"""


def _stop_if_requested(cancelled):
    if cancelled():
        raise Cancelled("已停止实验。")


class _LiveRecorder(Recorder):
    def __init__(self, client, folder, upper, progress, cancelled):
        super().__init__(client, folder, upper, quiet=True)
        self.progress = progress
        self.cancelled = cancelled
        self.reused = len(self.rows)

    def ask(self, meta, sheet, sizes):
        _stop_if_requested(self.cancelled)
        replay = self.pos < self.reused
        # 底层先核对断点或落盘，再更新进度，停止时可保留刚收到的答卷。
        ids = super().ask(meta, sheet, sizes)
        title = SKILLS[meta["skill"]]["title"]
        stage = "核对断点" if replay else meta["stage"]
        self.progress(self.pos, self.upper, f"{title} · 第 {meta['trial']} 次 · {stage}")
        return ids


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


def _offline(seed, budget, progress, cancelled):
    progress(0, 2, "正在运行离线规则模拟")
    _stop_if_requested(cancelled)
    data = run_lab.run_experiment(seed, budget)
    progress(1, 2, "正在保存报告和明细")
    _stop_if_requested(cancelled)
    path = run_lab.save_report(data, run_lab.ROOT / "实验结果")
    progress(2, 2, "规则模拟已完成")
    return path, f"规则模拟已完成，共 {data['development_calls']} 次本地开发调用。"


def run_job(mode, config, secrets, seed, budget, interval, resume, progress, cancelled):
    """返回 (HTML 报告路径或 None, 结果摘要)。请求上限可能高于实际用量。"""
    if mode not in ("offline", "check", "pilot", "full"):
        raise ValueError("请选择有效的实验模式。")
    _stop_if_requested(cancelled)
    with tracing_context(enabled=False):
        if mode == "offline":
            return _offline(seed, budget, progress, cancelled)

        client = Classroom(config, secrets)
        try:
            if mode == "check":
                return _check(client, config, progress, cancelled)

            plan = Plan(mode == "pilot", seed, budget, interval)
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
                    or json.loads(marker.read_text(encoding="utf-8")).get("id")
                    != model_outputs.identify(plan, config)
                ):
                    raise ValueError("此断点已失效或与当前模型配置不一致，未调用模型。")
            else:
                folder = begin(plan, config, resume)
            rec = _LiveRecorder(client, folder, plan.upper, progress, cancelled)
            study = Study(plan, rec)
            skills = study.run()
            _stop_if_requested(cancelled)
            path = report(folder, study, skills, config)
            message = f"实验完成，本次发送 {rec.pos - rec.reused} 次请求"
            if rec.reused:
                message += f"，复用 {rec.reused} 条已有记录"
            return path, message + "。"
        finally:
            client.close()

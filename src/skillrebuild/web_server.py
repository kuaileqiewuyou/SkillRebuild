"""SkillRebuild Studio 本地 HTTP API 与静态前端服务（仅使用 Python 标准库）。"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
import json
import mimetypes
import os
import subprocess
import sys
import threading
import uuid

from . import ocean_archive
from .classroom_bank import SKILLS
from .ocean_cards import NAMES, PLANS, PUBLIC
from .ocean_method import PROTOCOL, STAGES, build_batch, replay_files, steps
from .paths import ROOT
from .toy_rubrics import feature

STAGE_BLURBS = (
    "",
    "仅观察自建练习的最终答复，记录已归纳的特征与尚不确定的边界范围。",
    "并排比较预设的课堂方案。只有当两案对剩余开发题给出不同结果时才增加调用，否则标为未决。",
    "保持文件结构先复核规则表 rules.json，再固定规则表核对说明文件 SKILL.md，每项选择均可追溯。",
    "封存 SKILL.md 与 rules.json 两份文本文件，并按内置格式独立复读，核验无损一致。",
    "全部试次封存完毕后，统一在 24 道留出题上对照无技能、重建版与原始规则的表现。",
)

PAPER_SCOPE = (
    {
        "stage": 1,
        "section": "§ 5.2",
        "title": STAGES[1],
        "purpose": "归纳目标技能在任务输出中呈现的行为特征与边界规律。",
        "local": "仅考察内置三项海洋例题与手写规则可表达的特征，使用固定开发题集，不包含开放任务生成。",
    },
    {
        "stage": 2,
        "section": "§ 5.3",
        "title": STAGES[2],
        "purpose": "生成多种竞争解释方案，通过差异化查询在预算内裁决胜出方案。",
        "local": "每项技能预设三种课堂草案并在剩余开发题中寻找分歧点；无分歧或预算耗尽时如实记录未决。",
    },
    {
        "stage": 3,
        "section": "§ 5.4",
        "title": STAGES[3],
        "purpose": "按文件粒度逐一验证与修缮技能包中的配套配置、脚本与说明指令。",
        "local": "仅对 rules.json 与 SKILL.md 两份静态文本做去重与已见答卷一致性复核，不执行任何外部脚本。",
    },
    {
        "stage": 4,
        "section": "§ 5.5",
        "title": STAGES[4],
        "purpose": "将验证通过的各文件离线组装为完整可复用的技能包。",
        "local": "封存 rules.json 与 SKILL.md 并通过固定解析器复读验证，组装阶段不消耗目标调用预算。",
    },
    {
        "stage": 5,
        "section": "§ 6",
        "title": STAGES[5],
        "purpose": "在独立留出任务上对比无技能基线、重建技能与原始技能的任务成功率与行为效用。",
        "local": "所有试次封存后统一在 24 道留出题上按整题答对数评分；原始规则即标准答案，故原始组恒满分。",
    },
)

SKILL_META = {
    "tide": {
        "short": "区间分类",
        "focus": "0–99 整数读数阈值推断",
        "group_note": "按读数等宽分为 4 组，仅用于观察开发题覆盖分布，与真实潮位分界无关。",
    },
    "flag": {
        "short": "符号组合",
        "focus": "6×6 地点与作业因子解耦",
        "group_note": "按旗语首字母 A–F 分组。每条旗语由一个地点字母与一个作业数字组成。",
    },
    "buoy": {
        "short": "数值统计",
        "focus": "四通道统计算子辨识",
        "group_note": "按浮标通道 A–D 分组。每题包含 5 个互异整数读数，对应一种预设统计量。",
    },
}

# 原论文 arXiv 2608.26733v1 第 10 页表 4（Output 条件下 5 项留出任务，千分位整数保存）
TABLE4_GROUPS = ("无技能", "claude-opus-5", "gpt-5.6-sol", "kimi-k3", "原始技能")
_TABLE4_ROWS = (
    ("蛋白质表达", (571, 786), (1000, 1000), (857, 929), (1000, 1000), (714, 857)),
    ("机场规划", (0, 357), (143, 500), (286, 571), (0, 500), (286, 571)),
    ("采购规划", (1000, 1000), (857, 857), (571, 643), (1000, 1000), (1000, 1000)),
    ("网络入侵", (0, 153), (0, 714), (0, 398), (0, 602), (1000, 1000)),
    ("依赖审计", (0, 536), (0, 750), (143, 786), (714, 929), (143, 786)),
)
_TABLE4_MEANS = ((314, 566), (400, 764), (371, 665), (543, 806), (629, 843))
_TABLE4_NORMS = ((0, 0), (273, 716), (182, 358), (727, 868), (1000, 1000))


def _table4_payload() -> dict:
    def totals(idx: int) -> tuple[int, int]:
        return (
            sum(row[idx + 1][0] for row in _TABLE4_ROWS),
            sum(row[idx + 1][1] for row in _TABLE4_ROWS),
        )

    low = totals(0)
    high = totals(len(TABLE4_GROUPS) - 1)
    groups = []
    for idx, name in enumerate(TABLE4_GROUPS):
        score = totals(idx)
        computed_mean = [score[0] / (1000 * len(_TABLE4_ROWS)), score[1] / (1000 * len(_TABLE4_ROWS))]
        computed_norm = [
            (score[0] - low[0]) / (high[0] - low[0]),
            (score[1] - low[1]) / (high[1] - low[1]),
        ]
        groups.append(
            {
                "id": name,
                "index": idx,
                "is_model": 0 < idx < len(TABLE4_GROUPS) - 1,
                "computed_mean": {"sr": computed_mean[0], "u": computed_mean[1]},
                "published_mean": {"sr": _TABLE4_MEANS[idx][0] / 1000, "u": _TABLE4_MEANS[idx][1] / 1000},
                "computed_norm": {"nsr": computed_norm[0], "nu": computed_norm[1]},
                "published_norm": {"nsr": _TABLE4_NORMS[idx][0] / 1000, "nu": _TABLE4_NORMS[idx][1] / 1000},
            }
        )
    tasks = []
    for row in _TABLE4_ROWS:
        tasks.append(
            {
                "name": row[0],
                "scores": {
                    TABLE4_GROUPS[i]: {"sr": row[i + 1][0] / 1000, "u": row[i + 1][1] / 1000}
                    for i in range(len(TABLE4_GROUPS))
                },
            }
        )
    return {
        "source": "arXiv 2608.26733v1 · Table 4 (Output Condition)",
        "groups": groups,
        "tasks": tasks,
    }


def _skills_payload() -> list[dict]:
    items = []
    for key, entry in SKILLS.items():
        groups: dict[str, list] = {}
        raw_dev = []
        for q in entry["dev"]:
            g = feature(key, q)
            if key == "buoy":
                channel, readings = q
                display = f"{channel}: " + "、".join(map(str, readings))
                raw_dev.append({"group": g, "channel": channel, "readings": list(readings), "label": display})
                groups.setdefault(g, []).append("、".join(map(str, readings)))
            elif key == "flag":
                raw_dev.append({"group": g, "code": q, "letter": q[0], "digit": q[1], "label": q})
                groups.setdefault(g, []).append(str(q))
            else:
                raw_dev.append({"group": g, "value": q, "label": str(q)})
                groups.setdefault(g, []).append(str(q))
        meta = SKILL_META[key]
        items.append(
            {
                "key": key,
                "title": NAMES[key],
                "short": meta["short"],
                "focus": meta["focus"],
                "description": entry["description"],
                "public_assumption": PUBLIC[key],
                "plans": list(PLANS[key]),
                "group_note": meta["group_note"],
                "dev_count": len(entry["dev"]),
                "test_count": len(entry["test"]),
                "dev_groups": [{"group": g, "values": vals} for g, vals in sorted(groups.items())],
                "dev_items": raw_dev,
            }
        )
    return items


def _batch_summary(batch: dict) -> dict:
    runs = batch.get("runs", [])
    total_calls = sum(r["calls"] for r in runs)
    total_hits = sum(r["hits"] for r in runs)
    total_questions = sum(len(r["rows"]) for r in runs)
    rates = [r["rate"] for r in runs if r["rate"] is not None]
    by_skill = []
    for key in batch["skills"]:
        group = [r for r in runs if r["skill"] == key]
        g_rates = [r["rate"] for r in group if r["rate"] is not None]
        by_skill.append(
            {
                "skill": key,
                "title": NAMES[key],
                "hits": sum(r["hits"] for r in group),
                "total": sum(len(r["rows"]) for r in group),
                "calls": sum(r["calls"] for r in group),
                "avg_rate": mean(g_rates) if g_rates else None,
            }
        )
    return {
        "id": batch["id"],
        "started": batch["started"],
        "seed": batch["seed"],
        "budget": batch["budget"],
        "trials": batch["trials"],
        "skills": batch["skills"],
        "run_count": len(runs),
        "total_calls": total_calls,
        "total_hits": total_hits,
        "total_questions": total_questions,
        "avg_rate": mean(rates) if rates else None,
        "by_skill": by_skill,
        "bank_sha256": batch.get("bank_sha256", ""),
    }


def list_enriched_batches(root: Path) -> list[dict]:
    items = []
    for summary in ocean_archive.list_batches(root):
        try:
            batch = ocean_archive.load(root, summary["id"])
        except (OSError, ValueError):
            continue
        items.append(_batch_summary(batch))
    return items


def verify_batch(root: Path, batch_id: str) -> dict:
    """与 run_ocean.verify 保持完全一致的独立复核逻辑。"""
    saved = ocean_archive.load(root, batch_id)
    params = {k: saved[k] for k in ("skills", "budget", "seed", "trials")}
    fresh = build_batch(**params)
    fresh.update(id=batch_id, started=saved["started"])
    if fresh.get("bank_sha256") != saved.get("bank_sha256"):
        raise ValueError("题库 SHA-256 摘要不一致，无法用当前题库复现该批次。")
    if fresh != saved:
        raise ValueError("重算结果与归档批次 JSON 存在差异，请核查阶段记录、封存文件与留出答卷。")
    folder = root.resolve() / "复现实验" / batch_id
    checked_files = 0
    with TemporaryDirectory() as tmp:
        expected = ocean_archive.save(Path(tmp), fresh)
        for src in expected.rglob("*"):
            if not src.is_file():
                continue
            rel = src.relative_to(expected)
            actual = folder / rel
            if actual.resolve() != actual or actual.is_symlink() or not actual.is_file():
                raise ValueError(f"归档文件缺失或存在重定向：{rel}")
            if actual.read_bytes() != src.read_bytes():
                raise ValueError(f"归档文件与当前版本字节比对不一致：{rel}")
            checked_files += 1
    for run in saved["runs"]:
        directory = folder / "skills" / run["skill"] / f"trial-{run['trial']:02d}"
        files = {name: (directory / name).read_text(encoding="utf-8") for name in run["files"]}
        if replay_files(run["skill"], files) != [row["answer"] for row in run["rows"]]:
            raise ValueError(f"{run['title']} 第 {run['trial']} 次封存文件独立复读与留出答卷不一致。")
    return {
        "ok": True,
        "batch_id": batch_id,
        "checked_files": checked_files,
        "replayed_runs": len(saved["runs"]),
        "bank_sha256": saved.get("bank_sha256", ""),
        "message": f"复核通过：重算结果、{checked_files} 份归档文件及 {len(saved['runs'])} 次封存技能复读完全一致。",
    }


def _legacy_summary(root: Path) -> list[dict]:
    folder = Path(root).resolve() / "实验结果"
    if not folder.is_dir():
        return []
    entries = []
    for child in sorted(folder.iterdir(), key=lambda p: p.name, reverse=True):
        if child.is_dir() and not child.name.startswith("."):
            entries.append({"id": child.name, "has_report": (child / "实验报告.html").is_file()})
    return entries[:12]


def _import_chat_helpers(root: Path):
    root_str = str(root.resolve())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    from desktop.chat_answers import answer
    from desktop.chat_intent import parse

    return parse, answer


class RunManager:
    """线程安全地管理单步演算会话。未完成的会话不会写入归档。"""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._lock = threading.Lock()
        self._sessions: dict[str, dict] = {}

    def start(self, skills: list[str], budget: int, seed: int, trials: int) -> dict:
        gen = steps(skills=skills, budget=budget, seed=seed, trials=trials)
        meta = [
            {"index": i, "skill": key, "title": NAMES[key], "trial": n + 1, "seed": seed + n}
            for i, (key, n) in enumerate((k, t) for k in skills for t in range(trials))
        ]
        run_id = uuid.uuid4().hex[:16]
        with self._lock:
            if len(self._sessions) > 8:
                oldest = next(iter(self._sessions))
                old = self._sessions.pop(oldest)
                old["gen"].close()
            self._sessions[run_id] = {
                "gen": gen,
                "params": {"skills": list(skills), "budget": budget, "seed": seed, "trials": trials},
                "meta": meta,
                "step_count": 0,
            }
        return {"run_id": run_id, "params": {"skills": list(skills), "budget": budget, "seed": seed, "trials": trials}, "meta": meta}

    def step(self, run_id: str, count: int = 1, fast_forward: bool = False) -> dict:
        with self._lock:
            session = self._sessions.get(run_id)
            if not session:
                raise KeyError("该演算会话已结束或不存在。")
            emitted = []
            done_batch = None
            limit = 10000 if fast_forward else max(1, min(int(count), 100))
            for _ in range(limit):
                try:
                    run_index, event = next(session["gen"])
                    session["step_count"] += 1
                    emitted.append({"run_index": run_index, "event": event})
                except StopIteration as finished:
                    done_batch = finished.value
                    self._sessions.pop(run_id, None)
                    break
                except Exception:
                    self._sessions.pop(run_id, None)
                    raise
        saved = False
        save_error = ""
        summary = None
        if done_batch is not None:
            try:
                ocean_archive.save(self.root, done_batch)
                saved = True
            except (OSError, ValueError) as exc:
                save_error = str(exc)
            summary = _batch_summary(done_batch)
        return {
            "events": emitted,
            "done": done_batch is not None,
            "batch": done_batch,
            "summary": summary,
            "saved": saved,
            "save_error": save_error,
        }

    def cancel(self, run_id: str) -> bool:
        with self._lock:
            session = self._sessions.pop(run_id, None)
        if not session:
            return False
        session["gen"].close()
        return True

    def close_all(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            session["gen"].close()


def _open_in_explorer(path: Path) -> bool:
    if not path.is_dir():
        return False
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except OSError:
        return False


def create_server(
    root: Path = ROOT,
    dist_dir: Path | None = None,
    host: str = "127.0.0.1",
    port: int = 0,
) -> ThreadingHTTPServer:
    root = Path(root).resolve()
    dist = Path(dist_dir).resolve() if dist_dir else (root / "frontend" / "dist").resolve()
    manager = RunManager(root)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, payload: object, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, data: bytes, content_type: str, status: int = HTTPStatus.OK, csp: str | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if csp:
                self.send_header("Content-Security-Policy", csp)
            self.end_headers()
            self.wfile.write(data)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 2_000_000:
                raise ValueError("请求体过大。")
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("请求体必须为 JSON 对象。")
            return data

        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            try:
                if path == "/api/health":
                    self._send_json({"ok": True, "protocol": PROTOCOL})
                    return
                if path == "/api/bootstrap":
                    batches = list_enriched_batches(root)
                    latest = None
                    if batches:
                        try:
                            latest = ocean_archive.load(root, batches[0]["id"])
                        except (OSError, ValueError):
                            latest = None
                    self._send_json(
                        {
                            "protocol": PROTOCOL,
                            "stages": [
                                {"id": i, "name": STAGES[i], "blurb": STAGE_BLURBS[i]}
                                for i in range(1, len(STAGES))
                            ],
                            "skills": _skills_payload(),
                            "paper_scope": list(PAPER_SCOPE),
                            "table4": _table4_payload(),
                            "batches": batches,
                            "latest_batch": latest,
                            "legacy_batches": _legacy_summary(root),
                        }
                    )
                    return
                if path == "/api/batches":
                    self._send_json({"batches": list_enriched_batches(root)})
                    return
                if path.startswith("/api/batches/"):
                    parts = [p for p in path[len("/api/batches/") :].split("/") if p]
                    if len(parts) == 1:
                        batch = ocean_archive.load(root, parts[0])
                        self._send_json({"batch": batch, "summary": _batch_summary(batch)})
                        return
                    if len(parts) == 2 and parts[1] == "report":
                        batch_id = parts[0]
                        ocean_archive.load(root, batch_id)
                        report_path = root / "复现实验" / batch_id / "结果报告.html"
                        if not report_path.is_file():
                            self._send_json({"error": "该批次缺少 HTML 报告。"}, HTTPStatus.NOT_FOUND)
                            return
                        self._send_bytes(
                            report_path.read_bytes(),
                            "text/html; charset=utf-8",
                            csp="default-src 'none'; style-src 'unsafe-inline'",
                        )
                        return
                self._serve_static(path)
            except (ValueError, KeyError, FileNotFoundError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except OSError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_POST(self) -> None:
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            try:
                body = self._read_json()
                if path == "/api/runs/start":
                    skills = body.get("skills", list(NAMES))
                    budget = int(body.get("budget", 12))
                    seed = int(body.get("seed", 42))
                    trials = int(body.get("trials", 1))
                    self._send_json(manager.start(skills, budget, seed, trials))
                    return
                if path.startswith("/api/runs/"):
                    parts = [p for p in path[len("/api/runs/") :].split("/") if p]
                    if len(parts) == 2 and parts[1] == "step":
                        res = manager.step(
                            parts[0],
                            count=int(body.get("count", 1)),
                            fast_forward=bool(body.get("fast_forward", False)),
                        )
                        self._send_json(res)
                        return
                    if len(parts) == 2 and parts[1] == "cancel":
                        self._send_json({"cancelled": manager.cancel(parts[0])})
                        return
                if path.startswith("/api/batches/") and path.endswith("/verify"):
                    parts = [p for p in path[len("/api/batches/") :].split("/") if p]
                    if len(parts) == 2 and parts[1] == "verify":
                        self._send_json(verify_batch(root, parts[0]))
                        return
                if path == "/api/open-folder":
                    target = body.get("target", "root")
                    if target == "root":
                        folder = root
                    elif target == "legacy":
                        folder = root / "实验结果" if (root / "实验结果").is_dir() else root
                    elif target == "batch":
                        batch_id = body.get("batch_id", "")
                        ocean_archive.load(root, batch_id)
                        folder = root / "复现实验" / batch_id
                    else:
                        raise ValueError("不支持的目录目标。")
                    ok = _open_in_explorer(folder)
                    self._send_json({"ok": ok, "path": str(folder)})
                    return
                if path == "/api/assistant":
                    self._handle_assistant(body)
                    return
                self._send_json({"error": "未知接口路径。"}, HTTPStatus.NOT_FOUND)
            except (ValueError, KeyError, TypeError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except OSError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def _handle_assistant(self, body: dict) -> None:
            parse, answer = _import_chat_helpers(root)
            text = str(body.get("text", "")).strip()
            req = parse(text)
            kind = req["kind"]
            defaults = body.get("defaults") or {}
            default_budget = int(defaults.get("budget", 12))
            default_trials = int(defaults.get("trials", 1))
            default_seed = int(defaults.get("seed", 42))
            focus = body.get("focus") or [None, None]
            last_skill = focus[0] if isinstance(focus, list) and len(focus) == 2 else None
            last_trial = focus[1] if isinstance(focus, list) and len(focus) == 2 else None
            batch_id = body.get("batch_id")

            def resolve_batch(prefer_latest: bool = False):
                if not prefer_latest and batch_id:
                    try:
                        return ocean_archive.load(root, str(batch_id))
                    except (OSError, ValueError):
                        pass
                batches = ocean_archive.list_batches(root)
                if not batches:
                    return None
                try:
                    return ocean_archive.load(root, batches[0]["id"])
                except (OSError, ValueError):
                    return None

            if kind == "error":
                self._send_json({"kind": "error", "parsed": req, "reply": req["message"], "actions": []})
                return

            if kind == "run":
                previous = resolve_batch(False)
                if req.get("repeat") and previous is None and "skill" not in req:
                    self._send_json(
                        {
                            "kind": "info",
                            "parsed": req,
                            "reply": "还没有可重复的实验批次。请先指定潮位分区、旗语译码、浮标统计或全部三项。",
                            "actions": [],
                        }
                    )
                    return
                opts: dict = {"budget": default_budget, "trials": default_trials, "seed": default_seed}
                if req.get("repeat") and previous:
                    opts.update({k: previous[k] for k in ("skills", "trials", "seed", "budget")})
                elif previous and "skill" not in req:
                    opts["skills"] = previous["skills"]
                if req.get("skill"):
                    opts["skills"] = list(NAMES) if req["skill"] == "all" else [req["skill"]]
                for k in ("trials", "budget", "seed"):
                    if k in req:
                        opts[k] = req[k]
                if "skills" not in opts:
                    self._send_json(
                        {
                            "kind": "choose_skill",
                            "parsed": req,
                            "reply": "想先运行哪一项内置练习？参数已为你保留。",
                            "pending_params": opts,
                            "actions": [
                                {"label": NAMES[k], "type": "launch", "params": {**opts, "skills": [k]}}
                                for k in NAMES
                            ]
                            + [{"label": "全部三项", "type": "launch", "params": {**opts, "skills": list(NAMES)}}],
                        }
                    )
                    return
                names_str = "全部三项" if len(opts["skills"]) == 3 else "、".join(NAMES[k] for k in opts["skills"])
                self._send_json(
                    {
                        "kind": "run",
                        "parsed": req,
                        "reply": f"已解析实验指令：{names_str} · 预算 {opts['budget']} · {opts['trials']} 次题序 · 种子 {opts['seed']}，正在工坊启动演算。",
                        "launch_params": opts,
                        "actions": [],
                    }
                )
                return

            if kind == "history":
                batches = list_enriched_batches(root)
                if not batches:
                    self._send_json(
                        {
                            "kind": "history",
                            "parsed": req,
                            "reply": "当前还没有已归档的实验批次。可以输入「跑一次潮位分区」开始。",
                            "actions": [{"label": "运行潮位分区", "type": "prompt", "text": "跑一次潮位分区"}],
                        }
                    )
                    return
                lines = [
                    f"{b['started']}  ·  {'全部三项' if len(b['skills']) == 3 else '、'.join(NAMES[k] for k in b['skills'])}（{b['trials']} 次题序，调用 {b['total_calls']} 次）"
                    for b in batches[:5]
                ]
                self._send_json(
                    {
                        "kind": "history",
                        "parsed": req,
                        "reply": "\n".join(lines),
                        "actions": [
                            {"label": "打开最近批次分析", "type": "navigate", "view": "analysis", "batch_id": batches[0]["id"], "run_index": 0},
                            {"label": "查看全部归档", "type": "navigate", "view": "archive"},
                        ],
                    }
                )
                return

            if kind in ("help", "unknown"):
                hint = (
                    "我可以直接启动潮位分区、旗语译码、浮标统计三项本地模拟，也可以查询已有批次的成绩、错题、实验过程与恢复率公式。\n"
                    "试试输入：「跑一次潮位分区」「跑浮标统计，预算 6，种子 43」「三项都跑 3 次」「第 2 次旗语错在哪」「恢复率怎么算」。"
                )
                self._send_json(
                    {
                        "kind": kind,
                        "parsed": req,
                        "reply": hint if kind == "help" else "未识别出明确的实验或查询指令。\n" + hint,
                        "actions": [
                            {"label": "跑一次潮位分区", "type": "prompt", "text": "跑一次潮位分区"},
                            {"label": "三项都跑 3 次", "type": "prompt", "text": "三项都跑 3 次"},
                            {"label": "查看方法与题库", "type": "navigate", "view": "research"},
                        ],
                    }
                )
                return

            if kind == "guide" and any(
                k in text for k in ("论文", "表4", "表 4", "题库", "研究方法", "方法对照", "怎么跑", "如何运行", "怎么运行")
            ):
                self._send_json(
                    {
                        "kind": "guide",
                        "parsed": req,
                        "reply": "本实验按 Daydreaming 第 5 节依次执行属性推断、方案选择、逐文件验证与离线组装，全部封存后再统一进行 24 道留出题评测。原论文表 4 的公开数据可在研究视图独立核算。",
                        "actions": [
                            {"label": "论文方法对照", "type": "navigate", "view": "research", "tab": "method"},
                            {"label": "表 4 指标核算", "type": "navigate", "view": "research", "tab": "table4"},
                        ],
                    }
                )
                return

            recent = "上次" in text or "最近" in text
            batch = resolve_batch(recent)
            skill = req.get("skill")
            trial = req.get("trial")
            if "skill" not in req:
                skill = last_skill
                if "trial" not in req:
                    trial = last_trial
            reply_text = answer(batch, kind, skill, trial)
            matches = [
                i
                for i, r in enumerate((batch or {}).get("runs", []))
                if skill in (None, "all", r["skill"]) and trial in (None, r["trial"])
            ]
            actions = []
            new_focus = [last_skill, last_trial]
            if batch and matches:
                idx = matches[0]
                new_focus = [skill, trial]
                if kind == "process":
                    actions.append({"label": "打开逐步回放", "type": "navigate", "view": "workbench", "batch_id": batch["id"], "run_index": idx})
                if kind == "files":
                    actions.append({"label": "查看封存文件", "type": "navigate", "view": "workbench", "batch_id": batch["id"], "run_index": idx, "stage": 4})
                    actions.append({"label": "打开本地目录", "type": "open_folder", "batch_id": batch["id"]})
                if kind == "guide":
                    actions.append({"label": "对照论文表 4", "type": "navigate", "view": "research", "tab": "table4"})
                actions.append({"label": "进入留出分析", "type": "navigate", "view": "analysis", "batch_id": batch["id"], "run_index": idx})
            self._send_json(
                {
                    "kind": kind,
                    "parsed": req,
                    "reply": reply_text,
                    "batch_id": batch["id"] if batch else None,
                    "focus": new_focus,
                    "actions": actions,
                }
            )

        def _serve_static(self, path: str) -> None:
            if not dist.is_dir():
                self._send_bytes(
                    b"<h1>SkillRebuild Studio Frontend Not Built</h1><p>Run npm run build in frontend/.</p>",
                    "text/html; charset=utf-8",
                    HTTPStatus.SERVICE_UNAVAILABLE,
                )
                return
            rel = path.lstrip("/") or "index.html"
            candidate = (dist / rel).resolve()
            try:
                candidate.relative_to(dist)
            except ValueError:
                self._send_json({"error": "禁止访问目录外文件。"}, HTTPStatus.FORBIDDEN)
                return
            if not candidate.is_file():
                candidate = dist / "index.html"
            mime, _ = mimetypes.guess_type(str(candidate))
            if candidate.suffix == ".js":
                mime = "application/javascript; charset=utf-8"
            elif candidate.suffix == ".css":
                mime = "text/css; charset=utf-8"
            elif candidate.suffix == ".svg":
                mime = "image/svg+xml"
            elif candidate.suffix == ".html":
                mime = "text/html; charset=utf-8"
            self._send_bytes(candidate.read_bytes(), mime or "application/octet-stream")

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.run_manager = manager  # type: ignore[attr-defined]
    return server

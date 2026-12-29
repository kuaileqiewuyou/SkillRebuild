"""按固定文件名读取自建 Skill 与题库。只处理本地文本，不跟随链接或解析脚本。"""

import hashlib
import json
import math
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from random import Random
from unicodedata import category, normalize

from . import paths, study_tasks

MAX_SKILL_CHARS = 5000
MAX_BENCHMARK_BYTES = 512 * 1024
TASK_OPTIONS = {"fulfillment": "仓配履约", **study_tasks.TASKS}


def _local(path, *, directory=False):
    info = path.lstat()
    redirected = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    valid = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if redirected or not valid:
        raise ValueError("技能目录只支持普通文件和目录，不能使用链接或重定向路径。")
    return info


def _read(folder, name, limit, *, optional=False):
    path = folder / name
    try:
        if path.parent != folder:
            _local(path.parent, directory=True)
        info = _local(path)
    except FileNotFoundError:
        if optional:
            return None
        raise ValueError(f"所选目录缺少 {name}。") from None
    if info.st_size > limit:
        raise ValueError(f"{name} 超过大小限制。")
    with path.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("导入期间文件已改变，请重新选择。")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{name} 超过大小限制。")
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise ValueError(f"{name} 需要使用 UTF-8 编码。") from None
    return _text(text, name, limit)


def _text(value, name, limit, *, single_line=False):
    spaces = "" if single_line else "\n\r\t"
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or any(not c.isprintable() and c not in spaces and category(c) != "Zs" for c in value)
    ):
        raise ValueError(f"{name} 需为 1 至 {limit} 字的非空纯文本。")
    return value


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("字段重复")
    return obj


def _number(value):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("数值无效")
    return parsed


def _parse(source):
    return json.loads(source, object_pairs_hook=_unique, parse_constant=_number, parse_float=_number)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def _custom(folder):
    source = _read(folder, "benchmark.json", MAX_BENCHMARK_BYTES)
    try:
        spec = _parse(source)
    except (ValueError, RecursionError):
        raise ValueError("benchmark.json 需要合法 JSON，不能有重复字段或无效数值。") from None
    if not isinstance(spec, dict) or spec.keys() != {"title", "brief", "dev", "test"}:
        raise ValueError("benchmark.json 应仅包含 title、brief、dev 和 test。")
    title = _text(spec["title"], "标题", 80, single_line=True)
    brief = _text(spec["brief"], "公开说明", 1500)
    dev, test = spec["dev"], spec["test"]
    if not isinstance(dev, list) or not 6 <= len(dev) <= 96:
        raise ValueError("dev 需要 6 至 96 道开发题。")
    if not isinstance(test, list) or not 1 <= len(test) <= 24:
        raise ValueError("test 需要 1 至 24 道留出题。")
    seen = set()

    def question(value):
        text = _text(value, "题面", 1200)
        identity = normalize("NFC", text.strip().replace("\r\n", "\n"))
        if identity in seen:
            raise ValueError("题目不能重复，开发题和留出题必须独立。")
        seen.add(identity)
        return text

    questions = tuple(question(q) for q in dev)
    answers = {}
    fields = None
    for row in test:
        if not isinstance(row, dict) or row.keys() != {"question", "expected"}:
            raise ValueError("每道留出题仅包含 question 和 expected。")
        q = question(row["question"])
        expected = row["expected"]
        if not isinstance(expected, dict) or not 1 <= len(expected) <= 16:
            raise ValueError("expected 需要包含 1 至 16 个检查字段的 JSON 对象。")
        for name in expected:
            _text(name, "检查字段名", 40, single_line=True)
        if any(isinstance(value, (list, dict)) for value in expected.values()):
            raise ValueError("参考答案的每个字段只支持字符串、数值、布尔值或 null。")
        if fields is not None and fields != expected.keys():
            raise ValueError("所有留出题的检查字段应一致。")
        fields = expected.keys()
        try:
            if len(_canonical(expected)) > 8192:
                raise ValueError("单题参考答案超过 8192 字节。")
        except (UnicodeError, RecursionError):
            raise ValueError("参考答案含无效文本或嵌套过深。") from None
        answers[q] = expected
    return title, brief, questions, tuple(answers), answers


@dataclass(frozen=True, slots=True)
class Task:
    key: str
    title: str
    brief: str
    folder: Path
    fingerprint: str
    _files: dict = field(repr=False)
    _dev: tuple = field(repr=False)
    _test: tuple = field(repr=False)
    _answers: dict = field(repr=False)

    @property
    def files(self) -> dict[str, str]:
        return self._files.copy()

    @property
    def dev_count(self) -> int:
        return len(self._dev)

    @property
    def test_count(self) -> int:
        return len(self._test)

    def dev(self, seed: int) -> list[str]:
        if self.key == "fulfillment":
            from . import fulfillment

            return fulfillment.dev(seed)
        if self.key != "custom":
            return study_tasks.cases(self.key, seed, "dev")
        if type(seed) is not int:
            raise ValueError("题序种子必须为整数。")
        rows = list(self._dev)
        Random(seed).shuffle(rows)
        return rows

    def test(self) -> list[str]:
        return list(self._test)

    def grade(self, question: str, response: str) -> dict[str, bool]:
        if self.key == "fulfillment":
            from . import fulfillment

            return fulfillment.grade(question, response)
        if self.key != "custom":
            return study_tasks.grade(self.key, question, response)
        if not isinstance(question, str) or question not in self._answers:
            raise ValueError("自建任务仅对留出题评分。")
        expected = self._answers[question]
        failed = dict.fromkeys(expected, False)
        if not isinstance(response, str) or len(response) > 65536:
            return failed
        try:
            actual = _parse(response)
            if not isinstance(actual, dict) or expected.keys() != actual.keys():
                return failed
            # Python 会将 true、1、1.0 视为相等。这里须同时比较 JSON 解码后的类型。
            return {
                key: type(actual[key]) is type(value) and actual[key] == value for key, value in expected.items()
            }
        except (ValueError, RecursionError):
            return failed


def load_task(key: str, folder: Path | None = None, *, pilot=False) -> Task:
    """读取任务快照。目录不参与指纹，题序、参考答案或 Skill 内容变化都会改变指纹。"""
    if not isinstance(key, str) or key not in (*TASK_OPTIONS, "custom"):
        raise ValueError("请选择内置任务或自建任务。")
    base = Path(folder) if folder is not None else paths.DATASETS / "study" / key
    if ".." in base.parts or str(base).startswith(("\\\\", "//")):
        raise ValueError("需要本地技能目录，不能使用上级路径或网络共享。")
    base = base.absolute()
    try:
        for parent in (*reversed(base.parents), base):
            _local(parent, directory=True)
        limit = 4 * MAX_SKILL_CHARS + 3
        files = {"SKILL.md": _read(base, "SKILL.md", limit)}
        reference = _read(base, "references/规则.md", limit, optional=True)
        if reference is not None:
            files["references/规则.md"] = reference
        if key == "fulfillment":
            from . import fulfillment

            if reference is None:
                raise ValueError("仓配履约需要 references/规则.md。")
            files["references/例外.md"] = _read(base, "references/例外.md", limit)
        if sum(map(len, files.values())) > MAX_SKILL_CHARS:
            raise ValueError("技能文件总长度不得超过 5000 字。")
        if key == "custom":
            title, brief, dev, test, answers = _custom(base)
        elif key == "fulfillment":
            title, brief = TASK_OPTIONS[key], fulfillment.PILOT_BRIEF if pilot else fulfillment.BRIEF
            dev, test = tuple(fulfillment.dev(0)), tuple(fulfillment.test(pilot=pilot))
            # Only public interfaces are combined with the skill and the frozen split.
            answers = {
                "protocol": "fulfillment-v2",
                "actions": fulfillment.PILOT_ACTION if pilot else fulfillment.ACTION_BRIEF,
                "action_schema": fulfillment.ACTION_SCHEMA,
                "final_schema": fulfillment.FINAL_SCHEMA,
            }
        else:
            title, brief = study_tasks.TASKS[key], study_tasks.public_brief(key)
            dev = tuple(study_tasks.cases(key, 0, "dev"))
            test = tuple(study_tasks.cases(key, 0, "test"))
            answers = {}
    except OSError:
        raise ValueError("无法读取所选技能，请检查目录和文件权限。") from None
    digest = hashlib.sha256(_canonical([key, title, brief, files, dev, test, answers])).hexdigest()
    return Task(key, title, brief, base, digest, files, dev, test, answers)

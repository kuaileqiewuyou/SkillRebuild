"""课堂书写协议。生成物始终是本地数据，不能作为脚本或工具运行。"""

import json
import re
import unicodedata
from dataclasses import dataclass

WRITING = (
    "你是虚构海洋课堂的学员，正在为自己编写本项练习的 SKILL.md 正文。"
    "根据已学例题、老师的最终答案、自己的答案与当前笔记，比较差异。"
    "写一份可单独使用的简短中文学习笔记，面向接下来同类的课堂练习。"
    "整理有例题支持的方法，纠正错误，保留有用内容，区分尚未确定的情况。"
    "不要只罗列题号或照抄题目。不需要修改时原样返回当前正文。"
    "只能输出一个 JSON 对象，含两个非空字符串字段："
    "analysis 是可核对的一句差异摘要（限120字，不需要思考过程），"
    "skill 是修订后完整的中文学习笔记（建议250字以内）。"
    "只用纯文本，不写代码、链接、文件路径、元数据或工具指令。"
)
SCHEMA = "ocean-notes-v3"


@dataclass(frozen=True, slots=True)
class Draft:
    analysis: str = ""
    skill: str = ""
    error: str = ""

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, str) or len(raw) > 10000:
            return cls(error="撰写响应缺失或过长")
        body = re.sub(r"^\s*\x60{3}(?:json)?\s*|\s*\x60{3}\s*$", "", raw, flags=re.IGNORECASE)
        try:
            fields = json.loads(body)
        except (ValueError, RecursionError):
            return cls(error="撰写结果不是完整 JSON，请检查模型或输出上限")
        if not isinstance(fields, dict) or set(fields) != {"analysis", "skill"}:
            return cls(error="撰写结果需要 analysis 和 skill 两个字段")
        clean = []
        for key, limit in (("analysis", 240), ("skill", 1800)):
            value = fields[key]
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                return cls(error=f"{key} 为空、过长或不是文本")
            value = value.strip().replace("\r\n", "\n")
            if any(unicodedata.category(ch).startswith("C") and ch != "\n" for ch in value) or re.search(
                r"(?im)^\s*---|<[/!?a-z][^>]*>|\x60{3}|://|!\[|\]\(|\b(?:file|data|javascript):", value
            ):
                return cls(error="仅接受课堂纯文本，不接受链接、脚本或元数据")
            clean.append(value)
        return cls(*clean)

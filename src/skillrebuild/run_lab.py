"""运行本地规则实验，生成可离线打开的回放及 CSV。"""

import argparse
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
from statistics import mean
import tempfile
import webbrowser

# 即使系统中存在跟踪配置，也不向外部平台发送本实验记录。
for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING_V2"):
    os.environ[name] = "false"

from .experiment import BUDGET_MAX, run_experiment
from .paths import ROOT, TEMPLATES


def percentage(value):
    return f"{value:.2%}" if value is not None else "不适用"


def save_csv(data, folder):
    with (
        (folder / "汇总.csv").open("w", newline="", encoding="utf-8-sig") as overview,
        (folder / "逐轮记录.csv").open("w", newline="", encoding="utf-8-sig") as rounds,
        (folder / "留出题明细.csv").open("w", newline="", encoding="utf-8-sig") as tests,
    ):
        summary, steps, details = map(csv.writer, (overview, rounds, tests))
        prefix = ["技能", "方法", "重复序号", "种子"]
        summary.writerow(prefix + [
            "开发调用次数", "留出题数", "原始技能答对", "默认答对", "最终答对",
            "最终相对恢复率", "首次达到80%的调用次数", "旧题退化次数", "旧题通过项复查次数", "退化率",
        ])
        steps.writerow(prefix + [
            "累计调用", "开发题", "目标输出", "影子更新前", "影子更新后", "决策", "说明",
            "当前规则", "历史通过数", "实际退化数", "避免的退化数", "留出答对", "相对恢复率",
        ])
        details.writerow(prefix + ["累计调用", "留出题", "原始技能", "默认答案", "影子答案", "匹配"])
        for skill in data["skills"]:
            for index, trial in enumerate(skill["trials"]):
                for name, run in zip(data["methods"], trial):
                    key = [skill["title"], name, index + 1, data["seed"] + index]
                    final = run["steps"][-1]
                    threshold = run["first80"] if run["first80"] is not None else "未达"
                    if final["rate"] is None:
                        threshold = "不适用"
                    summary.writerow(key + [
                        final["calls"], skill["total"], skill["total"], skill["base"], final["hits"],
                        percentage(final["rate"]), threshold, run["lost"], run["checks"],
                        percentage(run["regression_rate"]),
                    ])
                    for step in run["steps"]:
                        steps.writerow(key + [
                            step["calls"], step.get("question"), step.get("target"), step.get("before"),
                            step.get("after"), step.get("decision", "初始"), step.get("note"),
                            step["rules"], step.get("old_passes", 0), step.get("regressed", 0),
                            step.get("avoided", 0), step["hits"], percentage(step["rate"]),
                        ])
                        for test, answer in zip(skill["tests"], step["answers"]):
                            details.writerow(key + [
                                step["calls"], test["question"], test["target"], test["base"], answer,
                                int(test["target"] == answer),
                            ])


def save_report(data, output):
    template = (TEMPLATES / "report.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    output.mkdir(exist_ok=True, parents=True)
    stage = Path(tempfile.mkdtemp(prefix=".writing-", dir=output))
    try:
        (stage / "实验报告.html").write_text(template.replace("__RESULTS__", payload), encoding="utf-8")
        save_csv(data, stage)
        folder = output / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        stage.rename(folder)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return folder / "实验报告.html"


def main():
    parser = argparse.ArgumentParser(description="本地规则实验，固定三项虚构练习，每项重复三次。")
    parser.add_argument("--budget", type=int, choices=range(1, BUDGET_MAX + 1),
                        default=BUDGET_MAX, help="每次开发的目标调用上限")
    parser.add_argument("--seed", type=int, default=42, help="首次题序的随机种子")
    parser.add_argument("--open", action="store_true", help="运行后打开离线报告")
    args = parser.parse_args()
    data = run_experiment(args.seed, args.budget)
    report = save_report(data, ROOT / "实验结果")
    print("本地规则演示 · 三种题序的最终平均恢复率")
    for skill in data["skills"]:
        comparisons = []
        for index, name in enumerate(data["methods"]):
            rates = [trial[index]["steps"][-1]["rate"] for trial in skill["trials"]]
            avg = mean(rates) if None not in rates else None
            comparisons.append(f"{name} {percentage(avg)}")
        print(skill["title"], " / ".join(comparisons))
    print(f"开发调用 {data['development_calls']} 次，另计留出参考输出 {data['evaluation_calls']} 次。")
    print(f"报告和 CSV 已保存至 {report.parent}")
    if args.open:
        webbrowser.open(report.as_uri())


if __name__ == "__main__":
    main()

"""Run one model study on the bundled local runtime. No remote profiles or API keys."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from skillrebuild.study import ROLES, allocation, schedule
from skillrebuild.study_input import TASK_OPTIONS, load_task


def main():
    parser = argparse.ArgumentParser(description="使用本机模型运行自建文本 Skill 实验")
    parser.add_argument("--task", choices=[*TASK_OPTIONS, "custom"], default="fulfillment")
    parser.add_argument("--folder", type=Path, help="自建技能目录")
    parser.add_argument("--budget", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--eval-repeats", type=int, default=1, help="每题独立评测次数，仓配任务支持 1–7")
    parser.add_argument("--verify", help="离线复算已有批次，使用批次编号")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--plan", action="store_true", help="仅列出请求计划")
    args = parser.parse_args()
    from skillrebuild import study_local, study_run

    try:
        if args.verify:
            from skillrebuild.study_verify import verify

            print(verify(ROOT, args.verify, args.folder))
            return 0
        task = load_task(args.task, args.folder)
        if args.budget > task.dev_count:
            parser.error("开发题数不足")
        counts = schedule(args.budget, args.repeats, task.test_count, task.key, args.eval_repeats)
        if not 0 <= args.seed <= 999999:
            parser.error("起始种子应为 0 至 999999。")
        print(task.title, study_local.MODEL, counts, "共", sum(counts.values()), "次请求", flush=True)
        if task.key == "fulfillment":
            print(
                f"{task.test_count} 道留出题 × {args.eval_repeats} 次评测 × {args.repeats} 次重建。",
                allocation(args.budget),
                flush=True,
            )
        if args.plan:
            return 0

        def log(evt):
            if not evt.get("progress"):
                print(evt["trial"], evt["title"], flush=True)

        batch = study_run.run(
            ROOT,
            task,
            args.budget,
            args.repeats,
            args.seed,
            {},
            dict.fromkeys(ROLES, study_run.LOCAL),
            emit=log,
            eval_repeats=args.eval_repeats,
        )
        print(batch["id"], batch["status"], batch["summary"], batch["error"], batch.get("save_error", ""))
        return int(batch["status"] != "completed" or bool(batch.get("save_error")))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())

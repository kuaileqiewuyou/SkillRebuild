"""Run one model study on the bundled local runtime. No remote profiles or API keys."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from skillrebuild.study import ROLES, schedule
from skillrebuild.study_tasks import TASKS


def main():
    parser = argparse.ArgumentParser(description="使用本机模型运行自建文本 Skill 实验")
    parser.add_argument("--task", choices=[*TASKS, "custom"], default="clean")
    parser.add_argument("--folder", type=Path, help="自建技能目录")
    parser.add_argument("--budget", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--plan", action="store_true", help="仅列出请求计划")
    args = parser.parse_args()
    from skillrebuild import study_local, study_run
    from skillrebuild.study_input import load_task

    try:
        task = load_task(args.task, args.folder)
        if args.budget > task.dev_count:
            parser.error("开发题数不足")
        print(task.title, study_local.MODEL, schedule(args.budget, args.repeats, task.test_count), flush=True)
        if args.plan:
            return 0

        def log(evt):
            if not evt.get("progress"):
                print(evt["trial"], evt["title"], flush=True)

        batch = study_run.run(
            ROOT, task, args.budget, args.repeats, args.seed, {}, dict.fromkeys(ROLES, study_run.LOCAL), emit=log
        )
        print(batch["id"], batch["status"], batch["summary"], batch["error"], batch.get("save_error", ""))
        return int(batch["status"] != "completed" or bool(batch.get("save_error")))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())

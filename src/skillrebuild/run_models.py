"""用户主动配置的四组课堂评测。配置、预估、连通检查、试跑和完整运行彼此独立。"""
import argparse
from getpass import getpass
import os
import sys
import webbrowser
from urllib.parse import urlsplit

for flag in ("LANGCHAIN_TRACING","LANGCHAIN_TRACING_V2","LANGSMITH_TRACING","LANGSMITH_TRACING_V2"):
    os.environ[flag] = "false"

from langsmith import tracing_context

from .model_config import ROLES, comparable, key_slot, profiles, read_config
from .model_outputs import Recorder, begin, report
from .model_study import Plan, Study
from .quiz_model import Classroom, ModelError


def get_secrets(config):
    """只为已绑定且缺少凭据的配置询问一次，临时密钥不写入配置。"""
    secrets = {}
    for name in dict.fromkeys(config["agents"].values()):
        slot = key_slot(name, config["models"][name])
        if not slot or slot in secrets:
            continue
        temporary = slot.startswith("@")
        if not temporary and os.environ.get(slot):
            continue
        if not sys.stdin.isatty():
            if temporary:
                raise ModelError(f"请在桌面版“模型配置”中为 {name} 保存 API 密钥，或在交互式终端临时输入。")
            raise ModelError(f"请先在本机配置环境变量 {slot}。")
        hint = f"配置 {name}" if temporary else f"未检测到环境变量 {slot}"
        secrets[slot] = getpass(f"{hint}，请临时输入 API 密钥（不回显、不保存，回车取消） ").strip()
        if not secrets[slot]:
            raise ModelError("未输入密钥，已取消。")
    return secrets


def preflight(plan):
    print(f"每种更新方法每次的目标调用预算为 {plan.limit}，观测点为 {plan.points}。")
    print(f"本次含 {len(plan.skills)} 项练习，各 {plan.trials} 次，"
          f"开发目标调用共 {len(plan.skills)*plan.trials*2*plan.limit} 次。")
    print(f"算入复查和留出评分后，四组总请求上限为 {plan.upper} 次。")


def main():
    cmd = argparse.ArgumentParser(description="本地海洋课堂模型评测")
    cmd.add_argument("mode", choices=["plan","check","pilot","full","menu"], nargs="?", default="plan")
    cmd.add_argument("--seed", type=int, default=42)
    cmd.add_argument("--budget", type=int, default=12, choices=range(1,13))
    cmd.add_argument("--step", type=int, default=3, choices=range(1,13))
    cmd.add_argument("--resume", action="store_true", help="继续最近同配置同参数的未完成批次")
    cmd.add_argument("--open", action="store_true", help="运行后用默认浏览器显示报告")
    args = cmd.parse_args()
    if args.mode == "plan":
        print("仅预估，不连接服务。")
        for p in (True, False):
            print("\n试跑" if p else "\n完整实验")
            preflight(Plan(p, args.seed, args.budget, args.step))
        return 0
    cfg = read_config()
    group = profiles(cfg)
    selected = {}
    for role,p in group.items():
        name = cfg["agents"][role]
        selected.setdefault(name, role)
        saved = "  ·  API 密钥已保存在 Windows" if p.get("key_id") else ""
        print(f"{ROLES[role]}  →  {name}  ·  {p['model']}  ·  {urlsplit(p['base_url']).netloc}{saved}")
    if args.mode == "menu":
        print(f"\n1  试跑一项练习（最多 {Plan(True,args.seed,args.budget,args.step).upper} 次请求）\n2  完整实验\n3  继续未完成的试跑\n4  继续未完成的完整实验")
        choice = input("请选择序号，直接回车退出：").strip()
        if choice not in ("1","2","3","4"):
            return 0
        args.mode = "pilot" if choice in ("1","3") else "full"
        args.resume = choice in ("3","4")
    if not comparable(cfg):
        print("\n四个角色的模型配置不同。报告会标明配置差异。")
    if args.mode == "check":
        print(f"仅发送一道固定数字选择题，每个已绑定的配置调用一次，共 {len(selected)} 次。")
    else:
        plan = Plan(args.mode=="pilot", args.seed, args.budget, args.step)
        preflight(plan)
        if args.resume:
            print("将先复用已有成功记录。上次未收到响应的请求可能已由服务计费。")
    print("检查只发送数字题。实验会发送自建课堂题目、对应角色的说明、作答反馈与学习笔记。远程推理可能收费。")
    if input("确认调用请键入 YES，直接回车取消：").strip().upper() != "YES":
        print("已取消，未调用模型。")
        return 0
    client = Classroom(cfg, get_secrets(cfg))
    try:
        with tracing_context(enabled=False):
            if args.mode == "check":
                ok = True
                for name, role in selected.items():
                    try:
                        reply = client.check(role)
                        if reply.ids != [2]:
                            print(f"{name} 已连接，但未按单题要求作答。请检查模型与输出设置。")
                            ok = False
                        else:
                            n = reply.usage["total_tokens"]
                            print(f"{name} 答题通过。返回模型 {reply.returned_model or '未报告'}，"
                                  f"总 Token {n if n is not None else '未报告'}。")
                    except ModelError as exc:
                        print(f"{name} 失败。{exc}")
                        ok = False
                return 0 if ok else 1
            folder = begin(plan, cfg, args.resume)
            print(f"本批目录 {folder}")
            record = Recorder(client, folder, plan.upper)
            study = Study(plan, record)
            skills = study.run()
            path = report(folder, study, skills, cfg)
            print(f"完成，共 {record.pos} 次模型请求。报告位置\n{path}")
            print("无效笔记次数", sum(bool(r.get("draft",{}).get("error")) for r in record.rows))
            if args.open:
                webbrowser.open(path.as_uri())
    finally:
        client.close()
    return 0


def cli():
    try:
        return main()
    except (KeyboardInterrupt, EOFError):
        print("\n已停止，已完成的实验请求保留在本批目录。")
        return 130
    except (OSError, ValueError, ModelError) as exc:
        print(f"\n未完成。{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())

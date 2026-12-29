"""自建海洋题库的离线方法演算与批次复核。"""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from skillrebuild import ocean_archive
from skillrebuild.ocean_method import build_batch, replay_files


def verify(root: Path, batch_id: str) -> None:
    """按归档参数独立演算，在系统临时目录重建导出文件。原批次只读。"""
    saved = ocean_archive.load(root, batch_id)
    params = {key: saved[key] for key in ("skills", "budget", "seed", "trials")}
    fresh = build_batch(**params)
    fresh.update(id=batch_id, started=saved["started"])
    if fresh.get("bank_sha256") != saved.get("bank_sha256"):
        raise ValueError("题库摘要不同，无法用当前题库复现此批次。")
    if fresh != saved:
        raise ValueError("批次记录与重新演算不一致，请核查阶段记录、封存文件与留出答卷。")

    folder = root.resolve() / "复现实验" / batch_id
    with TemporaryDirectory() as tmp:
        expected = ocean_archive.save(Path(tmp), fresh)
        for src in expected.rglob("*"):
            if not src.is_file():
                continue
            relative = src.relative_to(expected)
            actual = folder / relative
            if actual.resolve() != actual or actual.is_symlink() or not actual.is_file():
                raise ValueError(f"归档文件缺失或发生重定向，路径为 {relative}")
            if actual.read_bytes() != src.read_bytes():
                raise ValueError(f"归档文件与当前版本重算结果不同，路径为 {relative}")
    for run in saved["runs"]:
        directory = folder / "skills" / run["skill"] / f"trial-{run['trial']:02d}"
        files = {name: (directory / name).read_text(encoding="utf-8") for name in run["files"]}
        if replay_files(run["skill"], files) != [row["answer"] for row in run["rows"]]:
            raise ValueError(f"{run['title']} 第 {run['trial']} 次封存文件复读与答卷不一致。")


def main(argv=None, *, root=ROOT) -> int:
    parser = argparse.ArgumentParser(description="在固定海洋题库中进行离线演算，无网络请求或模型调用。")
    parser.add_argument("--skill", choices=("tide", "flag", "buoy", "all"), help="默认运行全部三项练习")
    parser.add_argument("--trials", type=int, choices=(1, 3), help="每项重复次数，默认 1")
    parser.add_argument("--budget", type=int, choices=range(1, 13), help="每次开发题预算，默认 12")
    parser.add_argument("--seed", type=int, help="初始题序种子，0 至 999999，默认 42")
    parser.add_argument("--verify", metavar="批次编号", help="只复核这一批，不生成新的项目归档")
    args = vars(parser.parse_args(argv))
    batch_id = args.pop("verify")
    params = {key: value for key, value in args.items() if value is not None}
    try:
        if batch_id is not None:
            if params:
                parser.error("--verify 只使用归档参数，不能同时指定新实验参数。")
            verify(root, batch_id)
            print(f"批次 {batch_id} 复核通过。重算结果、归档文件和留出答卷一致。")
            return 0
        skill = params.pop("skill", "all")
        if skill != "all":
            params["skills"] = (skill,)
        batch = build_batch(**params)
        folder = ocean_archive.save(root, batch)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        print(f"复核失败。{exc}" if batch_id is not None else f"离线实验失败。{exc}", file=sys.stderr)
        return 1
    print(f"离线规则演算  {batch['id']}   模型调用 0 次")
    for run in batch["runs"]:
        rate = "不适用" if run["rate"] is None else f"{run['rate']:.2%}"
        print(
            f"{run['title']}  第 {run['trial']} 次   开发调用 {run['calls']}   "
            f"留出答对 {run['hits']}/{len(run['rows'])}   相对恢复率 {rate}"
        )
    print(f"结果目录  {folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

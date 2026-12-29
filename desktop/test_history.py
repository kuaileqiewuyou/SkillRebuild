"""在独立临时目录验证历史读取，不触碰工作区实验记录。"""

import json
from pathlib import Path
import tempfile
import unittest

from desktop.history import curves, scan, summarize


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def folder(self, source, day):
        path = self.root / source / f"202612{day:02d}_090000_000120"
        path.mkdir(parents=True)
        return path

    def model(self, day, pilot, complete):
        folder = self.folder("模型结果", day)
        plan = dict(seed=52, budget=11, interval=3, pilot=pilot)
        name = "实验参数.json" if complete else "未完成.json"
        (folder / name).write_text(json.dumps({"plan": plan}), encoding="utf-8")
        return folder

    def test_offline_mean_from_exact_counts_and_no_duplicate_archives(self):
        path = self.folder("实验结果", 2)
        summary = "技能,方法,种子,开发调用次数,默认答对,原始技能答对,最终答对,最终相对恢复率\n"
        for i, hits in enumerate((18, 18, 20)):
            summary += f"潮位分区,逐轮更新,{42 + i},12,11,24,{hits},{(hits - 11) / 13:.2%}\n"
            summary += f"潮位分区,历史复查,{42 + i},12,11,24,24,100.00%\n"
        for dest in (path, self.folder("experiments", 3)):
            (dest / "汇总.csv").write_text(summary, encoding="utf-8-sig")
            (dest / "实验报告.html").write_bytes(b"report")
        (batch,) = scan(self.root)
        self.assertEqual((batch.title, batch.mode, batch.calls), ("规则模拟", "offline", 72))
        self.assertEqual((batch.seed, batch.limit, batch.interval), (42, 12, 1))
        self.assertEqual(batch.report, path / "实验报告.html")
        name, basic, review = summarize(batch)[0]
        self.assertEqual((name, f"{basic:.2%}", review), ("潮位分区", "58.97%", 1.0))

    def test_models_sorted_resumable_and_unbounded_means(self):
        full = self.model(2, False, True)
        (full / "评分汇总.csv").write_text(
            "技能,角色,相对恢复率\ntide,original,\ntide,plain,\ntide,basic,-0.25\n"
            "tide,review,1.5\ntide,basic,\ntide,review,1.0\nflag,basic,\nflag,review,\n",
            encoding="utf-8-sig",
        )
        (full / "模型用量.csv").write_text("请求序号\n1\n2\n", encoding="utf-8-sig")
        (full / "模型评测报告.html").write_bytes(b"html")
        pilot = self.model(3, True, False)
        (pilot / "逐次调用.jsonl").write_text("{}\n{}\n{}\n", encoding="utf-8")
        part, done = scan(self.root)
        self.assertFalse(part.complete)
        self.assertIsNone(part.report)
        self.assertEqual(
            (part.title, part.mode, part.budget, part.limit, part.calls), ("模型试跑", "pilot", 11, 2, 3)
        )
        self.assertEqual(summarize(part), [])
        self.assertTrue(done.complete)
        self.assertEqual((done.title, done.mode, done.calls, done.seed), ("完整实验", "full", 2, 52))
        self.assertEqual(summarize(done), [("潮位分区", -0.25, 1.25), ("旗语译码", None, None)])

    def test_bad_or_missing_files(self):
        self.assertEqual(scan(self.root), [])
        self.folder("实验结果", 1)
        (self.folder("实验结果", 2) / "汇总.csv").write_bytes(b"\xff")
        (self.folder("模型结果", 2) / "未完成.json").write_text("{}", encoding="utf-8")
        folder = self.model(3, False, True)
        (batch,) = scan(self.root)
        self.assertIsNone(batch.report)
        self.assertIsNone(batch.calls)
        self.assertEqual(summarize(batch), [])
        (folder / "评分汇总.csv").write_text("技能,角色,相对恢复率\ntide,basic,error\n", encoding="utf-8")
        self.assertEqual(summarize(batch), [])

    def test_protocols_distinguish_old_and_new_batches(self):
        for day, protocol in enumerate(("", "ocean-notes-v2", "ocean-notes-v3"), 1):
            meta = self.model(day, True, True) / "实验参数.json"
            data = json.loads(meta.read_text(encoding="utf-8"))
            if protocol:
                data["protocol"] = protocol
                meta.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(
            [batch.display_title for batch in scan(self.root)],
            ["模型试跑 v3", "模型试跑 v2", "模型试跑 旧格式"],
        )

    def test_offline_curves_use_hits_and_reject_missing_round(self):
        path = self.folder("实验结果", 1)
        totals = ["技能,方法,重复序号,种子,开发调用次数,默认答对,原始技能答对,最终答对"]
        details = ["技能,方法,重复序号,累计调用,留出答对"]
        for skill in ("潮位分区", "旗语译码", "浮标统计"):
            for trial, final in enumerate((18, 18, 20), 1):
                for method in ("逐轮更新", "历史复查"):
                    totals.append(f"{skill},{method},{trial},{41 + trial},2,11,24,{final}")
                    for point, hits in ((2, final), (1, 9), (0, 11)):
                        details.append(f"{skill},{method},{trial},{point},{hits}")
        (path / "汇总.csv").write_text("\n".join(totals), encoding="utf-8-sig")
        table = path / "逐轮记录.csv"
        table.write_text("\n".join(details), encoding="utf-8-sig")
        (batch,) = scan(self.root)
        result = curves(batch)
        for name, basic, review in summarize(batch):
            self.assertEqual(result[name], [(0, 0, 0), (1, -2 / 13, -2 / 13), (2, basic, review)])
        table.write_text("\n".join(details[:-1]), encoding="utf-8-sig")
        self.assertEqual(curves(batch), {})

    def test_pilot_curves_preserve_extremes_undefined_and_incomplete(self):
        path = self.model(1, True, True)
        (batch,) = scan(self.root)
        table = path / "逐题结果.csv"
        self.assertEqual(curves(batch), {})
        for target, expected in [(4, [(0, -0.5, 0), (2, 2, 1)]), (2, [(0, None, None), (2, None, None)])]:
            lines = ["技能,重复序号,角色,观测点,题目,匹配"]
            for role, point, hits in (
                ("original", 0, target),
                ("plain", 0, 2),
                ("basic", 0, 1),
                ("review", 0, 2),
                ("basic", 2, 6),
                ("review", 2, 4),
            ):
                for q in range(6):
                    lines.append(f"tide,1,{role},{point},Q{q},{int(q < hits)}")
            table.write_text("\n".join(lines), encoding="utf-8-sig")
            self.assertEqual(curves(batch), {"潮位分区": expected})
        (path / "实验参数.json").rename(path / "未完成.json")
        (unfinished,) = scan(self.root)
        self.assertEqual(curves(unfinished), {})
        table.write_text("\n".join(lines[:-1] + [lines[-2]]), encoding="utf-8-sig")
        self.assertEqual(curves(batch), {})

    def test_full_curves_average_per_trial_and_keep_last_partial_step(self):
        path = self.model(1, False, True)
        lines = ["技能,重复序号,角色,观测点,题目,匹配"]
        for skill in ("tide", "flag", "buoy"):
            for trial, top in enumerate((3, 4, 1), 1):
                for role, hits in (("original", top), ("plain", 2), ("basic", 3), ("review", 4)):
                    for point in (0,) if role in ("original", "plain") else (0, 3, 6, 9, 11):
                        for q in range(24):
                            lines.append(f"{skill},{trial},{role},{point},Q{q},{int(q < hits)}")
        (path / "逐题结果.csv").write_text("\n".join(lines), encoding="utf-8-sig")
        (batch,) = scan(self.root)
        result = curves(batch)
        self.assertEqual(result["旗语译码"], [(p, 0.75, 1.5) for p in (0, 3, 6, 9, 11)])

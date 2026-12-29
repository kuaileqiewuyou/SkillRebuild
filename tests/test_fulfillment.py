"""仓配题库、内存库存流水和交付判分。全部使用独立的本地数据。"""

import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from skillrebuild import fulfillment as f


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class FulfillmentTests(unittest.TestCase):
    def test_partitions_are_disjoint_and_stratified(self):
        dev, held = f.dev(42), f.test()
        self.assertEqual(Counter(map(f.category, dev)), dict.fromkeys(f.CATEGORIES, 24))
        self.assertEqual(Counter(map(f.category, held)), dict.fromkeys(f.CATEGORIES, 5))
        self.assertEqual(len(set(dev + held + f.test(pilot=True))), 170)
        # 排除交换行号或重新命名订单造成的重复题。
        unique = set()
        for question in dev + held + f.test(pilot=True):
            data = json.loads(question)
            rows = tuple(sorted((encode(data["甲"]), encode(data["乙"]))))
            unique.add((data["目的地"], data["整单"], rows))
        self.assertEqual(len(unique), 170)
        for questions in (dev, held):
            for start in range(0, len(questions), 5):
                self.assertCountEqual(map(f.category, questions[start : start + 5]), f.CATEGORIES)
        self.assertEqual(dev, f.dev(42))
        self.assertNotEqual(dev, f.dev(43))
        self.assertCountEqual(dev, f.dev(43))
        self.assertEqual(sorted(Counter(map(f.category, dev[:96])).values()), [19, 19, 19, 19, 20])
        held.pop()
        self.assertEqual(len(f.test()), 25)
        with self.assertRaises(ValueError):
            f.dev(True)
        for function in (f.oracle_final, f.oracle_action, f.category):
            with self.assertRaises(ValueError):
                function("{}")

    def test_skill_files_and_public_contract(self):
        folder = ROOT / "datasets" / "study" / "fulfillment"
        sources = {name: (folder / name).read_text(encoding="utf8") for name in f.FILES}
        self.assertEqual(len(sources), 3)
        for name in f.FILES[1:]:
            self.assertIn(name, sources["SKILL.md"])
        self.assertLess(sum(map(len, sources.values())), 5000)
        for text, schema in ((f.BRIEF, f.FINAL_SCHEMA), (f.ACTION_BRIEF, f.ACTION_SCHEMA)):
            self.assertNotIn("12 件", text)
            self.assertNotIn("冷藏品只有西仓", text)
            self.assertIn("JSON", text)
            for name in schema["required"]:
                self.assertIn(name, text)

    def test_inventory_conservation_and_independent_grading(self):
        totals = set()
        for question in f.dev(42) + f.test():
            data = json.loads(question)
            action, final = f.oracle_action(question), f.oracle_final(question)
            result = f.execute(question, encode(action))
            self.assertTrue(all(result["checks"].values()))
            self.assertTrue(all(f.grade(question, encode(final)).values()))
            self.assertEqual(set(result["state"]), {"库存流水", "运输"})
            self.assertEqual(set(action), set(f.ACTION_SCHEMA["required"]))
            self.assertEqual(set(final), set(f.FINAL_SCHEMA["required"]))
            ledger = result["state"]["库存流水"]
            for key in ("甲", "乙"):
                line = ledger[key]
                for depot in ("东仓", "西仓"):
                    self.assertEqual(line[depot + "结余"] + line[depot + "拣出"], data[key][depot])
                    self.assertGreaterEqual(line[depot + "结余"], 0)
                self.assertEqual(line["未拣"] + line["东仓拣出"] + line["西仓拣出"], data[key]["需求"])
            self.assertEqual(sum(v["未拣"] for v in ledger.values()), final["未发件数"])
            if question in f.test():
                totals.add(len(result["checks"]))
        self.assertGreater(len(totals), 1)

    def test_hand_computed_examples(self):
        expected = {
            # 甲乙就近发货，达到运费减免门槛。
            0: (20, 0, 0, "普通", 2, "全部发出"),
            1: (10, 0, 3, "普通", 6, "部分发出"),
            2: (11, 2, 0, "普通", 8, "全部发出"),
            # 冷藏甲完全未发，不能对常温乙收冷链费。
            3: (5, 0, 5, "普通", 6, "部分发出"),
            # 一行缺货，另一行也要撤销。
            4: (0, 0, 12, "待发", 0, "等待备货"),
            # 两仓都发，冷链费只加一次。
            8: (1, 14, 1, "冷链", 15, "部分发出"),
            18: (0, 10, 0, "冷链", 13, "全部发出"),
            # 整单可由两仓共同满足，发出 12 件恰好触发折扣。
            19: (11, 1, 0, "普通", 8, "全部发出"),
        }
        fields = ("东仓出库", "西仓出库", "未发件数", "配送方式", "运费", "订单状态")
        for i, answers in expected.items():
            with self.subTest(i=i):
                answer = dict(zip(fields, answers, strict=True))
                self.assertEqual(f.grade(f.test(pilot=True)[i], encode(answer)), dict.fromkeys(fields, True))

    def test_real_actions_have_independent_consequences(self):
        q = f.test(pilot=True)[8]
        action = {"甲东": 0, "甲西": 8, "乙东": 1, "乙西": 6, "运输": "冷链"}
        valid = f.execute(q, encode(action))
        self.assertTrue(all(valid["checks"].values()))
        # 实际上从东仓拣出冷藏品，流水保留违规动作，不把它纠正为标准答案。
        wrong = f.execute(q, encode({**action, "甲东": 1, "甲西": 7}))
        self.assertFalse(wrong["checks"]["甲冷藏仓限制"])
        self.assertTrue(wrong["checks"]["甲拣货数量"])
        self.assertEqual(wrong["state"]["库存流水"]["甲"]["东仓结余"], 0)
        self.assertNotEqual(valid["state"], wrong["state"])
        self.assertEqual(f.execute(q, encode(action)), valid)
        self.assertTrue(all(f.grade(q, encode(f.oracle_final(q))).values()))
        bad = f.grade(q, encode({**f.oracle_final(q), "运费": 7}))
        self.assertFalse(bad["运费"])
        self.assertEqual(sum(bad.values()), 5)
        self.assertTrue(all(valid["checks"].values()))

    def test_hold_rule_and_warehouse_choice(self):
        q = f.test(pilot=True)[4]
        partly = {"甲东": 0, "甲西": 0, "乙东": 7, "乙西": 0, "运输": "普通"}
        result = f.execute(q, encode(partly))
        self.assertFalse(result["checks"]["整单联动"])
        self.assertFalse(result["checks"]["运输选择"])
        self.assertEqual(result["state"]["库存流水"]["乙"]["东仓结余"], 2)
        q = f.test(pilot=True)[0]
        wrong = {"甲东": 4, "甲西": 6, "乙东": 10, "乙西": 0, "运输": "普通"}
        self.assertFalse(f.execute(q, encode(wrong))["checks"]["甲就近出库"])
        inactive = {"甲东": 0, "甲西": 0, "乙东": 0, "乙西": 0, "运输": "待发"}
        self.assertFalse(any(f.execute(q, encode(inactive))["checks"].values()))

    def test_invalid_actions_are_atomic_and_cannot_skip_checks(self):
        q = f.test(pilot=True)[0]
        action = f.oracle_action(q)
        correct = f.execute(q, encode(action))
        invalid = [
            None,
            "",
            "{}",
            "{",
            "[]",
            "null",
            "[" * 2000,
            "x" * 65537,
            '{"甲东":10,' + encode(action)[1:],
            encode({**action, "额外": 1}),
            encode({**action, "运输": "错误"}),
            encode({**action, "乙西": 1}),
        ]
        invalid += [encode({**action, "甲东": v}) for v in (True, "1", None, 3.0, -1, 11, 13, {}, [])]
        for raw in invalid:
            result = f.execute(q, raw)
            self.assertEqual(result["state"], {"库存流水": {}, "运输": None})
            self.assertEqual(result["checks"], dict.fromkeys(correct["checks"], False))
        self.assertEqual(f.execute(q, encode(action)), correct)

    def test_final_type_and_schema_strictness(self):
        q = f.test(pilot=True)[4]
        answer = f.oracle_final(q)
        for raw in (None, "null", "[]", "{}", '{"运费":0,' + encode(answer)[1:], encode({**answer, "x": 1})):
            self.assertEqual(f.grade(q, raw), dict.fromkeys(answer, False))
        for wrong in ("0", 0.0, False, None):
            result = f.grade(q, encode({**answer, "运费": wrong}))
            self.assertFalse(result["运费"])
            self.assertEqual(sum(result.values()), 5)

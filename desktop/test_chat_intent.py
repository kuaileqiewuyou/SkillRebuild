"""验证受限中文口令，尤其是询问、否定和参数错误绝不产生运行意图。"""

import unittest

from desktop.chat_intent import parse


class ChatIntentTests(unittest.TestCase):
    def test_runs(self):
        cases = {
            "跑一次潮位分区": {"skill": "tide", "trials": 1},
            "试试旗语": {"skill": "flag"},
            "跑浮标统计，预算6，种子43": {"skill": "buoy", "budget": 6, "seed": 43},
            "三项都跑一遍": {"skill": "all", "trials": 1},
            "把三项都跑一遍": {"skill": "all", "trials": 1},
            "三个都跑一遍": {"skill": "all", "trials": 1},
            "帮我跑一下所有实验": {"skill": "all"},
            "先试试潮位": {"skill": "tide"},
            "重新跑一遍": {"repeat": True},
            "再运行一次": {"repeat": True},
            "全部跑3次": {"skill": "all", "trials": 3},
            "跑一下潮位": {"skill": "tide"},
            "来一次潮位分区": {"skill": "tide", "trials": 1},
            "用同样的设置再跑一次": {"repeat": True},
            "再跑一次": {"repeat": True},
            "请帮我运行旗语译码，种子为零，预算十二，重复三次": {
                "skill": "flag",
                "seed": 0,
                "budget": 12,
                "trials": 3,
            },
            "浮标": {"skill": "buoy"},
            "  运行 TIDE，预算：１２，seed = 999999。": {"skill": "tide", "budget": 12, "seed": 999999},
            "开始运行": {},
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(parse(source), {"kind": "run", **expected})

    def test_followup(self):
        for source, expected in {
            "这次错在哪": {"kind": "mistakes"},
            "这轮为什么错了": {"kind": "mistakes"},
            "怎么运行潮位分区": {"kind": "help"},
            "哪项表现最好": {"kind": "summary"},
            "恢复率怎么算": {"kind": "guide"},
            "第三次浮标的恢复率怎么算？": {"kind": "guide", "trial": 3, "skill": "buoy"},
            "这次调用了几次": {"kind": "process"},
            "看看第二次旗语错题": {"kind": "mistakes", "trial": 2, "skill": "flag"},
            "查看第2次潮位分区的过程": {"kind": "process", "skill": "tide", "trial": 2},
            "查看生成文件": {"kind": "files"},
            "最近的实验": {"kind": "history"},
            "你能做什么": {"kind": "help"},
            "第三轮浮标的 SKILL.md": {"kind": "files", "skill": "buoy", "trial": 3},
            "为什么上次运行旗语会错？": {"kind": "mistakes", "skill": "flag"},
            "运行的潮位成绩如何？": {"kind": "summary", "skill": "tide"},
        }.items():
            with self.subTest(source=source):
                self.assertEqual(parse(source), expected)

    def test_invalid_options(self):
        for source in (
            "潮位和旗语都跑一次",
            "跑潮位，预算 13",
            "跑旗语预算0",
            "三项都跑2次",
            "浮标运行0遍",
            "跑浮标种子-1",
            "跑浮标种子1000000",
            "运行潮位 预算 2.5",
            "跑浮标种子1种子2",
            "跑旗语温度0.6",
            "运行潮位，预算A",
            "第0次的成绩",
            "查看第4次错题",
        ):
            with self.subTest(source=source):
                got = parse(source)
                self.assertEqual(got["kind"], "error")
                self.assertTrue(got["message"])

    def test_uncertain_does_not_start(self):
        for source in (
            "",
            "   ",
            "??",
            "先别跑潮位",
            "三个都跑一遍吗？",
            "别把三项都跑一遍",
            "三个都不跑",
            "先试试潮位还是浮标",
            "不要运行",
            "不跑浮标",
            "潮位还是浮标",
            "能跑旗语吗？",
            "能不能运行潮位",
            "怎么运行实验",
            "跑潮位？",
            "我之前跑了两次",
            "跑姓名统计",
            "跑旗语 && rm",
            "先跑浮标再跑一次",
            "打开https://example.org/",
            "预算5种子3",
            "潮位分区的意思是什么",
            "潮位" * 450,
            None,
        ):
            with self.subTest(source=source):
                self.assertNotEqual(parse(source)["kind"], "run")

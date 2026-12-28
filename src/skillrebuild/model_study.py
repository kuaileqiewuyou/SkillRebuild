"""固定海洋题的四角色对照。选择题模型只答题，候选说明卡由本地有限规则产生。"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from random import Random

from .experiment import relative_recovery
from .quiz_model import make_sheet, ModelError
from .sea_tasks import SKILLS, baseline, target
from .shadow import Shadow, Example
from .toy_rubrics import feature, failure, learner_card, manual, question_text

METHODS = ("basic", "review")
BATCH = 6


@dataclass(frozen=True)
class Plan:
    pilot: bool = False
    seed: int = 42
    budget: int = 12
    interval: int = 3

    def __post_init__(self):
        if not (1 <= self.budget <= 12 and 1 <= self.interval <= 12):
            raise ValueError("预算与观测间隔需在 1 到 12 之间。")

    @property
    def points(self):
        return list(range(0, self.limit, self.interval)) + [self.limit]

    @property
    def limit(self):
        return 2 if self.pilot else self.budget

    @property
    def skills(self):
        return ("tide",) if self.pilot else tuple(SKILLS)

    @property
    def trials(self):
        return 1 if self.pilot else 3

    @property
    def upper(self):
        batches = 1 if self.pilot else 4
        return len(self.skills) * self.trials * (
            2 * self.limit * 3 + (2 + 2 * len(self.points)) * batches)


def feature_stats(skill, qs, labels, answers):
    stats = defaultdict(list)
    for q, expected, got in zip(qs, labels, answers, strict=True):
        stats[feature(skill, q)].append(failure(skill, q, got, expected))
    return dict(stats)


def passed(stats):
    return {name for name, errors in stats.items() if not any(errors)}


def issues(errors):
    return "、".join(f"{k}×{n}" for k, n in Counter(e for e in errors if e).items())


def decide(review, new_ok, lost, gain):
    if not new_ok:
        return "不采用", "候选未答对当前开发题。"
    if review and lost and gain <= 0:
        return "回退", "已通过功能项出现退化，开发题总分未增加。"
    return "采用", "候选通过当前题。" if not review else "候选通过当前题，未触发回退条件。"


class Study:
    def __init__(self, plan, transport):
        self.plan = plan
        self.transport = transport
        self.details, self.features, self.devrows, self.totals = [], [], [], []

    def ask(self, role, questions, card, label):
        sheet, options = make_sheet(self.skill, questions, card)
        meta = dict(skill=self.skill, trial=self.trial, method=self.method, role=role,
                    stage=self.stage, point=self.point, purpose=label)
        ids = self.transport.ask(meta, sheet, [len(x) for x in options])
        return [opts[i-1] if i is not None else None for i, opts in zip(ids, options, strict=True)]

    def develop(self, order, role):
        self.method = role
        self.stage = "开发"
        state = Shadow(self.skill)
        versions = {0: ""}
        qs, labels, prior, rounds = [], [], [], []
        checks = losses = 0
        for self.point, q in enumerate(order, 1):
            # 每轮只处理当前题的一个封闭选项，不把模型返回的自由文本转入下一轮。
            observed = self.ask("original", [q], manual(self.skill), "开发题")[0]
            if observed is None:
                raise ModelError("原始技能开发答卷无法解析，缺少有效选项。已停止，未补入标准答案。")
            before = self.ask(role, [q], learner_card(state), "当前题")[0]
            sample = Example(q, baseline(self.skill, q), observed)
            candidate, reason = state.propose(sample)
            current = prior + [before]
            old = feature_stats(self.skill, qs, labels, prior)
            old_ok = passed(old)
            questions, expected = qs + [q], labels + [observed]
            if candidate == state:
                proposal = current
            else:
                proposal = self.ask(role, questions, learner_card(candidate), "候选复核")
            candidate_old = feature_stats(self.skill, qs, labels, proposal[:-1])
            lost = old_ok - passed(candidate_old)
            fixed = passed(candidate_old) - old_ok
            gain = sum(int(a == y) - int(b == y) for a, b, y in zip(proposal, current, expected))
            valid = None not in proposal
            if not valid:
                lost, fixed = set(), set()
            if candidate == state:
                decision, why = "保持", "说明卡未变。"
            elif not valid:
                decision, why = "不采用", "候选答卷存在无效选项。"
            else:
                decision, why = decide(role == "review", proposal[-1] == observed, lost, gain)
            if decision == "采用":
                state, prior = candidate, proposal
            else:
                prior = current
            qs, labels = questions, expected
            result = feature_stats(self.skill, qs, labels, prior)
            after = passed(result)
            # 在完全相同的旧题上计算退化，新增的难题不算作旧题退化。
            actual = len(lost) if decision == "采用" else 0
            checks += len(old_ok)
            losses += actual
            tag = [self.skill, self.trial, role, self.point]
            for key, errs in result.items():
                self.features.append(tag + [key, len(errs), len(errs)-sum(bool(e) for e in errs),
                    int(key in after), issues(errs), int(key in lost) if valid else None, int(key in fixed) if valid else None,
                    int(key in lost and decision == "采用")])
            item = dict(calls=self.point, question=question_text(self.skill, q), target=observed,
                decision=decision, note=reason + " " + why, passed=len(after), count=len(result),
                failures=issues([e for group in result.values() for e in group]) or "无",
                regressed=actual)
            rounds.append(item)
            self.devrows.append(tag + [item["question"], observed, before, proposal[-1], prior[-1],
                decision, item["note"], item["passed"], item["count"], item["failures"],
                len(old_ok), len(lost) if valid else None, len(fixed) if valid else None,
                gain if valid and None not in current else None, actual, learner_card(state)])
            if self.point in self.plan.points:
                versions[self.point] = learner_card(state)
        return dict(versions=versions, rounds=rounds, checks=checks, lost=losses)

    def score(self, role, questions, card, point):
        self.stage, self.method, self.point = "留出评分", role, point
        answers = []
        for start in range(0, len(questions), BATCH):
            answers.extend(self.ask(role, questions[start:start+BATCH], card, "封存评分"))
        hits = 0
        for q, answer in zip(questions, answers, strict=True):
            # 四组统一对照独立题库标准，原始技能也可能答错。
            truth = target(self.skill, q)
            hits += int(answer == truth)
            self.details.append([self.skill, self.trial, role, point, question_text(self.skill, q),
                                 feature(self.skill, q), truth, answer, int(answer == truth),
                                 failure(self.skill, q, answer, truth)])
        return hits

    def run(self):
        frozen = {}
        for self.skill in self.plan.skills:
            for self.trial in range(1, self.plan.trials+1):
                order = list(SKILLS[self.skill]["dev"])
                Random(self.plan.seed+self.trial-1).shuffle(order)
                if len(set(order)) != len(order) or len(order) < self.plan.limit:
                    raise ValueError("开发题不足或重叠。")
                frozen[self.skill, self.trial] = {
                    role: self.develop(order[:self.plan.limit], role) for role in METHODS}

        # 全部方法完成开发，再统一打开留出题。评分不会反馈给开发流程。
        output = []
        for self.skill in self.plan.skills:
            bank = SKILLS[self.skill]
            questions = bank["test"] if not self.plan.pilot else bank["test"][::4]
            if set(questions).intersection(bank["dev"]) or len(set(questions)) != len(questions):
                raise ValueError("留出题与开发题重叠或重复。")
            runs = []
            for self.trial in range(1, self.plan.trials+1):
                top = self.score("original", questions, manual(self.skill), 0)
                base = self.score("plain", questions, "", 0)
                run = dict(trial=self.trial, seed=self.plan.seed+self.trial-1, original=top, plain=base)
                prefix = [self.skill, self.trial, run["seed"]]
                for role, hits in (("original", top), ("plain", base)):
                    self.totals.append(prefix + [role, len(questions), hits, "", "", "", "", "", ""])
                for role, version in frozen[self.skill, self.trial].items():
                    steps = []
                    for n, card in version.pop("versions").items():
                        hits = self.score(role, questions, card, n)
                        rate = relative_recovery(hits, base, top)
                        steps.append(dict(calls=n, hits=hits, rate=rate))
                    first = next((s["calls"] for s in steps if s["rate"] is not None and s["rate"] >= .8), None)
                    run[role] = dict(**version, steps=steps, first80=first, hits=hits, rate=rate)
                    checks, lost = version["checks"], version["lost"]
                    cost = "不适用" if rate is None else ("未达" if first is None else first)
                    self.totals.append(prefix + [role, len(questions), hits, rate, cost,
                                                  self.plan.limit, checks, lost, lost/checks if checks else None])
                runs.append(run)
            output.append(dict(id=self.skill, title=bank["title"], total=len(questions), runs=runs))
        # 标记无技能组在各次题序上都答对的留出题，便于复核净增益。
        easy = Counter((r[0], r[4]) for r in self.details if r[2] == "plain" and r[8])
        for line in self.details:
            line.append(int(easy[line[0], line[4]] == self.plan.trials))
        return output

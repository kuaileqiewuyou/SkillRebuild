# SkillRebuild

SkillRebuild 用潮位分区、旗语译码和浮标统计三项自建练习，比较两种更新方式在相同调用预算下对新题的影响。逐轮更新组根据当前题决定是否采用修改，历史复查组还检查此前通过的题目或功能项。

目标 Agent 读取三份自建课堂 Skill。两组影子 Agent 各自从空笔记开始，观察课堂例题的最终选项，调用配置的模型总结差异并重写本组的 SKILL.md。模型版只使用固定海洋选择题，学习内容由模型生成。旧规则演示只用于复核早期记录。

## 从这里开始

Windows 桌面版把模型配置、实验运行、恢复曲线和批次明细放在同一个窗口。已有打包文件时，打开 `desktop\dist\SkillRebuild-Agents\SkillRebuild.exe`。从仓库重新构建可参考[桌面版说明](desktop/README.md)。下方命令行入口仍可使用。

已验证的环境为 Windows、Python 3.13。首次使用时，在项目根目录打开 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

| 目的 | Windows 入口 | 结果 |
| --- | --- | --- |
| 启动实验平台 | 双击 **运行实验.cmd** | 默认打开新版桌面程序，未安装界面时进入模型菜单 |
| 分配四个答题角色 | 双击 **配置模型.cmd** | 设置本地模型配置，保存时不发请求 |
| 检查模型服务 | 双击 **检查模型连接.cmd** | 确认后每个已绑定的配置答一道题 |
| 试跑或复跑模型 | 双击 **运行模型实验.cmd** | 先选 1 试跑，确认后最多请求 22 次 |

默认完整批次的开发目标调用共 216 次。计入学员作答、编写 Skill、复查与留出评分后，模型请求上限为 1,296 次。运行 `python -B run_models.py plan` 可以只查看预算。模型服务由使用者自行配置。使用本机推理服务可将题目与回答留在本机。

## Agent 与 Skill

| 位置 | 用途 |
| --- | --- |
| [目标 Agent](src/skillrebuild/agents/teacher.py) | 加载项目自建的[三份课堂 Skill](datasets/teacher)，独立回答选择题 |
| [影子 Agent](src/skillrebuild/agents/student.py) | 每组、每种题序和每个技能各有独立的例题记录、候选和已保留笔记 |
| [学习笔记协议](src/skillrebuild/agents/notes.py) | 规定输出结构与文本边界，由模型填写差异说明和完整正文 |
| [评测调度](src/skillrebuild/model_study.py) | 统一题序和调用预算，分开记录候选选择和留出评分 |

打开桌面版的“实验记录”，选中已完成的模型批次，点击“Skill 版本”可逐轮对比候选与最终保留的内容。正式实验请使用同一模型参数和本机推理服务。若配置远程接口，请单独记录运行条件。

## 如何读结果

每项练习有 12 道开发题和 24 道留出题。两种方法各自从空规则开始，使用相同题序。程序先保留各预算点的版本，全部开发结束后再统一评分。

相对恢复率 =（更新组得分 − 无技能组得分）÷（原始技能组得分 − 无技能组得分）。分母非正时不计算。首次达到 80% 的调用数与最终得分分别记录。

[首批规则模拟的 18 条记录](experiments/SIM-001/summary.csv)中，潮位分区的逐轮更新组平均恢复率为 58.97%，历史复查组为 82.05%。在第二次题序中，逐轮更新组第 8 轮曾达到 92.31%，最终回落到 53.85%。这说明只看首次达标时间会遗漏后续退化。数字只描述本批模拟。

## 目录与记录

| 位置 | 用途 |
| --- | --- |
| [src/skillrebuild](src/skillrebuild) | 实验流程、模型适配、评分与导出 |
| [datasets](datasets) | 三项练习的固定开发题与留出题 |
| [configs](configs) | 不含凭据的模型配置样例 |
| [templates](templates) | 两种模式的离线 HTML 模板 |
| [tests](tests) | 离线测试，无需真实模型 |
| [experiments](experiments) | 分批实验索引与可公开的规则模拟汇总 |
| [tools](tools) | 把已完成的模型批次转换成实验记录表追加数据 |

[规则模拟说明](docs/规则模拟.md)　[模型实验说明](docs/模型实验说明.md)　[实验记录与版本管理](docs/实验记录.md)

根目录保留了原有的双击入口。运行产生的完整结果、个人模型配置与密钥文件默认不进入版本库。

# SkillRebuild 技能实验桌面程序

首次从 GitHub 下载源码，请先按[从源码运行](#从源码运行)安装依赖。以后可以双击项目根目录的 **运行实验.cmd**。它会优先启动已打包的 `desktop\dist\SkillRebuild-Behavior\SkillRebuild.exe`，找不到时再从源码启动。使用独立压缩包时请完整解压至可写位置，保留同级的 `_internal` 文件夹。

默认打开新建实验。使用「模型设置」配置模型接口。官方 DeepSeek Flash 使用非思考模式和 1024 token 的输出上限。仓配任务中，目标和评测温度为 0.2，重建温度为 0.7，top-p 均为 0.95。旧版字段任务温度为 0。用量按服务响应记录。三角色均为官方 Flash 且未手填单价时，按输入缓存命中、未命中、输出每百万 token 闲时 0.02、1、4 元和峰时 0.04、2、8 元估算区间。启动前按每次 900 输入和 150 输出估算，不含缓存折扣。价格可能调整，参见 [DeepSeek 计费说明](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)，实际以账单为准。

项目内运行把批次写入项目根目录下的 **技能实验**。独立运行时使用程序所在目录。不会打包用户的个人接口配置、密钥和凭据。生成文件、原始答卷及批次 JSON 可能含任务内容，分享前请检查。

本机推理需要另备 `本地推理` 目录。源码仓库不含模型权重或推理程序。程序读取 `本地推理/qwen1.5.gguf`（[Qwen2.5-1.5B-Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)）和 `本地推理/bin/` 下的 [llama.cpp b13793](https://github.com/ggml-org/llama.cpp/releases/tag/b13793) Windows Vulkan 程序及配套文件，启动前[校验权重和文件清单](../src/skillrebuild/study_local.py)。独立运行时可将整个目录复制到程序旁。本机推理会约束输出字段和类型，并将规则草稿分成两个短段。该设置与远程推理条件不同。

左下角「旧版实验」和 `--research` 打开[海洋练习工作台](../docs/Daydreaming方法复现.md)。早期课堂版保留 `--legacy` 入口，详见[旧版说明](README-legacy.md)。

## 从源码运行

在项目根目录执行。已有可用的 desktop 虚拟环境时可跳过安装。

```powershell
python -m venv desktop\.venv
.\desktop\.venv\Scripts\python.exe -m pip install -r desktop\requirements.txt
.\desktop\.venv\Scripts\python.exe -B desktop\main.py
```

## 测试和打包

```powershell
.\desktop\.venv\Scripts\python.exe -B -m unittest discover -s tests
.\desktop\.venv\Scripts\python.exe -B -m unittest discover -s desktop -t .
.\desktop\.venv\Scripts\python.exe -B desktop\study_preview.py
.\desktop\.venv\Scripts\python.exe -B desktop\build.py
Start-Process -FilePath .\desktop\dist\SkillRebuild-Behavior\SkillRebuild.exe -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
Get-Content -Encoding utf8 .\study-self-test.log
```

预览使用临时目录，可在命令后追加批次编号以预览实际结果。截图在 `desktop\.checks\study`。构建只更新 SkillRebuild-Behavior 目录，保留旧的程序。个人文件和实验记录请保存在打包目录之外。

## 代码位置

| 组件 | 文件 |
| --- | --- |
| 新建实验、模型选择和用量预估 | study_setup.py |
| 过程、归档和文件快照 | study_window.py |
| 三组比较、观测点和逐题答卷 | study_results.py |
| 实验执行、模型、题库和复算 | ../src/skillrebuild/study*.py |
| 研究视图导航、批次与窗口 | ocean_window.py |
| 总览、配置与实验历史 | ocean_pages.py |
| 论文对照、表 4 复算与开发题 | ocean_guide.py |
| 实验运行、暂停与逐步回放 | ocean_board.py |
| 留出分析和恢复曲线 | ocean_analysis.py |
| 视觉与组件 | ocean_ui.py、theme.py、art.py |
| 离屏预览与打包自检 | study_preview.py |

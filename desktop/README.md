# SkillRebuild Windows 桌面版

## 直接使用

在 Windows 桌面双击 **SkillRebuild**。项目内的程序位于 `desktop\dist\SkillRebuild\SkillRebuild.exe`，请保留同目录的 `_internal` 文件夹。

- **实验工作台** 默认选中规则模拟。点“运行模拟”即可完成一次离线实验。切换图表上方的练习，移动鼠标查看各观测点的平均相对恢复率。蓝色为逐轮更新，绿色为历史复查。两组得分相同时曲线重叠。模拟结果仅用于检查流程。
- **模型配置** 支持兼容 Chat Completions 的本机或远程服务。填写接口根地址和模型 ID，再为四个角色分配配置。需密钥时填环境变量名，例如 `LAB_MODEL_KEY`。如该变量未设置，可以在确认请求时临时输入密钥。请勿把密钥写入模型名、网址或配置名。
- **试跑与完整实验** 建议先点“保存并检查连接”，每份已绑定的配置将答一道题。检查、试跑和完整实验分别确认。默认试跑最多 18 次请求，完整实验最多 1,080 次。调整观测间隔会改变上限。使用远程服务可能产生费用。
- **实验记录** 可筛选批次、查看均值和逐题明细，或用系统浏览器打开原始交互报告。“停止”将在当前步骤结束后生效。在未完成批次中点“继续此批次”可核对参数并复用已收到的响应。请勿同时从命令行续跑同一批次。
- **导出记录表数据** 为已完成的模型批次生成三份 TSV，分别对应实验配置、实验结果和资源消耗。文件在对应批次的“表格追加_批次编号”内。桌面应用不会自动写入在线文档。

## 文件位置

在上述项目路径启动时，沿用项目根目录的 `models.local.json`、`实验结果` 和 `模型结果`。如果使用独立压缩包，请先完整解压至可写文件夹，再运行程序。独立版在程序旁边保存新数据，不附带原项目中的个人配置或历史批次。应用内的“项目目录”会打开当前数据位置。

## 重新构建

在项目根目录使用 Windows PowerShell 和 Python 3.13。仅使用打包好的程序时无需安装 Python。

```powershell
python -m venv desktop\.venv
.\desktop\.venv\Scripts\python.exe -m pip install -r desktop\requirements.txt
.\desktop\.venv\Scripts\python.exe -B desktop\main.py
```

关闭窗口后，可执行下面的测试和打包命令。重新打包会重建 `desktop\dist\SkillRebuild`，请不要在该文件夹内额外存放个人文件。

```powershell
.\desktop\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\desktop\.venv\Scripts\python.exe -B -m unittest desktop.test_jobs desktop.test_history -v
.\desktop\.venv\Scripts\python.exe -B desktop\build.py
Start-Process -FilePath .\desktop\dist\SkillRebuild\SkillRebuild.exe -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
Get-Content -Encoding utf8 .\self-test.log
```

程序自检使用临时目录和内存模拟服务，退出码 0 表示通过。运行 `desktop\preview.py` 可在后台将当前界面预览输出到 `desktop\.checks`。预览包含本地实验统计，配置页只显示样例。

[实验说明](../docs/模型实验说明.md) · [记录与导出](../docs/实验记录.md)

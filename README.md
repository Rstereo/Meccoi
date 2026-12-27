<img src="assets/Meccoi.png" width="96" alt="Meccoi">

# Meccoi

Windows 离线 AI 游戏汉化工具，支持 Ren’Py、Unity 和 RPG Maker MV / MZ。

[下载 Windows x64 免安装版](https://github.com/Rstereo/Meccoi/releases/latest) · [使用说明](GUIDE.md)

![Meccoi 主界面，使用示例项目展示翻译和补丁功能](assets/screenshot.png)

1. 解压 Windows-x64.zip，运行 Meccoi.exe。
2. 选择本地 GGUF 模型，或阅读模型许可后运行 Download-Model.cmd 下载默认模型（约 1.13 GB）。
3. 选择游戏副本，试译并检查效果后安装补丁。请提前备份存档。

## 分享汉化补丁

翻译完成或暂停后，点击 **导出补丁** 保存 ZIP。内含译文数据、安装说明和指向本仓库的 HTML 网页。

收到补丁后，选择同版本游戏和相同原文语言，点击 **导入补丁** 选择原 ZIP，再点击 **安装补丁**。无需模型，已有译文会保留。请只分享有权分发的内容，详细步骤见[补丁说明](GUIDE.md#分享汉化补丁)。

## 引擎支持

| 引擎 | 支持范围 | 验证情况 |
| --- | --- | --- |
| Ren’Py | 脚本提取、动态译文补丁 | 已测试 |
| Unity Mono / IL2CPP | 英文字符串表及部分结构化资源 | 已在部分游戏菜单实测 |
| RPG Maker MV / MZ | 标准 JSON 数据与事件 | 模拟项目测试通过，待实机验证 |

## 从源码运行

在 Windows x64 上使用带 Tk 的 Python 3.9 或兼容版本。以下命令在仓库根目录的 PowerShell 中运行。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Force runtime
~~~

1. 从 [llama.cpp Releases](https://github.com/ggml-org/llama.cpp/releases) 获取 Windows x64 运行包，将 llama-completion.exe 和配套 DLL 放在 runtime 下。
2. 自行获取 [腾讯 HY-MT1.5-1.8B GGUF](https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF) 的 Q4_K_M 文件，保存为 runtime/model.gguf。请遵守模型和运行库各自的许可。也可在界面中选择其他兼容的 GGUF 指令模型。
3. 运行以下命令，选取游戏副本，先试译，再安装补丁。

~~~powershell
.\.venv\Scripts\python.exe src/app.py
~~~

请仅处理来源可信且有权修改的游戏。先独立备份存档，游戏副本也可能共用存档。升级游戏或移动工具前先卸载补丁。不要公开 projects 目录中的原始资源、文本或译文。详见 [使用说明](GUIDE.md)。

## 测试与打包

~~~powershell
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe tests/test_adapters.py
# 以下模型测试需要先准备运行库和默认模型
.\.venv\Scripts\python.exe tests/test_style_model.py
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.12.0
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm Meccoi.spec
~~~

生成的 dist/Meccoi.exe 需要同目录的 runtime 文件夹。打包不会自动复制模型或运行库。

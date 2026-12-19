# 西西弗斯 · Sisyphus

你在键盘上敲字，他在桌面一角推石头。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/sisyphus.gif">
  <img src="assets/sisyphus-paper.gif" width="440" alt="西西弗斯在山顶前撑住石头，目送它滚回山脚，自己再慢慢走下去。">
</picture>

你能拖到 **99%**。剩下的 1% 归加缪。

[下载桌面版](https://github.com/QPWang66/Sisyphus/releases/latest) · [从源码运行](#开发) · [English](README.md)

## 一天的工作

你在哪个应用里打字，他都跟着加快脚步。快到山顶时，只要你还在敲，他就一直撑着。
偶尔往下滑一点，再一点点推回去。你一歇手，石头滚回山脚。他看一会儿，走下去，重新开始。

每走完一圈，山里就换一个季节。忙了一天，把鼠标移到他身边，看看今天的击键数和石头的净位移。只有一个数字变了。

| 操作 | 会发生什么 |
| --- | --- |
| 点一下小人 | 他抬手擦汗，石头趁机滚走。 |
| 拖着石头上山 | 他的胳膊会一直伸长。 |
| 在下山途中拖住石头 | 他站稳脚，伸手拽住石头，直到你松手。 |
| 把光标挡在他前面 | 他停下来，等你让路。 |
| 拖动空白处 | 移动窗口。 |
| 右键，或在窗口获得焦点后按 <kbd>Esc</kbd> | 退出。 |

<details>
<summary>怎么遇见另一个西西弗斯</summary>

避开小人和石头，点一下山坡让窗口获得焦点，再把鼠标移开。用数字键就能预览彩蛋，也能换墨色和石头。

| 按键 | 效果 |
| --- | --- |
| 1 | 远山上出现另一个推石头的人。 |
| 2 | 一颗流星划过。 |
| 3 | 小鸟落在石头上。 |
| 4 | 等他回到山脚，靠着石头坐一会儿。拖动时先松手。 |
| 5 | 在上坡前半段按下，他会滑一跤。 |
| 6 | 上坡时按下，快到山顶时停手，他会多撑 8 秒。 |
| 7 | 切换深墨和暖白。macOS 默认深墨，Windows 默认暖白。 |
| 8 | 切换普通石头和重石。下一圈还是同一块。 |

</details>

## 安装

从[最新发布页](https://github.com/QPWang66/Sisyphus/releases/latest)下载。上方动图展示的是 `main` 分支，部分动作可能还没进入发布版。

| 平台 | 文件 |
| --- | --- |
| macOS · Apple Silicon | `Sisyphus-macos-arm64.zip` |
| Windows · x64 | `Sisyphus-windows-x64.exe` |

macOS 版解压后打开。应用未经公证，若被拦截，打开**系统设置 → 隐私与安全性**，在提示下方点**仍要打开**。Windows 可能弹出 SmartScreen 提醒。请先确认下载来源。

**打字与隐私**　当前 macOS 源码读取系统按键计数的增量，Windows 使用键盘监听器。近期的击键时间只留在内存里，`~/.sisyphus_stats.json` 只保存日期和当天的击键总数，不保存按键内容。可以在其他应用里打几个字，再把鼠标移到小人身边，看计数有没有增加。旧版 macOS 应用可能需要开启输入监控后重启。

## 开发

CI 使用 Python 3.12。在仓库根目录运行 `python -m venv .venv` 创建虚拟环境。macOS 用 `source .venv/bin/activate` 激活，Windows PowerShell 用 `.venv\Scripts\Activate.ps1`。

```sh
python -m pip install -r requirements.txt
python -m sisyphus --check
python -m sisyphus
```

[无窗口自检](sisyphus/check.py)覆盖完整循环、击键计数、拖放、随机事件和 1×、2× 渲染。要检查桌面交互，可以在另一个窗口打字，等石头滚下来时拖住它，再松手，看小人走回原来那块石头旁。

| 代码 | 职责 |
| --- | --- |
| [inputs.py](sisyphus/inputs.py) | 根据打字节奏计算用力程度，记录每日击键数。 |
| [sim.py](sisyphus/sim.py) | 推进状态机，不依赖桌面窗口。 |
| [geometry.py](sisyphus/geometry.py) · [render.py](sisyphus/render.py) | 计算坡面和人物的位置，用 Pillow 逐帧绘制。 |
| [macOS](sisyphus/app_mac.py) · [Windows](sisyphus/app_win.py) | 处理输入，分别用 AppKit 和 Tk 显示透明窗口。 |

向 main 推送或提交拉取请求时运行[自动检查](.github/workflows/check.yml)。推送版本标签时，[发布流程](.github/workflows/release.yml)用 PyInstaller 打包。

*灵感来自阿尔贝·加缪的《西西弗神话》。*

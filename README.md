# Sisyphus

A tiny desktop companion who pushes a boulder uphill as you type.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/sisyphus.gif">
  <img src="assets/sisyphus-paper.gif" width="440" alt="Sisyphus holds the boulder just below the summit, watches it roll away and walks back down.">
</picture>

You can drag the boulder **99%** of the way up. The last 1% belongs to Camus.

[Download](https://github.com/QPWang66/Sisyphus/releases/latest) · [Development](#development) · [中文](README.zh-CN.md)

## A day at work

Type in any app and he picks up the pace. Keep typing near the summit and he
holds his ground, slipping a little every few seconds. Take a break and the
boulder rolls back down. He watches it go, walks down and starts again.

Each lap brings a new season. Hover over him after a long day and you'll
find two numbers. Only the keystroke count has changed.

| Action | What happens |
| --- | --- |
| Click him | He wipes his brow. Gravity takes over. |
| Drag the boulder uphill | His arm stretches to keep up. |
| Catch it on the way down | He plants his feet and reaches after it until you let go. |
| Leave the pointer in his path | He stops and waits for you to move. |
| Drag the background | Move the window. |
| Right-click or press <kbd>Esc</kbd> with the window focused | Quit. |

<details>
<summary>How to meet the other Sisyphus</summary>

Click the slope away from the figure and boulder to focus the window, then move
the pointer aside. These keys let you preview events and change the ink or stone.

| Key | Effect |
| --- | --- |
| 1 | Another Sisyphus appears on the distant ridge. |
| 2 | A meteor passes overhead. |
| 3 | A bird lands on the boulder. |
| 4 | He rests against the boulder once he's back at the base. Release any drag first. |
| 5 | Press early in the climb to make him stumble. |
| 6 | Press during the climb, then stop typing near the summit. He holds on for eight extra seconds. |
| 7 | Switch between dark ink (macOS default) and warm white (Windows default). |
| 8 | Switch between the regular and heavy boulder. Its size carries over to the next lap. |

</details>

## Install

Get the [latest release](https://github.com/QPWang66/Sisyphus/releases/latest). The demo above follows `main`, which may be ahead of the release.

| Platform | File |
| --- | --- |
| macOS · Apple Silicon | `Sisyphus-macos-arm64.zip` |
| Windows · x64 | `Sisyphus-windows-x64.exe` |

On macOS, unzip the app and open it. The build is unnotarized. If macOS blocks it,
open **System Settings → Privacy & Security** and click **Open Anyway** below the
alert. On Windows, SmartScreen may flag the executable. Verify the download source
before proceeding.

**Typing and privacy.** The macOS source reads changes in the system key-down
counter. Windows uses a keyboard listener. The app keeps recent timing in memory
and saves only the date and daily count to `~/.sisyphus_stats.json`. It never
saves which keys you pressed. To check the input, type in another app and hover
over the figure. Older macOS builds may need Input Monitoring and a restart.

## Development

Use Python 3.12, the version used in CI. From the repository root, create a
virtual environment with `python -m venv .venv`. Activate it with
`source .venv/bin/activate` on macOS or `.venv\Scripts\Activate.ps1` in PowerShell.

```sh
python -m pip install -r requirements.txt
python -m sisyphus --check
python -m sisyphus
```

The [headless checks](sisyphus/check.py) exercise the full cycle, input counts,
drag and release, rare events, and rendering at 1× and 2×. To check the desktop
integration, type in another window, catch a rolling boulder and let go. Watch
the figure return to the same stone.

| Code | Responsibility |
| --- | --- |
| [inputs.py](sisyphus/inputs.py) | Convert typing rhythm into effort and track the daily count. |
| [sim.py](sisyphus/sim.py) | Advance the state machine without a window. |
| [geometry.py](sisyphus/geometry.py) · [render.py](sisyphus/render.py) | Place the figure on the slope and draw each frame with Pillow. |
| [macOS](sisyphus/app_mac.py) · [Windows](sisyphus/app_win.py) | Handle input and display the transparent AppKit or Tk window. |

[CI](.github/workflows/check.yml) runs on pushes to main and pull requests.
[Release builds](.github/workflows/release.yml) use PyInstaller on version tags.

*Inspired by Albert Camus’ The Myth of Sisyphus.*

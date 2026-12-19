"""The desktop window on Windows: tk with color-key transparency.

Windows tk supports `-transparentcolor`: every pixel of an exact key color
becomes see-through. Each frame is flattened onto that key color, so the
strokes stay and the rest of the window vanishes. Anti-aliased edges blend
toward the (near-black) key, which reads as the same soft dark shade the
renderer already puts under everything.

Start with light strokes against the near-black color key.
"""
import math
import sys
import time
import tkinter as tk

from PIL import Image, ImageTk

from .geometry import H, W, project
from .inputs import Stats, Typing
from .render import SS, render
from .sim import Sim

FPS_MS = 33
KEY_RGB = (1, 2, 3)          # improbable color, keyed to transparent
KEY = "#010203"


def _dpi_aware():
    """Opt the process into per-monitor DPI awareness so tk stops letting
    Windows bitmap-stretch (and blur) the window on HiDPI displays."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()       # older Windows
        except (AttributeError, OSError):
            pass


def main():
    _dpi_aware()
    root = tk.Tk()
    scale = root.winfo_fpixels("1i") / 96.0     # 1.0 at 100%, 1.5 at 150%, …
    pw, ph = round(W * scale), round(H * scale)  # window in physical pixels
    oss = max(SS, math.ceil(scale))              # render supersample, then downscale
    root.overrideredirect(True)                 # frameless
    root.attributes("-topmost", True)
    try:
        root.attributes("-transparentcolor", KEY)
    except tk.TclError:
        pass                                    # e.g. Linux: opaque dark window
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    mx, my = round(24 * scale), round(80 * scale)
    root.geometry(f"{pw}x{ph}+{sw - pw - mx}+{sh - ph - my}")   # bottom-right corner

    c = tk.Canvas(root, width=pw, height=ph, bg=KEY, highlightthickness=0)
    c.pack()

    sim, stats = Sim(), Stats()
    sim.dark_ink = False
    key_bg = Image.new("RGBA", (pw, ph), KEY_RGB + (255,))

    def flat_frame():
        # no shade, no glow: color-key transparency can't key out the dark
        # semi-transparent layers — they'd composite into black blobs/halos
        frame = render(sim, stats, out_scale=oss, shade=False, glow=False).resize(
            (pw, ph), Image.LANCZOS)
        return Image.alpha_composite(key_bg, frame).convert("RGB")

    press = {"x": 0, "y": 0, "moved": False, "ball": False}

    def p_down(e):
        point = (e.x / scale, e.y / scale)
        press.update(x=e.x, y=e.y, moved=False, ball=sim.near_ball(point),
                     figure=sim.near_figure(point))
        if press["ball"]:
            sim.start_drag()

    def p_move(e):
        if abs(e.x - press["x"]) + abs(e.y - press["y"]) > 3:
            press["moved"] = True
        if press["ball"]:
            sim.drag_to(project(e.x / scale, e.y / scale))
        else:
            root.geometry(f"+{root.winfo_x() + e.x - press['x']}"
                          f"+{root.winfo_y() + e.y - press['y']}")

    def p_up(_):
        if press["ball"]:
            sim.end_drag()
        elif not press["moved"] and press["figure"]:
            sim.poke()

    def hover(e):
        lx, ly = e.x / scale, e.y / scale
        sim.cursor = (lx, ly)                   # he notices where you stand

    def quit_(*_):
        stats.save()
        root.destroy()

    PREVIEW = {"1": "companion", "2": "meteor", "3": "bird", "4": "sit",
               "5": "slip", "6": "tease", "7": "ink", "8": "rock"}

    c.bind("<ButtonPress-1>", p_down)
    c.bind("<B1-Motion>", p_move)
    c.bind("<ButtonRelease-1>", p_up)
    c.bind("<Motion>", hover)
    c.bind("<Leave>", lambda e: setattr(sim, "cursor", None))
    c.bind("<Button-3>", quit_)                 # right-click quits, same as macOS
    root.bind("<Escape>", quit_)
    root.bind("<Key>", lambda e: sim.trigger(PREVIEW[e.char])
              if e.char in PREVIEW else None)   # preview keys force a rare event

    typing = Typing()
    print("Keyboard listener started." if typing.ok
          else "pynput unavailable — falling back to the slow automatic loop.")

    photo = ImageTk.PhotoImage(flat_frame())
    c.create_image(0, 0, image=photo, anchor="nw")
    last, saved = [time.monotonic()], [time.monotonic()]

    def tick():
        now = time.monotonic()
        dt = min(0.05, now - last[0])
        last[0] = now
        drive, n, chaos = typing.update(dt)
        stats.hit(n)
        if now - saved[0] > 10:
            saved[0] = now
            stats.save()
        sim.update(dt, drive, chaos)
        photo.paste(flat_frame())
        root.after(FPS_MS, tick)

    tick()
    root.mainloop()

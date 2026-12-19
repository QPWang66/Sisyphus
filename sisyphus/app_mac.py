"""The desktop window, via AppKit.

Tk cannot composite an RGBA image over a transparent window on macOS (the
frame simply never shows), so the display layer is a borderless NSWindow with
a clear background — which also buys true per-pixel alpha: the glow really
glows over any wallpaper. Everything else (sim, render, inputs) is unchanged.
"""
import io
import time

import objc
from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory,
                    NSBackingStoreBuffered, NSColor, NSEvent, NSImage,
                    NSCompositingOperationCopy, NSFloatingWindowLevel,
                    NSMakeRect, NSScreen, NSTimer, NSTrackingActiveAlways,
                    NSTrackingArea, NSTrackingMouseMoved, NSView, NSWindow,
                    NSWindowCollectionBehaviorCanJoinAllSpaces,
                    NSWindowStyleMaskBorderless, NSZeroRect)
from Foundation import NSData, NSObject
from Quartz import (CGEventSourceCounterForEventType, kCGEventKeyDown,
                    kCGEventSourceStateCombinedSessionState)

from .geometry import H, W, project
from .inputs import Stats, Typing
from .render import render
from .sim import Sim

FPS = 30.0


def key_count():
    return CGEventSourceCounterForEventType(kCGEventSourceStateCombinedSessionState,
                                           kCGEventKeyDown)


def _nsimage(pil_img):
    buf = io.BytesIO()
    pil_img.save(buf, "PNG")
    raw = buf.getvalue()
    return NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(raw, len(raw)))


class SisyphusWindow(NSWindow):
    def canBecomeKeyWindow(self):               # borderless windows say no by default
        return True


class SisyphusView(NSView):
    def isFlipped(self):                        # y grows downward = scene coordinates
        return True

    @objc.python_method
    def setup(self):
        self.sim, self.stats, self.typing = Sim(), Stats(), Typing(counter=key_count)
        self.image = None
        self.last = time.monotonic()
        self.saved = self.last
        self.press_ball = False
        self.press_figure = False
        self.press_moved = False
        self.press_at = (0, 0)

    def updateTrackingAreas(self):
        from AppKit import NSTrackingMouseEnteredAndExited
        for ta in self.trackingAreas():
            self.removeTrackingArea_(ta)
        self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(),
            NSTrackingMouseMoved | NSTrackingMouseEnteredAndExited
            | NSTrackingActiveAlways, self, None))

    # ── frame loop ──
    def tick_(self, _timer):
        now = time.monotonic()
        dt = min(0.05, now - self.last)
        self.last = now
        drive, n, chaos = self.typing.update(dt)
        self.stats.hit(n)
        if now - self.saved > 10:
            self.saved = now
            self.stats.save()
        self.sim.update(dt, drive, chaos)
        self.image = _nsimage(render(self.sim, self.stats, out_scale=2))
        self.setNeedsDisplay_(True)

    def drawRect_(self, _rect):
        if self.image:
            self.image.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
                NSMakeRect(0, 0, W, H), NSZeroRect,
                NSCompositingOperationCopy, 1.0, True, None)

    # ── mouse ──
    @objc.python_method
    def _pt(self, event):
        p = self.convertPoint_fromView_(event.locationInWindow(), None)
        return (p.x, p.y)

    def mouseDown_(self, event):
        self.window().makeKeyWindow()           # so Esc works after any click
        x, y = self._pt(event)
        self.press_ball = self.sim.near_ball((x, y))
        self.press_figure = self.sim.near_figure((x, y))
        self.press_moved = False
        self.press_at = NSEvent.mouseLocation()
        if self.press_ball:
            self.sim.start_drag()

    def mouseDragged_(self, event):
        if self.press_ball:
            x, y = self._pt(event)
            self.sim.drag_to(project(x, y))
            return
        loc = NSEvent.mouseLocation()
        dx, dy = loc.x - self.press_at.x, loc.y - self.press_at.y
        if abs(dx) + abs(dy) > 3:
            self.press_moved = True
        f = self.window().frame()
        self.window().setFrameOrigin_((f.origin.x + dx, f.origin.y + dy))
        self.press_at = loc

    def mouseUp_(self, _event):
        if self.press_ball:
            self.press_ball = False
            self.sim.end_drag()
        elif not self.press_moved and self.press_figure:
            self.sim.poke()

    def rightMouseDown_(self, _event):          # quit — never collides with play
        self._quit()

    def mouseMoved_(self, event):
        x, y = self._pt(event)
        self.sim.cursor = (x, y)                # he notices where you stand

    def mouseExited_(self, _event):
        self.sim.cursor = None

    # ── keys ──
    def acceptsFirstResponder(self):
        return True

    PREVIEW = {"1": "companion", "2": "meteor", "3": "bird", "4": "sit",
               "5": "slip", "6": "tease", "7": "ink", "8": "rock"}

    def keyDown_(self, event):
        if event.keyCode() == 53:               # Esc
            self._quit()
            return
        name = self.PREVIEW.get(str(event.characters()))
        if name:                                # preview keys force a rare event
            self.sim.trigger(name)

    @objc.python_method
    def _quit(self):
        self.stats.save()
        NSApplication.sharedApplication().terminate_(None)


def main():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)  # no Dock icon

    screen = NSScreen.mainScreen().frame()
    rect = NSMakeRect(screen.size.width - W - 24, 80, W, H)   # bottom-right corner
    win = SisyphusWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        rect, NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
    win.setOpaque_(False)
    win.setBackgroundColor_(NSColor.clearColor())
    win.setLevel_(NSFloatingWindowLevel)                      # always on top
    win.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
    win.setHasShadow_(False)

    view = SisyphusView.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
    view.setup()
    win.setContentView_(view)
    win.makeFirstResponder_(view)
    win.orderFrontRegardless()

    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        1.0 / FPS, view, objc.selector(view.tick_, signature=b"v@:@"), None, True)
    app.run()

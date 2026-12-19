"""Self-checks: drive the FSM headless through every scenario, then a render
smoke test across seasons. Run with `python3 -m sisyphus --check`."""
import math
import random
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

from . import inputs
from .geometry import A, DIR, H, M, NRM, R, W, terrain
from .inputs import Stats, Typing
from .render import render
from .sim import TOP_T, Sim


def _run(sim, dt, secs, drive=1.0):
    peak_fallen = 0.0
    for _ in range(int(secs / dt)):
        sim.update(dt, drive)
        peak_fallen = max(peak_fallen, sim.fallen)
    return peak_fallen


def check():
    dt = 1 / 30
    # A cumulative system count must start at zero for this session.
    total = 500
    typing = Typing(counter=lambda: total)
    assert typing.update(dt) == (0.0, 0, 0.0)
    total += 3
    drive, keys, _ = typing.update(dt)
    assert keys == 3 and drive == 1.0
    assert typing.update(dt)[1] == 0
    total = 0
    assert typing.update(dt)[1] == 0, "counter reset must not subtract keys"
    # Several keys in one frame are one beat, not a burst of zero-length gaps.
    clock = [0.0]
    with mock.patch.object(inputs.time, "monotonic", lambda: clock[0]):
        steady = Typing(counter=lambda: total)
        for _ in range(60):
            clock[0] += dt
            total += 2
            *_, chaos = steady.update(dt)
    assert chaos < 0.05, f"steady typing read as frantic ({chaos:.2f})"
    sim = Sim()
    sim.tease = sim.will_slip = False
    sim.meteor_at = sim.companion_at = None
    for frame in range(600):
        if frame % 5 == 0:
            total += 1
        drive, keys, chaos = typing.update(dt)
        sim.update(dt, drive, chaos)
    assert sim.state == "TOP" and sim.strain > 0.9, "typing should pin the rock"
    for _ in range(240):
        drive, keys, chaos = typing.update(dt)
        sim.update(dt, drive, chaos)
    assert drive < 0.01 and sim.ball_t < 0.05, "idle should release the rock"
    # 1. a plain full cycle: all five states, the turn, the season advancing
    sim = Sim()
    sim.tease = sim.will_slip = False
    sim.meteor_at = sim.companion_at = None
    seen, turned, s0 = {"ASCEND"}, False, sim.season
    for _ in range(int(60 / dt)):
        # ease off the keys at the crest, else typing would pin him there forever
        sim.update(dt, 0.4 if sim.state == "TOP" else 1.0)
        if sim.state == "ASCEND":
            sim.tease = sim.will_slip = False
        seen.add(sim.state)
        turned = turned or sim.face < -0.9
        assert -1e-6 <= sim.ball_t <= TOP_T + 0.02, sim.ball_t
        if len(seen) >= 5 and sim.state == "ASCEND":
            break
    else:
        raise AssertionError(f"no full cycle, stuck near {sim.state}")
    assert turned, "figure never turned around before descending"
    assert sim.season == (s0 + 1) % 4, "a lap should advance the season"
    # The season changes at the base, not the stone or his stance.
    for heavy in (False, True):
        sim = Sim()
        sim.rock = 1.0
        if heavy:
            sim.trigger("rock")
        before = sim.rock, sim.ball_center, sim.feet
        sim.flourish = False
        stone = render(sim, out_scale=2).crop((104, 336, 224, 452))
        sim._lap_done()
        assert (sim.rock, sim.ball_center, sim.feet) == before, "stone jumped on reset"
        sim.flourish = False
        assert render(sim, out_scale=2).crop((104, 336, 224, 452)) == stone
    # 2. His hands can stop, but gravity cannot.
    for event in ("poke", "meteor", "companion"):
        sim = Sim()
        sim.ball_t = sim.fig_t = 0.5
        if event == "poke":
            assert sim.near_figure(A(sim.feet, (8, -33))) and not sim.near_figure((0, 0))
            sim.poke()
            assert sim.wipe > 0
        elif event == "meteor":
            sim.trigger(event)
            sim.meteor["p"] = 0.25
        else:
            sim.trigger(event)
            sim.companion["p"] = 0.45
        _run(sim, dt, 0.4)
        assert sim.rest > 0.7 and sim.ball_t < 0.5, event
        b = sim.ball_t
        sim.poke()
        _run(sim, dt, 0.2)
        assert sim.ball_t < b, "clicking again must not stop the fall"
        _run(sim, dt, 2)
        assert sim.ball_t == 0 and sim.fig_t == 0.5
    # 3. slip: he falls, the boulder returns to base, he gets up into a new lap
    sim = Sim()
    sim.tease = False
    sim.trigger("slip")
    peak, recovered = 0.0, False
    for _ in range(int(60 / dt)):
        sim.update(dt, 1.0)
        peak = max(peak, sim.fallen)
        if peak > 0.6 and sim.state == "ASCEND" and sim.fallen < 0.3:
            recovered = True
            break
    assert peak > 0.6, f"never properly fell (peak fallen {peak:.2f})"
    assert recovered, "never got back up into a new lap"
    # 4. drag to 99%, release → it rolls all the way back
    sim = Sim()
    sim.tease = sim.will_slip = False
    sim.start_drag()
    sim.trigger("meteor")  # a passing event must not freeze a drag
    for frame in range(60):
        sim.drag_to(0.99)
        sim.update(dt)
        if frame == 12:
            assert sim.push > 0.99 and sim.ball_t - sim.fig_t > 0.4, "stretch to the dragged rock"
    assert sim.ball_t > 0.9 and sim.pause <= 0, sim.ball_t
    sim.end_drag()
    planted = sim.feet
    for _ in range(540):
        sim.update(dt)
        if sim.state in ("ROLL", "WATCH"):
            assert sim.feet == planted, "he stays put as the stone rolls past"
        if sim.state == "RETURN":
            assert sim.ball_t == 0
            assert sim.feet == terrain(sim.foot_t), "walk past the stone without climbing"
        if sim.state in ("ASCEND", "SIT"):
            break
    else:
        raise AssertionError("he never walked back to the base")
    # Catch a rolling stone. The arm follows it in both directions, the feet stay put.
    sim = Sim()
    sim.ball_t = sim.fig_t = sim.top_t
    sim._start_roll("ROLL")
    _run(sim, dt, 0.65)
    planted = sim.feet
    sim.start_drag()
    for target in (0.08, 0.95):
        sim.drag_to(target)
        _run(sim, dt, 1)
        assert sim.feet == planted and abs(sim.ball_t - target) < 0.01
        assert sim.tug > 0.99
    sim.end_drag()
    _run(sim, dt, 0.1)
    assert sim.state == "ROLL" and 0 < sim.tug < 1 and sim.feet == planted
    _run(sim, dt, sim.roll_dur)
    assert sim.ball_t == 0 and sim.tug == 0
    # 5. tease: an extended TOP still ends in a fall
    sim = Sim()
    sim.will_slip = False
    sim.meteor_at = sim.companion_at = None
    sim.trigger("tease")
    for _ in range(int(30 / dt)):               # ride the ascent up to the crest
        sim.update(dt, 1.0)
        if sim.state == "TOP":
            break
    assert sim.state == "TOP" and sim.top_hold > 8, (sim.state, sim.top_hold)
    for _ in range(int(30 / dt)):               # hands off — it still must come down
        sim.update(dt, 0.0)
        if sim.state != "TOP" and sim.ball_t < 0.05:
            break
    else:
        raise AssertionError("even the near-success must roll back")
    # 5b. typing at the crest pins the boulder there — straining, slipping, never over
    sim = Sim()
    sim.tease = sim.will_slip = False
    sim.meteor_at = sim.companion_at = None
    for _ in range(int(30 / dt)):
        sim.update(dt, 1.0)
        if sim.state == "TOP":
            break
    assert sim.state == "TOP", sim.state
    low, dusty = 1.0, False
    for _ in range(int(10 / dt)):
        previous = sim.ball_center
        sim.update(dt, 1.0)
        assert math.dist(previous, sim.ball_center) < 3, "crest slip jumped in one frame"
        low = min(low, sim.ball_t)
        dusty = dusty or bool(sim.dust)
    assert sim.state == "TOP", f"typing must hold him at the crest ({sim.state})"
    assert sim.ball_t <= sim.top_t + 1e-6, "the boulder must never crest"
    assert sim.strain > 0.9 and sim.effort > 1.3, (sim.strain, sim.effort)
    assert low < sim.top_t - 0.01 and dusty, "it should slip and kick up dust"
    _run(sim, dt, 8, 0.0)                       # hands leave the keys → down it goes
    assert sim.ball_t < 0.05 and sim.state != "TOP", (sim.ball_t, sim.state)
    # 6. events: each preview trigger runs its course and clears itself
    sim = Sim()
    sim.tease = sim.will_slip = False
    for name in ("companion", "meteor", "bird"):
        sim.trigger(name)
    assert sim.companion and sim.meteor and sim.bird
    for _ in range(int(40 / dt)):               # all gone by ~23s; a later WATCH may
        sim.update(dt, 0.0)                     # legitimately invite a fresh bird
        if sim.companion is None and sim.meteor is None and sim.bird is None:
            break
    else:
        raise AssertionError("a triggered event failed to clear itself")
    sim = Sim()                                 # fresh, boulder at the base:
    sim.tease = sim.will_slip = False
    sim.trigger("sit")                          # he sits, then goes back to it
    _run(sim, dt, 0.5, 0.0)
    assert sim.state == "SIT" and sim.sit > 0.1, (sim.state, sim.sit)
    _run(sim, dt, 1, 0.0)
    head = A(sim.ball_center, (-R * sim.rock - 5, 0))
    assert sim.sit == 1 and sim.near_figure(head) and not sim.near_ball(head)
    _run(sim, dt, 12, 0.0)
    assert sim.state != "SIT", "he cannot sit forever"
    sim.rock = 1.0
    sim.trigger("rock")
    assert sim.rock > 1.4                       # a heavy day
    sim.hop = 12
    edge = A(terrain(sim.ball_t), M(NRM, 2 * R * sim.rock + sim.hop))
    assert sim.near_ball(edge), "the raised edge of a heavy rock must be draggable"
    assert not sim.near_ball(sim.feet)
    sim = Sim()                                 # sit mid-roll must NOT freeze the ball
    sim.tease = sim.will_slip = False
    sim.ball_t = sim.fig_t = sim.top_t
    sim._start_roll("ROLL")
    sim.trigger("sit")
    assert sim.state == "ROLL" and sim.force_sit, "mid-roll sit should be queued"
    _run(sim, dt, 4, 0.0)
    assert sim.ball_t < 0.05, "the ball must finish its fall"
    for _ in range(360):
        sim.update(dt)
        if sim.state == "SIT":
            break
    assert sim.state == "SIT" and sim.fig_t == 0, "sit beside the stone after walking back"
    # 7. a parked cursor blocks the walk; moving it away frees him
    sim = Sim()
    sim.tease = sim.will_slip = False
    sim.meteor_at = sim.companion_at = None
    _run(sim, dt, 2)
    sim.cursor = A(terrain(sim.fig_t), M(DIR, 20))
    b = sim.fig_t
    _run(sim, dt, 0.8)
    assert sim.state == "ROLL" and sim.ball_t < b, "a blocked pusher must lose the rock"
    assert sim.push < 0.1
    sim.cursor = sim.feet
    _run(sim, dt, 0.3)
    assert sim.info > 0.95
    sim.cursor = None
    _run(sim, dt, 3)
    assert sim.ball_t == 0 and sim.info < 0.02
    # 7b. a cursor in the rolling ball's way: it hops, and still reaches the base
    sim = Sim()
    sim.tease = sim.will_slip = False
    sim.ball_t = sim.fig_t = sim.top_t
    sim._start_roll("ROLL")
    hopped = False
    for _ in range(int(6 / dt)):
        sim.cursor = A(terrain(sim.ball_t * 0.8), M(NRM, 17 * sim.rock))
        sim.update(dt, 0.0)
        hopped = hopped or sim.hop > 1
    assert hopped, "the rolling ball should hop over the cursor"
    assert sim.ball_t < 0.05, "hop or no hop, it reaches the bottom"
    with TemporaryDirectory() as tmp:
        class TestStats(Stats):
            PATH = Path(tmp) / "stats.json"

        stats = TestStats()
        stats.hit(12)
        stats.save()
        assert TestStats().keys == 12
        stats.PATH.unlink()
        stats.save()
        assert not stats.PATH.exists(), "idle frames should not rewrite the count"
        stats.date = "2000-01-01"
        stats.hit(0)
        assert stats.keys == 0, "midnight reset should not need a keypress"
        stats.save()
        assert stats.PATH.exists() and TestStats().keys == 0
    # 8. render smoke: seasons × fallen × hover text × trail × wind, plus timing
    sim = Sim()
    sim.flourish, sim.info, sim.windy, sim.state = True, 1.0, True, "TOP"
    sim.meteor = {"p": 0.4, "paused": True}
    sim.companion = {"p": 0.5, "paused": True}
    sim.bird = {"ph": "perch", "t": 1.0}
    sim.sit, sim.chaos, sim.rock = 0.6, 0.8, 1.4
    sim.cursor, sim.blocked = (200, 150), 0.7
    stats = SimpleNamespace(keys=1234)          # render only reads the count
    t0 = time.perf_counter()
    frames = 0
    for season in range(4):
        sim.season = season
        for fallen in (0.0, 1.0):
            sim.dark_ink = bool(fallen)
            sim.fallen = fallen
            sim.trail = [(0.4, 0.1), (0.3, 0.3)]
            img = render(sim, stats)
            assert img.size == (W, H)
            assert render(sim, stats, out_scale=2).size == (W * 2, H * 2)
            frames += 2
    ms = (time.perf_counter() - t0) / frames * 1000
    # sanity bound only — CI runners are slow; ~15ms on a dev machine
    assert ms < 200, f"frame render pathologically slow: {ms:.1f}ms"
    # Ink on paper has no outer glow.
    scene = Sim()
    scene.dim = 1.0
    rng_state = random.getstate()
    paper = render(scene, out_scale=2)
    assert random.getstate() == rng_state, "rendering must not affect random events"
    assert paper.tobytes() == render(scene, out_scale=2, glow=False).tobytes()
    assert any(a > 240 and max(r, g, b) < 70
               for r, g, b, a in paper.crop((0, 360, 240, 540)).getdata())
    scene.trigger("ink")
    assert not scene.dark_ink
    # The mountains must survive Windows color-key rendering without a glow layer.
    flat = render(Sim(), shade=False, glow=False).getchannel("A")
    assert flat.getpixel((0, 0)) == 0
    assert flat.crop((75, 100, 110, 125)).getbbox(), "missing distant ridge"
    print(f"ok: cycle+poke+slip+drag+tease+render ({ms:.1f}ms/frame)")

"""Original short-form music beds and effects, synthesised with numpy. $0, deterministic, no third-party audio of any kind (no samples, no loops, no recordings, no imitation of any specific track).

Why these exist: the first library's beds were sustained pads and drones. Those are what the owner called a "low humming bed". These beds have a groove (drums + bass), a harmonic
progression and an identifiable melodic motif each, in five different styles at five tempos, so they can be told apart by ear.

HONESTY: nobody has listened to these on the assistant's behalf. They are measured (tempo, level, how different they are from each other) but whether they are GOOD is the owner's call.

    C:/dev/clipsmith/.venv/Scripts/python.exe scripts/make_audio_beds_v2.py
Outputs: assets/audio/original/v2/*.mp3 and assets/audio/sfx/v2/*.wav (git-ignored); the rights record config/audio/rights/audio_beds_v2.json (tracked)."""
from __future__ import annotations
import hashlib, json, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MUS = ROOT / "assets" / "audio" / "original" / "v2"
SFX = ROOT / "assets" / "audio" / "sfx" / "v2"
SR = 48000
DUR = 40.0
RNG = np.random.default_rng(20261215)


# ------------------------------------------------------------------------------------------------------------------------------ primitives
def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def t_of(n: int) -> np.ndarray:
    return np.arange(n) / SR


def lp(x: np.ndarray, fc: float, order: int = 2) -> np.ndarray:
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(X / (1 + (f / fc) ** (2 * order)), len(x))


def hp(x: np.ndarray, fc: float, order: int = 2) -> np.ndarray:
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = (f / fc) ** (2 * order)
    return np.fft.irfft(X * g / (1 + g), len(x))


def bp(x, lo, hi):
    return lp(hp(x, lo), hi)


def env_ad(n: int, a: float, tau: float) -> np.ndarray:
    t = t_of(n)
    return np.minimum(t / max(a, 1e-4), 1.0) * np.exp(-t / tau)


def saw(f, n, harm=14):
    t = t_of(n)
    out = np.zeros(n)
    for k in range(1, harm + 1):
        if f * k > SR / 2.2:
            break
        out += np.sin(2 * np.pi * f * k * t) / k * (1 if k % 2 else 0.9)
    return out * 0.55


def square(f, n, harm=11):
    t = t_of(n)
    out = np.zeros(n)
    for k in range(1, harm + 1, 2):
        if f * k > SR / 2.2:
            break
        out += np.sin(2 * np.pi * f * k * t) / k
    return out * 0.8


def fm_keys(f, n, tau=0.9, idx=1.4):
    """An electric-piano-like FM tone: a sine carrier with a decaying 1:1 modulator and a soft second partial."""
    t = t_of(n)
    e = np.exp(-t / tau)
    mod = np.sin(2 * np.pi * f * t) * idx * np.exp(-t / (tau * 0.4))
    tone = np.sin(2 * np.pi * f * t + mod) + 0.25 * np.sin(2 * np.pi * 2 * f * t + 0.5 * mod) * np.exp(-t / (tau * 0.5))
    return tone * e * np.minimum(t / 0.004, 1.0)


def bell(f, n, tau=1.1):
    t = t_of(n)
    parts = [(1.0, 1.0), (2.76, 0.45), (5.4, 0.2), (8.93, 0.08)]
    return sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / (tau / (1 + 0.6 * i))) for i, (r, a) in enumerate(parts)) * np.minimum(t / 0.002, 1.0)


def pluck_ks(f, n, damp=0.996):
    """Karplus-Strong plucked string, vectorised by blocks of one period."""
    p = max(int(round(SR / f)), 2)
    buf = RNG.uniform(-1, 1, p)
    out = np.zeros(n)
    cur = buf
    for i in range(0, n, p):
        out[i:i + p] = cur[: min(p, n - i)]
        nxt = 0.5 * (cur + np.roll(cur, -1)) * damp
        cur = nxt
    return out


def kick(n=int(SR * 0.4), f0=150, f1=46, tau=0.07, drive=1.0):
    t = t_of(n)
    ph = 2 * np.pi * (f1 * t + (f0 - f1) * tau * (1 - np.exp(-t / tau)))
    return np.tanh(drive * np.sin(ph)) * np.exp(-t / 0.16) * np.minimum(t / 0.002, 1.0)


def snare(n=int(SR * 0.3), tone=190):
    t = t_of(n)
    noise = hp(RNG.uniform(-1, 1, n), 1500)
    return (0.65 * noise * np.exp(-t / 0.07) + 0.5 * np.sin(2 * np.pi * tone * t) * np.exp(-t / 0.05)) * np.minimum(t / 0.001, 1.0)


def clap(n=int(SR * 0.3)):
    out = np.zeros(n)
    for d in (0.0, 0.011, 0.022):
        k = int(d * SR)
        x = bp(RNG.uniform(-1, 1, n - k), 900, 5000) * np.exp(-t_of(n - k) / 0.012)
        out[k:] += x
    tail = bp(RNG.uniform(-1, 1, n), 900, 4500) * np.exp(-t_of(n) / 0.09) * 0.7
    return (out + tail) * 0.7


def hat(n=int(SR * 0.08), tau=0.02):
    return hp(RNG.uniform(-1, 1, n), 6500) * np.exp(-t_of(n) / tau)


def shaker(n=int(SR * 0.07)):
    return bp(RNG.uniform(-1, 1, n), 4000, 11000) * np.minimum(t_of(n) / 0.012, 1.0) * np.exp(-t_of(n) / 0.03)


class Track:
    def __init__(self, seconds: float):
        self.n = int(seconds * SR)
        self.l = np.zeros(self.n)
        self.r = np.zeros(self.n)

    def add(self, t: float, x: np.ndarray, gain: float = 1.0, pan: float = 0.0):
        i = int(t * SR)
        if i >= self.n or i < 0:
            return
        x = x[: self.n - i]
        gl, gr = gain * np.cos((pan + 1) * np.pi / 4), gain * np.sin((pan + 1) * np.pi / 4)
        self.l[i:i + len(x)] += x * gl
        self.r[i:i + len(x)] += x * gr

    def stereo(self):
        return np.stack([self.l, self.r], 1)


def echo(x: np.ndarray, delay_s: float, fb: float = 0.35, taps: int = 3) -> np.ndarray:
    out = x.copy()
    for k in range(1, taps + 1):
        d = int(delay_s * SR * k)
        if d < len(x):
            out[d:] += x[: len(x) - d] * fb ** k
    return out


def master(st: np.ndarray, fade_in=0.15, fade_out=2.5, peak=0.89, lufs_gain=None) -> np.ndarray:
    n = len(st)
    t = np.arange(n) / SR
    fi = np.minimum(t / fade_in, 1.0)
    fo = np.minimum((n / SR - t) / fade_out, 1.0)
    st = st * (fi * fo)[:, None]
    st = np.tanh(st * 1.1) / np.tanh(1.1)
    st = st / max(np.max(np.abs(st)), 1e-9) * peak
    return st


def write_wav(path: Path, st: np.ndarray):
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(st, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(st.shape[1] if st.ndim == 2 else 1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def to_mp3(wav: Path, mp3: Path):
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "192k", str(mp3)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-500:])


# ------------------------------------------------------------------------------------------------------------------------------ beds
def bed_pocket_funk() -> np.ndarray:
    bpm = 100; st = 60 / bpm / 4; bar = 16 * st; T = Track(DUR + 3)
    K, S, H, HO = kick(drive=1.4), snare(), hat(), hat(int(SR * 0.22), 0.07)
    bass_riff = [[(0, 40, 2), (3, 43, 1), (5, 45, 1), (6, 47, 1), (8, 40, 2), (11, 50, 1), (12, 47, 1), (14, 45, 1)],
                 [(0, 40, 2), (3, 43, 1), (5, 45, 1), (6, 47, 1), (8, 43, 2), (11, 45, 1), (12, 47, 1), (14, 50, 1)]]
    stab_notes = [59, 64, 67, 74]
    melody = {0: [(0, 76, 2), (3, 79, 1), (4, 81, 3), (8, 79, 2), (11, 76, 1), (12, 74, 4)], 1: [(0, 76, 2), (3, 79, 1), (4, 83, 3), (8, 81, 2), (11, 79, 1), (12, 76, 4)]}
    for b in range(int((DUR + 3) / bar) + 1):
        t0 = b * bar
        has_stab, has_mel = b >= 2, 4 <= b < 12
        for s in (0, 6, 10):
            T.add(t0 + s * st, K, 0.5)
        for s in (4, 12):
            T.add(t0 + s * st, S, 0.8)
        for s in (7, 15):
            T.add(t0 + s * st, S, 0.17)
        for s in range(16):
            if s == 14:
                T.add(t0 + s * st, HO, 0.22, 0.25)
            else:
                T.add(t0 + s * st, H, 0.24 if s % 2 == 0 else 0.1, -0.2 + 0.4 * (s % 2))
        for s, m, ln in bass_riff[b % 2]:
            n = int(ln * st * SR * 0.95) + int(SR * 0.04)
            tone = lp(saw(hz(m), n), 1100) + 0.5 * np.sin(2 * np.pi * hz(m) * t_of(n))
            T.add(t0 + s * st, tone * np.minimum(t_of(n) / 0.005, 1) * np.exp(-t_of(n) / (ln * st * 0.9)), 0.22)
        if has_stab:
            for s in (2, 7, 10):
                for m in stab_notes:
                    n = int(0.16 * SR)
                    T.add(t0 + s * st, lp(square(hz(m), n), 3200) * np.exp(-t_of(n) / 0.05), 0.15, 0.3)
        if has_mel:
            for s, m, ln in melody[(b // 2) % 2]:
                n = int(ln * st * SR) + int(SR * 0.1)
                t = t_of(n)
                vib = np.sin(2 * np.pi * 5.5 * t) * 0.004 * np.minimum(t / 0.2, 1)
                tone = np.sin(2 * np.pi * hz(m) * t * (1 + vib)) + 0.35 * np.sin(2 * np.pi * 2 * hz(m) * t) + 0.12 * np.sin(2 * np.pi * 3 * hz(m) * t)
                T.add(t0 + s * st, tone * np.minimum(t / 0.01, 1) * np.exp(-t / (ln * st * 1.2)) * 0.5, 0.4, -0.15)
    return master(T.stereo()[: int(DUR * SR)])


def bed_soft_hop() -> np.ndarray:
    bpm = 84; st = 60 / bpm / 4; bar = 16 * st; T = Track(DUR + 3)
    K, S, H = kick(f0=120, f1=50, drive=0.8), snare(tone=170), hat(tau=0.03)
    chords = [[50, 53, 57, 60, 64], [55, 59, 62, 65], [48, 55, 59, 64], [57, 60, 64, 67]]          # Dm9, G7, Cmaj7, Am7
    roots = [38, 43, 36, 45]
    motif = [[(0, 74, 3), (4, 77, 2), (6, 76, 2), (8, 74, 4)], [(0, 71, 3), (4, 74, 2), (6, 72, 2), (8, 71, 4)], [(0, 72, 3), (4, 76, 2), (6, 79, 2), (8, 76, 4)], [(0, 69, 3), (4, 72, 2), (6, 74, 4), (12, 72, 3)]]
    for b in range(int((DUR + 3) / bar) + 1):
        t0, c = b * bar, b % 4
        sw = lambda s: s * st + (0.28 * 2 * st if s % 4 == 2 else 0.0)          # swing on the off-eighths
        for s in (0, 10):
            T.add(t0 + sw(s), K, 0.85)
        for s in (4, 12):
            T.add(t0 + sw(s), S, 0.5)
        for s in range(0, 16, 2):
            T.add(t0 + sw(s), hat(), 0.16 if s % 4 == 0 else 0.1, 0.2)
        for k, m in enumerate(chords[c]):
            for s in (0, 7):
                n = int(1.6 * SR)
                T.add(t0 + sw(s) + k * 0.012, fm_keys(hz(m), n, tau=0.8) * 0.16, 1.0, -0.2 + 0.1 * k)
        n = int(0.9 * SR)
        T.add(t0, np.sin(2 * np.pi * hz(roots[c]) * t_of(n)) * env_ad(n, 0.01, 0.5) * 0.7, 0.6)
        T.add(t0 + sw(10), np.sin(2 * np.pi * hz(roots[c] + 7) * t_of(n)) * env_ad(n, 0.01, 0.35) * 0.6, 0.5)
        if b >= 2 and b % 2 == 0 or b >= 6:
            for s, m, ln in motif[c]:
                n = int(1.4 * SR)
                T.add(t0 + sw(s), bell(hz(m), n, tau=0.7) * 0.18, 1.0, 0.25)
    mix = T.stereo()[: int(DUR * SR)]
    for ch in (0, 1):
        mix[:, ch] = lp(mix[:, ch], 7500)
    return master(mix)


def bed_night_drive() -> np.ndarray:
    bpm = 120; st = 60 / bpm / 4; bar = 16 * st; T = Track(DUR + 3)
    K, C, H, HO = kick(drive=1.6), clap(), hat(tau=0.015), hat(int(SR * 0.2), 0.06)
    prog = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]                  # Am F C G
    roots = [33, 29, 36, 31]
    pump = np.ones(int(bar * SR) + 1)
    tt = np.arange(len(pump)) / SR
    for beat in range(4):
        m = (tt >= beat * 4 * st)
        pump = np.where(m, 0.25 + 0.75 * (1 - np.exp(-(tt - beat * 4 * st) / 0.11)), pump)
    arps = [[0, 1, 2, 1, 2, 1, 0, 1, 2, 1, 2, 1, 0, 1, 2, 1]]
    for b in range(int((DUR + 3) / bar) + 1):
        t0, c = b * bar, b % 4
        for s in (0, 4, 8, 12):
            T.add(t0 + s * st, K, 0.55)
        if b >= 1:
            for s in (4, 12):
                T.add(t0 + s * st, C, 0.5)
            for s in (2, 6, 10, 14):
                T.add(t0 + s * st, HO, 0.2, 0.2)
            for s in range(16):
                T.add(t0 + s * st, H, 0.09 if s % 2 else 0.14, -0.25 if s % 2 else 0.25)
        n = len(pump)
        pad = sum(lp(saw(hz(m), n, 9), 1800) + lp(saw(hz(m) * 1.004, n, 9), 1800) for m in chords_up(prog[c])) * 0.08
        T.add(t0, pad * pump, 1.0, 0.0)
        for s in (2, 6, 10, 14):
            m = roots[c]
            nn = int(0.2 * SR)
            T.add(t0 + s * st, lp(saw(hz(m), nn), 500) * np.exp(-t_of(nn) / 0.09) * 0.8, 0.3)
        if b >= 2:
            seq = [prog[c][i % 3] + (12 if i >= 3 else 0) + 12 for i in range(16)]
            order = arps[0]
            for s in range(16):
                m = prog[c][order[s]] + 24
                nn = int(0.35 * SR)
                x = lp(square(hz(m), nn), 3800) * np.exp(-t_of(nn) / 0.07)
                T.add(t0 + s * st, x, 0.17 if b < 6 else 0.22, -0.4 + 0.8 * ((s * 7) % 16) / 16)
    mix = T.stereo()
    mix[:, 0], mix[:, 1] = echo(mix[:, 0], 0.1875, 0.2, 2), echo(mix[:, 1], 0.25, 0.2, 2)
    return master(mix[: int(DUR * SR)])


def chords_up(c):
    return [m for m in c]


def bed_pluck_stroll() -> np.ndarray:
    bpm = 108; st = 60 / bpm / 4; bar = 16 * st; T = Track(DUR + 3)
    prog = [[43, 47, 50, 55, 59, 62], [50, 54, 57, 62, 66, 69], [40, 47, 52, 55, 59, 64], [48, 52, 55, 60, 64, 67]]          # G D Em C
    roots = [31, 38, 40, 36]
    tune = [[(0, 79, 3), (4, 83, 2), (6, 81, 2), (8, 79, 4), (12, 74, 4)], [(0, 78, 3), (4, 81, 2), (6, 78, 2), (8, 74, 4), (12, 78, 4)],
            [(0, 79, 3), (4, 76, 2), (6, 79, 2), (8, 83, 4), (12, 81, 4)], [(0, 76, 3), (4, 79, 2), (6, 76, 2), (8, 72, 4), (12, 74, 4)]]
    for b in range(int((DUR + 3) / bar) + 1):
        t0, c = b * bar, b % 4
        for k, s in enumerate((0, 3, 6, 8, 11, 14)):          # down, down-up pattern
            amp = 1.0 if s in (0, 8) else 0.7
            dirn = 1 if s in (0, 3, 8, 11) else -1
            notes = prog[c] if dirn == 1 else prog[c][2:]
            for i, m in enumerate(notes if dirn == 1 else notes[::-1]):
                n = int(1.4 * SR)
                x = lp(pluck_ks(hz(m), n, 0.9965), 5200) * 0.5
                T.add(t0 + s * st + i * 0.011, x, 0.5 * amp, -0.35 + 0.1 * i)
        for s in (0, 8):
            n = int(0.6 * SR)
            T.add(t0 + s * st, np.sin(2 * np.pi * hz(roots[c]) * t_of(n)) * env_ad(n, 0.008, 0.28) * 0.7, 0.3)
        for s in (6, 14):
            n = int(0.5 * SR)
            T.add(t0 + s * st, np.sin(2 * np.pi * hz(roots[c] + (7 if c != 2 else 7)) * t_of(n)) * env_ad(n, 0.008, 0.2) * 0.6, 0.25)
        for s in (4, 12):
            T.add(t0 + s * st, bp(RNG.uniform(-1, 1, int(SR * 0.09)), 1400, 6000) * np.exp(-t_of(int(SR * 0.09)) / 0.02), 0.5)
        T.add(t0, kick(f0=110, f1=52, drive=0.6), 0.32)
        T.add(t0 + 8 * st, kick(f0=110, f1=52, drive=0.6), 0.28)
        for s in range(16):
            T.add(t0 + s * st, shaker(), 0.07 if s % 2 else 0.12, 0.3)
        if b >= 2:
            for s, m, ln in tune[c]:
                n = int(ln * st * SR) + int(SR * 0.15)
                t = t_of(n)
                vib = np.sin(2 * np.pi * 5.8 * t) * 0.005 * np.minimum(t / 0.25, 1)
                tone = np.sin(2 * np.pi * hz(m) * t * (1 + vib)) + 0.18 * np.sin(2 * np.pi * 2 * hz(m) * t)
                T.add(t0 + s * st, tone * np.minimum(t / 0.03, 1) * np.exp(-t / (ln * st * 1.5)) * 0.35, 0.4, 0.2)
    return master(T.stereo()[: int(DUR * SR)])


def bed_dark_trap() -> np.ndarray:
    bpm = 140; st = 60 / bpm / 4; bar = 16 * st; T = Track(DUR + 3)
    C, H = clap(), hat(tau=0.012)
    riff = [(0, 30, 6), (7, 30, 2), (10, 33, 3), (14, 28, 2)]
    notes = [[(0, 78, 2), (3, 81, 1), (6, 78, 2), (10, 76, 3)], [(0, 76, 2), (3, 78, 1), (6, 81, 3), (12, 78, 2)]]
    for b in range(int((DUR + 3) / bar) + 1):
        t0 = b * bar
        T.add(t0 + 8 * st, C, 0.62)
        T.add(t0 + 8 * st, snare(tone=210), 0.25)
        for s in range(16):
            roll = (b % 4 == 3 and s >= 13)
            if roll:
                for q in range(3):
                    T.add(t0 + s * st + q * st / 3, H, 0.13 + 0.03 * q, -0.3 + 0.3 * q)
            else:
                T.add(t0 + s * st, H, 0.2 if s % 2 == 0 else 0.1, 0.3 if s % 4 else -0.3)
        for s, m, ln in riff:
            n = int(ln * st * SR) + int(SR * 0.1)
            t = t_of(n)
            glide = 1 + 0.5 * np.exp(-t / 0.03)
            ph = 2 * np.pi * np.cumsum(hz(m) * glide) / SR
            x = np.tanh(2.2 * np.sin(ph)) * np.minimum(t / 0.004, 1) * np.exp(-t / (ln * st * 1.1))
            T.add(t0 + s * st, x * 0.85, 0.5)
        if b >= 2:
            for s, m, ln in notes[(b // 2) % 2]:
                n = int(1.2 * SR)
                T.add(t0 + s * st, bell(hz(m), n, tau=0.8) * 0.4, 1.0, 0.3)
    mix = T.stereo()
    mix[:, 1] = echo(mix[:, 1], 3 * st, 0.25, 2)
    return master(mix[: int(DUR * SR)])


BEDS = {
    "pocket_funk": (bed_pocket_funk, "100 bpm, E minor", "Funk groove: straight-16th hi-hats, a syncopated slap-style bass riff, short minor-9 chord stabs from bar 3, and a vibrato lead motif (E-G-A-G, then up to B) from bar 5.",
                    "energetic", ["upbeat story", "quick win", "confident claim"]),
    "soft_hop": (bed_soft_hop, "84 bpm, D minor", "Laid-back swung hip-hop: soft kick and snare, electric-piano chords (Dm9, G7, Cmaj7, Am7) strummed twice a bar, a bell motif that answers the chords from bar 3.",
                 "reflective", ["reflective story", "personal lesson", "calm explanation"]),
    "night_drive": (bed_night_drive, "120 bpm, A minor", "Four-on-the-floor house: kick, clap, off-beat open hat and bass, a pad (Am, F, C, G) that pumps with the kick, and a 16th-note arpeggio that enters at bar 3.",
                    "driving", ["momentum", "fast list", "hype"]),
    "pluck_stroll": (bed_pluck_stroll, "108 bpm, G major", "Acoustic pop stroll: strummed plucked-string chords (G, D, Em, C), root-and-fifth bass, soft kick, rim-click backbeat, shaker, and a singable whistle-like tune from bar 3.",
                     "warm", ["feel-good", "advice", "friendly"]),
    "dark_trap": (bed_dark_trap, "140 bpm (half-time), F# minor", "Trap: 808 sub riff with glide, clap on the third beat, rolling hats with a roll every fourth bar, and a sparse minor bell line from bar 3.",
                  "serious", ["tension", "stakes", "big number"]),
}


# ------------------------------------------------------------------------------------------------------------------------------ effects
def sfx_whoosh() -> np.ndarray:
    n = int(0.9 * SR); t = t_of(n)
    nz = RNG.uniform(-1, 1, n)
    bands = [bp(nz, 300 * 2 ** k, 600 * 2 ** k) * np.exp(-((t - (0.25 + 0.1 * k)) / 0.16) ** 2) for k in range(5)]
    x = sum(bands)
    x /= np.max(np.abs(x))
    return np.stack([x * 0.7, np.roll(x, 40) * 0.7], 1)


def sfx_sub_drop() -> np.ndarray:
    n = int(1.2 * SR); t = t_of(n)
    f = 38 + 70 * np.exp(-t / 0.18)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.5) * np.minimum(t / 0.003, 1)
    click = hp(RNG.uniform(-1, 1, n), 2000) * np.exp(-t / 0.006) * 0.25
    y = np.tanh(1.6 * (x + click))
    return np.stack([y * 0.8, y * 0.8], 1)


def sfx_riser() -> np.ndarray:
    n = int(1.6 * SR); t = t_of(n)
    f = 180 * 2 ** (3.2 * t / 1.6)
    ph = 2 * np.pi * np.cumsum(f) / SR
    tone = (np.sin(ph) + 0.4 * np.sin(2 * ph)) * (t / 1.6) ** 1.6
    nz = hp(RNG.uniform(-1, 1, n), 2500) * (t / 1.6) ** 2.2 * 0.5
    x = (tone * 0.5 + nz) * np.minimum((1.6 - t) / 0.03, 1)
    x /= np.max(np.abs(x))
    return np.stack([x * 0.7, x * 0.7], 1)


def sfx_pop() -> np.ndarray:
    n = int(0.35 * SR); t = t_of(n)
    x = (np.sin(2 * np.pi * 740 * t) + 0.3 * np.sin(2 * np.pi * 1480 * t)) * np.exp(-t / 0.05) * np.minimum(t / 0.001, 1)
    y = x + 0.6 * np.roll(x, int(0.09 * SR)) * (t > 0.09) * 1.0
    y *= 0.6 / np.max(np.abs(y))
    return np.stack([y, y], 1)


SFXS = {
    "soft_whoosh": (sfx_whoosh, "neutral", ["transition between two shots"], "A filtered-noise sweep that rises through five bands and falls away (0.9 s)."),
    "sub_drop": (sfx_sub_drop, "serious", ["land a heavy line", "reveal a big number"], "A pitch-falling sub-bass thump with a short click on top (1.2 s)."),
    "short_riser": (sfx_riser, "tension", ["build into a reveal"], "A rising tone with a noise sweep that stops on the beat (1.6 s)."),
    "double_pop": (sfx_pop, "positive", ["light accent on a word"], "Two short pitched pops 90 ms apart (0.35 s)."),
}


# ------------------------------------------------------------------------------------------------------------------------------ measurement
def measure_file(p: Path) -> dict:
    import re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "astats=measure_perchannel=none:measure_overall=Peak_level+RMS_level,ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    g = lambda pat: (re.findall(pat, r.stderr) or [None])[-1]
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()
    return {"duration_s": round(float(d), 3), "peak_db": float(g(r"Peak level dB:\s*(-?[\d.]+)") or 0), "rms_db": float(g(r"RMS level dB:\s*(-?[\d.]+)") or 0), "lufs": float(g(r"I:\s*(-?[\d.]+) LUFS") or 0)}


def features(st: np.ndarray) -> dict:
    """Measurements only: onset-based tempo, spectral centroid, a coarse 8-band spectral shape. These say how different two beds are, not how good they are."""
    m = st.mean(1)
    hop = 512
    frames = len(m) // hop
    seg = m[: frames * hop].reshape(frames, hop)
    flux = np.maximum(np.diff(np.log1p(1000 * np.sqrt((seg ** 2).mean(1)))), 0)
    flux = flux - flux.mean()
    ac = np.correlate(flux, flux, "full")[len(flux) - 1:]
    lags = np.arange(len(ac)) * hop / SR
    ok = (lags > 60 / 190) & (lags < 60 / 60)
    best = lags[ok][np.argmax(ac[ok])]
    spec = np.abs(np.fft.rfft(m[: SR * 30])) ** 2
    f = np.fft.rfftfreq(SR * 30, 1 / SR)
    centroid = float((spec * f).sum() / spec.sum())
    edges = [30, 80, 160, 320, 640, 1280, 2560, 5120, 12000]
    bands = np.array([spec[(f >= a) & (f < b)].sum() for a, b in zip(edges[:-1], edges[1:])])
    bands = np.log10(bands / bands.sum() + 1e-9)
    onsets_per_s = float((flux > flux.std() * 1.2).sum() / (frames * hop / SR))
    return {"onset_period_bpm_unreliable": round(60 / best, 1), "spectral_centroid_hz": round(centroid), "onsets_per_s": round(onsets_per_s, 2), "band_shape": [round(float(x), 2) for x in bands]}


def main() -> None:
    MUS.mkdir(parents=True, exist_ok=True); SFX.mkdir(parents=True, exist_ok=True)
    rec = {"id": "audio_beds_v2", "creator": "this project (synthesised locally with numpy by scripts/make_audio_beds_v2.py)", "source_url": "none: synthesised",
           "license": "Original work of this project: every sound is computed from the code in scripts/make_audio_beds_v2.py. No samples, loops, recordings or third-party audio, and not an imitation of any specific recording.",
           "commercial_use": True, "synchronization_allowed": True, "modification_allowed": True, "attribution_required": False, "has_lyrics": False, "acquired": "2026-12-15", "cost_usd": 0,
           "content_id_risk": "none expected (computed, not sampled); not checked against any fingerprinting system",
           "listening_note": "NOT LISTENED TO by the assistant (it cannot hear). Measured only: duration, peak, RMS, loudness, onset tempo and spectral shape. Whether these are good is the owner's call; audition before relying on any of them.",
           "campaign_compatibility": {"label": "Local preview only until the owner confirms the record and clears it for a campaign."}, "files": {}}
    feats = {}
    for name, (fn, key, desc, mood, purposes) in BEDS.items():
        st = fn()
        wav = MUS / f"{name}.wav"; mp3 = MUS / f"{name}.mp3"
        write_wav(wav, st); to_mp3(wav, mp3); wav.unlink()
        m = measure_file(mp3)
        feats[name] = features(st)
        data = mp3.read_bytes()
        rec["files"][name] = {"type": "music", "file": f"assets/audio/original/v2/{name}.mp3", "sha256": hashlib.sha256(data).hexdigest(), "title": name.replace("_", " ").title(), "mood": mood, "purposes": purposes,
                              "description": f"{key}. {desc}", **m, "features": feats[name]}
    for name, (fn, mood, purposes, desc) in SFXS.items():
        st = fn()
        wav = SFX / f"{name}.wav"
        write_wav(wav, master(st, 0.002, 0.05, 0.8))
        m = measure_file(wav)
        rec["files"][name] = {"type": "sfx", "file": f"assets/audio/sfx/v2/{name}.wav", "sha256": hashlib.sha256(wav.read_bytes()).hexdigest(), "title": name.replace("_", " ").title(), "mood": mood, "purposes": purposes,
                              "description": desc, **m}
    names = list(BEDS)
    dist = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            va, vb = np.array(feats[a]["band_shape"]), np.array(feats[b]["band_shape"])
            dist[f"{a} / {b}"] = round(float(np.abs(va - vb).mean()), 2)
    rec["distinctness"] = {"note": "Mean absolute difference of the 8-band log spectral shape between beds (0 = identical shape). Measured, not judged by ear.", "pairs": dist}
    (ROOT / "config" / "audio" / "rights" / "audio_beds_v2.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    for n, f in rec["files"].items():
        print(f"{n:14} {f['type']:5} {f['duration_s']:6.2f}s peak {f['peak_db']:6.1f} rms {f['rms_db']:6.1f} lufs {f['lufs']:6.1f} {f.get('features', {}).get('tempo_from_onsets_bpm', '')} {f['sha256'][:10]}")
    print(json.dumps(dist, indent=1))


if __name__ == "__main__":
    main()

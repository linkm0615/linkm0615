"""Original background music, synthesized from scratch (no samples, no third-party audio).
usage: python bgm.py <preset> <seconds> <out.wav>
presets: tip (bright lo-fi pop, C major, 100 BPM) / product (warm, F major, 96 BPM)
"""
import sys
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt

SR = 44100
PRESETS = {
    # chords as MIDI notes; I-V-vi-IV with 7ths for a soft lo-fi colour
    "tip": dict(bpm=100, seed=7, chords=[[48, 55, 64, 71], [43, 55, 62, 69], [45, 57, 64, 72], [41, 57, 64, 69]]),
    # I-vi-IV-V in F
    "product": dict(bpm=96, seed=11, chords=[[41, 57, 64, 69], [38, 57, 62, 65], [46, 58, 62, 69], [48, 55, 64, 67]]),
}

def hz(m): return 440.0 * 2 ** ((m - 69) / 12)
def lp(x, f, o=2): return sosfilt(butter(o, f, "low", fs=SR, output="sos"), x)
def hp(x, f, o=2): return sosfilt(butter(o, f, "high", fs=SR, output="sos"), x)
def bp(x, a, b): return sosfilt(butter(2, [a, b], "band", fs=SR, output="sos"), x)

def tone(f, dur, harm=(1, .35, .15, .07), detune=0.0):
    t = np.arange(int(dur * SR)) / SR
    y = np.zeros_like(t)
    for k, a in enumerate(harm, 1):
        y += a * np.sin(2 * np.pi * f * k * (1 + detune) * t)
    return y

def place(buf, x, start):
    s = int(start * SR); e = min(len(buf), s + len(x))
    if s < len(buf): buf[s:e] += x[: e - s]

def make(preset, secs):
    p = PRESETS[preset]; rng = np.random.default_rng(p["seed"])
    beat = 60 / p["bpm"]; bar = 4 * beat
    n = int((secs + 2) * SR)
    pad, pluck, bass, drums = (np.zeros(n) for _ in range(4))
    nbars = int(np.ceil(secs / bar)) + 1
    arp = [0, 1, 2, 3, 2, 1, 2, 3]
    for b in range(nbars):
        ch = p["chords"][b % len(p["chords"])]; t0 = b * bar
        # pad: detuned soft chord, slow attack and release
        for m in ch[1:]:
            for d in (-0.003, 0.003):
                y = tone(hz(m), bar + 0.5, harm=(1, .25, .08), detune=d)
                env = np.minimum(1, np.arange(len(y)) / (0.35 * SR)) * np.minimum(1, (len(y) - np.arange(len(y))) / (0.5 * SR))
                place(pad, y * env * 0.05, t0)
        # pluck arpeggio on 8ths, one octave up
        for i in range(8):
            m = ch[1:][arp[i] % 3] + 12 + (12 if arp[i] == 3 else 0)
            y = tone(hz(m), 0.6, harm=(1, .5, .25, .12, .06))
            y *= np.exp(-np.arange(len(y)) / (0.16 * SR)) * (0.9 + 0.2 * rng.random())
            place(pluck, y * 0.09, t0 + i * beat / 2)
        # bass: root on 1, and 3, pickup on the "and" of 4
        for when, length in ((0, 1.4), (2, 1.2), (3.5, 0.45)):
            f = hz(ch[0] - 12 if ch[0] > 40 else ch[0])
            y = tone(f, length * beat, harm=(1, .3, .05))
            y *= np.minimum(1, np.arange(len(y)) / 200) * np.exp(-np.arange(len(y)) / (0.6 * SR))
            place(bass, y * 0.32, t0 + when * beat)
        # drums from bar 2 on (bar 1 is a lighter intro with hats only)
        for k in range(8):
            tt = t0 + k * beat / 2
            h = hp(rng.standard_normal(int(0.05 * SR)), 7000) * np.exp(-np.arange(int(0.05 * SR)) / (0.012 * SR))
            place(drums, h * (0.05 if k % 2 else 0.03), tt)
        if b >= 1:
            for k in (0, 2):
                L = int(0.35 * SR); t = np.arange(L) / SR
                f = 45 + 75 * np.exp(-t / 0.035)
                y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12)
                place(drums, y * 0.55, t0 + k * beat)
            for k in (1, 3):
                L = int(0.2 * SR)
                y = bp(rng.standard_normal(L), 1200, 5000) * np.exp(-np.arange(L) / (0.045 * SR))
                place(drums, y * 0.16, t0 + k * beat)
    # light echo on the pluck (dotted 8th)
    d = int(0.75 * beat * SR); echo = np.zeros(n); echo[d:] = pluck[:-d] * 0.3
    mix = lp(pad, 1800) + lp(pluck + echo, 4200) + lp(bass, 500) + drums
    mix = np.tanh(mix * 1.2)
    mix = mix[: int(secs * SR)]
    fade = int(1.5 * SR); mix[-fade:] *= np.linspace(1, 0, fade) ** 1.5
    mix[: int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))
    mix /= np.max(np.abs(mix)) or 1
    st = np.stack([mix, np.concatenate([np.zeros(int(0.008 * SR)), mix[: -int(0.008 * SR)]])], 1)  # tiny Haas width
    return st * 0.9

if __name__ == "__main__":
    sf.write(sys.argv[3], make(sys.argv[1], float(sys.argv[2])), SR)

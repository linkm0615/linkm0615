"""Narration with a per-line listening check, plus subtitles taken from the same lines.

usage: python narrate2.py <script.json> <outdir>
script.json:
  {"voice": "M1", "speeds": [1.3, 1.25, 1.2, 1.15], "end": 31.5,
   "lines": [{"t": [0, 2.0], "say": "...", "sub": "...|...", "check": "(optional STT text)"}]}
  - t: scene slot in the HTML timeline (old time), stretched to fit the voice
  - say: what the voice reads (numbers spelled out)
  - sub: what the subtitle shows; "|" splits it into on-screen chunks, **x** marks the keyword.
         say must contain the same number of "|" (or none: then chunks are timed by length).
Each line is synthesized, transcribed with Whisper and compared to the script; it is redone at
the next speed until the character error rate is under MAX_CER. Lines that never pass fail the run.
Writes narration.wav, timemap.json, subs.json (new-time chunks) and lines.json (per-line QA).
"""
import json, re, sys, pathlib, subprocess
import numpy as np, soundfile as sf
from supertonic import TTS
from faster_whisper import WhisperModel

MAX_CER = 0.12
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
tts = TTS(model="supertonic-2", auto_download=True)
voice = tts.get_voice_style(cfg.get("voice", "M1"))
sr = tts.sample_rate
stt = WhisperModel("small", device="cpu", compute_type="int8")
LEAD, GAP, TAIL = 0.03, cfg.get("gap", 0.03), 0.8
POST = cfg.get("post", None)  # e.g. {"tempo": 1.2, "pitch": 1.5}: pitch-kept speed-up, slight pitch lift, punch

def norm(s):
    s = s.replace("|", "").replace("**", "")
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s).lower()

def cer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i, a in enumerate(r, 1):
        p, d[0] = d[0], i
        for j, b in enumerate(h, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (a != b))
    return d[-1] / max(1, len(r))

def listen(w):
    y = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                        "-ar", "16000", "-f", "f32le", "-"], input=w.astype(np.float32).tobytes(), capture_output=True).stdout
    segs, _ = stt.transcribe(np.frombuffer(y, dtype=np.float32), language="ko", condition_on_previous_text=False)
    return " ".join(s.text.strip() for s in segs)

def post(w):
    if not POST: return w
    p = 2 ** (POST.get("pitch", 0) / 12); tempo = POST.get("tempo", 1.0)
    f = (f"asetrate={int(sr*p)},aresample={sr},atempo={tempo/p:.5f},"
         "equalizer=f=3200:t=q:w=1.2:g=3,acompressor=threshold=-22dB:ratio=3:attack=4:release=60:makeup=2")
    y = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", "-af", f,
                        "-ar", str(sr), "-f", "f32le", "-"], input=w.astype(np.float32).tobytes(), capture_output=True).stdout
    return np.frombuffer(y, dtype=np.float32).copy()

def trim(w):
    # keep soft onsets/endings: low threshold, generous padding
    idx = np.where(np.abs(w) > 0.003)[0]
    if not len(idx): return w
    return w[max(0, idx[0] - int(0.05 * sr)): idx[-1] + int(0.12 * sr)]

lines = cfg["lines"]
clips, old, new, report, subs = [], [0.0], [0.0], [], []
t_new, failed = 0.0, False
for i, L in enumerate(lines):
    a, b = L["t"]
    best = None
    for sp in cfg.get("speeds", [1.3, 1.25, 1.2, 1.15]):
        w, _ = tts.synthesize(L["say"].replace("|", ""), voice_style=voice, lang="ko", speed=sp, silence_duration=0.05)
        w = trim(post(trim(np.asarray(w, dtype=np.float32).squeeze())))
        heard = listen(w)
        chk = L.get("check", L["say"]); chk = chk if isinstance(chk, list) else [chk]
        e = min(cer(c, heard) for c in chk)
        if best is None or e < best[0]: best = (e, sp, w, heard)
        if e <= MAX_CER: break
    e, sp, w, heard = best
    ok = e <= MAX_CER
    failed |= not ok
    dur = len(w) / sr
    last = i == len(lines) - 1
    seg_len = LEAD + dur + (TAIL if last else GAP)  # scenes follow the voice: no dead air
    v0 = t_new + LEAD
    clips.append((v0, w))
    # subtitle chunks over the voiced span, split at "|" and timed by spoken length
    says = L["say"].split("|"); shows = L["sub"].split("|")
    if len(says) != len(shows): says = shows
    lens = [max(1, len(norm(x))) for x in says]; tot = sum(lens); c = v0
    for k, (n_, txt) in enumerate(zip(lens, shows)):
        s0 = c; c = v0 + dur * sum(lens[:k + 1]) / tot
        s1 = (t_new + seg_len) if k == len(shows) - 1 else c
        subs.append([round(s0 - 0.05, 3), round(s1, 3), txt.strip()])
    t_new += seg_len
    old.append(b if not last else cfg["end"]); new.append(round(t_new, 3))
    report.append({"i": i + 1, "say": L["say"].replace("|", ""), "heard": heard, "cer": round(e, 3), "speed": sp,
                   "ok": ok, "voice_start": round(v0, 3), "voice_end": round(v0 + dur, 3)})
    print(f"{'OK ' if ok else 'BAD'} {i+1:2d} cer {e:4.2f} x{sp}  {L['say'].replace('|','')}  ->  {heard}")

total = new[-1]
mix = np.zeros(int(total * sr) + sr, dtype=np.float32)
for start, w in clips:
    s = int(start * sr); mix[s:s + len(w)] += w
mix = mix / (np.max(np.abs(mix)) or 1.0) * 0.89
sf.write(out / "narration.wav", mix[: int(total * sr)], sr)
json.dump({"old": old, "new": new}, open(out / "timemap.json", "w"))
json.dump(subs, open(out / "subs.json", "w"), ensure_ascii=False)
json.dump({"voice": cfg.get("voice", "M1"), "lines": report}, open(out / "lines.json", "w"), ensure_ascii=False, indent=1)
print("total", round(total, 2), "FAILED LINES" if failed else "all lines pass")
sys.exit(1 if failed else 0)

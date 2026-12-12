"""Make narration for a reel and a time map that stretches scenes to fit it.
usage: python narrate.py <segments.json> <outdir>
segments.json: {"end": 20, "speed": 1.1, "segs": [[start, end, "text"], ...]}
writes <outdir>/narration.wav and <outdir>/timemap.json ({"old": [...], "new": [...]})
"""
import json, sys, pathlib
import numpy as np, soundfile as sf
from supertonic import TTS

cfg = json.load(open(sys.argv[1], encoding="utf-8"))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
tts = TTS(model="supertonic-2", auto_download=True)
voice = tts.get_voice_style(cfg.get("voice", "M5"))
sr = tts.sample_rate
LEAD, GAP = 0.08, 0.16  # silence before each line, minimum pause after it

clips, old, new = [], [0.0], [0.0]
t_new = 0.0
segs = cfg["segs"]
for i, (a, b, text) in enumerate(segs):
    w, _ = tts.synthesize(text, voice_style=voice, lang="ko", speed=cfg.get("speed", 1.1), silence_duration=0.05)
    w = np.asarray(w, dtype=np.float32).squeeze()
    # trim leading/trailing near-silence
    idx = np.where(np.abs(w) > 0.01)[0]
    if len(idx): w = w[max(0, idx[0] - int(0.02 * sr)): idx[-1] + int(0.06 * sr)]
    dur = len(w) / sr
    seg_len = max(b - a, LEAD + dur + GAP)
    if i == len(segs) - 1: seg_len = max(cfg["end"] - a if False else 0, LEAD + dur + 1.1)
    clips.append((t_new + LEAD, w))
    t_new += seg_len
    old.append(b if i < len(segs) - 1 else cfg["end"]); new.append(round(t_new, 3))
    print(f"{a:5.1f}-{b:5.1f} -> {new[-2]:5.2f}-{new[-1]:5.2f}  voice {dur:4.2f}s  {text}")

total = new[-1]
mix = np.zeros(int(total * sr) + sr, dtype=np.float32)
for start, w in clips:
    s = int(start * sr); mix[s:s + len(w)] += w
peak = np.max(np.abs(mix)) or 1.0
mix = mix / peak * 0.89
sf.write(out / "narration.wav", mix[: int(total * sr)], sr)
json.dump({"old": old, "new": new}, open(out / "timemap.json", "w"))
print("total", total)

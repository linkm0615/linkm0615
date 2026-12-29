"""Release check for a reel. Nothing is delivered unless every check passes.
usage: python qa.py <final.mp4> <reel.html> <audio dir> <script.json> [report.md]
"""
import json, re, sys, subprocess, os
import numpy as np, soundfile as sf
mp4, html, d, scr = sys.argv[1:5]; rep = sys.argv[5] if len(sys.argv) > 5 else None
E = os.path.dirname(os.path.abspath(__file__))
lines = json.load(open(f"{d}/lines.json"))["lines"]; subs = json.load(open(f"{d}/subs.json"))
script = json.load(open(scr))["lines"]; tm = json.load(open(f"{d}/timemap.json"))
rows, fails = [], 0
def check(name, ok, detail):
    global fails; fails += (not ok); rows.append((("PASS" if ok else "FAIL"), name, detail))
def norm(s): return re.sub(r"[^0-9A-Za-z가-힣]", "", s.replace("**", "").replace("|", "")).lower()
def cer(r, h):
    r, h = norm(r), norm(h); dd = list(range(len(h) + 1))
    for i, a in enumerate(r, 1):
        p, dd[0] = dd[0], i
        for j, b in enumerate(h, 1): p, dd[j] = dd[j], min(dd[j] + 1, dd[j - 1] + 1, p + (a != b))
    return dd[-1] / max(1, len(r))
def pcm(path, sr=16000):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout, dtype=np.float32)

# A. heard in the FINAL mix (music + effects on), line by line
from faster_whisper import WhisperModel
stt = WhisperModel("small", device="cpu", compute_type="int8")
fin = pcm(mp4)
for L, S in zip(lines, script):
    a, b = int(max(0, L["voice_start"] - 0.1) * 16000), int((L["voice_end"] + 0.2) * 16000)
    segs, _ = stt.transcribe(fin[a:b], language="ko", condition_on_previous_text=False)
    heard = " ".join(s.text.strip() for s in segs)
    chk = S.get("check", S["say"]); chk = chk if isinstance(chk, list) else [chk]
    e = min(cer(c, heard) for c in chk)
    check(f"나레이션 {L['i']:02d} 들림", e <= 0.15, f"대본「{S['say'].replace('|','')}」 → 들린 말「{heard}」 (오차 {e:.2f})")

# B. no clipped onsets / endings in the narration track
nar, sr = sf.read(f"{d}/narration.wav"); nar = nar if nar.ndim == 1 else nar.mean(1)
def db(x): return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
for L in lines:
    s, e = int(L["voice_start"] * sr), int(L["voice_end"] * sr); w = int(0.025 * sr)
    head, tail = db(nar[s:s + w]), db(nar[e - w:e])
    check(f"잘림 {L['i']:02d}", head < -30 and tail < -30, f"시작 {head:.0f}dB / 끝 {tail:.0f}dB (둘 다 -30dB 아래여야 말이 안 잘림)")

# C. subtitle text == narration text
for k, (L, S) in enumerate(zip(lines, script)):
    chunks = [t for (a, b, t) in subs if a >= L["voice_start"] - 0.2 and a < L["voice_end"]]
    shown = " ".join(chunks); chk = S.get("check", S["say"]); chk = chk if isinstance(chk, list) else [chk]
    e = min([cer(S["say"], shown)] + [cer(c, shown) for c in chk])
    check(f"자막 문구 {L['i']:02d}", e <= 0.25, f"자막「{shown.replace('**','')}」 vs 나레이션「{S['say'].replace('|','')}」 (차이 {e:.2f}, 숫자 표기 차이만 허용)")

# D. the right subtitle is actually on screen while each chunk is spoken (rendered frames)
o, n = tm["old"], tm["new"]
def to_old(T):
    for k in range(1, len(n)):
        if T <= n[k] or k == len(n) - 1: return o[k-1] + (T - n[k-1]) * (o[k] - o[k-1]) / (n[k] - n[k-1])
probe = []
for a, b, t in subs:
    for f in (0.25, 0.5, 0.85): probe.append((to_old(a + (b - a) * f), t))
json.dump([p[0] for p in probe], open("/tmp/qa_t.json", "w"))
vis = json.loads(subprocess.run(["node", f"{E}/qa_captions.js", html, "/tmp/qa_t.json"], capture_output=True, text=True).stdout)
bad = [f"{p[1]} @{p[0]:.2f}s → 화면 {v['shown']}" for p, v in zip(probe, vis)
       if len(v["shown"]) != 1 or norm(v["shown"][0]) != norm(p[1])]
check("자막 싱크 (렌더 확인)", not bad, f"{len(probe)}개 시점 검사, 어긋남 {len(bad)}개" + ("" if not bad else ": " + " | ".join(bad[:4])))
voiced = sum(L["voice_end"] - L["voice_start"] for L in lines)
covered = 0
for L in lines:
    for a, b, t in subs: covered += max(0, min(b, L["voice_end"]) - max(a, L["voice_start"]))
check("자막 덮음", covered / voiced >= 0.97, f"목소리 나오는 시간의 {covered/voiced*100:.0f}%에 자막 있음")

# E. loudness
st = subprocess.run(["ffmpeg", "-hide_banner", "-i", mp4, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", st)[-1]); TP = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", st)[-1])
check("음량", -15 <= I <= -13 and TP <= -1.0, f"{I} LUFS (기준 -14±1), 최고 {TP} dBFS (기준 -1 이하)")

# F. energy: speaking rate and pitch range of the narration
import librosa
syl = sum(len(re.findall(r"[가-힣]", S["say"])) + 2 * len(re.findall(r"[A-Za-z]+", S["say"])) for S in script)
rate = syl / voiced
y = librosa.resample(nar.astype(np.float32), orig_sr=sr, target_sr=16000)
f0, _, _ = librosa.pyin(y, fmin=60, fmax=400, sr=16000); f = f0[~np.isnan(f0)]; stn = 12 * np.log2(f / np.median(f))
rng = np.percentile(stn, 90) - np.percentile(stn, 10)
check("말 속도", 7.0 <= rate <= 9.5, f"초당 {rate:.1f}음절 (빠른 숏폼 기준 7~9.5)")
check("억양 폭 (텐션)", rng >= 8.0 and np.median(f) >= 150, f"억양 폭 {rng:.1f}반음 (8 이상), 평균 음높이 {np.median(f):.0f}Hz (150Hz 이상)")
gaps = [b["voice_start"] - a["voice_end"] for a, b in zip(lines, lines[1:])]
check("문장 사이 쉼", max(gaps) <= 0.25, f"최대 {max(gaps):.2f}초, 평균 {np.mean(gaps):.2f}초 (0.25초 이하)")

# G. length
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4], capture_output=True, text=True).stdout)
check("길이", 20 <= dur <= 40, f"{dur:.1f}초 (20~40초)")

txt = "\n".join(f"| {r} | {nme} | {det} |" for r, nme, det in rows)
md = f"# 검수 결과: {'통과' if not fails else f'불합격 {fails}건'}\n\n| 결과 | 항목 | 내용 |\n|---|---|---|\n{txt}\n"
print(md)
if rep: open(rep, "w").write(md)
sys.exit(1 if fails else 0)

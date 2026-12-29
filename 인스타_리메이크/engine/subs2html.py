"""Replace the reel's caption block with captions built from subs.json (exact narration text, voice timing).
usage: python subs2html.py <reel.html> <audio dir> [white_until_old_t]
Captions shown before white_until (old time) use the white style for the illustrated cold open."""
import json, re, sys
html, d = sys.argv[1], sys.argv[2]; white_until = float(sys.argv[3]) if len(sys.argv) > 3 else 0
m = json.load(open(f"{d}/timemap.json")); o, n = m["old"], m["new"]
def to_old(T):
    for k in range(1, len(n)):
        if T <= n[k] or k == len(n) - 1:
            return o[k-1] + (T - n[k-1]) * (o[k] - o[k-1]) / (n[k] - n[k-1])
subs = json.load(open(f"{d}/subs.json"))
divs = []
for i, (a, b, t) in enumerate(subs):
    if i + 1 < len(subs): b = min(b, subs[i + 1][0])
    a, b = max(0, to_old(a)), to_old(b)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    cls = "cap capw" if a < white_until else "cap"
    divs.append(f'  <div class="abs {cls}" data-in="{a:.3f}" data-out="{b:.3f}" data-dur="0.06" data-fo="0.04">{t}</div>')
s = open(html).read()
s = re.sub(r'\n  <div class="abs cap[^"]*"[^>]*>.*?</div>', '', s)
s = s.replace('<!-- captions -->', '<!-- captions (generated from narration) -->\n' + '\n'.join(divs), 1) if '<!-- captions -->' in s \
    else re.sub(r'<!-- captions \(generated from narration\) -->', '<!-- captions (generated from narration) -->\n' + '\n'.join(divs), s, 1)
open(html, "w").write(s)
print(len(divs), "captions")

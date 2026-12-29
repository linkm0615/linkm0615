import json, numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt
m = json.load(open('audio/timemap.json')); o, n = m['old'], m['new']
def warp(T):
    for k in range(1, len(o)):
        if T <= o[k] or k == len(o)-1:
            return n[k-1] + (T-o[k-1])*(n[k]-n[k-1])/(o[k]-o[k-1])
v, sr = sf.read('audio/narration.wav'); v = v if v.ndim == 1 else v.mean(1)
out = np.zeros(len(v) + sr)
rng = np.random.default_rng(3)
def whoosh(d=0.32):
    t = np.arange(int(d*sr))/sr; x = rng.standard_normal(len(t))
    lo = sosfilt(butter(2, [600, 5000], 'band', fs=sr, output='sos'), x)
    return lo * np.sin(np.pi*t/d)**2 * 0.35
def pop(f=880, d=0.09):
    t = np.arange(int(d*sr))/sr
    return np.sin(2*np.pi*f*t*(1+2*t)) * np.exp(-t*45) * 0.5
def click():
    t = np.arange(int(0.03*sr))/sr
    return rng.standard_normal(len(t)) * np.exp(-t*220) * 0.6
def ding():
    t = np.arange(int(0.5*sr))/sr
    return (np.sin(2*np.pi*1320*t)+0.5*np.sin(2*np.pi*1980*t)) * np.exp(-t*8) * 0.25
def put(x, T):
    s = int(warp(T)*sr); out[s:s+len(x)] += x[:max(0, len(out)-s)]
for T in [2.0, 4.0, 6.6, 12.0, 17.5, 23.0, 25.5]: put(whoosh(), T - 0.12)
for T in [5.2, 5.5, 14.6, 17.6, 19.6, 21.6, 23.7, 23.9]: put(pop(), T)
put(click(), 10.5); put(pop(660, 0.12), 10.9); put(ding(), 24.3); put(ding(), 28.5)
for i in range(4): put(click()*0.5, 25.9 + i*0.25)
mix = v + out[:len(v)]
mix = mix / max(1e-9, np.abs(mix).max()) * 0.89
sf.write('audio/voice_sfx.wav', mix, sr)
print('ok', len(mix)/sr)

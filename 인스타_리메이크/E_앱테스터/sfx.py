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
for T in [2.0, 4.0, 6.8, 8.8, 10.6, 12.4, 15.4, 18.0, 20.0, 22.2, 24.4]: put(whoosh(), T - 0.12)
for i in range(20): put(pop(700+i*25, 0.06)*0.6, 2.05+i*0.06)
for T in [5.3, 5.6, 9.6, 16.2, 18.4, 18.6, 18.8, 20.2]: put(pop(), T)
for T in [11.0, 11.45, 11.9]: put(click(), T)
put(ding(), 14.8); put(ding(), 16.6); put(ding(), 19.2); put(ding(), 27.6)
for i in range(2): put(click()*0.5, 24.8 + i*0.3)
mix = v + out[:len(v)]
mix = mix / max(1e-9, np.abs(mix).max()) * 0.89
sf.write('audio/voice_sfx.wav', mix, sr)
print('ok', len(mix)/sr)

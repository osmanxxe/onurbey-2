import subprocess, os, math, random, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

import json, sys
CFG = json.load(open(sys.argv[1]))
OUT = os.path.dirname(os.path.abspath(sys.argv[2]))
OUTFILE = os.path.abspath(sys.argv[2])
W, H, FPS = 1080, 1920, 30
SR = 44100
VOICE = "tr1"
SEED = int(CFG.get("seed", 0)) or random.SystemRandom().randrange(1, 10**6)
random.seed(SEED); np.random.seed(SEED % (2**32))
_n = SEED
def _pick(lst, a, b): return lst[(_n * a + b) % len(lst)]
STYLE = dict(
    bg=_pick(["radial", "linear", "grid", "stripes", "bokeh", "waves", "diamond", "rays", "hex", "aurora", "dots"], 1, 0),
    icon=_pick(["bar", "coinstack", "coin", "pyramid", "nugget", "kilobar", "chartcoin"], 1, 3),
    iconlabel=_pick(["999.9", "24 AYAR", "Au", "1 KG", "GOLD", "%99,99"], 5, 1),
    tints=_pick(["classic", "deep", "neon", "warm", "cold"], 3, 2),
    pal=_pick(["gold", "amber", "champagne", "rose", "teal", "violet", "ice"], 3, 1),
    parts=_pick(["dots", "sparkle", "coins", "rain", "embers"], 2, 3),
    font=_pick(["inter", "fira", "poppins", "archivo"], 5, 2),
    chart=_pick(["line", "area", "bars"], 1, 1),
    sub=_pick(["box", "under", "plain"], 2, 0),
    suby=_pick([1480, 1540], 1, 1),
    hookbg=_pick(["color", "gold", "dark"], 2, 1),
    hookflip=_pick([False, True], 1, 0),
    bpm=_pick([88, 96, 104, 112, 120], 3, 2),
    root=_pick([49.0, 55.0, 61.7, 65.4, 73.4], 2, 1),
    trans=_pick(["flash", "none", "dark"], 5, 0),
    zoom=_pick([0.03, 0.07, 0.0, 0.05], 3, 3))
STYLE.update(CFG.get("style", {}))
print("STYLE", SEED, STYLE, flush=True)

# (spoken text, subtitle text, scene)
ORDER = ["hook","drop","dark","up","ons","ask","split","level","zones","cta"]
LINES = [(CFG["lines"][k]["say"], CFG["lines"][k]["sub"], k) for k in ORDER]

def tts(text, path):
    if not os.environ.get("XI_KEY"):
        return np.zeros(int(SR * max(1.6, 0.075 * len(text))), np.float32)
    import json, urllib.request
    body = json.dumps({"text": text, "model_id": "eleven_multilingual_v2",
                       "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.35, "use_speaker_boost": True}}).encode()
    req = urllib.request.Request("https://api.elevenlabs.io/v1/text-to-speech/nPczCjzI2devNBz1zQrb?output_format=mp3_44100_128",
                                 data=body, headers={"xi-api-key": os.environ["XI_KEY"], "Content-Type": "application/json"})
    open(path + ".mp3", "wb").write(urllib.request.urlopen(req, timeout=120).read())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path + ".mp3", "-ar", str(SR), "-ac", "1",
                    "-af", "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,volume=1.3", path], check=True)
    with wave.open(path) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return a

# ---------- voice + timeline ----------
segs, t = [], 0.35
voice = [np.zeros(int(SR * t), np.float32)]
for i, (sp, sub, sc) in enumerate(LINES):
    a = tts(sp, f"{OUT}/_v{i}.wav")
    d = len(a) / SR
    segs.append(dict(start=t, end=t + d, sub=sub, scene=sc))
    gap = 0.18
    voice += [a, np.zeros(int(SR * gap), np.float32)]
    t += d + gap
TOTAL = t + 1.4
voice = np.concatenate(voice)
voice = np.pad(voice, (0, int(SR * TOTAL) - len(voice)))
# scene boundaries: each scene runs from its line start to next line start
for i, s in enumerate(segs):
    s["s0"] = 0 if i == 0 else s["start"] - 0.05
    s["s1"] = segs[i + 1]["start"] - 0.05 if i + 1 < len(segs) else TOTAL

# ---------- sound design ----------
N = int(SR * TOTAL)
tt = np.arange(N) / SR
sfx = np.zeros(N, np.float32)
def add(sig, at, g=1.0):
    i = int(at * SR); j = min(N, i + len(sig)); sfx[i:j] += g * sig[:j - i]
def env(n, a=0.005, r=0.3):
    x = np.arange(n) / SR; return np.minimum(1, x / a) * np.exp(-x / r)
def impact(dur=1.2):
    n = int(SR * dur); x = np.arange(n) / SR
    f = 45 + 80 * np.exp(-x * 18)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.35)
    s += 0.5 * np.random.randn(n) * env(n, 0.001, 0.04)
    return np.tanh(1.6 * s).astype(np.float32)
def whoosh(dur=0.45, up=True):
    n = int(SR * dur); x = np.linspace(0, 1, n)
    noise = np.random.randn(n)
    # simple moving-average bandpass sweep
    k = (np.linspace(40, 4, n) if up else np.linspace(4, 40, n)).astype(int)
    cs = np.cumsum(np.insert(noise, 0, 0)); idx = np.arange(n)
    lo = np.maximum(0, idx - k); s = (cs[idx + 1] - cs[lo]) / (idx + 1 - lo)
    s = s - np.convolve(s, np.ones(200) / 200, "same")
    return (s * np.sin(np.pi * x) ** 1.5 * 3).astype(np.float32)
def ding(f=1320, dur=1.0):
    n = int(SR * dur); x = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * m * x) / m for m in (1, 2.01, 3.03)) * env(n, 0.002, 0.25)
    return (0.4 * s).astype(np.float32)
def tick():
    n = int(SR * 0.03); return (np.random.randn(n) * env(n, 0.0005, 0.006)).astype(np.float32)
def riser(dur=1.5):
    n = int(SR * dur); x = np.arange(n) / SR
    f = 200 * (8 ** (x / dur)); s = np.sin(2 * np.pi * np.cumsum(f) / SR) * (x / dur) ** 2
    return (0.25 * s + 0.15 * whoosh(dur)).astype(np.float32)
def coins():
    out = np.zeros(int(SR * 0.9), np.float32)
    for k in range(9):
        d = ding(random.uniform(2400, 4200), 0.25) * 0.5
        i = int(random.uniform(0, 0.6) * SR); out[i:i + len(d)] += d[:len(out) - i]
    return out

# music bed: dark pulse
bpm = STYLE["bpm"]; beat = 60 / bpm
bed = 0.06 * np.sin(2 * np.pi * STYLE["root"] * tt) * (0.6 + 0.4 * np.sin(2 * np.pi * tt / 8))
bed += 0.035 * np.sin(2 * np.pi * STYLE["root"] * 1.498 * tt) + 0.02 * np.sin(2 * np.pi * STYLE["root"] * 2 * tt + np.sin(tt))
for b in np.arange(0.35, TOTAL - 0.5, beat):
    add(impact(0.5) * 0.22, b)
    add(tick() * 0.25, b + beat / 2)
sfx += bed.astype(np.float32)

for s in segs:
    sc, st = s["scene"], s["s0"]
    add(whoosh(0.4), max(0, st - 0.1), 0.5)
    if sc == "hook": add(impact(1.4), 0.3, 1.0)
    if sc == "drop": add(impact(0.9), st + 0.9, 0.6)
    if sc == "dark": add(riser(s["s1"] - st), st, 0.8)
    if sc == "up": add(impact(1.0), st + 0.05, 0.8); add(coins(), st + 2.0, 0.7)
    if sc == "ons": add(ding(1760), st + 0.2, 0.6)
    if sc == "split": add(impact(1.0), st + 0.05, 0.7); add(impact(1.0), (st + s["s1"]) / 2, 0.7)
    if sc == "level": add(ding(990, 1.4), st + 0.3, 0.7)
    if sc == "cta": add(coins(), st + 0.1, 0.8); add(ding(1980, 1.6), s["end"] - 0.4, 0.6)

mix = voice * 1.0 + sfx * 0.4
mix /= max(1e-6, np.abs(mix).max()) / 0.95
with wave.open(f"{OUT}/_audio.wav", "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())

# ---------- visuals ----------
_GF = "/usr/share/fonts/truetype/google-fonts/"
_INTER = ("/usr/share/fonts/opentype/inter/InterDisplay-Black.otf", "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf",
          "/usr/share/fonts/opentype/inter/InterDisplay-Medium.otf")
_FONTS = {"inter": _INTER,
          "fira": (_GF + "ofl/firasans/FiraSans-Black.ttf", _GF + "ofl/firasans/FiraSans-ExtraBold.ttf", _GF + "ofl/firasans/FiraSans-Medium.ttf"),
          "poppins": (_GF + "Poppins-Bold.ttf", _GF + "Poppins-Bold.ttf", _GF + "Poppins-Medium.ttf"),
          "archivo": (_GF + "ofl/archivoblack/ArchivoBlack-Regular.ttf", _GF + "ofl/firasans/FiraSans-ExtraBold.ttf", _GF + "ofl/firasans/FiraSans-Medium.ttf")}
_ft = _FONTS.get(STYLE["font"], _INTER)
if not all(os.path.exists(p) for p in _ft): _ft = _INTER
FB, FX, FM = _ft
_fc = {}
def F(p, s):
    s = max(4, int(s)); k = (p, s)
    if k not in _fc: _fc[k] = ImageFont.truetype(p, s)
    return _fc[k]

def tl(v): return f"{int(round(v)):,}".replace(",", ".") + " TL"
_PAL = {"gold": ((245, 196, 66), (255, 228, 140), (26, 19, 6)), "amber": ((255, 160, 40), (255, 210, 130), (30, 14, 4)),
        "champagne": ((235, 215, 160), (255, 245, 215), (22, 20, 16)), "rose": ((240, 150, 120), (255, 205, 185), (30, 12, 14)),
        "teal": ((60, 215, 200), (170, 250, 240), (4, 22, 26)), "violet": ((190, 150, 255), (225, 205, 255), (16, 8, 30)),
        "ice": ((130, 200, 255), (210, 235, 255), (6, 14, 28))}
GOLD, GOLD2, _TINT = _PAL.get(STYLE["pal"], _PAL["gold"]); RED = (255, 64, 64); GREEN = (40, 220, 120); WHITE = (255, 255, 255)

def bg_base(tint=(18, 14, 6)):
    y = np.linspace(0, 1, H)[:, None]; x = np.linspace(-1, 1, W)[None, :]
    st = STYLE["bg"]
    if st == "linear": v = (1 - y) * 0.85 + 0.1 + 0 * x
    elif st == "diamond": v = np.clip(1.1 - (np.abs(x) + np.abs((y - 0.45) * 1.8)), 0, 1)
    else: v = np.clip(1.15 - np.sqrt(x ** 2 + ((y - 0.45) * 1.6) ** 2), 0, 1)
    v = v[..., None]
    t = np.array(tint, np.float32)
    base = t * (0.3 + 1.6 * v) + np.array([3, 3, 6], np.float32)
    X, Y = np.meshgrid(np.arange(W), np.arange(H))
    pat = None
    if st == "grid": pat = (((X % 90) < 3) | ((Y % 90) < 3)) * 0.35
    elif st == "stripes": pat = (((X + Y) // 70) % 2) * 0.14
    elif st == "waves": pat = 0.2 * (0.5 + 0.5 * np.sin(X / 70 + 3 * np.sin(Y / 260)))
    elif st == "bokeh":
        rs = np.random.RandomState(SEED); pat = np.zeros((H, W), np.float32)
        for _ in range(18):
            cx, cy, rr = rs.uniform(0, W), rs.uniform(0, H), rs.uniform(60, 220)
            pat += 0.45 * np.exp(-(((X - cx) ** 2 + (Y - cy) ** 2) / (2 * rr ** 2)))
    elif st == "rays":
        ang = np.arctan2(Y - H * 0.42, X - W / 2); pat = 0.22 * (np.sin(ang * 14) > 0.3)
    elif st == "hex":
        q = (X / 60.0); r = (Y / 52.0) + (np.floor(q) % 2) * 0.5; pat = 0.28 * ((np.abs((q % 1) - 0.5) > 0.46) | (np.abs((r % 1) - 0.5) > 0.46))
    elif st == "aurora":
        pat = 0.35 * np.exp(-((Y - (H * 0.3 + 180 * np.sin(X / 160 + SEED))) ** 2) / (2 * 140 ** 2)) + 0.25 * np.exp(-((Y - (H * 0.75 + 140 * np.cos(X / 200))) ** 2) / (2 * 110 ** 2))
    elif st == "dots":
        pat = 0.4 * (((X % 46) - 23) ** 2 + ((Y % 46) - 23) ** 2 < 25)
    if pat is not None: base = base + pat[..., None].astype(np.float32) * (t * 3 + 18)
    return np.clip(base, 0, 255).astype(np.uint8)
_TS = {"classic": ((34, 6, 6), (6, 28, 14), (6, 6, 10)), "deep": ((40, 4, 18), (4, 26, 28), (4, 4, 18)),
       "neon": ((44, 4, 30), (4, 34, 18), (14, 4, 26)), "warm": ((38, 12, 2), (18, 28, 4), (16, 10, 6)), "cold": ((30, 6, 22), (2, 22, 34), (4, 10, 20))}
_tr, _tg, _td = _TS[STYLE["tints"]]
BG_GOLD = bg_base(_TINT); BG_RED = bg_base(_tr); BG_GREEN = bg_base(_tg); BG_DARK = bg_base(_td)

PARTS = [dict(x=random.uniform(0, W), y=random.uniform(0, H), v=random.uniform(20, 90), r=random.uniform(1.5, 4.5),
              ph=random.uniform(0, 6.28)) for _ in range(70)]

def ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
def eback(x):
    x = max(0, min(1, x)); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2

def text_c(d, txt, y, font, fill, stroke=0, sc=(0, 0, 0), x=W // 2, anchor="mm"):
    d.text((x, y), txt, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=sc)

def glow_text(img, txt, y, size, fill, glow, k=1.0, font=FB):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    text_c(ld, txt, y, F(font, size), glow + (int(200 * k),), stroke=10)
    lay = lay.filter(ImageFilter.GaussianBlur(22))
    img.alpha_composite(lay)
    d = ImageDraw.Draw(img); text_c(d, txt, y, F(font, size), fill, stroke=4, sc=(0, 0, 0))

def gold_bar(img, cx, cy, w, ang=0, shine=0.0, label="999.9", tall=False):
    h = int(w * (0.62 if tall else 0.45)); bar = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0)); d = ImageDraw.Draw(bar)
    o = 20; inset = int(w * 0.14)
    d.polygon([(o, o + h), (o + w, o + h), (o + w - inset, o), (o + inset, o)], fill=(176, 124, 26))
    d.polygon([(o + inset * 0.6, o + h * 0.2), (o + w - inset * 0.6, o + h * 0.2), (o + w - inset, o), (o + inset, o)],
              fill=(255, 220, 120))
    d.rectangle([o + inset * 0.7, o + h * 0.35, o + w - inset * 0.7, o + h * 0.8], fill=(222, 168, 46))
    d.text((o + w / 2, o + h * 0.58), label, font=F(FX, int(h * 0.22)), fill=(150, 100, 20), anchor="mm")
    if shine > 0:
        sx = o + (w + 200) * shine - 100
        sl = Image.new("L", bar.size, 0); sd = ImageDraw.Draw(sl)
        sd.polygon([(sx, o), (sx + 50, o), (sx - 30, o + h), (sx - 80, o + h)], fill=150)
        sl = sl.filter(ImageFilter.GaussianBlur(8))
        white = Image.new("RGBA", bar.size, (255, 255, 230, 0)); white.putalpha(sl)
        mask = bar.split()[3]; white.putalpha(Image.fromarray(np.minimum(np.array(sl), np.array(mask))))
        bar.alpha_composite(white)
    if ang: bar = bar.rotate(ang, resample=Image.BICUBIC, expand=True)
    sh = Image.new("RGBA", bar.size, (0, 0, 0, 0)); sh.putalpha(bar.split()[3].point(lambda p: p * 0.6))
    sh = sh.filter(ImageFilter.GaussianBlur(18))
    img.alpha_composite(sh, (int(cx - bar.width / 2 + 14), int(cy - bar.height / 2 + 30)))
    img.alpha_composite(bar, (int(cx - bar.width / 2), int(cy - bar.height / 2)))

def _metal(o, w, h):
    return (176, 124, 26), (255, 220, 120), (222, 168, 46), (150, 100, 20)
def _coin(d, cx, cy, r, face, rim, txt, tc):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rim); d.ellipse([cx - r * 0.86, cy - r * 0.86, cx + r * 0.86, cy + r * 0.86], fill=face)
    d.ellipse([cx - r * 0.7, cy - r * 0.7, cx + r * 0.7, cy + r * 0.7], outline=rim, width=max(2, int(r * 0.05)))
    if txt: d.text((cx, cy), txt, font=F(FB, int(r * 0.55)), fill=tc, anchor="mm")
def hero(img, cx, cy, w, ang=0, shine=0.0):
    ic = STYLE["icon"]; lab = STYLE["iconlabel"]
    if ic == "bar": return gold_bar(img, cx, cy, w, ang, shine, lab)
    if ic == "kilobar": return gold_bar(img, cx, cy, int(w * 0.8), ang, shine, "1 KG" if lab == "999.9" else lab, tall=True)
    S = int(w * 1.1); lay = Image.new("RGBA", (S + 80, S + 80), (0, 0, 0, 0)); d = ImageDraw.Draw(lay); c = (S + 80) / 2
    dark, light, mid, txt = (176, 124, 26), (255, 220, 120), (222, 168, 46), (130, 85, 15)
    if ic == "coin":
        _coin(d, c, c, S * 0.34, mid, dark, lab if len(lab) <= 4 else "Au", txt)
        d.polygon([(c - S * 0.2, c - S * 0.3), (c - S * 0.05, c - S * 0.36), (c - S * 0.25, c - S * 0.1)], fill=light + (160,))
    elif ic == "coinstack":
        for k in range(6):
            yy = c + S * 0.28 - k * S * 0.075; d.ellipse([c - S * 0.32, yy - S * 0.08, c + S * 0.32, yy + S * 0.08], fill=dark if k % 2 else mid, outline=light, width=3)
        _coin(d, c + S * 0.12, c - S * 0.12, S * 0.2, mid, dark, "₺", txt)
    elif ic == "pyramid":
        bw, bh = S * 0.3, S * 0.13
        for row, n in enumerate([3, 2, 1]):
            for j in range(n):
                x0 = c - n * bw / 2 + j * bw + 6; y0 = c + S * 0.2 - row * bh * 1.05
                d.polygon([(x0, y0 + bh), (x0 + bw - 12, y0 + bh), (x0 + bw - 12 - bw * 0.12, y0), (x0 + bw * 0.12, y0)], fill=mid, outline=dark)
                d.line([(x0 + bw * 0.12, y0 + 3), (x0 + bw - 12 - bw * 0.12, y0 + 3)], fill=light, width=4)
    elif ic == "nugget":
        rs = np.random.RandomState(SEED); pts = []
        for k in range(14):
            a = k / 14 * 2 * math.pi; rr = S * (0.28 + 0.1 * rs.rand()); pts.append((c + rr * math.cos(a) * 1.25, c + rr * math.sin(a) * 0.8))
        d.polygon(pts, fill=mid, outline=dark)
        for k in range(5):
            ex, ey = c - S * 0.2 + rs.rand() * S * 0.4, c - S * 0.12 + rs.rand() * S * 0.2; d.ellipse([ex - 12, ey - 8, ex + 12, ey + 8], fill=light)
    elif ic == "chartcoin":
        _coin(d, c - S * 0.12, c + S * 0.08, S * 0.3, mid, dark, "Au", txt)
        d.line([(c - S * 0.42, c + S * 0.32), (c - S * 0.1, c), (c + S * 0.08, c + S * 0.12), (c + S * 0.4, c - S * 0.3)], fill=GOLD2, width=int(S * 0.05), joint="curve")
        d.polygon([(c + S * 0.44, c - S * 0.36), (c + S * 0.28, c - S * 0.32), (c + S * 0.4, c - S * 0.2)], fill=GOLD2)
    if shine > 0:
        sl = Image.new("L", lay.size, 0); sd = ImageDraw.Draw(sl); sx = (S + 80) * shine
        sd.polygon([(sx, 0), (sx + 50, 0), (sx - 60, S + 80), (sx - 110, S + 80)], fill=130); sl = sl.filter(ImageFilter.GaussianBlur(10))
        wh = Image.new("RGBA", lay.size, (255, 255, 230, 0)); wh.putalpha(Image.fromarray(np.minimum(np.array(sl), np.array(lay.split()[3])))); lay.alpha_composite(wh)
    if ang: lay = lay.rotate(ang, resample=Image.BICUBIC, expand=True)
    sh = Image.new("RGBA", lay.size, (0, 0, 0, 0)); sh.putalpha(lay.split()[3].point(lambda p: p * 0.55)); sh = sh.filter(ImageFilter.GaussianBlur(18))
    img.alpha_composite(sh, (int(cx - lay.width / 2 + 14), int(cy - lay.height / 2 + 30)))
    img.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)))

# illustrative intraday path (temsili): ~5.930 -> dip 5.890 -> 5.970
PP = CFG["path"]
def price_path(u):
    n = len(PP) - 1; x = u * n; i = min(int(x), n - 1); f = x - i
    return PP[i] + (PP[i + 1] - PP[i]) * f
def chart(img, u_end, box, lvl=False, zones=0.0, color=None):
    x0, y0, x1, y1 = box; d = ImageDraw.Draw(img)
    lo = min(PP + [CFG["level"]]) - 0.15 * (max(PP + [CFG["level"]]) - min(PP + [CFG["level"]]) + 1); hi = max(PP + [CFG["level"]]) + 0.15 * (max(PP + [CFG["level"]]) - min(PP + [CFG["level"]]) + 1)
    Y = lambda p: y1 - (p - lo) / (hi - lo) * (y1 - y0)
    for g in range(5):
        gy = y0 + g * (y1 - y0) / 4; d.line([(x0, gy), (x1, gy)], fill=(255, 255, 255, 25), width=2)
    if zones > 0:
        a = int(70 * zones)
        z = Image.new("RGBA", img.size, (0, 0, 0, 0)); zd = ImageDraw.Draw(z)
        zd.rectangle([x0, y0, x1, Y(CFG["level"])], fill=(40, 220, 120, a)); zd.rectangle([x0, Y(CFG["level"]), x1, y1], fill=(255, 64, 64, a))
        img.alpha_composite(z); d = ImageDraw.Draw(img)
        d.text((x0 + 20, y0 + 20), CFG["zones"][0], font=F(FX, 40), fill=GREEN + (int(255 * zones),))
        d.text((x0 + 20, y1 - 60), CFG["zones"][1], font=F(FX, 40), fill=RED + (int(255 * zones),))
    if lvl:
        yy = Y(CFG["level"]); n = int((x1 - x0) / 30)
        for k in range(n):
            if k % 2 == 0: d.line([(x0 + k * 30, yy), (x0 + k * 30 + 30, yy)], fill=GOLD2, width=6)
        d.rounded_rectangle([x1 - 230, yy - 38, x1, yy + 38], 14, fill=GOLD)
        d.text((x1 - 115, yy), tl(CFG["level"]), font=F(FB, 40), fill=(20, 14, 0), anchor="mm")
    steps = max(2, int(200 * u_end))
    pts = [(x0 + (x1 - x0) * (k / 200), Y(price_path(k / 200))) for k in range(steps + 1)]
    c = color or GOLD
    if STYLE["chart"] in ("area", "bars") and len(pts) > 1:
        ar = Image.new("RGBA", img.size, (0, 0, 0, 0)); ad = ImageDraw.Draw(ar)
        if STYLE["chart"] == "area": ad.polygon(pts + [(pts[-1][0], y1), (pts[0][0], y1)], fill=c + (70,))
        else:
            for k in range(0, len(pts), 8):
                bx, by = pts[k]; ad.rectangle([bx - 8, by, bx + 8, y1], fill=c + (85,))
        img.alpha_composite(ar); d = ImageDraw.Draw(img)
    gl = Image.new("RGBA", img.size, (0, 0, 0, 0)); gd = ImageDraw.Draw(gl)
    gd.line(pts, fill=c + (255,), width=18, joint="curve"); gl = gl.filter(ImageFilter.GaussianBlur(14))
    img.alpha_composite(gl); d = ImageDraw.Draw(img)
    d.line(pts, fill=c, width=8, joint="curve")
    ex, ey = pts[-1]; d.ellipse([ex - 16, ey - 16, ex + 16, ey + 16], fill=WHITE)
    d.text((x0, y1 + 30), "Temsili gün içi grafik", font=F(FM, 30), fill=(255, 255, 255, 120))
    return pts[-1]

def particles(img, tsec, col=None, k=1.0):
    col = col or GOLD2; d = ImageDraw.Draw(img); mode = STYLE["parts"]
    for i, p in enumerate(PARTS):
        r = p["r"]
        if mode == "rain":
            y = (p["y"] + p["v"] * 3 * tsec * k) % H; x = p["x"]
            d.line([(x, y), (x, y + 14 + r * 6)], fill=col + (110,), width=2); continue
        y = (p["y"] - p["v"] * tsec * k) % H; x = p["x"] + 20 * math.sin(tsec + p["ph"])
        a = max(0, int(120 + 120 * math.sin(tsec * 3 + p["ph"])))
        if mode == "sparkle":
            L = r * 3; d.line([(x - L, y), (x + L, y)], fill=col + (a,), width=2); d.line([(x, y - L), (x, y + L)], fill=col + (a,), width=2)
        elif mode == "coins":
            if i % 3: continue
            R2 = r * 4; sq = abs(math.cos(tsec * 2 + p["ph"])) * 0.8 + 0.2
            d.ellipse([x - R2 * sq, y - R2, x + R2 * sq, y + R2], fill=(222, 168, 46), outline=(255, 228, 140), width=2)
        elif mode == "embers":
            R2 = r * 1.3; d.ellipse([x - R2, y - R2, x + R2, y + R2], fill=(255, 120 + int(60 * math.sin(p["ph"])), 40))
        else:
            d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))

def subtitle(img, tsec):
    for s in segs:
        if s["start"] - 0.05 <= tsec <= s["end"] + 0.15:
            words = s["sub"].split(); n = len(words)
            u = (tsec - s["start"]) / max(0.01, s["end"] - s["start"])
            # chunk of up to 4 words, active word highlighted
            lens = np.cumsum([len(w) + 1 for w in words]); tot = lens[-1]
            wi = int(np.searchsorted(lens, u * tot)); wi = min(max(wi, 0), n - 1)
            f = F(FB, 66); d = ImageDraw.Draw(img)
            chunks, cur, cw = [], [], 0
            for k, w in enumerate(words):
                ww = d.textlength(w + " ", font=f)
                if cur and (cw + ww > 900 or len(cur) >= 3): chunks.append(cur); cur, cw = [], 0
                cur.append(k); cw += ww
            chunks.append(cur)
            ci = next(ci for ci, c in enumerate(chunks) if wi in c)
            c0 = chunks[ci][0]; chunk = [words[k] for k in chunks[ci]]
            widths = [d.textlength(w + " ", font=f) for w in chunk]
            x = W / 2 - sum(widths) / 2; y = STYLE["suby"]
            for k, w in enumerate(chunk):
                act = (c0 + k) == wi
                col = GOLD if act else WHITE
                if act and STYLE["sub"] == "under":
                    d.rounded_rectangle([x, y + 42, x + widths[k] - 18, y + 54], 6, fill=GOLD)
                if act and STYLE["sub"] == "box":
                    pad = 10; d.rounded_rectangle([x - pad, y - 48, x + widths[k] - 6, y + 48], 16, fill=(0, 0, 0, 150))
                d.text((x, y), w, font=f, fill=col, anchor="lm", stroke_width=6, stroke_fill=(0, 0, 0))
                x += widths[k]
            return

def frame(tsec):
    s = next(x for x in segs if x["s0"] <= tsec < x["s1"] + 1e-6) if tsec < segs[-1]["s1"] else segs[-1]
    sc = s["scene"]; lt = tsec - s["s0"]; L = s["s1"] - s["s0"]; u = lt / L
    bgs = dict(hook={"gold": BG_GOLD, "dark": BG_DARK}.get(STYLE["hookbg"], BG_RED if CFG["hook"]["color"] == "red" else BG_GREEN), drop=(BG_RED if CFG["move1"]["to"] < CFG["move1"]["from"] else BG_GREEN), dark=BG_DARK, up=(BG_GREEN if CFG["move2"]["pct"] >= 0 else BG_RED), ons=BG_GOLD, ask=BG_DARK, split=BG_DARK,
               level=BG_GOLD, zones=BG_GOLD, cta=BG_GOLD)
    img = Image.fromarray(bgs[sc]).convert("RGBA")
    particles(img, tsec, k=3 if sc in ("up", "cta") else 1)
    d = ImageDraw.Draw(img)
    if sc == "hook":
        _by = 560 if STYLE["hookflip"] else 900; y = -300 + (_by + 300) * ease(lt / 0.35)
        hero(img, W / 2, y, 560, ang=-8 + 8 * ease(lt / 0.35), shine=(lt % 1.2) / 1.2)
        if lt > 0.3:
            k = eback((lt - 0.3) / 0.35); sz = int(150 * max(0.2, k))
            HC = RED if CFG["hook"]["color"] == "red" else GREEN
            glow_text(img, CFG["hook"]["top"], 1000 if STYLE["hookflip"] else 470, sz, WHITE, HC)
            glow_text(img, CFG["hook"]["bottom"], 1170 if STYLE["hookflip"] else 640, int(sz * 0.85), HC, HC)
        bt = CFG["hook"].get("badge", "SON DAKİKA")
        if lt > 0.15:
            pul = 1 + 0.05 * math.sin(tsec * 10); bf = F(FB, int(52 * pul)); dd = ImageDraw.Draw(img)
            tw = dd.textlength(bt, font=bf); bw2 = tw + 100; on = int(tsec * 3) % 2 == 0
            dd.rounded_rectangle([W / 2 - bw2 / 2, 280 - 46 * pul, W / 2 + bw2 / 2, 280 + 46 * pul], 26, fill=(230, 30, 40) if on else (150, 10, 20))
            dd.ellipse([W / 2 - bw2 / 2 + 24, 268, W / 2 - bw2 / 2 + 48, 292], fill=WHITE if on else (255, 170, 170))
            text_c(dd, bt, 282, bf, WHITE, x=W / 2 + 16)
        if lt < 0.6:
            fl = Image.new("RGBA", img.size, (255, 255, 255, int(200 * max(0, 1 - abs(lt - 0.32) / 0.25)))); img.alpha_composite(fl)
    elif sc == "drop":
        M = CFG["move1"]; MC = RED if M["to"] < M["from"] else GREEN
        text_c(d, M["label"], 300, F(FX, 48), GOLD2)
        ex, ey = chart(img, 0.1 + M["chart_until"] * ease(u * 1.3), (90, 520, 990, 1150), color=MC)
        p = M["from"] + (M["to"] - M["from"]) * ease(u * 1.3)
        glow_text(img, tl(p), 430, 120, WHITE, MC)
        text_c(ImageDraw.Draw(img), "▼" if MC == RED else "▲", 430, F(_INTER[0], 90), MC, x=110)
    elif sc == "dark":
        z = 1 + 0.25 * u
        f = F(FB, int(118 * z)); glow_text(img, CFG.get("dark_big", "AMA..."), 760, int(150 * z), GOLD, GOLD, k=0.6 + 0.4 * u)
        text_c(ImageDraw.Draw(img), CFG.get("dark_small", "asıl hikâye bu değil"), 930, F(FX, int(64 * z)), (220, 220, 220))
        vig = Image.new("RGBA", img.size, (0, 0, 0, int(80 * u))); img.alpha_composite(vig)
    elif sc == "up":
        uu = ease(u * 1.15)
        M = CFG["move2"]; MC = RED if M["pct"] < 0 else GREEN
        chart(img, CFG["move1"]["chart_until"] + 0.1 + (0.9 - CFG["move1"]["chart_until"]) * uu, (90, 560, 990, 1150), color=MC)
        p = M["from"] + (M["to"] - M["from"]) * uu
        glow_text(img, tl(p), 330, 130, WHITE, MC)
        pct = abs(M["pct"]) * uu
        d = ImageDraw.Draw(img); d.rounded_rectangle([W / 2 - 170, 440, W / 2 + 170, 520], 40, fill=MC)
        text_c(d, f"{'▲' if MC == GREEN else '▼'} %{pct:.2f}".replace(".", ","), 480, F(_INTER[0], 56), (0, 30, 10) if MC == GREEN else WHITE)
        text_c(d, M["source"], 1275, F(FM, 36), (200, 200, 200))
    elif sc == "ons":
        k = eback(u / 0.25)
        hero(img, W / 2, 1050, int(520 * max(0.1, min(1, k))), ang=6 * math.sin(tsec * 2), shine=(lt % 1.0))
        text_c(d, "ONS ALTIN", 380, F(FX, 70), GOLD2)
        glow_text(img, "$" + f"{int(round(CFG['ons'])):,}".replace(",", "."), 560, int(190 * max(0.2, min(1.05, k))), WHITE, GOLD)
    elif sc == "ask":
        for i, q in enumerate("???"):
            a = ease((lt - i * 0.12) / 0.3)
            if a > 0: glow_text(img, q, 760 + 40 * math.sin(tsec * 4 + i), int(260 * a), GOLD, GOLD) if i == 1 else \
                text_c(ImageDraw.Draw(img), q, 820, F(FB, int(200 * a)), (255, 255, 255, 140), x=W / 2 + (i - 1) * 300)
    elif sc == "split":
        half = u < 0.5; o = Image.new("RGBA", img.size, (0, 0, 0, 0)); od = ImageDraw.Draw(o)
        od.rectangle([0, 0, W, H // 2 - 60], fill=(10, 60, 30, 200 if half else 90))
        od.rectangle([0, H // 2 - 60, W, H], fill=(90, 10, 10, 90 if half else 200)); img.alpha_composite(o)
        glow_text(img, CFG["split"][0], 520, 150 if half else 110, WHITE, GREEN, k=1 if half else 0.3)
        glow_text(img, CFG["split"][1], 1160, 110 if half else 150, WHITE, RED, k=0.3 if half else 1)
        text_c(ImageDraw.Draw(img), "▲", 330, F(_INTER[0], 110), GREEN); text_c(ImageDraw.Draw(img), "▼", 1330, F(_INTER[0], 110), RED)
    elif sc in ("level", "zones"):
        text_c(d, "KRİTİK SEVİYE", 300, F(FX, 70), GOLD2)
        z = ease(u / 0.4) if sc == "zones" else 0
        chart(img, 1.0, (90, 480, 990, 1180), lvl=ease(u / 0.2) > 0.5 or sc == "zones", zones=z)
        if sc == "level": glow_text(img, tl(CFG["level"]), 420, int(110 * eback(u / 0.3)), WHITE, GOLD)
    elif sc == "cta":
        hero(img, W / 2, 760, 600, ang=4 * math.sin(tsec * 2), shine=(lt % 1.1) / 1.1)
        k = eback((lt - 0.2) / 0.4)
        glow_text(img, "TAKİPTE KAL", 420, int(130 * max(0.1, min(1.05, k))), GOLD, GOLD)
        text_c(ImageDraw.Draw(img), CFG.get("cta_sub", "Kritik seviyeler her gün burada"), 1080, F(FX, 50), WHITE)
        pulse = 1 + 0.06 * math.sin(tsec * 8)
        bw, bh = 420 * pulse, 110 * pulse; d = ImageDraw.Draw(img)
        d.rounded_rectangle([W / 2 - bw / 2, 1220 - bh / 2, W / 2 + bw / 2, 1220 + bh / 2], 55, fill=(254, 44, 85))
        text_c(d, "+ TAKİP ET", 1220, F(FB, int(56 * pulse)), WHITE)
    # brand tag
    d = ImageDraw.Draw(img); text_c(d, "@altinuzmancisi", 150, F(FX, 40), (255, 255, 255, 170))
    subtitle(img, tsec)
    # camera: slow push-in + shake on hits
    zoom = 1.0 + STYLE["zoom"] * u
    shake = 0
    for hit in [0.3] + [x["s0"] for x in segs if x["scene"] in ("up", "split")]:
        if 0 <= tsec - hit < 0.25: shake = 14 * (1 - (tsec - hit) / 0.25)
    rgb = img.convert("RGB")
    if zoom != 1 or shake:
        nw, nh = int(W * zoom), int(H * zoom); rgb = rgb.resize((nw, nh), Image.BILINEAR)
        ox = (nw - W) // 2 + int(random.uniform(-shake, shake)); oy = (nh - H) // 2 + int(random.uniform(-shake, shake))
        ox = max(0, min(nw - W, ox)); oy = max(0, min(nh - H, oy))
        rgb = rgb.crop((ox, oy, ox + W, oy + H))
    # transition flash at scene starts
    for x in segs[1:]:
        if 0 <= tsec - x["s0"] < 0.12:
            a = 1 - (tsec - x["s0"]) / 0.12
            if STYLE["trans"] == "flash": rgb = Image.blend(rgb, Image.new("RGB", (W, H), (255, 240, 200)), 0.35 * a)
            elif STYLE["trans"] == "dark": rgb = Image.blend(rgb, Image.new("RGB", (W, H), (0, 0, 0)), 0.6 * a)
    return rgb

if os.environ.get("PREVIEW"):
    for ts in [float(v) for v in os.environ["PREVIEW"].split(",")]:
        frame(ts).resize((360, 640)).save(f"{OUT}/prev_{ts:g}.png")
    sys.exit(0)
nf = int(TOTAL * FPS)
p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                      "-r", str(FPS), "-i", "-", "-i", f"{OUT}/_audio.wav", "-c:v", "libx264", "-preset", "veryfast",
                      "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
                      "-movflags", "+faststart", OUTFILE], stdin=subprocess.PIPE)
for i in range(nf):
    p.stdin.write(np.asarray(frame(i / FPS)).tobytes())
p.stdin.close(); p.wait()
print("done", OUTFILE, round(TOTAL,1))

"""ABD borsasi hisse tarayici (X/Merve gonderileri icin; Nasdaq videosunda da kullanilabilir).

  python3 tara.py bul --mod dun|bugun|hafta [--kesim HH:MM] [--min 10] [--haric A,B] [--ekle A,B] [--top 5]
      Yahoo aday listelerini (day_gainers, small_cap_gainers, most_actives) + --ekle sembollerini tarar,
      her biri icin dipten (once) zirveye (sonra) en buyuk yukselisi bulur, en iyileri JSON satirlari olarak yazar.
      dun   : bir onceki ABD islem gunu (piyasa oncesi + normal + piyasa sonrasi)
      bugun : bugunun verisi, Istanbul saatiyle --kesim'e kadar (varsayilan: simdi)
      hafta : bu haftanin tum verisi (hafta sonu / tatil icin)
  python3 tara.py grafik --sym SEM --mod ... [--kesim HH:MM] --out grafik.png
      1080x1080 koyu tema fiyat grafigi: dip/zirve isaretleri, aradaki alan, buyuk +% yazisi.
  python3 tara.py hesap TUTAR DIP ZIRVE
      sonuc = tutar x zirve/dip ; kar = sonuc - tutar (Python ile, yuvarlamasiz).
Saatler Istanbul saatidir. Rakamlar Yahoo Finance 1 dakikalik verisinden gelir; degistirilmez.
"""
import sys, json, argparse, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor

IST = dt.timezone(dt.timedelta(hours=3))
UA = {'User-Agent': 'Mozilla/5.0'}
SEANS = {'pre': 'piyasa öncesi', 'reg': 'normal seans', 'post': 'piyasa sonrası'}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()


def adaylar(ekle=()):
    s = []
    for scr in ('day_gainers', 'small_cap_gainers', 'most_actives'):
        try:
            d = json.loads(get(f"https://query2.finance.yahoo.com/v1/finance/screener/predefined/saved?scrIds={scr}&count=50"))
            s += [q['symbol'] for q in d['finance']['result'][0]['quotes']]
        except Exception as e:
            print(f"# {scr} alinamadi: {e}", file=sys.stderr)
    s += [x.strip().upper() for x in ekle if x.strip()]
    seen, out = set(), []
    for x in s:
        if x not in seen and '^' not in x and '=' not in x:
            seen.add(x); out.append(x)
    return out


def veri(sym):
    d = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1m&includePrePost=true"))['chart']['result'][0]
    m = d['meta']; off = m['currentTradingPeriod']['regular']['gmtoffset']
    q = d['indicators']['quote'][0]
    hi = q.get('high') or q['close']; lo = q.get('low') or q['close']; cl = q['close']
    bars = [(t, l, h, c) for t, l, h, c in zip(d['timestamp'], lo, hi, cl) if c and l and h]
    return m, off, bars


def et(t, off):
    return dt.datetime.fromtimestamp(t + off, dt.timezone.utc)


def seans(t, off):
    e = et(t, off); mm = e.hour * 60 + e.minute
    return 'pre' if mm < 570 else ('reg' if mm < 960 else 'post')


def pencere(bars, off, mod, kesim=None):
    days = {}
    for b in bars:
        days.setdefault(et(b[0], off).date(), []).append(b)
    if not days:
        return None, []
    bugun_et = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=off)
    bugun_et = bugun_et.date()
    has_reg = lambda L: any(seans(b[0], off) == 'reg' for b in L)
    if mod == 'dun':
        c = [k for k in sorted(days) if has_reg(days[k]) and k < bugun_et]
        if not c:
            return None, []
        return c[-1], days[c[-1]]
    if mod == 'bugun':
        if bugun_et not in days:
            return None, []
        L = days[bugun_et]
        if kesim:
            hh, mm = map(int, kesim.split(':'))
            now_ist = dt.datetime.now(IST)
            lim = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0).timestamp()
            L = [b for b in L if b[0] <= lim]
        return bugun_et, L
    if mod == 'hafta':
        son = max(days)
        pazartesi = son - dt.timedelta(days=son.weekday())
        L = [b for k in sorted(days) if k >= pazartesi for b in days[k]]
        return son, L
    raise SystemExit('mod: dun | bugun | hafta')


def yukselis(L):
    # dip once, zirve sonra: dip = 1 dk mumun en dusugu, zirve = en yuksegi
    best = (1.0, 0, 0); mi = 0
    for j in range(len(L)):
        if L[j][1] < L[mi][1]:
            mi = j
        r = L[j][2] / L[mi][1]
        if j > mi and r > best[0]:
            best = (r, mi, j)
    return best


def ist(t):
    return dt.datetime.fromtimestamp(t, IST).strftime('%Y-%m-%d %H:%M')


def analiz(sym, mod, kesim=None):
    m, off, bars = veri(sym)
    gun, L = pencere(bars, off, mod, kesim)
    if not L or len(L) < 2:
        return None
    r, i, j = yukselis(L)
    if j <= i:
        return None
    lo, hi = L[i], L[j]
    return dict(sym=sym, ad=m.get('longName') or m.get('shortName') or sym, gun=str(gun),
                dip=round(lo[1], 4), dip_ist=ist(lo[0]), dip_seans=SEANS[seans(lo[0], off)],
                zirve=round(hi[2], 4), zirve_ist=ist(hi[0]), zirve_seans=SEANS[seans(hi[0], off)],
                pct=round((r - 1) * 100, 1), dakika=int((hi[0] - lo[0]) / 60),
                son=round(L[-1][3], 4), onceki_kapanis=m.get('chartPreviousClose'))


def bul(a):
    syms = adaylar((a.ekle or '').split(','))
    haric = {x.strip().upper() for x in (a.haric or '').split(',') if x.strip()}
    syms = [s for s in syms if s not in haric]
    print(f"# {len(syms)} aday taraniyor (mod={a.mod})", file=sys.stderr)

    def f(s):
        try:
            return analiz(s, a.mod, a.kesim)
        except Exception:
            return None
    with ThreadPoolExecutor(8) as ex:
        res = [r for r in ex.map(f, syms) if r]
    ok = [r for r in res if r['pct'] >= a.min and r['dip'] >= 0.01 and r['dakika'] >= 5]
    ok.sort(key=lambda r: -r['pct'])
    print(f"# {len(res)} veri alindi, {len(ok)} uygun", file=sys.stderr)
    for r in ok[:a.top]:
        print(json.dumps(r, ensure_ascii=False))


def grafik(a):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    m, off, bars = veri(a.sym)
    gun, L = pencere(bars, off, a.mod, a.kesim)
    r, i, j = yukselis(L)
    X = [dt.datetime.fromtimestamp(b[0], IST).replace(tzinfo=None) for b in L]
    Y = [b[3] for b in L]
    lo, hi = L[i], L[j]
    pct = (r - 1) * 100
    bg = '#0d1117'
    fig = plt.figure(figsize=(10.8, 10.8), dpi=100, facecolor=bg)
    ax = fig.add_axes([0.09, 0.14, 0.86, 0.66], facecolor=bg)
    ax.vlines(X, [b[1] for b in L], [b[2] for b in L], color='#d0d7de', alpha=0.35, lw=0.9)
    ax.plot(X, Y, color='#d0d7de', lw=1.6)
    ax.fill_between(X[i:j + 1], [lo[1]] * (j - i + 1), Y[i:j + 1], color='#2ea043', alpha=0.28)
    ax.scatter([X[i]], [lo[1]], s=160, color='#2ea043', zorder=5, edgecolors='white')
    ax.scatter([X[j]], [hi[2]], s=160, color='#f85149', zorder=5, edgecolors='white')
    fp = lambda p: (f"{p:.4f}" if p < 1 else (f"{p:.3f}" if p < 10 else f"{p:.2f}")).replace('.', ',')
    ax.annotate(f"DİP {fp(lo[1])} $ • {X[i]:%H:%M}", (X[i], lo[1]), xytext=(12, -28), textcoords='offset points',
                color='#3fb950', fontsize=17, weight='bold')
    ax.annotate(f"ZİRVE {fp(hi[2])} $ • {X[j]:%H:%M}", (X[j], hi[2]), xytext=(-12, 14), textcoords='offset points',
                color='#ff7b72', fontsize=17, weight='bold', ha='right')
    for s in ax.spines.values():
        s.set_color('#30363d')
    ax.tick_params(colors='#8b949e', labelsize=12)
    ax.grid(color='#21262d', lw=0.8)
    import matplotlib.dates as md
    ax.xaxis.set_major_formatter(md.DateFormatter('%d.%m %H:%M' if a.mod == 'hafta' else '%H:%M'))
    fig.text(0.09, 0.93, f"${a.sym}", color='white', fontsize=40, weight='bold')
    fig.text(0.09, 0.875, f"{(m.get('shortName') or '')[:40]} • {gun}", color='#8b949e', fontsize=17)
    fig.text(0.95, 0.90, f"+%{pct:.1f}".replace('.', ','), color='#3fb950', fontsize=54, weight='bold', ha='right')
    fig.text(0.5, 0.04, "Kaynak: Yahoo Finance • Varsayımsal hesaplama, yatırım tavsiyesi değildir",
             color='#6e7681', fontsize=13, ha='center')
    fig.savefig(a.out, facecolor=bg)
    print(json.dumps(dict(out=a.out, sym=a.sym, gun=str(gun), dip=lo[1], zirve=hi[2], pct=round(pct, 1)), ensure_ascii=False))


def hesap(tutar, dip, zirve):
    sonuc = tutar * zirve / dip
    tl = lambda x: f"{x:,.0f}".replace(',', '.')
    print(json.dumps(dict(tutar=tutar, sonuc=round(sonuc, 2), kar=round(sonuc - tutar, 2),
                          sonuc_yazi=tl(sonuc) + " TL", kar_yazi=tl(sonuc - tutar) + " TL"), ensure_ascii=False))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'hesap':
        hesap(float(sys.argv[2]), float(sys.argv[3].replace(',', '.')), float(sys.argv[4].replace(',', '.')))
        sys.exit()
    p = argparse.ArgumentParser()
    p.add_argument('komut', choices=['bul', 'grafik'])
    p.add_argument('--mod', default='dun', choices=['dun', 'bugun', 'hafta'])
    p.add_argument('--kesim')
    p.add_argument('--min', type=float, default=10)
    p.add_argument('--haric')
    p.add_argument('--ekle')
    p.add_argument('--top', type=int, default=5)
    p.add_argument('--sym')
    p.add_argument('--out', default='grafik.png')
    a = p.parse_args()
    bul(a) if a.komut == 'bul' else grafik(a)

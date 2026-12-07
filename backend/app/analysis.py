"""Kumpulan analisis per saham. Tambah analisis baru: tulis fungsi f(hist) lalu daftarkan di REGISTRY."""
import contextvars
import numpy as np
from scipy import stats

def merged_history(auto, manual):
    """Riwayat laba bersih {tahun: rupiah}. Data manual/CSV menimpa data yfinance per tahun."""
    h = {**((auto or {}).get("ni_history") or {}), **((manual or {}).get("ni_history") or {})}
    return {int(k): float(v) for k, v in h.items() if v is not None}

_SYM = contextvars.ContextVar("sym", default="Rp")
def _num(x, d=1): return f"{x:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")
def _pct(x, d=1): return f"{_num(x * 100, d)}%"
def _rp(v):
    a, s, y = abs(v), "-" if v < 0 else "", _SYM.get()
    if a >= 1e12: return f"{s}{y}{_num(a / 1e12)} triliun"
    if a >= 1e9: return f"{s}{y}{_num(a / 1e9, 0)} miliar"
    if a >= 1e6: return f"{s}{y}{_num(a / 1e6, 0)} juta"
    return f"{s}{y}{_num(a, 0)}"


def regression(hist):
    """Y_t = b0 + b1*t + e, dengan Y = laba bersih, t = tahun ke-n."""
    years = sorted(hist)[-10:]
    n = len(years)
    if n < 3:
        return {"ok": False, "message": f"Baru ada {n} tahun data laba. Minimal 3 tahun (disarankan 8-10). Unggah riwayat laba lewat CSV."}
    y = np.array([hist[k] for k in years]); x = np.array(years, float) - years[0]
    r = stats.linregress(x, y)
    fit = r.intercept + r.slope * x; resid = y - fit
    s = float(np.sqrt((resid ** 2).sum() / (n - 2)))
    z = resid / s if s > 0 else np.zeros(n)
    mean, r2, p = float(y.mean()), float(r.rvalue ** 2), float(r.pvalue)
    tc = stats.t.ppf(0.975, n - 2)
    lo, hi = r.slope - tc * r.stderr, r.slope + tc * r.stderr
    g = float(r.slope / abs(mean)) if mean else 0.0
    cv = s / abs(mean) if mean else 0.0
    cagr = float(np.exp(stats.linregress(x, np.log(y)).slope) - 1) if (y > 0).all() else None
    losses = [years[i] for i in range(n) if y[i] < 0]
    outl = [i for i in range(n) if abs(z[i]) >= 1.5]

    notes = []
    if n < 8: notes.append(f"Data hanya {n} tahun. Hasil regresi dengan data sesedikit ini kurang andal, idealnya 8-10 tahun.")
    if years[-1] - years[0] + 1 != n: notes.append("Ada tahun yang bolong di data, jarak antar tahun tetap dihitung berdasarkan tahun sebenarnya.")
    notes.append("Laba bersih bisa terdistorsi kejadian sekali-jalan (penjualan aset, pandemi, perubahan akuntansi). Cek laporan keuangan untuk tahun yang menyimpang.")

    pos = r.slope > 0
    if pos and p < 0.05: a1 = ("good", "Ya, ada tren naik yang meyakinkan", f"Garis tren naik dan signifikan secara statistik (p = {_num(p, 3)}). Peluang pola ini hanya kebetulan kecil.")
    elif pos: a1 = ("warn", "Condong naik, tapi belum meyakinkan", f"Garis tren naik, tetapi p = {_num(p, 3)} (di atas 0,05). Naik-turun laba terlalu besar atau datanya terlalu sedikit untuk memastikan ini tren sungguhan.")
    else: a1 = ("bad", "Tidak ada tren naik", f"Garis tren datar atau menurun (p = {_num(p, 3)}). Laba tidak menunjukkan pertumbuhan yang konsisten.")

    cross = " Rentang ini mencakup nol, jadi kenaikannya bisa saja nol." if lo <= 0 <= hi else ""
    t2 = "good" if (pos and g >= 0.05) else ("warn" if pos else "bad")
    h2 = f"Laba {'bertambah' if pos else 'berkurang'} sekitar {_rp(abs(r.slope))} per tahun"
    d2 = (f"Itu setara {_pct(abs(g))} per tahun dari rata-rata laba ({_rp(mean)}). Dengan keyakinan 95%, perubahannya berkisar {_rp(lo)} sampai {_rp(hi)} per tahun.{cross}"
          + (f" Dengan hitungan pertumbuhan majemuk (log-linear): {_pct(cagr)} per tahun." if cagr is not None else ""))

    cat = "sangat stabil" if cv < 0.10 else ("cukup stabil" if cv < 0.25 else "berfluktuasi")
    t3 = "good" if (r2 >= 0.8 and cv < 0.15) else ("warn" if r2 >= 0.5 else "bad")
    h3 = f"Pertumbuhan {cat}"
    d3 = (f"R² = {_num(r2, 2)}: sekitar {_pct(r2, 0)} naik-turunnya laba bisa dijelaskan oleh tren waktu, sisanya oleh faktor lain. "
          f"Simpangan laba dari garis tren rata-rata {_pct(cv)} dari rata-rata laba.")

    if outl:
        det = "; ".join(f"{years[i]}: laba {_rp(y[i])}, perkiraan tren {_rp(fit[i])} ({'lebih tinggi' if resid[i] > 0 else 'lebih rendah'} {_pct(abs(resid[i]) / abs(fit[i]) if fit[i] else 0, 0)})" for i in outl)
        a4 = ("warn", f"{len(outl)} tahun menyimpang jauh dari tren", det + ". Cari tahu penyebabnya di laporan keuangan atau berita tahun tersebut.")
    else: a4 = ("good", "Tidak ada tahun yang menyimpang jauh", "Semua tahun berada dalam jangkauan wajar di sekitar garis tren.")
    if losses: a4 = ("bad", a4[1], a4[2] + f" Perusahaan rugi pada {', '.join(map(str, losses))}.")

    if not pos: verdict = ("Tidak konsisten naik", "bad")
    elif p < 0.05 and r2 >= 0.6 and not losses: verdict = ("Laba konsisten naik", "good")
    elif p < 0.05: verdict = ("Naik, tetapi berfluktuasi", "warn")
    else: verdict = ("Belum terbukti konsisten", "warn")
    if n < 5: verdict = ("Data terlalu sedikit", "warn")

    return {"ok": True, "verdict": {"label": verdict[0], "tone": verdict[1]},
            "answers": [{"q": q, "tone": a[0], "headline": a[1], "detail": a[2]} for q, a in zip(
                ["Apakah laba punya tren positif?", "Seberapa besar pertumbuhan labanya?", "Seberapa stabil pertumbuhannya?", "Adakah tahun yang menyimpang jauh dari tren?"],
                [a1, (t2, h2, d2), (t3, h3, d3), a4])],
            "stats": {"b0": float(r.intercept), "b1": float(r.slope), "r2": r2, "p": p, "n": n, "s": s, "growth_pct": g, "cv": cv},
            "series": [{"year": years[i], "actual": float(y[i]), "fit": float(fit[i]), "z": float(z[i]), "outlier": i in outl} for i in range(n)],
            "notes": notes}

# ---------- Beneish M-Score ----------
B_COEF = {"DSRI": .920, "GMI": .528, "AQI": .404, "SGI": .892, "DEPI": .115, "SGAI": -.172, "LVGI": -.327, "TATA": 4.679}
B_INTERCEPT = -4.84
# nama, penjelasan sederhana, ambang waspada kasar (None = tidak diberi bendera)
B_INFO = {
    "DSRI": ("Piutang vs penjualan", "Di atas 1: piutang tumbuh lebih cepat dari penjualan. Bisa tanda penjualan dikejar lewat kredit longgar atau pendapatan diakui terlalu dini.", 1.3),
    "GMI": ("Margin kotor", "Di atas 1: margin kotor memburuk dibanding tahun lalu, menambah tekanan untuk mempercantik angka.", 1.2),
    "AQI": ("Kualitas aset", "Di atas 1: porsi aset di luar aset lancar dan aset tetap membesar, misalnya biaya yang dikapitalisasi.", 1.25),
    "SGI": ("Pertumbuhan penjualan", "Di atas 1: penjualan tumbuh. Pertumbuhan sangat cepat memberi tekanan menjaga angka tetap bagus, tapi juga wajar untuk perusahaan yang sedang ekspansi.", 1.5),
    "DEPI": ("Laju depresiasi", "Di atas 1: depresiasi melambat, yang membuat laba terlihat lebih besar.", 1.1),
    "SGAI": ("Beban penjualan dan umum", "Di atas 1: beban SG&A naik lebih cepat dari penjualan (efisiensi turun). Tidak diberi bendera karena arah pengaruhnya terbalik.", None),
    "LVGI": ("Leverage", "Di atas 1: utang terhadap aset naik, mendorong motif menjaga angka.", 1.1),
    "TATA": ("Akrual terhadap aset", "Makin positif: laba lebih banyak berasal dari akuntansi (akrual) dibanding kas nyata. Ini salah satu sinyal terkuat.", 0.03),
}
FINANCIAL = {"bank", "insurance"}

def merged_fin(auto, manual):
    """Data laporan keuangan per tahun {tahun: {field: nilai}}; manual menimpa yfinance."""
    out = {}
    for src in ((auto or {}).get("fin_history") or {}, (manual or {}).get("fin_history") or {}):
        for y, d in src.items():
            out.setdefault(int(y), {}).update({k: v for k, v in d.items() if v is not None})
    return out

def _r(x, y): return x / y if (x is not None and y) else None
def _sub(a, b): return None if a is None or b is None else a - b
def _add(*xs): return None if any(x is None for x in xs) else sum(xs)

def _metrics(d):
    rev, ta, ppe, dep = d.get("revenue"), d.get("total_assets"), d.get("ppe"), d.get("depreciation")
    soft = _r(_add(d.get("current_assets"), ppe), ta)
    return {"rec_sales": _r(d.get("receivables"), rev), "gm": _r(_sub(rev, d.get("cogs")), rev),
            "aq": None if soft is None else 1 - soft, "dep_rate": _r(dep, _add(dep, ppe)),
            "sga_sales": _r(d.get("sga"), rev), "lev": _r(_add(d.get("current_liabilities"), d.get("lt_debt") or 0), ta)}

def _vars(c, p):
    mc, mp = _metrics(c), _metrics(p)
    return {"DSRI": _r(mc["rec_sales"], mp["rec_sales"]), "GMI": _r(mp["gm"], mc["gm"]), "AQI": _r(mc["aq"], mp["aq"]),
            "SGI": _r(c.get("revenue"), p.get("revenue")), "DEPI": _r(mp["dep_rate"], mc["dep_rate"]),
            "SGAI": _r(mc["sga_sales"], mp["sga_sales"]), "LVGI": _r(mc["lev"], mp["lev"]),
            "TATA": _r(_sub(c.get("ni_cont"), c.get("cfo")), c.get("total_assets"))}

def _mscore(v):
    miss = [k for k, x in v.items() if x is None]
    if len(miss) > 2: return None, miss
    m = B_INTERCEPT + sum(B_COEF[k] * (v[k] if v[k] is not None else (0.0 if k == "TATA" else 1.0)) for k in B_COEF)
    return float(m), miss

def _extra(c, p):
    out = []
    rc, rp, sc, sp = c.get("receivables"), p.get("receivables"), c.get("revenue"), p.get("revenue")
    if None not in (rc, rp, sc, sp) and rp > 0 and sp > 0:
        rg, sg = rc / rp - 1, sc / sp - 1
        out.append({"name": "Piutang vs pendapatan", "flag": rg > sg + 0.10 and rg > 0.10,
                    "detail": f"Piutang {'naik' if rg >= 0 else 'turun'} {_pct(abs(rg))}, pendapatan {'naik' if sg >= 0 else 'turun'} {_pct(abs(sg))}."})
    ni, cfo, nip, cfop = c.get("ni_cont"), c.get("cfo"), p.get("ni_cont"), p.get("cfo")
    if ni and cfo is not None and ni > 0:
        out.append({"name": "Arus kas operasi vs laba", "flag": cfo / ni < 0.8,
                    "detail": f"Arus kas operasi = {_pct(cfo / ni, 0)} dari laba bersih. Idealnya mendekati atau di atas 100% dalam jangka panjang."})
    if None not in (ni, cfo, nip, cfop):
        out.append({"name": "Arah laba vs arus kas", "flag": ni > nip and cfo < cfop,
                    "detail": "Laba naik tetapi arus kas operasi turun." if ni > nip and cfo < cfop else "Laba dan arus kas operasi bergerak searah atau tidak berlawanan."})
    return out

def beneish(ctx):
    """Beneish M-Score 8 variabel (1999)."""
    sector = ctx.get("sector")
    if sector in FINANCIAL:
        return {"ok": False, "message": "M-Score tidak berlaku untuk bank dan lembaga keuangan, karena tidak punya HPP, piutang usaha, dan SG&A seperti perusahaan non-keuangan."}
    fin = ctx.get("fin") or {}
    res = []
    for y in sorted(fin):
        if y - 1 in fin:
            v = _vars(fin[y], fin[y - 1]); m, miss = _mscore(v)
            if m is not None: res.append((y, m, v, miss))
    if not res:
        return {"ok": False, "message": "Data laporan keuangan belum cukup (butuh piutang, HPP, aset lancar, aset tetap, total aset, depresiasi, SG&A, liabilitas, dan arus kas untuk 2 tahun berturut-turut). Isi manual lewat fin_history."}
    res = res[-3:]
    y, m, v, miss = res[-1]
    lvl = "high" if m > -1.78 else ("watch" if m > -2.22 else "low")
    verdict = {"high": ("Risiko manipulasi tinggi", "bad"), "watch": ("Perlu diwaspadai", "warn"), "low": ("Risiko rendah", "good")}[lvl]
    variables = []
    for k, (name, expl, th) in B_INFO.items():
        x = v[k]
        variables.append({"key": k, "name": name, "value": x, "flag": bool(th is not None and x is not None and x > th), "explain": expl})
    notes = ["Model dibuat dari perusahaan manufaktur AS tahun 1982-1992. Skor tinggi bukan bukti penipuan, hanya alasan untuk membaca catatan laporan keuangan lebih teliti.",
             "Sering salah menandai perusahaan yang sedang ekspansi cepat (SGI tinggi) atau bisnis siklikal."]
    if miss: notes.append(f"Variabel {', '.join(miss)} tidak bisa dihitung dari data yang ada, jadi diberi nilai netral.")
    if sector == "conglomerate": notes.append("Grup konglomerasi seperti ASII memiliki anak usaha keuangan, sehingga angka konsolidasinya kurang cocok untuk model ini.")
    return {"ok": True, "year": y, "score": m, "level": lvl, "verdict": {"label": verdict[0], "tone": verdict[1]},
            "history": [{"year": a, "score": b} for a, b, _, _ in res], "variables": variables,
            "extra": _extra(fin[y], fin[y - 1]), "notes": notes}

# ---------- Piotroski F-Score ----------
P_INFO = {
    "roa": ("ROA positif", "Perusahaan menghasilkan laba dari asetnya."),
    "cfo": ("Arus kas operasi positif", "Bisnis menghasilkan kas nyata dari operasinya."),
    "droa": ("ROA meningkat", "Efisiensi aset membaik dibanding tahun lalu."),
    "accrual": ("Arus kas operasi > laba bersih", "Laba didukung kas, bukan hanya angka akuntansi. Ini sinyal kualitas laba."),
    "debt": ("Utang jangka panjang menurun", "Beban utang jangka panjang terhadap aset berkurang atau tetap nol."),
    "current": ("Current ratio meningkat", "Kemampuan membayar kewajiban jangka pendek membaik."),
    "shares": ("Tidak ada penerbitan saham baru", "Pemegang saham tidak terdilusi."),
    "gm": ("Margin kotor meningkat", "Profitabilitas per penjualan membaik."),
    "turnover": ("Perputaran aset meningkat", "Aset dipakai lebih produktif untuk menghasilkan penjualan."),
}
P_GROUPS = [("Profitabilitas", ["roa", "cfo", "droa", "accrual"]),
            ("Leverage, likuiditas, dan pendanaan", ["debt", "current", "shares"]),
            ("Efisiensi operasional", ["gm", "turnover"])]

def _cmp(a, b, label, fmt):
    if a is None or b is None: return None, "data kosong"
    return a > b, f"{label} {fmt(a)} (tahun lalu {fmt(b)})"

def _p_criteria(c, p):
    roa = lambda d: _r(d.get("ni_cont"), d.get("total_assets"))
    cur = lambda d: _r(d.get("current_assets"), d.get("current_liabilities"))
    gm = lambda d: _r(_sub(d.get("revenue"), d.get("cogs")), d.get("revenue"))
    turn = lambda d: _r(d.get("revenue"), d.get("total_assets"))
    ltd = lambda d: _r(d.get("lt_debt"), d.get("total_assets"))
    out = {}
    a = roa(c)
    out["roa"] = (None, "data kosong") if a is None else (a > 0, f"ROA {_pct(a)}")
    cfo, ni = c.get("cfo"), c.get("ni_cont")
    out["cfo"] = (None, "data kosong") if cfo is None else (cfo > 0, "Arus kas operasi positif" if cfo > 0 else "Arus kas operasi negatif")
    out["droa"] = _cmp(a, roa(p), "ROA", _pct)
    out["accrual"] = (None, "data kosong") if cfo is None or ni is None else (cfo > ni, "Arus kas operasi lebih besar dari laba bersih" if cfo > ni else "Arus kas operasi lebih kecil dari laba bersih")
    d1, d0 = ltd(c), ltd(p)
    out["debt"] = (None, "data kosong") if d1 is None or d0 is None else (d1 < d0 or (d1 == 0 and d0 == 0), f"Utang jangka panjang/aset {_pct(d1)} (tahun lalu {_pct(d0)})")
    out["current"] = _cmp(cur(c), cur(p), "Current ratio", lambda x: _num(x, 2))
    s1, s0 = c.get("shares"), p.get("shares")
    out["shares"] = (None, "data kosong") if not s1 or not s0 else (s1 <= s0 * 1.005, f"Jumlah saham beredar {'bertambah' if s1 > s0 * 1.005 else 'tidak bertambah'} ({_pct(s1 / s0 - 1)})")
    out["gm"] = _cmp(gm(c), gm(p), "Margin kotor", _pct)
    out["turnover"] = _cmp(turn(c), turn(p), "Perputaran aset", lambda x: _num(x, 2) + "x")
    return out

def piotroski(ctx):
    """Piotroski F-Score (2000), 9 kriteria. Memakai total aset akhir tahun (aslinya awal tahun)."""
    sector = ctx.get("sector")
    if sector in FINANCIAL:
        return {"ok": False, "message": "F-Score tidak berlaku untuk bank dan lembaga keuangan, karena margin kotor, current ratio, dan perputaran aset tidak bermakna untuk mereka."}
    fin = ctx.get("fin") or {}
    res = []
    for y in sorted(fin):
        if y - 1 in fin:
            cr = _p_criteria(fin[y], fin[y - 1])
            vals = [v[0] for v in cr.values() if v[0] is not None]
            if len(vals) >= 6: res.append((y, cr, sum(vals), len(vals)))
    if not res:
        return {"ok": False, "message": "Data belum cukup: butuh minimal 6 dari 9 kriteria bisa dihitung, dari laporan keuangan 2 tahun berturut-turut. Isi manual lewat fin_history (termasuk field shares)."}
    res = res[-3:]
    y, cr, score, n = res[-1]
    s = round(score / n * 9)
    label, tone = (("Fundamental relatif lemah", "bad") if s <= 2 else ("Perlu perhatian", "warn") if s <= 4
                   else ("Cukup baik", "good") if s <= 6 else ("Fundamental relatif kuat", "good"))
    groups = [{"name": g, "items": [{"key": k, "name": P_INFO[k][0], "explain": P_INFO[k][1], "ok": cr[k][0], "detail": cr[k][1]} for k in ks]} for g, ks in P_GROUPS]
    notes = ["F-Score awalnya dirancang untuk memisahkan perusahaan kuat dan lemah di antara saham value (harga murah terhadap nilai buku). Ini bukan penentu nilai intrinsik dan bukan jaminan keuntungan.",
             "Skor ini hanya melihat perubahan dibanding tahun lalu. Perusahaan sangat bagus yang labanya sudah di puncak bisa kehilangan poin karena tidak ada lagi yang 'meningkat'."]
    if n < 9: notes.append(f"Hanya {n} dari 9 kriteria yang datanya tersedia. Skor {score} dari {n} dikonversi ke skala 9 (menjadi {s}).")
    if sector == "conglomerate": notes.append("Grup konglomerasi seperti ASII punya anak usaha keuangan, sehingga angka konsolidasinya kurang cocok untuk model ini.")
    return {"ok": True, "year": y, "score": score, "computed": n, "scaled": s, "verdict": {"label": label, "tone": tone},
            "groups": groups, "history": [{"year": a, "score": b, "computed": d} for a, _, b, d in res], "notes": notes}

# ---------- DCF (Discounted Cash Flow) ----------
def _dcf_value(fcf0, g0, r, tg, n=10):
    """V0 = sum FCF_t/(1+r)^t + nilai terminal. Pertumbuhan menurun linear dari g0 (tahun 1) ke tg (tahun n)."""
    tg = min(tg, r - 0.03)
    rows, pv, f = [], 0.0, fcf0
    for t in range(1, n + 1):
        g = g0 + (tg - g0) * (t - 1) / (n - 1)
        f *= 1 + g
        d = f / (1 + r) ** t
        pv += d
        rows.append({"t": t, "growth": g, "fcf": f, "pv": d})
    tv_pv = f * (1 + tg) / (r - tg) / (1 + r) ** n
    return {"rows": rows, "pv_fcf": pv, "pv_tv": tv_pv, "ev": pv + tv_pv}

def dcf_analysis(ctx):
    if ctx.get("sector") in FINANCIAL:
        return {"ok": False, "message": "DCF arus kas bebas tidak cocok untuk bank, karena arus kas bank bercampur dengan aktivitas pendanaan. Untuk bank gunakan DDM atau justified PBV di dashboard."}
    fin, fund, price = ctx.get("fin") or {}, ctx.get("fund") or {}, ctx.get("price")
    
    cur = fund.get("currency")
    if cur and ctx.get("currency") and cur != ctx["currency"]:
        return {"ok": False, "message": f"Laporan keuangan perusahaan ini dalam {cur}, sedangkan harga dalam {ctx['currency']}, sehingga nilai per saham tidak bisa dibandingkan tanpa konversi kurs."}

    a = ctx.get("assumptions") or {"ke": 0.12, "g": 0.05, "terminal_g": 0.04}
    hist = [{"year": y, "cfo": fin[y]["cfo"], "capex": abs(fin[y]["capex"]), "fcf": fin[y]["cfo"] - abs(fin[y]["capex"])}
            for y in sorted(fin) if fin[y].get("cfo") is not None and fin[y].get("capex") is not None]
    manual_base = fund.get("fcf_base")
    recent = hist[-3:]
    if manual_base is not None: fcf0, src_txt = float(manual_base), "nilai manual (fcf_base)"
    elif recent: fcf0, src_txt = sum(h["fcf"] for h in recent) / len(recent), f"rata-rata {len(recent)} tahun terakhir"
    else: return {"ok": False, "message": "Data arus kas operasi dan belanja modal (capex) belum tersedia. Isi lewat fin_history (field cfo dan capex) atau fcf_base."}
    if fcf0 <= 0:
        return {"ok": False, "message": f"Arus kas bebas dasar negatif ({_rp(fcf0)}), jadi DCF tidak bisa dipakai apa adanya. Ini umum pada perusahaan yang sedang ekspansi besar. Kalau Anda yakin FCF normalnya positif, isi perkiraannya lewat fcf_base.",
                "history": hist}
    shares = fund.get("shares")
    if not shares: return {"ok": False, "message": "Jumlah saham beredar belum tersedia."}
    net_debt = float((fund.get("debt") or 0) - (fund.get("cash") or 0))
    r0, tg0 = float(a["ke"]), float(a.get("terminal_g", 0.04))
    cagr = fund.get("eps_cagr")
    g_start = float(min(max(cagr, 0), 0.10)) if cagr is not None else float(min(a["g"], 0.10))
    scen = {"bear": (r0 + .01, max(g_start - .03, 0.0), tg0 - .01), "base": (r0, g_start, tg0), "bull": (r0 - .01, g_start + .03, tg0 + .005)}
    out = {}
    for k, (r, g0, tg) in scen.items():
        d = _dcf_value(fcf0, g0, r, tg); eq = d["ev"] - net_debt; ps = eq / shares
        out[k] = {"r": r, "g0": g0, "tg": min(tg, r - 0.03), "ev": d["ev"], "equity": eq, "per_share": ps,
                  "tv_share": d["pv_tv"] / d["ev"], "mos": (ps - price) / ps if price and ps > 0 else None}
        if k == "base": out[k]["rows"] = d["rows"]
    rs = [r0 + x for x in (-.02, -.01, 0, .01, .02)]
    tgs = [tg0 + x for x in (-.01, -.005, 0, .005, .01)]
    grid = {"r": rs, "tg": tgs, "values": [[None if r - t < 0.03 else (_dcf_value(fcf0, g_start, r, t)["ev"] - net_debt) / shares for t in tgs] for r in rs]}

    b = out["base"]
    if not price: verdict = ("Harga pasar belum tersedia", "warn")
    elif b["per_share"] <= 0: verdict = ("Nilai intrinsik tidak positif", "bad")
    elif price < out["bear"]["per_share"]: verdict = ("Harga di bawah semua skenario", "good")
    elif price < b["per_share"]: verdict = ("Harga di bawah nilai intrinsik base", "good")
    elif price <= out["bull"]["per_share"]: verdict = ("Harga di atas base, masih dalam rentang", "warn")
    else: verdict = ("Harga di atas semua skenario", "bad")
    summary = [f"Arus kas bebas dasar {_rp(fcf0)} per tahun ({src_txt}), tumbuh dari {_pct(g_start)} dan menurun bertahap ke {_pct(b['tg'])} pada tahun ke-10, didiskonto {_pct(r0)} per tahun.",
               f"Nilai intrinsik skenario base Rp{_num(b['per_share'], 0)} per saham (bear Rp{_num(out['bear']['per_share'], 0)}, bull Rp{_num(out['bull']['per_share'], 0)})."
               + (f" Harga pasar Rp{_num(price, 0)}, selisih {_pct(abs(b['mos']))} {'di bawah' if b['mos'] > 0 else 'di atas'} nilai base." if b["mos"] is not None else "")]
    notes = ["Rumus dasar V0 = jumlah FCF_t/(1+r)^t hanya menghitung tahun yang diproyeksikan. Di sini ditambah nilai terminal (pertumbuhan stabil setelah tahun ke-10), karena bisnis dianggap terus berjalan.",
             f"FCF = arus kas operasi dikurangi belanja modal (capex). Dasar proyeksi memakai {src_txt} agar tidak bergantung pada satu tahun ekstrem.",
             "Discount rate memakai biaya ekuitas dari config (ke), bukan WACC. Arus kas operasi sudah setelah bunga, lalu utang bersih dikurangkan lagi, sehingga hasilnya cenderung sedikit konservatif.",
             "Capex dihitung penuh (tidak dipisah antara pemeliharaan dan ekspansi), sehingga perusahaan yang sedang ekspansi bisa terlihat lebih mahal dari sebenarnya.",
             "Nilai per saham dihitung dalam rupiah penuh. Kalau Anda mengisi fin_history manual, pakai satuan yang sama dengan jumlah saham."]
    if b["tv_share"] > 0.75: notes.insert(0, f"Sekitar {_pct(b['tv_share'], 0)} nilai berasal dari nilai terminal. Hasil sangat sensitif terhadap discount rate dan pertumbuhan jangka panjang, lihat tabel sensitivitas.")
    if cagr is None: notes.append("Pertumbuhan awal diambil dari asumsi umum karena riwayat laba belum cukup untuk menghitung tren.")
    return {"ok": True, "verdict": {"label": verdict[0], "tone": verdict[1]}, "price": price, "fcf0": fcf0, "fcf_source": src_txt,
            "history": hist, "net_debt": net_debt, "shares": float(shares), "scenarios": out, "grid": grid, "summary": summary, "notes": notes}

REGISTRY = {"regression": lambda c: regression(c["ni"]), "beneish": beneish, "piotroski": piotroski, "dcf": dcf_analysis}

def run_all(ctx):
    _SYM.set(ctx.get("symbol") or "Rp")
    return {k: fn(ctx) for k, fn in REGISTRY.items()}
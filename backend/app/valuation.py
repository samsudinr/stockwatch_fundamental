import math

def _pos(x): return x is not None and x > 0

def ddm(d, ke, g):
    dps = d.get("dps_avg3") or d.get("dps_last")
    if not _pos(dps): return None
    g = min(g, ke - 0.03)
    return dps * (1 + g) / (ke - g)

def pbv_justified(d, ke, g):
    roe, bvps = d.get("roe_avg"), d.get("bvps")
    if not (_pos(roe) and _pos(bvps)): return None
    g = min(g, ke - 0.03)
    return max((min(roe, 0.30) - g) / (ke - g), 0) * bvps

def per_reversion(d, ke, g):
    e, p = d.get("eps"), d.get("per_avg")
    return e * p if _pos(e) and _pos(p) else None

def pbv_reversion(d, ke, g):
    b, p = d.get("bvps"), d.get("pbv_avg")
    return b * p if _pos(b) and _pos(p) else None

def graham(d, ke, g):
    e, b = d.get("eps"), d.get("bvps")
    return math.sqrt(22.5 * e * b) if _pos(e) and _pos(b) else None

def dcf(d, ke, g, years=10, tg=0.04):
    """DCF dari owner earnings = laba + D&A - capex (capex penuh = asumsi konservatif)."""
    ni, sh = d.get("ni_last"), d.get("shares")
    if ni is None or not _pos(sh): return None
    oe = ni + (d.get("da") or 0) - abs(d.get("capex") or 0)
    if oe <= 0: return None
    tg = min(tg, ke - 0.03)
    growth = min(max(d.get("eps_cagr") or 0, 0), g)
    pv = 0
    for t in range(1, years + 1):
        oe *= 1 + growth
        pv += oe / (1 + ke) ** t
    pv += oe * (1 + tg) / (ke - tg) / (1 + ke) ** years
    pv -= max((d.get("debt") or 0) - (d.get("cash") or 0), 0)
    return pv / sh if pv > 0 else None

MODELS = dict(ddm=ddm, pbv_justified=pbv_justified, per_reversion=per_reversion,
              pbv_reversion=pbv_reversion, graham=graham, dcf=dcf)
PARAM_MODELS = {"ddm", "pbv_justified", "dcf"}   # model yang bergantung pada ke & g
SCENARIOS = {"bear": (0.01, -0.015, 0.9), "base": (0, 0, 1.0), "bull": (-0.01, 0.015, 1.1)}

def fair_range(d, models, a):
    res, base_models = {}, {}
    for name, (dk, dg, mult) in SCENARIOS.items():
        vals = {}
        for m in models:
            v = MODELS[m](d, a["ke"] + dk, a["g"] + dg)
            if v and v > 0:
                vals[m] = v * (1 if m in PARAM_MODELS else mult)
        res[name] = sum(vals.values()) / len(vals) if vals else None
        if name == "base": base_models = vals
    if res["base"] is None: return None
    res["models"] = {m: round(v) for m, v in base_models.items()}
    return res

def buffett_checks(d, sector):
    chk = []
    def add(name, val, ok_fn, fmt):
        ok = val is not None and ok_fn(val)
        chk.append({"name": name, "ok": bool(ok), "detail": fmt(val) if val is not None else "data kosong"})
    add("ROE rata-rata > 15%", d.get("roe_avg"), lambda v: v > 0.15, lambda v: f"{v:.1%}")
    ns = d.get("ni_series")
    add("Laba positif tiap tahun", None if not ns else min(x or 0 for x in ns), lambda v: v > 0, lambda v: "ya" if v > 0 else "ada tahun rugi")
    add("Laba tumbuh (CAGR > 0)", d.get("eps_cagr"), lambda v: v > 0, lambda v: f"{v:.1%}/thn")
    if sector != "bank":
        ni = d.get("ni_last")
        nd = (d.get("debt") or 0) - (d.get("cash") or 0)
        yrs = nd / ni if ni and ni > 0 else None
        add("Utang bersih < 4 tahun laba", yrs, lambda v: v < 4, lambda v: f"{max(v,0):.1f} tahun")
    mc, ret = d.get("mcap_change"), d.get("retained")
    add("Tes retained earnings", None if mc is None or ret is None else mc - ret, lambda v: v >= 0,
        lambda v: "nilai pasar naik >= laba ditahan" if v >= 0 else "nilai pasar naik < laba ditahan")
    n_ok = sum(c["ok"] for c in chk)
    return {"checks": chk, "passed": n_ok, "total": len(chk), "ratio": n_ok / len(chk)}

def decide(price, fair, quality, flags, th):
    if flags: return "DATA_CHECK", None
    if not price or not fair or not fair.get("base"): return "NA", None
    mos = (fair["base"] - price) / fair["base"]
    if mos <= th["expensive"]: return "EXPENSIVE", mos
    if mos < th["buy"]: return "HOLD", mos
    if quality["ratio"] < th["min_quality"]: return "VALUE_TRAP", mos
    return ("STRONG_BUY" if mos >= th["strong_buy"] else "BUY"), mos

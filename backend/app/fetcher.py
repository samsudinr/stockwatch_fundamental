"""Adapter sumber data. Ganti isi file ini jika pindah dari yfinance ke API lain."""
import math
from datetime import datetime
import pandas as pd
import yfinance as yf

def f(x):
    try:
        x = float(x)
        return None if math.isnan(x) or math.isinf(x) else x
    except (TypeError, ValueError):
        return None

def _row(df, names):
    if df is None or df.empty:
        return None
    for n in names:
        if n in df.index:
            s = df.loc[n].dropna().sort_index()
            if len(s):
                return s.astype(float)
    return None

def _row_like(df, *words):
    """Cari baris yang namanya memuat semua kata (tidak peka huruf besar/kecil)."""
    if df is None or df.empty: return None
    for n in df.index:
        if all(w in str(n).lower() for w in words):
            s = df.loc[n].dropna().sort_index()
            if len(s): return s.astype(float)
    return None

def _first(*cands):
    return next((c for c in cands if c is not None), None)

def price(ticker):
    fi = yf.Ticker(ticker).fast_info
    return {"price": f(getattr(fi, "last_price", None)), "prev_close": f(getattr(fi, "previous_close", None))}

def history(ticker, period="10y"):
    c = yf.Ticker(ticker).history(period=period, auto_adjust=False)["Close"].dropna()
    if c.index.tz is not None:
        c.index = c.index.tz_localize(None)
    return c

def fundamentals(ticker, source="yfinance"):
    t = yf.Ticker(ticker)
    flags, out = [], {}
    try:
        info = t.info or {}
    except Exception:
        info = {}
    ni = _row(t.financials, ["Net Income", "Net Income Common Stockholders"])
    eq = _row(t.balance_sheet, ["Stockholders Equity", "Common Stock Equity"])
    shares = f(info.get("sharesOutstanding"))
    out["flags"] = flags
    if shares is None or ni is None or eq is None:
        flags.append("Data dasar (laba, ekuitas, jumlah saham) tidak lengkap")
        return out
    debt = _row(t.balance_sheet, ["Total Debt"])
    cash = _row(t.balance_sheet, ["Cash And Cash Equivalents"])
    cfo = _row(t.cashflow, ["Operating Cash Flow"])
    capex = _row(t.cashflow, ["Capital Expenditure"])
    da = _row(t.cashflow, ["Depreciation And Amortization", "Depreciation Amortization Depletion"])
    last = lambda s: f(s.iloc[-1]) if s is not None else None

    out.update(shares=shares, eps=ni.iloc[-1] / shares, bvps=eq.iloc[-1] / shares,
               ni_last=f(ni.iloc[-1]), ni_series=[f(x) for x in ni],
               debt=last(debt), cash=last(cash), cfo=last(cfo), capex=last(capex), da=last(da))
    common = ni.index.intersection(eq.index)
    if len(common):
        out["roe_avg"] = f((ni[common] / eq[common]).mean())
    if len(ni) >= 2 and ni.iloc[0] > 0 and ni.iloc[-1] > 0:
        out["eps_cagr"] = f((ni.iloc[-1] / ni.iloc[0]) ** (1 / (len(ni) - 1)) - 1)

    assets = _row(t.balance_sheet, ["Total Assets"])
    liab = _row(t.balance_sheet, ["Total Liabilities Net Minority Interest"])
    cur_a = _row(t.balance_sheet, ["Current Assets"])
    cur_l = _row(t.balance_sheet, ["Current Liabilities"])
    rev = _row(t.financials, ["Total Revenue", "Operating Revenue"])
    out.update(
        total_assets=last(assets), total_liabilities=last(liab), equity=f(eq.iloc[-1]),
        current_assets=last(cur_a), current_liabilities=last(cur_l),
        revenue=last(rev), revenue_prev=f(rev.iloc[-2]) if rev is not None and len(rev) > 1 else None,
        ni_prev=f(ni.iloc[-2]) if len(ni) > 1 else None,
        report_date=str(ni.index[-1].date()),
    )
    out["ni_history"] = {str(dt.year): f(v) for dt, v in ni.items()}

    fs, bsh, cfs = t.financials, t.balance_sheet, t.cashflow
    series = {
        "revenue": _row(fs, ["Total Revenue", "Operating Revenue"]),
        "cogs": _row(fs, ["Cost Of Revenue"]),
        "sga": _row(fs, ["Selling General And Administration"]),
        "ni_cont": _row(fs, ["Net Income From Continuing Operation Net Minority Interest", "Net Income Continuous Operations", "Net Income"]),
        "receivables": _row(bsh, ["Accounts Receivable", "Receivables", "Gross Accounts Receivable"]),
        "current_assets": _row(bsh, ["Current Assets"]),
        "ppe": _row(bsh, ["Net PPE"]),
        "total_assets": _row(bsh, ["Total Assets"]),
        "current_liabilities": _row(bsh, ["Current Liabilities"]),
        "lt_debt": _row(bsh, ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"]),
        "depreciation": _first(_row(cfs, ["Depreciation And Amortization", "Depreciation Amortization Depletion", "Depreciation"]), _row_like(cfs, "depreciation")),
        "cfo": _first(_row(cfs, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities", "Total Cash From Operating Activities"]), _row_like(cfs, "operating", "activities"), _row_like(cfs, "operating", "cash")),
        "shares": _row(bsh, ["Ordinary Shares Number", "Share Issued"]),
        "capex": _row(cfs, ["Capital Expenditure", "Purchase Of PPE", "Net PPE Purchase And Sale"]),
    }
    fcf_row = _row(cfs, ["Free Cash Flow"])
    if series["cfo"] is None and fcf_row is not None and series["capex"] is not None:
        series["cfo"] = (fcf_row + series["capex"].abs()).dropna()
    fh = {}
    for k, s_ in series.items():
        if s_ is None: continue
        for dt, v_ in s_.items(): fh.setdefault(str(dt.year), {})[k] = f(v_)
    out["fin_history"] = fh

    d = t.dividends
    by_year = pd.Series(dtype=float)
    if len(d):
        if d.index.tz is not None:
            d.index = d.index.tz_localize(None)
        by_year = d.groupby(d.index.year).sum()
        full = by_year[by_year.index < datetime.now().year]
        s = full if len(full) else by_year
        out["dps_last"], out["dps_avg3"] = f(s.iloc[-1]), f(s.tail(3).mean())

    close = history(ticker)
    pers, pbvs = [], []
    for dt in ni.index:
        p = close[:dt]
        if p.empty or dt not in eq.index:
            continue
        p = p.iloc[-1]
        if ni[dt] > 0: pers.append(p / (ni[dt] / shares))
        if eq[dt] > 0: pbvs.append(p / (eq[dt] / shares))
    out["per_avg"] = f(sum(pers) / len(pers)) if pers else None
    out["pbv_avg"] = f(sum(pbvs) / len(pbvs)) if pbvs else None

    first = close[:ni.index[0]]
    if len(first):
        paid = sum(float(by_year.get(y, 0)) for y in ni.index.year) * shares
        out["mcap_change"] = f((close.iloc[-1] - first.iloc[-1]) * shares)
        out["retained"] = f(ni.sum() - paid)

    # validasi
    if len(ni) < 3: flags.append("Riwayat laba kurang dari 3 tahun")
    te = f(info.get("trailingEps"))
    if te and abs(out["eps"] / te - 1) > 0.5:
        flags.append("EPS hitungan berbeda >50% dari EPS yfinance")
    if out["bvps"] <= 0: flags.append("BVPS tidak positif")
    if source == "sec":
        from . import sec
        try: out.update(sec.history(ticker))
        except Exception as e: flags.append(f"Gagal mengambil data SEC: {e}")
    return out

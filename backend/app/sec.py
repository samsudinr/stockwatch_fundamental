"""Adapter SEC EDGAR (XBRL companyfacts) untuk saham AS. Gratis, tanpa API key, wajib User-Agent berkontak."""
import os, threading, time
from datetime import date, timedelta
import requests

UA = {"User-Agent": os.getenv("SEC_USER_AGENT", "StockWatch riset-pribadi email@contoh.com"), "Accept-Encoding": "gzip, deflate"}
TAGS = {  # urutan = prioritas; tahun yang kosong diisi dari alias berikutnya
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "ni_cont": ["NetIncomeLoss", "ProfitLoss"],
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    "current_assets": ["AssetsCurrent"],
    "ppe": ["PropertyPlantAndEquipmentNet"],
    "total_assets": ["Assets"],
    "current_liabilities": ["LiabilitiesCurrent"],
    "lt_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "depreciation": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "Depreciation"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "shares": ["WeightedAverageNumberOfSharesOutstandingBasic", "CommonStockSharesOutstanding"],
}
FLOW = {"revenue", "cogs", "sga", "ni_cont", "depreciation", "cfo", "capex"}
_lock, _last, _cik = threading.Lock(), [0.0], {}

def _get(url):
    with _lock:  # jaga di bawah batas 10 permintaan/detik
        gap = 0.2 - (time.time() - _last[0])
        if gap > 0: time.sleep(gap)
        _last[0] = time.time()
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    return r.json()

def _cik_of(ticker):
    if not _cik:
        for v in _get("https://www.sec.gov/files/company_tickers.json").values():
            _cik[v["ticker"].upper()] = str(v["cik_str"]).zfill(10)
    t = ticker.upper()
    return _cik.get(t) or _cik.get(t.replace("-", ".")) or _cik.get(t.replace(".", "-"))

def _year(end):  # tahun fiskal: tahun dari (tanggal akhir - 20 hari), aman untuk tahun buku 52/53 minggu
    return (date.fromisoformat(end) - timedelta(days=20)).year

def _annual(entries, flow):
    best = {}
    for e in entries:
        if not str(e.get("form", "")).startswith("10-K"): continue
        if flow:
            if not e.get("start"): continue
            days = (date.fromisoformat(e["end"]) - date.fromisoformat(e["start"])).days
            if not 340 <= days <= 380: continue  # buang data kuartalan/kumulatif
        y = _year(e["end"])
        if y not in best or e.get("filed", "") > best[y].get("filed", ""): best[y] = e  # pakai versi terbaru (restatement)
    return {y: float(e["val"]) for y, e in best.items()}

def parse(facts):
    gaap = (facts.get("facts") or {}).get("us-gaap", {})
    fin = {}
    for field, aliases in TAGS.items():
        merged = {}
        for tag in aliases:
            node = gaap.get(tag)
            if not node: continue
            vals = _annual(node.get("units", {}).get("shares" if field == "shares" else "USD", []), field in FLOW)
            for y, v in vals.items(): merged.setdefault(y, v)
        for y, v in merged.items(): fin.setdefault(y, {})[field] = v
    fin = {y: fin[y] for y in sorted(fin)[-12:]}
    ni = {y: d["ni_cont"] for y, d in fin.items() if "ni_cont" in d}
    out = {"fin_history": {str(y): d for y, d in fin.items()}, "ni_history": {str(y): v for y, v in ni.items()}}
    ks = sorted(ni)[-10:]
    out["ni_series"] = [ni[y] for y in ks]
    if len(ks) >= 2 and ni[ks[0]] > 0 and ni[ks[-1]] > 0:
        out["eps_cagr"] = (ni[ks[-1]] / ni[ks[0]]) ** (1 / (ks[-1] - ks[0])) - 1
    roes = [fin[y]["ni_cont"] / fin[y]["equity"] for y in ks if fin[y].get("equity", 0) > 0 and "ni_cont" in fin[y]]
    if roes: out["roe_avg"] = sum(roes) / len(roes)
    return out

def history(ticker):
    c = _cik_of(ticker)
    if not c: raise ValueError(f"{ticker} tidak ditemukan di daftar SEC")
    return parse(_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c}.json"))
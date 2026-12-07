"""Kalender event: jadwal makro/indeks (events.yaml), perkiraan berbasis aturan (BPS), dan event per saham (yfinance)."""
import logging, os, time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml
from . import config
from .db import Session, Event

log = logging.getLogger("events")
HARI = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

def today(): return datetime.now(ZoneInfo("Asia/Jakarta")).date()
def _d(x): return x if isinstance(x, date) else date.fromisoformat(str(x))

def _yaml_items():
    p = Path(os.getenv("WATCHLIST", "config/watchlist.yaml")).with_name("events.yaml")
    if not p.exists(): return []
    return [{"date": _d(e["date"]), "end_date": _d(e["end"]) if e.get("end") else None, "type": e.get("type", "other"), "title": e["title"],
             "markets": ",".join(e.get("markets") or ["ID", "US"]), "scope": e.get("scope", "market"), "confirmed": e.get("confirmed", True),
             "source": e.get("source"), "url": e.get("url"), "note": e.get("note"), "impact": e.get("impact"), "origin": "yaml"}
            for e in (yaml.safe_load(p.read_text()) or {}).get("events", [])]

def _workday(y, m, day=1):
    d = date(y, m, day)
    while d.weekday() >= 5: d += timedelta(days=1)
    return d

def _rule_items(start, months=6):
    """Perkiraan jadwal BPS (bukan jadwal resmi): inflasi dan neraca perdagangan di hari kerja pertama tiap bulan, PDB sekitar tanggal 5."""
    out, y, m = [], start.year, start.month
    base = {"markets": "ID", "scope": "market", "confirmed": False, "source": "perkiraan", "url": "https://www.bps.go.id/id/release",
            "note": "Perkiraan berdasarkan pola rilis BPS, bukan jadwal resmi. Cek kalender rilis BPS.", "origin": "rule", "end_date": None}
    for _ in range(months + 1):
        py, pm = (y, m - 1) if m > 1 else (y - 1, 12)
        d = _workday(y, m)
        out.append({**base, "date": d, "type": "bps", "title": f"BPS: inflasi {BULAN[pm - 1]} {py} (perkiraan tanggal)", "impact": "Ekspektasi suku bunga dan daya beli"})
        out.append({**base, "date": d, "type": "bps", "title": f"BPS: neraca perdagangan {BULAN[pm - 1]} {py} (perkiraan tanggal)", "impact": "Kondisi eksternal dan rupiah"})
        q = {2: ("IV", y - 1), 5: ("I", y), 8: ("II", y), 11: ("III", y)}.get(m)
        if q: out.append({**base, "date": _workday(y, m, 5), "type": "bps", "title": f"BPS: pertumbuhan ekonomi triwulan {q[0]} {q[1]} (perkiraan tanggal)", "impact": "Pertumbuhan ekonomi"})
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return out

def _auto_items(cfg):
    """Tanggal ex-dividen dan laporan laba dari yfinance. Untuk saham AS biasanya ada, untuk IDX sering kosong."""
    import pandas as pd
    import yfinance as yf
    out, t0 = [], today() - timedelta(days=30)
    for st in cfg["stocks"]:
        time.sleep(0.3)
        try:
            cal = yf.Ticker(st["ticker"]).calendar
            if not isinstance(cal, dict): continue
            name = st["ticker"].replace(".JK", "")
            for key, typ, label, ok in (("Ex-Dividend Date", "ex_div", "tanggal ex-dividen", True), ("Earnings Date", "earnings", "perkiraan laporan laba", False)):
                v = cal.get(key)
                for x in (v if isinstance(v, (list, tuple)) else [v])[:1]:
                    if x is None or pd.isna(x): continue  # tanggal kosong
                    d = pd.Timestamp(x).date()
                    if pd.isna(d) or d < t0: continue
                    out.append({"date": d, "end_date": None, "type": typ, "title": f"{name}: {label}", "markets": st.get("market", "ID"), "scope": st["ticker"],
                                "confirmed": ok, "source": "yfinance", "url": None, "note": None, "impact": None, "origin": "auto"})
        except Exception as e:  # satu saham bermasalah tidak boleh menggagalkan seluruh pembaruan
            log.warning("event otomatis %s dilewati: %s", st["ticker"], e)
    return out

def refresh(auto=True):
    cfg = config.load()
    items = _yaml_items() + _rule_items(today())
    auto_items = _auto_items(cfg) if auto else []
    with Session() as s:
        s.query(Event).filter(Event.origin.in_(["yaml", "rule"])).delete(synchronize_session=False)
        if auto_items: s.query(Event).filter(Event.origin == "auto").delete(synchronize_session=False)  # kalau yfinance gagal, data lama dipertahankan
        for it in items + auto_items: s.add(Event(**it))
        s.commit()
    return len(items) + len(auto_items)

def query(start, end, market=None):
    t = today()
    with Session() as s:
        rows = s.query(Event).filter(Event.date <= end).order_by(Event.date, Event.id).all()
        return [{"id": e.id, "date": e.date.isoformat(), "end_date": e.end_date.isoformat() if e.end_date else None, "type": e.type, "title": e.title,
                 "markets": e.markets.split(","), "scope": e.scope, "confirmed": bool(e.confirmed), "source": e.source, "url": e.url,
                 "note": e.note, "impact": e.impact, "days_to": (e.date - t).days}
                for e in rows if (e.end_date or e.date) >= start and (not market or market in e.markets.split(","))]

def upcoming(market, days=7):
    """Baris teks untuk ringkasan harian."""
    out = []
    for e in query(today(), today() + timedelta(days=days), market):
        d = date.fromisoformat(e["date"])
        when = f"{HARI[d.weekday()]} {d.day} {BLN[d.month - 1]}"
        tag = "hari ini" if e["days_to"] == 0 else f"H-{e['days_to']}" if e["days_to"] > 0 else "sedang berlangsung"
        out.append(f"• {when} ({tag}): {e['title']}" + ("" if e["confirmed"] else " [perkiraan]"))
    return out
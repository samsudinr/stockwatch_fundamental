import logging
from datetime import datetime
from . import config, fetcher, valuation, ml
from .db import Session, Fundamental, Snapshot

log = logging.getLogger("pipeline")
FIELDS = ["eps", "bvps", "shares", "roe_avg", "dps_last", "dps_avg3", "per_avg", "pbv_avg", "eps_cagr",
          "total_assets", "total_liabilities", "equity", "debt", "cash", "revenue", "revenue_prev",
          "ni_last", "ni_prev", "cfo", "capex", "current_assets", "current_liabilities", "report_date"]

def _stock(cfg, ticker):
    return next(s for s in cfg["stocks"] if s["ticker"] == ticker)

def _get_snap(s, ticker):
    r = s.get(Snapshot, ticker)
    return dict(r.data) if r else None

def _save_snap(s, ticker, data):
    r = s.get(Snapshot, ticker)
    if r: r.data, r.updated_at = data, datetime.utcnow()
    else: s.add(Snapshot(ticker=ticker, data=data))
    s.commit()

def full_refresh(ticker):
    cfg = config.load(); st = _stock(cfg, ticker); mk = config.market(cfg, st); a = config.assumptions(cfg, st)
    with Session() as s:
        row = s.get(Fundamental, ticker) or Fundamental(ticker=ticker, auto={}, manual={})
        try:
            row.auto = fetcher.fundamentals(ticker, source=mk["source"])
        except Exception as e:
            log.exception("fundamental gagal %s", ticker)
            row.auto = row.auto or {"flags": [f"Gagal ambil data: {e}"]}
        row.updated_at = datetime.utcnow(); s.merge(row); s.commit()
        data = {**row.auto, **(row.manual or {})}
        flags = [] if (row.manual or {}).get("verified") else list(row.auto.get("flags", []))
        fair = valuation.fair_range(data, st["models"], a)
        quality = valuation.buffett_checks(data, st["sector"])
        try:
            mlres = ml.analyze(fetcher.history(ticker))
        except Exception:
            log.exception("ml gagal %s", ticker); mlres = None
        try:
            p = fetcher.price(ticker)
        except Exception:
            log.warning("harga gagal %s, memakai harga snapshot lama", ticker)
            old = _get_snap(s, ticker) or {}
            p = {"price": old.get("price"), "prev_close": old.get("prev_close")}
        snap = {"ticker": ticker, "name": st["name"], "sector": st["sector"], **p, "fair": fair,
                "quality": quality, "ml": mlres, "flags": flags,
                "fundamentals": {k: data.get(k) for k in FIELDS}, "assumptions": a, "market": mk["code"], "currency": mk["currency"], "symbol": mk["symbol"]}
        _finish(snap, cfg); _save_snap(s, ticker, snap)

def _finish(snap, cfg):
    pr, pv = snap.get("price"), snap.get("prev_close")
    snap["change_pct"] = (pr / pv - 1) if pr and pv else None
    snap["signal"], snap["mos"] = valuation.decide(pr, snap.get("fair"), snap["quality"], snap["flags"], cfg["thresholds"])
    snap["updated_at"] = datetime.utcnow().isoformat() + "Z"

def refresh_prices():
    cfg = config.load()
    with Session() as s:
        for st in cfg["stocks"]:
            snap = _get_snap(s, st["ticker"])
            if not snap: continue
            try: snap.update(fetcher.price(st["ticker"]))
            except Exception as e:
                log.warning("harga gagal %s: %r", st["ticker"], e); continue
            _finish(snap, cfg); _save_snap(s, st["ticker"], snap)

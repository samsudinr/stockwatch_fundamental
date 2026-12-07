import asyncio, io
import pandas as pd
from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from datetime import date, timedelta
from . import config, db, pipeline, news, analysis, digest, events as events_mod
from .db import Session, Snapshot, Fundamental, Insight, Digest

app = FastAPI(title="StockWatch")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def _startup(): db.init()

def snapshots():
    order = [s["ticker"] for s in config.load()["stocks"]]
    with Session() as s:
        m = {r.ticker: r.data for r in s.query(Snapshot).all()}
    return [m[t] for t in order if t in m]

@app.get("/api/stocks")
def list_stocks(): return snapshots()

@app.get("/api/stocks/{ticker}")
def one(ticker: str):
    for x in snapshots():
        if x["ticker"] == ticker: return x
    raise HTTPException(404, "Ticker belum punya data")

@app.post("/api/refresh/{ticker}")
def refresh(ticker: str, bg: BackgroundTasks):
    if ticker not in [s["ticker"] for s in config.load()["stocks"]]: raise HTTPException(404, "Ticker tidak ada di watchlist")
    bg.add_task(pipeline.full_refresh, ticker)
    return {"status": "dihitung ulang di latar belakang"}

def _merge_manual(ticker, values):
    with Session() as s:
        r = s.get(Fundamental, ticker) or Fundamental(ticker=ticker, auto={}, manual={})
        r.manual = {**(r.manual or {}), **values}
        s.merge(r); s.commit()

@app.get("/api/fundamentals/{ticker}")
def get_fund(ticker: str):
    with Session() as s:
        r = s.get(Fundamental, ticker)
        return {"auto": r.auto, "manual": r.manual} if r else {"auto": {}, "manual": {}}

@app.put("/api/fundamentals/{ticker}")
def put_fund(ticker: str, values: dict, bg: BackgroundTasks):
    """Override manual, mis. {"eps": 480, "bvps": 2400, "roe_avg": 0.18, "verified": true}"""
    _merge_manual(ticker, values); bg.add_task(pipeline.full_refresh, ticker)
    return {"status": "disimpan"}

@app.post("/api/fundamentals/upload")
async def upload(file: UploadFile, bg: BackgroundTasks):
    """CSV dengan kolom ticker + field fundamental (eps, bvps, roe_avg, dps_last, ..., verified)."""
    df = pd.read_csv(io.BytesIO(await file.read()))
    for _, r in df.iterrows():
        vals = {k: float(v) for k, v in r.items() if k != "ticker" and pd.notna(v)}
        if vals.get("verified") is not None: vals["verified"] = bool(vals["verified"])
        _merge_manual(r["ticker"], vals); bg.add_task(pipeline.full_refresh, r["ticker"])
    return {"status": "ok", "rows": len(df)}

@app.get("/api/insight/{ticker}")
def get_insight(ticker: str):
    with Session() as s:
        r = s.get(Insight, ticker)
        return {**(r.data or {}), "manual": r.manual or {}} if r else {"manual": {}}

@app.put("/api/insight/{ticker}")
def put_insight(ticker: str, values: dict):
    """Koreksi manual, mis. {"owners": [{"name": "...", "type": "keluarga", "stake_pct": 54.9, "summary": "..."}]}"""
    with Session() as s:
        r = s.get(Insight, ticker) or Insight(ticker=ticker, data={}, manual={})
        r.manual = {**(r.manual or {}), **values}
        s.merge(r); s.commit()
    return {"status": "disimpan"}

@app.post("/api/insight/{ticker}/refresh")
def refresh_insight(ticker: str, bg: BackgroundTasks):
    bg.add_task(news.refresh_news, ticker); bg.add_task(news.refresh_owners, ticker)
    return {"status": "diambil di latar belakang"}

@app.get("/api/analysis/{ticker}")
def get_analysis(ticker: str):
    with Session() as s:
        r = s.get(Fundamental, ticker)
        if not r: raise HTTPException(404, "Ticker belum punya data")
        auto, manual = r.auto or {}, r.manual or {}
        snap = s.get(Snapshot, ticker)
        price = (snap.data or {}).get("price") if snap else None
    cfg = config.load()
    st = next((x for x in cfg["stocks"] if x["ticker"] == ticker), {})
    mk = config.market(cfg, st)
    return analysis.run_all({"ni": analysis.merged_history(auto, manual), "fin": analysis.merged_fin(auto, manual),
                             "sector": st.get("sector"), "fund": {**auto, **manual}, "price": price,
                             "assumptions": config.assumptions(cfg, st) if st else cfg["assumptions"],
                             "currency": mk["currency"], "symbol": mk["symbol"]})

@app.post("/api/history/upload")
async def upload_history(file: UploadFile):
    """CSV: ticker,year,net_income_miliar  (laba bersih dalam miliar rupiah)"""
    df = pd.read_csv(io.BytesIO(await file.read()))
    for t, g in df.groupby("ticker"):
        hist = {str(int(x.year)): float(x.net_income_miliar) * 1e9 for x in g.itertuples()}
        with Session() as s:
            r = s.get(Fundamental, t) or Fundamental(ticker=t, auto={}, manual={})
            m = dict(r.manual or {})
            m["ni_history"] = {**m.get("ni_history", {}), **hist}
            r.manual = m; s.merge(r); s.commit()
    return {"status": "ok", "tickers": int(df["ticker"].nunique())}

@app.get("/api/digest/latest")
def digest_latest(market: str = "ID", format: str = "json"):
    with Session() as s:
        d = s.query(Digest).filter(Digest.market == market).order_by(Digest.id.desc()).first()
        if not d: raise HTTPException(404, "Belum ada ringkasan. Jalankan POST /api/digest/run?market=ID")
        text, data, at = d.text, d.data, d.created_at.isoformat() + "Z"
    return PlainTextResponse(text) if format == "text" else {"market": market, "created_at": at, "text": text, "data": data}

@app.post("/api/digest/run")
def digest_run(market: str = "ID", send: bool = False, save: bool = False):
    """Pratinjau (tidak disimpan, tidak dikirim). Tambahkan save=true atau send=true bila perlu."""
    return PlainTextResponse(digest.run(market, send=send, save=save) or "Tidak ada saham untuk pasar ini")

@app.get("/api/digest/history")
def digest_history(market: str = "ID", limit: int = 14):
    with Session() as s:
        rows = s.query(Digest).filter(Digest.market == market).order_by(Digest.id.desc()).limit(limit).all()
        return [{"id": d.id, "created_at": d.created_at.isoformat() + "Z", "text": d.text,
                 "counts": {z: sum(1 for r in (d.data or {}).get("rows", []) if r["zone"] == z) for z in ("cheap_ok", "cheap_note", "data")}}
                for d in rows]

@app.post("/api/telegram/test")
def telegram_test():
    try: return {"terkirim": digest.send_telegram("StockWatch: tes koneksi Telegram berhasil.")}
    except Exception as e: return {"terkirim": False, "error": str(e)}

@app.get("/api/events")
def get_events(start: date | None = None, end: date | None = None, market: str | None = None):
    start = start or events_mod.today()
    end = end or start + timedelta(days=90)
    return events_mod.query(start, end, market if market and market != "ALL" else None)

@app.post("/api/events/refresh")
def refresh_events(auto: bool = True):
    return {"jumlah": events_mod.refresh(auto)}

@app.websocket("/ws")
async def ws(w: WebSocket):
    await w.accept()
    try:
        while True:
            await w.send_json(snapshots()); await asyncio.sleep(5)
    except WebSocketDisconnect:
        pass

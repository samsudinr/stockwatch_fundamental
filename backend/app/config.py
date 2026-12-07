import os, yaml
from pathlib import Path

def load():
    return yaml.safe_load(Path(os.getenv("WATCHLIST", "config/watchlist.yaml")).read_text())

def market(cfg, st):
    code = st.get("market", "ID")
    m = cfg.get("markets", {}).get(code, {})
    return {"code": code, "currency": m.get("currency", "IDR"), "symbol": m.get("symbol", "Rp"), "source": m.get("source", "yfinance")}

def assumptions(cfg, st):
    return {**cfg["assumptions"], **cfg.get("markets", {}).get(st.get("market", "ID"), {}).get("assumptions", {})}

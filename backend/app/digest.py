"""Ringkasan harian per pasar: memadukan analisis terbaik (F-Score, Beneish, kualitas, DCF, tren laba, anomali),
disimpan ke database, lalu dikirim ke email dan/atau Telegram."""
import html, logging, os, re, smtplib, ssl
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo
import requests
from . import analysis, config, pipeline
from .db import Session, Snapshot, Fundamental, Digest
from . import events as events_mod


log = logging.getLogger("digest")
DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
CHEAP = ("BUY", "STRONG_BUY")

def _ctx(cfg, st, snap):
    with Session() as s:
        r = s.get(Fundamental, st["ticker"])
        auto, manual = (r.auto or {}, r.manual or {}) if r else ({}, {})
    mk = config.market(cfg, st)
    return {"ni": analysis.merged_history(auto, manual), "fin": analysis.merged_fin(auto, manual), "sector": st["sector"],
            "fund": {**auto, **manual}, "price": snap.get("price"), "assumptions": config.assumptions(cfg, st),
            "currency": mk["currency"], "symbol": mk["symbol"]}

def _px(v, cur): return "-" if v is None else analysis._num(v, 0 if cur == "IDR" else 2)
def _pc(x, d=1): return "-" if x is None else analysis._pct(x, d)
def _sg(x, d=1): return "-" if x is None else f"{'+' if x > 0 else ''}{analysis._pct(x, d)}"

def _facts(res):
    p, b, d, g = (res.get(k) or {} for k in ("piotroski", "beneish", "dcf", "regression"))
    out = []
    if p.get("ok"): out.append(f"F-Score {p['scaled']}/9")
    if b.get("ok"): out.append({"low": "M-Score aman", "watch": "M-Score waspada", "high": "M-Score tinggi"}[b["level"]])
    if d.get("ok"): out.append("DCF: " + d["verdict"]["label"].lower())
    if g.get("ok"): out.append("laba: " + g["verdict"]["label"].lower())
    return out

def _flags(snap, res):
    p, b, d = (res.get(k) or {} for k in ("piotroski", "beneish", "dcf"))
    f = []
    if p.get("ok") and p["scaled"] <= 4: f.append(f"F-Score rendah ({p['scaled']}/9)")
    if b.get("ok") and b["level"] == "high": f.append("Beneish M-Score tinggi")
    elif b.get("ok") and b["level"] == "watch": f.append("Beneish M-Score perlu diwaspadai")
    if snap.get("signal") == "VALUE_TRAP": f.append("kualitas bisnis di bawah ambang")
    if d.get("ok") and d["verdict"]["tone"] == "bad": f.append("DCF: harga di atas semua skenario")
    return f

def _row(cfg, st, snap):
    try: res = analysis.run_all(_ctx(cfg, st, snap))
    except Exception: log.exception("analisis gagal %s", st["ticker"]); res = {}
    mk = config.market(cfg, st)
    sig, fl = snap.get("signal"), _flags(snap, res)
    zone = "data" if sig == "DATA_CHECK" else "cheap_ok" if sig in CHEAP and not fl else "cheap_note" if (sig in CHEAP or sig == "VALUE_TRAP") else "other"
    p, b = res.get("piotroski") or {}, res.get("beneish") or {}
    return {"ticker": st["ticker"], "t": st["ticker"].replace(".JK", ""), "cur": mk["currency"], "sym": "" if mk["currency"] == "IDR" else mk["symbol"],
            "price": snap.get("price"), "chg": snap.get("change_pct"), "base": (snap.get("fair") or {}).get("base"), "mos": snap.get("mos"),
            "zone": zone, "signal": sig, "facts": _facts(res), "flags": snap.get("flags") if zone == "data" else fl,
            "fscore": p.get("scaled") if p.get("ok") else None, "mhigh": bool(b.get("ok") and b["level"] == "high"),
            "anomaly": (snap.get("ml") or {}).get("drop_label")}

def _line(r):
    s = f"• {r['t']} {r['sym']}{_px(r['price'], r['cur'])}"
    if r["base"]: s += f" | wajar {r['sym']}{_px(r['base'], r['cur'])} | MoS {_pc(r['mos'], 0)}"
    return s

def _text(name, now, rows, changes, note, upcoming=()):
    L = [f"StockWatch | Ringkasan {name}", f"{DAYS[now.weekday()]}, {now.day} {MONTHS[now.month - 1]} {now.year}", ""]
    ch = [r["chg"] for r in rows if r["chg"] is not None]
    if ch: L.append(f"Pasar: {sum(c > 0 for c in ch)} naik, {sum(c < 0 for c in ch)} turun, rata-rata {_sg(sum(ch) / len(ch), 2)}")
    if note: L.append(note)
    def sec(title, items):
        if items: L.extend(["", title, *items])
    sec("DI BAWAH NILAI WAJAR MODEL, KUALITAS LOLOS (layak ditelaah lebih dalam)",
        [_line(r) + ("\n   " + " | ".join(r["facts"]) if r["facts"] else "") for r in rows if r["zone"] == "cheap_ok"])
    sec("DI BAWAH NILAI WAJAR MODEL, TAPI ADA CATATAN",
        [_line(r) + "\n   Catatan: " + "; ".join(r["flags"]) for r in rows if r["zone"] == "cheap_note"])
    sec("DATA PERLU DICEK (sinyal ditahan)", [f"• {r['t']}: " + "; ".join(r["flags"] or ["data tidak lengkap"]) for r in rows if r["zone"] == "data"])
    sec("PERUBAHAN SEJAK RINGKASAN TERAKHIR", changes)
    sec("EVENT 7 HARI KE DEPAN", list(upcoming))
    thr = float(os.getenv("DIGEST_MOVE_PCT", "4")) / 100
    al = []
    for r in rows:
        a = []
        if r["mhigh"]: a.append("Beneish M-Score tinggi")
        if r["fscore"] is not None and r["fscore"] <= 2: a.append(f"F-Score {r['fscore']}/9")
        if r["anomaly"] == "panic": a.append("penurunan anomali (mungkin panic selling)")
        if r["chg"] is not None and abs(r["chg"]) >= thr: a.append(f"harga {'naik' if r['chg'] > 0 else 'turun'} {_pc(abs(r['chg']))} hari ini")
        if a: al.append(f"• {r['t']}: " + "; ".join(a))
    sec("PERINGATAN", al)
    mv = sorted([r for r in rows if r["chg"] is not None], key=lambda r: r["chg"])
    if len(mv) >= 2: L.extend(["", f"Naik terbesar: {mv[-1]['t']} {_sg(mv[-1]['chg'])} | Turun terbesar: {mv[0]['t']} {_sg(mv[0]['chg'])}"])
    L.extend(["", "Alat bantu analisis berbasis model dan data publik, bukan nasihat investasi."])
    return "\n".join(L)

def send_email(subject, text):
    host, to = os.getenv("SMTP_HOST"), os.getenv("EMAIL_TO")
    if not (host and to): return False
    msg = EmailMessage()
    msg["Subject"], msg["To"] = subject, to
    msg["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER", "stockwatch@localhost")
    msg.set_content(text)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", 587)), timeout=30) as s:
        s.starttls(context=ssl.create_default_context())
        if os.getenv("SMTP_USER"): s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD", ""))
        s.send_message(msg)
    return True

TITLES = {"DI BAWAH NILAI WAJAR MODEL, KUALITAS LOLOS": "🟢", "DI BAWAH NILAI WAJAR MODEL, TAPI ADA CATATAN": "🟡",
          "DATA PERLU DICEK": "🔧", "PERUBAHAN SEJAK": "🔄", "PERINGATAN": "⚠️", "EVENT 7 HARI": "📅",}

def tg_html(text):
    """Ubah teks ringkasan menjadi baris-baris berformat HTML Telegram (judul tebal, ticker tebal, catatan miring)."""
    out = []
    for i, line in enumerate(text.split("\n")):
        e = html.escape(line, quote=False)
        icon = next((v for k, v in TITLES.items() if line.startswith(k)), None)
        if i == 0: e = f"<b>{e}</b>"
        elif icon: e = f"{icon} <b>{e}</b>"
        elif line.startswith("• "): e = re.sub(r"^• (\S+)", r"• <b>\1</b>", e)
        elif line.startswith("   "): e = f"<i>↳ {e.strip()}</i>"
        elif line.startswith("Alat bantu"): e = f"<i>{e}</i>"
        out.append(e)
    return out

def _chunks(lines, limit=3800):  # batas Telegram 4096 karakter per pesan; potong per baris agar tag tidak terpotong
    cur, n = [], 0
    for l in lines:
        if cur and n + len(l) + 1 > limit:
            yield "\n".join(cur); cur, n = [], 0
        cur.append(l); n += len(l) + 1
    if cur: yield "\n".join(cur)

def send_telegram(text):
    tok = os.getenv("TELEGRAM_BOT_TOKEN")
    chats = [c.strip() for c in os.getenv("TELEGRAM_CHAT_ID", "").split(",") if c.strip()]  # boleh beberapa tujuan
    if not (tok and chats): return False
    url = f"https://api.telegram.org/bot{tok}/sendMessage"
    for chat in chats:
        for part in _chunks(tg_html(text)):
            r = requests.post(url, json={"chat_id": chat, "text": part, "parse_mode": "HTML"}, timeout=20)
            if r.status_code == 400:  # format HTML ditolak: kirim ulang sebagai teks polos
                r = requests.post(url, json={"chat_id": chat, "text": html.unescape(re.sub(r"<[^>]+>", "", part))}, timeout=20)
            if not r.ok: raise RuntimeError(f"Telegram menolak ({r.status_code}): {r.text[:200]}")  # tanpa URL agar token tidak masuk log
    return True

def run(market, send=True, save=True):
    cfg = config.load()
    stocks = [s for s in cfg["stocks"] if s.get("market", "ID") == market]
    if not stocks: return None
    pipeline.refresh_prices()
    with Session() as s:
        snaps = {r.ticker: r.data for r in s.query(Snapshot).all()}
        prev = s.query(Digest).filter(Digest.market == market).order_by(Digest.id.desc()).first()
        prev_zones = dict((prev.data or {}).get("zones", {})) if prev else {}
    rows = [_row(cfg, st, snaps[st["ticker"]]) for st in stocks if st["ticker"] in snaps]
    changes = []
    for r in rows:
        was = prev_zones.get(r["ticker"])
        if was is None: continue
        if r["zone"].startswith("cheap") and not was.startswith("cheap"): changes.append(f"• {r['t']} masuk zona di bawah nilai wajar model")
        elif was.startswith("cheap") and not r["zone"].startswith("cheap"): changes.append(f"• {r['t']} keluar dari zona di bawah nilai wajar model")
    note = "Catatan: harga semua saham tidak berubah, pasar kemungkinan libur." if rows and all(not r["chg"] for r in rows) else ""
    name = cfg.get("markets", {}).get(market, {}).get("name", market)
    text = _text(name, datetime.now(ZoneInfo("Asia/Jakarta")), rows, changes, note, events_mod.upcoming(market, 7))
    if save:
        with Session() as s:
            s.add(Digest(market=market, data={"zones": {r["ticker"]: r["zone"] for r in rows}, "rows": rows}, text=text)); s.commit()
    if send:
        for fn, label in ((lambda: send_email(f"StockWatch: Ringkasan {name}", text), "email"), (lambda: send_telegram(text), "telegram")):
            try: log.info("kirim %s: %s", label, "terkirim" if fn() else "dilewati (belum dikonfigurasi)")
            except Exception: log.exception("kirim %s gagal", label)
    return text
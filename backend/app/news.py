import json, logging, os, re
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote
import xml.etree.ElementTree as ET
import requests
from . import config
from .db import Session, Insight
import time, threading
import openai

_lock = threading.Lock()
_last = [0.0]

log = logging.getLogger("news")
UA = {"User-Agent": "StockWatch/1.0 (https://contoh.id; emailanda@contoh.id)"}
UA_BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
MODEL = os.getenv("OPENAI_MODEL", "gpt-5.6-terra")

class QuotaHabis(Exception): pass

def _get(url, params=None, headers=UA):
    """Beri jeda 2 detik antar permintaan dan coba ulang saat kena 429."""
    for wait in (0, 5, 15, 40):
        time.sleep(wait)
        with _lock:
            gap = 2.0 - (time.time() - _last[0])
            if gap > 0:
                time.sleep(gap)
            _last[0] = time.time()
        r = requests.get(url, headers=headers, params=params, timeout=15)
        if r.status_code != 429:
            r.raise_for_status()
            return r
    r.raise_for_status()

def google_news(query, limit=8, loc=None):
    loc = loc or {"hl": "id", "gl": "ID", "ceid": "ID:id"}
    url = f"https://news.google.com/rss/search?q={quote(query)}&hl={loc['hl']}&gl={loc['gl']}&ceid={loc['ceid']}"

    r = _get(url, headers=UA_BROWSER)
    items, seen = [], set()
    for it in ET.fromstring(r.content).iter("item"):
        title = (it.findtext("title") or "").strip()
        key = title.lower()[:60]
        if not title or key in seen: continue
        seen.add(key)
        try: date = parsedate_to_datetime(it.findtext("pubDate")).date().isoformat()
        except Exception: date = None
        src = it.find("source")
        items.append({"title": title, "source": src.text if src is not None else "", "date": date,
                      "url": it.findtext("link"), "text": title})
        if len(items) >= limit: break
    return items

def wiki(query, lang):
    r = _get(f"https://{lang}.wikipedia.org/w/api.php", params={
        "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 1,
        "prop": "extracts", "explaintext": 1, "exlimit": 1, "format": "json"})
    pages = (r.json().get("query") or {}).get("pages", {})
    return [{"title": p["title"], "source": f"Wikipedia ({lang})", "date": None,
             "url": f"https://{lang}.wikipedia.org/wiki/{quote(p['title'].replace(' ', '_'))}",
             "text": (p.get("extract") or "")[:6000]} for p in pages.values() if p.get("extract")]

def _safe(fn, *a):
    try: return fn(*a)
    except requests.HTTPError as e:
        log.warning("ambil sumber gagal: %s -> %s", a[0], e.response.status_code); return []
    except Exception: log.exception("ambil sumber gagal: %s", a); return []

SYSTEM = ("Kamu mengekstrak fakta dari sumber teks yang diberikan. Gunakan HANYA teks sumber, jangan pakai "
          "pengetahuan lain. Jika tidak disebut, isi null atau lewati. Setiap item wajib punya source_id dan "
          "evidence berupa kutipan PERSIS (maks 200 karakter) dari sumber itu. Balas hanya JSON valid.")
SCHEMAS = {
    "owners": 'Format: {"owners":[{"name":str,"type":"keluarga|individu|negara|korporasi|asing|publik",'
              '"stake_pct":number|null,"summary":"1-2 kalimat","source_id":int,"evidence":str}]}. '
              'Hanya pemegang saham pengendali atau di atas 5%.',
    "actions": 'Format: {"actions":[{"date":"YYYY-MM-DD"|null,"actor":str,"action":"beli_saham|jual_saham|buyback|'
               'akuisisi|divestasi|sengketa|lainnya","summary":"1 kalimat","sentiment":"positif|netral|negatif",'
               '"source_id":int,"evidence":str}]}. Maksimal 5 aksi terbaru soal bisnis/investasi; abaikan kehidupan pribadi.',
}

def _norm(s): return re.sub(r"\s+", " ", s or "").lower().strip()

def _validate(items, sources):
    out = []
    for it in items:
        try: src = sources[int(it["source_id"])]
        except Exception: continue
        ev = _norm(it.get("evidence"))
        if len(ev) < 10 or ev not in _norm(src["text"]): continue      # kutipan harus ada di sumber
        if it.get("stake_pct") is not None:                            # persentase harus ada di kutipan
            try:
                nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", ev)]
                if not any(abs(n - float(it["stake_pct"])) < 0.05 for n in nums): it["stake_pct"] = None
            except Exception: it["stake_pct"] = None
        it["source"], it["url"] = src["source"], src["url"]
        out.append(it)
    return out

def extract(kind, company, sources):
    key = os.getenv("CHATGPT_API_KEY")
    if not key:
        log.warning("CHATGPT_API_KEY kosong, ekstraksi %s dilewati", kind); return []
    if not sources: return []
    from openai import OpenAI
    body = "\n\n".join(f"[{i}] {s['source']} | {s['date'] or '-'} | {s['title']}\n{s['text']}" for i, s in enumerate(sources))
    try:
        resp = OpenAI(api_key=key, max_retries=2).chat.completions.create(
            model=MODEL,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": f"Perusahaan: {company}\n{SCHEMAS[kind]}\n\nSUMBER:\n{body}"}])
        items = json.loads(resp.choices[0].message.content)[kind]
    except openai.RateLimitError as e:
        if "insufficient_quota" in e.response.text:
            raise QuotaHabis() from e
        log.error("ekstraksi %s kena rate limit: %s", kind, e.response.text)
        return []
    except Exception:
        log.exception("ekstraksi %s gagal", kind); return []
    return _validate(items, sources)

def _update(ticker, **kw):
    with Session() as s:
        r = s.get(Insight, ticker) or Insight(ticker=ticker, data={}, manual={})
        r.data = {**(r.data or {}), **kw}; r.updated_at = datetime.utcnow()
        s.merge(r); s.commit()

def _name(ticker):
    return next(s["name"] for s in config.load()["stocks"] if s["ticker"] == ticker)

def _loc(ticker):
    cfg = config.load()
    st = next(s for s in cfg["stocks"] if s["ticker"] == ticker)
    base = {"hl": "id", "gl": "ID", "ceid": "ID:id", "word": "saham", "owner_word": "pemegang saham pengendali"}
    return {**base, **cfg.get("markets", {}).get(st.get("market", "ID"), {}).get("news", {})}

def _now(): return datetime.utcnow().isoformat() + "Z"

def refresh_news(ticker):
    loc = _loc(ticker)
    items = _safe(google_news, f'"{_name(ticker)}" {loc["word"]}', 10, loc)
    if not items:
        log.warning("berita %s kosong, data lama dipertahankan", ticker)
        return
    items.sort(key=lambda x: x["date"] or "", reverse=True)
    _update(ticker, news=[{k: i[k] for k in ("title", "source", "date", "url")} for i in items[:6]], news_at=_now())

def refresh_owners(ticker):
    with Session() as s:
        row = s.get(Insight, ticker)
    at = (row.data or {}).get("owners_at") if row else None
    if at and (datetime.utcnow() - datetime.fromisoformat(at.rstrip("Z"))).days < 6:
        return
    name = _name(ticker)
    loc = _loc(ticker)
    src = _safe(wiki, f"{name} pemegang saham", "id") + _safe(wiki, f"{name} company", "en") \
        + _safe(google_news, f"{name} {loc['owner_word']}", 6, loc)
    owners = extract("owners", name, src)
    src2 = []
    for n in [o["name"] for o in owners if o.get("type") != "publik"][:3]:
        src2 += _safe(google_news, f'"{n}" {name}', 5, loc)
    actions = extract("actions", name, src2)
    actions.sort(key=lambda a: a.get("date") or "", reverse=True)
    _update(ticker, owners=owners, actions=actions[:6], owners_at=_now())
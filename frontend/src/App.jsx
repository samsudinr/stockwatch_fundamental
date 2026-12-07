import { useEffect, useMemo, useState } from "react";
import Analysis from "./Analysis.jsx";
import Digest from "./Digest.jsx";
import Calendar from "./Calendar.jsx";

const SIGNALS = {
  STRONG_BUY: ["Beli kuat", "buy"], BUY: ["Beli", "buy"], HOLD: ["Wajar", "hold"],
  EXPENSIVE: ["Mahal", "exp"], VALUE_TRAP: ["Murah, kualitas lemah", "warn"],
  DATA_CHECK: ["Cek data", "warn"], NA: ["Belum ada data", "hold"],
};
const idr = (n) => (n == null ? "-" : Math.abs(n) >= 100 ? Math.round(n).toLocaleString("id-ID") : n.toLocaleString("id-ID", { maximumFractionDigits: 2 }));
const money = (s, n) => (n == null ? "-" : (s.currency || "IDR") === "IDR" ? Math.round(n).toLocaleString("id-ID") : n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

// b. ganti seluruh helper big dengan (dan tambahkan baris curSym di atasnya):
const pct = (n, d = 1) => (n == null ? "-" : `${(n * 100).toFixed(d)}%`);

let curSym = "Rp";
const big = (n) => n == null ? "-" : Math.abs(n) >= 1e12 ? `${curSym}${(n / 1e12).toLocaleString("id-ID", { maximumFractionDigits: 1 })} T`
  : Math.abs(n) >= 1e9 ? `${curSym}${(n / 1e9).toLocaleString("id-ID", { maximumFractionDigits: 1 })} M` : idr(n);
const ratio = (a, b) => (a != null && b ? a / b : null);
const x = (n, d = 1) => (n == null ? "-" : n.toFixed(d));

function RangeBar({ s }) {
  const f = s.fair;
  if (!f || !s.price) return <span className="muted">-</span>;
  const lo = Math.min(f.bear ?? f.base, s.price) * 0.95, hi = Math.max(f.bull ?? f.base, s.price) * 1.05;
  const at = (v) => `${((v - lo) / (hi - lo)) * 100}%`;
  return (
    <div className="range" title={`Bear ${idr(f.bear)} / Base ${idr(f.base)} / Bull ${idr(f.bull)}`}>
      <div className="band" style={{ left: at(f.bear ?? f.base), width: `calc(${at(f.bull ?? f.base)} - ${at(f.bear ?? f.base)})` }} />
      <div className="base" style={{ left: at(f.base) }} />
      <div className="px" style={{ left: at(s.price) }} />
    </div>
  );
}

function Insight({ ticker }) {
  const [d, setD] = useState(null);
  const [msg, setMsg] = useState("");
  const load = () => fetch(`/api/insight/${ticker}`).then((r) => r.json()).then(setD).catch(() => setD({}));
  useEffect(() => { setD(null); setMsg(""); load(); }, [ticker]);
  if (!d) return <p className="muted small">Memuat info pemilik...</p>;
  const manual = d.manual?.owners?.length > 0;
  const owners = manual ? d.manual.owners : d.owners || [];
  const tone = { positif: "up", negatif: "down" };
  return (
    <>
      <h3>Pemilik</h3>
      <p className="muted small">{manual ? "Diisi manual." : `Diekstrak otomatis dari sumber publik, belum diverifikasi. Cek tautan sumbernya.${d.owners_at ? ` Diambil ${d.owners_at.slice(0, 10)}.` : ""}`}</p>
      {owners.length === 0 && <p className="muted small">Belum ada data pemilik. Pastikan CHATGPT_API_KEY terisi, lalu klik tombol ambil ulang.</p>}
      <ul className="items">{owners.map((o) => (
        <li key={o.name} title={o.evidence ? `Kutipan: ${o.evidence}` : ""}>
          <b>{o.name}</b> <span className="muted">{o.type}{o.stake_pct != null ? `, ${o.stake_pct}%` : ""}</span>
          <div className="small">{o.summary}</div>
          {o.url && <a className="small" href={o.url} target="_blank" rel="noreferrer">{o.source}</a>}
        </li>))}
      </ul>
      <h3>Aksi terakhir pemilik</h3>
      {!d.actions?.length && <p className="muted small">Belum ada aksi yang terdeteksi.</p>}
      <ul className="items">{(d.actions || []).map((a, i) => (
        <li key={i} title={a.evidence ? `Kutipan: ${a.evidence}` : ""}>
          <span className="muted small">{a.date ?? "tanggal tidak diketahui"}</span> <b>{a.actor}</b>
          <span className={`small ${tone[a.sentiment] || "muted"}`}> {a.action?.replace("_", " ")}</span>
          <div className="small">{a.summary}</div>
          {a.url && <a className="small" href={a.url} target="_blank" rel="noreferrer">{a.source}</a>}
        </li>))}
      </ul>
      <h3>Berita terbaru</h3>
      <ul className="items">{(d.news || []).map((n) => (
        <li key={n.url}><a href={n.url} target="_blank" rel="noreferrer">{n.title}</a>
          <div className="muted small">{n.source} {n.date && `(${n.date})`}</div></li>))}
      </ul>
      <button className="ghost" onClick={() => { fetch(`/api/insight/${ticker}/refresh`, { method: "POST" }); setMsg("Sedang diambil, panel dimuat ulang dalam 20 detik"); setTimeout(load, 20000); }}>Ambil ulang pemilik dan berita</button>
      {msg && <p className="small">{msg}</p>}
    </>
  );
}

function Detail({ s, onRefresh }) {
  curSym = s.symbol || "Rp";
  const [json, setJson] = useState('{"verified": true}');
  const [msg, setMsg] = useState("");
  const save = async () => {
    try {
      const r = await fetch(`/api/fundamentals/${s.ticker}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: json });
      setMsg(r.ok ? "Disimpan, sedang dihitung ulang" : "Gagal menyimpan");
    } catch { setMsg("JSON tidak valid"); }
  };
  const m = s.ml, f = s.fundamentals || {};
  const px = s.price;
  const fcf = f.cfo != null && f.capex != null ? f.cfo - Math.abs(f.capex) : null;
  const rows = [
    ["Laporan terakhir", f.report_date ?? "-"],
    ["Kapitalisasi pasar", big(px && f.shares ? px * f.shares : null)],
    ["Total aset", big(f.total_assets)],
    ["Total liabilitas", big(f.total_liabilities)],
    ["Ekuitas", big(f.equity)],
    ["Utang berbunga", big(f.debt)],
    ["Kas", big(f.cash)],
    ["Pendapatan", big(f.revenue)],
    ["Pertumbuhan pendapatan", pct(ratio(f.revenue, f.revenue_prev) && f.revenue / f.revenue_prev - 1)],
    ["Laba bersih", big(f.ni_last)],
    ["Pertumbuhan laba", pct(ratio(f.ni_last, f.ni_prev) && f.ni_last / f.ni_prev - 1)],
    ["Margin laba bersih", pct(ratio(f.ni_last, f.revenue))],
    ["Arus kas operasi", big(f.cfo)],
    ["Arus kas bebas (CFO - capex)", big(fcf)],
    ["Liabilitas / ekuitas", x(ratio(f.total_liabilities, f.equity), 2)],
    ["Current ratio", x(ratio(f.current_assets, f.current_liabilities), 2)],
    ["ROE rata-rata", pct(f.roe_avg)],
    ["PER sekarang (rata-rata)", `${x(ratio(px, f.eps))} (${x(f.per_avg)})`],
    ["PBV sekarang (rata-rata)", `${x(ratio(px, f.bvps), 2)} (${x(f.pbv_avg, 2)})`],
    ["Dividend yield", pct(ratio(f.dps_last, px))],
    ["Payout ratio", pct(ratio(f.dps_last, f.eps))],
    ["EPS / BVPS / DPS", `${idr(f.eps)} / ${idr(f.bvps)} / ${idr(f.dps_last)}`],
  ];
  return (
    <aside className="detail">
      <h2>{s.ticker.replace(".JK", "")} <span className="muted">{s.name}</span></h2>
      <p><a className="btn" href={`#/analisis/${s.ticker}`}>Lihat analisis lengkap</a></p>
      {s.flags?.length > 0 && <div className="alert"><b>Data mencurigakan, sinyal beli ditahan:</b><ul>{s.flags.map((x) => <li key={x}>{x}</li>)}</ul></div>}

      <h3>Harga wajar per model (base)</h3>
      {s.fair ? <table className="mini"><tbody>
        {Object.entries(s.fair.models).map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{idr(v)}</td></tr>)}
        <tr><td><b>Rentang bear / base / bull</b></td><td className="num"><b>{idr(s.fair.bear)} / {idr(s.fair.base)} / {idr(s.fair.bull)}</b></td></tr>
      </tbody></table> : <p className="muted">Belum bisa dihitung. Isi data manual di bawah.</p>}

      <h3>Kualitas bisnis ({s.quality.passed}/{s.quality.total} lolos)</h3>
      <ul className="checks">{s.quality.checks.map((c) => <li key={c.name} className={c.ok ? "ok" : "no"}><span>{c.ok ? "Lolos" : "Gagal"}</span> {c.name}<em>{c.detail}</em></li>)}</ul>

      <h3>Analisis machine learning</h3>
      {m ? <table className="mini"><tbody>
        <tr><td>Penurunan 5 hari (z-score)</td><td className="num">{m.return_5d_z}</td></tr>
        <tr><td>Status penurunan</td><td className="num">{{ panic: "Anomali (panic selling?)", turun_tajam: "Turun tajam", normal: "Normal" }[m.drop_label]}</td></tr>
        <tr><td>Diskon dari rata-rata 1 tahun</td><td className="num">{pct(m.discount_to_ma252)}</td></tr>
        <tr><td>Peluang kembali dalam 6 bulan</td><td className="num">{m.revert_prob_6m == null ? "tidak sedang diskon / sampel kurang" : `${pct(m.revert_prob_6m, 0)} (n=${m.revert_samples})`}</td></tr>
        <tr><td>Volatilitas 30 hari (tahunan)</td><td className="num">{pct(m.vol_30d)}</td></tr>
      </tbody></table> : <p className="muted">Data harga belum cukup.</p>}

      <h3>Ringkasan fundamental</h3>
      <table className="mini"><tbody>
        {rows.map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{v}</td></tr>)}
      </tbody></table>
      <p className="muted small">Asumsi valuasi: Ke {pct(s.assumptions.ke)}, g {pct(s.assumptions.g)}.</p>

      <Insight ticker={s.ticker} />

      <h3>Koreksi data manual</h3>
      <p className="muted small">Isi field seperti eps, bvps, roe_avg, dps_last, per_avg, pbv_avg. Tambahkan <code>"verified": true</code> jika data sudah Anda cek.</p>
      <textarea value={json} onChange={(e) => setJson(e.target.value)} rows={4} spellCheck={false} />
      <div className="row"><button onClick={save}>Simpan dan hitung ulang</button><button className="ghost" onClick={() => { fetch(`/api/refresh/${s.ticker}`, { method: "POST" }); setMsg("Dihitung ulang"); }}>Ambil data ulang</button></div>
      {msg && <p className="small">{msg}</p>}
    </aside>
  );
}

export default function App() {
  const [stocks, setStocks] = useState([]);
  const [sel, setSel] = useState(null);
  const [live, setLive] = useState(false);
  const [mk, setMk] = useState("ALL");
  const [hash, setHash] = useState(location.hash);
  
  useEffect(() => { const h = () => setHash(location.hash); window.addEventListener("hashchange", h); return () => window.removeEventListener("hashchange", h); }, []);

  useEffect(() => {
    fetch("/api/stocks").then((r) => r.json()).then(setStocks).catch(() => {});
    let ws, timer, closed = false;
    const connect = () => {
      ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
      ws.onopen = () => setLive(true);
      ws.onmessage = (e) => setStocks(JSON.parse(e.data));
      ws.onclose = () => { setLive(false); if (!closed) timer = setTimeout(connect, 3000); };
    };
    connect();
    return () => { closed = true; clearTimeout(timer); ws?.close(); };
  }, []);

  const rows = useMemo(() => [...stocks].filter((s) => mk === "ALL" || (s.market || "ID") === mk).sort((a, b) => (b.mos ?? -9) - (a.mos ?? -9)), [stocks, mk]);
  const route = hash.match(/^#\/analisis\/(.+)$/);
  if (route) { const t = decodeURIComponent(route[1]); return <Analysis ticker={t} stock={stocks.find((x) => x.ticker === t)} />; }
  if (/^#\/ringkasan/.test(hash)) return <Digest markets={[...new Set(stocks.map((s) => s.market || "ID"))].length ? [...new Set(stocks.map((s) => s.market || "ID"))] : ["ID"]} />;
  if (/^#\/kalender/.test(hash)) return <Calendar />;
  const current = rows.find((r) => r.ticker === sel);
  const buys = rows.filter((r) => r.signal === "BUY" || r.signal === "STRONG_BUY").length;

  return (
    <div className="app">
      <header>
        <h1>StockWatch</h1>
        <p>{buys > 0 ? `${buys} saham ada di zona beli` : "Belum ada saham di zona beli"}</p>
        <span className={`status ${live ? "on" : ""}`}>{live ? "Terhubung" : "Terputus, mencoba lagi"}</span>
        <a className="btn" href="#/ringkasan">Ringkasan harian</a>
        <a className="btn" href="#/kalender">Kalender</a>
      </header>
      <div className="tabs">{["ALL", ...new Set(stocks.map((s) => s.market || "ID"))].map((m) => (
        <button key={m} className={m === mk ? "on" : ""} onClick={() => setMk(m)}>{m === "ALL" ? "Semua" : m === "ID" ? "Indonesia" : m === "US" ? "Amerika Serikat" : m}</button>))}</div>
      <div className={`layout ${current ? "with-detail" : ""}`}>
        <div className="tablewrap">
          {rows.length === 0 && <p className="empty">Belum ada data. Worker sedang mengambil data pertama, biasanya butuh beberapa menit. Cek dengan <code>docker compose logs -f worker</code>.</p>}
          {rows.length > 0 && <table>
            <thead><tr><th>Saham</th><th className="num">Harga</th><th className="num">Hari ini</th><th>Posisi vs harga wajar (bear sampai bull)</th><th className="num">Harga wajar</th><th className="num">Margin of safety</th><th>Sinyal</th></tr></thead>
            <tbody>{rows.map((s) => {
              const [label, cls] = SIGNALS[s.signal] || SIGNALS.NA;
              return <tr key={s.ticker} tabIndex={0} className={s.ticker === sel ? "sel" : ""} onClick={() => setSel(s.ticker)} onKeyDown={(e) => e.key === "Enter" && setSel(s.ticker)}>
                <td><b>{s.ticker.replace(".JK", "")}</b><div className="muted small">{s.name} · {s.market || "ID"}</div> </td>
                <td className="num">{money(s, s.price)}</td> 
                <td className={`num ${s.change_pct > 0 ? "up" : s.change_pct < 0 ? "down" : ""}`}>{s.change_pct == null ? "-" : `${s.change_pct > 0 ? "+" : ""}${pct(s.change_pct, 2)}`}</td>
                <td><RangeBar s={s} /></td>
                <td className="num">{money(s, s.fair?.base)}</td>  
                <td className="num">{s.mos == null ? "-" : pct(s.mos)}</td>
                <td><span className={`badge ${cls}`}>{label}</span>{s.ml?.drop_label === "panic" && <span className="badge warn" title="Penurunan tidak biasa dibanding riwayatnya">Panic?</span>}</td>
              </tr>;
            })}</tbody>
          </table>}
          <p className="muted small foot">Alat bantu analisis, bukan nasihat investasi. Hasil sangat bergantung pada asumsi dan kualitas data.</p>
        </div>
        {current && <Detail s={current} />}
      </div>
    </div>
  );
}

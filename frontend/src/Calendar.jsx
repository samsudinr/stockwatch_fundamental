import { useEffect, useMemo, useState } from "react";

const TYPES = {
  fomc: ["FOMC", "#27408B"], bi_rdg: ["BI", "#0E7C66"], cpi_us: ["CPI AS", "#8A5A00"], jobs_us: ["Tenaga kerja AS", "#8A5A00"],
  msci_ann: ["MSCI", "#6B3FA0"], msci_eff: ["MSCI", "#6B3FA0"], bps: ["BPS", "#0E7C66"], ex_div: ["Ex-dividen", "#B3372E"],
  earnings: ["Laba", "#B3372E"], seasonal: ["Musiman", "#5C6B7A"], other: ["Info", "#5C6B7A"],
};
const BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"];
const HARI = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"];
const NAMES = { ALL: "Semua", ID: "Indonesia", US: "Amerika Serikat" };
const iso = (y, m, d) => `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
const tag = (t) => TYPES[t] || TYPES.other;
const fmt = (s) => { const d = new Date(s + "T12:00:00"); return `${HARI[(d.getDay() + 6) % 7]}, ${d.getDate()} ${BULAN[d.getMonth()].slice(0, 3)}`; };
const label = (e) => (e.end_date && e.end_date !== e.date ? `${fmt(e.date)} - ${fmt(e.end_date)}` : fmt(e.date));

function Row({ e, today }) {
  const end = e.end_date || e.date;
  const st = end < today ? "Sudah lewat" : e.date === today ? "Hari ini" : e.date < today ? "Sedang berlangsung" : `H-${e.days_to}`;
  const [name, color] = tag(e.type);
  return (
    <div className="ev">
      <div className="dt"><b>{label(e)}</b><div className="muted small">{st}</div></div>
      <div>
        <span className="tag" style={{ background: color }}>{name}</span><b>{e.title}</b>
        {!e.confirmed && <span className="badge warn" style={{ marginLeft: 8 }}>Perkiraan</span>}
        {e.impact && <div className="muted small">Dampak potensial: {e.impact}</div>}
        {e.note && <div className="muted small">{e.note}</div>}
        {e.url ? <a className="small" href={e.url} target="_blank" rel="noreferrer">Sumber: {e.source || "tautan"}</a> : e.source && <span className="muted small">Sumber: {e.source}</span>}
      </div>
    </div>
  );
}

export default function Calendar() {
  const now = new Date();
  const today = iso(now.getFullYear(), now.getMonth(), now.getDate());
  const [cur, setCur] = useState({ y: now.getFullYear(), m: now.getMonth() });
  const [mk, setMk] = useState("ALL");
  const [sel, setSel] = useState(null);
  const [events, setEvents] = useState(null);
  const [next, setNext] = useState([]);
  const [busy, setBusy] = useState(false);
  const last = new Date(cur.y, cur.m + 1, 0).getDate();
  const lead = (new Date(cur.y, cur.m, 1).getDay() + 6) % 7;

  useEffect(() => {
    setEvents(null); setSel(null);
    fetch(`/api/events?start=${iso(cur.y, cur.m, 1)}&end=${iso(cur.y, cur.m, last)}&market=${mk}`).then((r) => r.json()).then(setEvents).catch(() => setEvents([]));
  }, [cur, mk]);
  useEffect(() => {
    const e = new Date(now.getTime() + 30 * 864e5);
    fetch(`/api/events?start=${today}&end=${iso(e.getFullYear(), e.getMonth(), e.getDate())}&market=${mk}`).then((r) => r.json()).then(setNext).catch(() => setNext([]));
  }, [mk, cur]);

  const byDay = useMemo(() => {
    const m = {};
    (events || []).forEach((e) => {
      let d = new Date(e.date + "T12:00:00"); const end = new Date((e.end_date || e.date) + "T12:00:00");
      while (d <= end) { const k = iso(d.getFullYear(), d.getMonth(), d.getDate()); (m[k] = m[k] || []).push(e); d = new Date(d.getTime() + 864e5); }
    });
    return m;
  }, [events]);

  const shift = (n) => setCur(({ y, m }) => { const d = new Date(y, m + n, 1); return { y: d.getFullYear(), m: d.getMonth() }; });
  const refresh = async () => { setBusy(true); try { await fetch("/api/events/refresh", { method: "POST" }); } catch {} setBusy(false); setCur({ ...cur }); };
  const cells = [...Array(lead).fill(null), ...Array.from({ length: last }, (_, i) => i + 1)];
  const shown = sel ? byDay[sel] || [] : events || [];

  return (
    <div className="app page">
      <a href="#/" className="back">← Kembali ke dashboard</a>
      <h1>Kalender event</h1>
      <div className="tabs">{Object.keys(NAMES).map((m) => <button key={m} className={m === mk ? "on" : ""} onClick={() => setMk(m)}>{NAMES[m]}</button>)}</div>

      <section className="card">
        <h2>Dalam 30 hari ke depan</h2>
        {next.length === 0 ? <p className="muted">Tidak ada event terjadwal.</p> : next.slice(0, 6).map((e) => <Row key={e.id} e={e} today={today} />)}
      </section>

      <section className="card">
        <div className="cardhead">
          <h2>{BULAN[cur.m]} {cur.y}</h2>
          <div className="row" style={{ margin: 0 }}>
            <button className="ghost" onClick={() => shift(-1)}>←</button>
            <button className="ghost" onClick={() => setCur({ y: now.getFullYear(), m: now.getMonth() })}>Hari ini</button>
            <button className="ghost" onClick={() => shift(1)}>→</button>
          </div>
        </div>
        <div className="cal" style={{ marginTop: 12 }}>
          {HARI.map((h) => <div key={h} className="h">{h}</div>)}
          {cells.map((d, i) => {
            if (!d) return <div key={i} className="d off" />;
            const k = iso(cur.y, cur.m, d), ev = byDay[k] || [];
            return (
              <div key={i} className={`d ${k === today ? "today" : ""} ${k === sel ? "sel" : ""}`} onClick={() => setSel(k === sel ? null : k)}>
                {d}<div className="dots">{ev.slice(0, 4).map((e, j) => <i key={j} style={{ background: tag(e.type)[1] }} />)}</div>
              </div>
            );
          })}
        </div>
        <p className="muted small">{sel ? `Event pada ${fmt(sel)}. Klik tanggal lagi untuk melihat seluruh bulan.` : "Klik sebuah tanggal untuk menyaring."}</p>
        {events === null ? <p className="muted">Memuat...</p> : shown.length === 0 ? <p className="muted">Tidak ada event.</p> : shown.map((e) => <Row key={e.id} e={e} today={today} />)}
      </section>

      <div className="row"><button className="ghost" onClick={refresh} disabled={busy}>{busy ? "Memperbarui..." : "Muat ulang events.yaml dan data otomatis"}</button></div>
      <p className="muted small">Tanggal berlabel "Perkiraan" belum resmi. Selalu cek sumbernya sebelum mengambil keputusan.</p>
    </div>
  );
}
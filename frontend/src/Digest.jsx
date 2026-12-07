import { useEffect, useState } from "react";

const NAMES = { ID: "Indonesia", US: "Amerika Serikat" };
const when = (iso) => new Date(iso).toLocaleString("id-ID", { timeZone: "Asia/Jakarta", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export default function Digest({ markets }) {
  const [mk, setMk] = useState(markets[0] || "ID");
  const [list, setList] = useState(null);
  const [sel, setSel] = useState(0);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = () => fetch(`/api/digest/history?market=${mk}`).then((r) => r.json()).then((d) => { setList(d); setSel(0); }).catch(() => setList([]));
  useEffect(() => { setList(null); setPreview(null); load(); }, [mk]);

  const run = async () => {
    setBusy(true);
    try { setPreview(await (await fetch(`/api/digest/run?market=${mk}`, { method: "POST" })).text()); }
    catch { setPreview("Gagal membuat pratinjau."); }
    setBusy(false);
  };
  const cur = preview ?? list?.[sel]?.text;

  return (
    <div className="app page">
      <a href="#/" className="back">← Kembali ke dashboard</a>
      <h1>Ringkasan harian</h1>
      <div className="tabs">{markets.map((m) => <button key={m} className={m === mk ? "on" : ""} onClick={() => setMk(m)}>{NAMES[m] || m}</button>)}</div>
      <div className="row" style={{ margin: "0 0 12px" }}>
        <button onClick={run} disabled={busy}>{busy ? "Menghitung..." : "Buat pratinjau sekarang"}</button>
        {preview && <button className="ghost" onClick={() => setPreview(null)}>Tutup pratinjau</button>}
      </div>
      {preview && <p className="muted small">Pratinjau dari data terkini. Belum disimpan dan tidak dikirim.</p>}
      {!preview && list && list.length === 0 && <p className="muted">Belum ada ringkasan tersimpan. Ringkasan terjadwal akan muncul di sini setelah jadwalnya berjalan. Anda bisa melihat pratinjau dengan tombol di atas.</p>}
      {!preview && list && list.length > 0 && (
        <div className="tabs">{list.map((d, i) => (
          <button key={d.id} className={i === sel ? "on" : ""} onClick={() => setSel(i)} title={`${d.counts.cheap_ok} lolos, ${d.counts.cheap_note} dengan catatan`}>{when(d.created_at)}</button>))}</div>
      )}
      {cur && <pre className="digest">{cur}</pre>}
    </div>
  );
}
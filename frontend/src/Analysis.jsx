import { useEffect, useState } from "react";

const num = (n, d = 1) => n.toLocaleString("id-ID", { maximumFractionDigits: d });
const short = (n) => (Math.abs(n) >= 1e12 ? `${num(n / 1e12)} T` : Math.abs(n) >= 1e9 ? `${num(n / 1e9, 0)} M` : num(n, 0));
const BADGE = { good: "buy", warn: "warn", bad: "exp" };

function Chart({ series }) {
  const W = 640, H = 260, pl = 56, pr = 12, pt = 14, pb = 28;
  const vals = series.flatMap((d) => [d.actual, d.fit]);
  const lo = Math.min(0, ...vals), hi = Math.max(...vals) * 1.08;
  const step = (W - pl - pr) / series.length;
  const X = (i) => pl + (i + 0.5) * step, Y = (v) => pt + ((hi - v) / (hi - lo)) * (H - pt - pb);
  const ticks = [0, 1, 2, 3].map((i) => lo + ((hi - lo) * i) / 3);
  return (
    <div className="chartwrap"><svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Grafik laba bersih per tahun dengan garis tren">
      {ticks.map((t) => <g key={t}><line x1={pl} x2={W - pr} y1={Y(t)} y2={Y(t)} stroke="var(--line)" /><text x={pl - 6} y={Y(t) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{short(t)}</text></g>)}
      {series.map((d, i) => <g key={d.year}>
        <rect x={X(i) - step * 0.28} width={step * 0.56} y={Math.min(Y(d.actual), Y(0))} height={Math.abs(Y(d.actual) - Y(0))} fill={d.outlier ? "var(--down)" : "#b7c5e6"} />
        <text x={X(i)} y={H - 8} textAnchor="middle" fontSize="11" fill="var(--muted)">{d.year}</text>
      </g>)}
      <polyline fill="none" stroke="var(--accent)" strokeWidth="2.5" points={series.map((d, i) => `${X(i)},${Y(d.fit)}`).join(" ")} />
    </svg>
    <p className="muted small">Batang = laba bersih aktual. Garis biru = tren regresi. Batang merah = tahun yang menyimpang jauh dari tren.</p></div>
  );
}

function RegressionCard({ r }) {
  if (!r.ok) return <section className="card"><h2>Regresi tren laba</h2><p className="muted">{r.message}</p></section>;
  const s = r.stats;
  return (
    <section className="card">
      <div className="cardhead"><h2>Regresi tren laba bersih</h2><span className={`badge ${BADGE[r.verdict.tone]}`}>{r.verdict.label}</span></div>
      <p className="muted small">Model: Y<sub>t</sub> = β₀ + β₁t + ε, dengan Y = laba bersih per tahun dan t = urutan tahun. Data {r.series[0].year} sampai {r.series.at(-1).year} ({s.n} tahun).</p>
      <Chart series={r.series} />
      {r.answers.map((a) => (
        <div key={a.q} className={`ans ${a.tone}`}><div className="muted small">{a.q}</div><b>{a.headline}</b><p>{a.detail}</p></div>
      ))}
      <h3>Angka regresi</h3>
      <table className="mini"><tbody>
        <tr><td>β₀ (laba awal pada garis tren)</td><td className="num">{short(s.b0)}</td></tr>
        <tr><td>β₁ (pertambahan laba per tahun)</td><td className="num">{short(s.b1)}</td></tr>
        <tr><td>R² (seberapa pas garis tren)</td><td className="num">{num(s.r2, 2)}</td></tr>
        <tr><td>p-value tren</td><td className="num">{num(s.p, 3)}</td></tr>
        <tr><td>Simpangan residual (ε)</td><td className="num">{short(s.s)}</td></tr>
      </tbody></table>
      <details><summary>Cara membaca hasil ini</summary>
        <ul className="guide">
          <li><b>β₁ positif</b> berarti laba cenderung naik tiap tahun. Makin besar, makin cepat pertumbuhannya.</li>
          <li><b>p-value di bawah 0,05</b> berarti tren naik/turunnya kemungkinan besar nyata, bukan kebetulan. Di atas 0,05, anggap belum terbukti.</li>
          <li><b>R² mendekati 1</b> berarti laba naik mulus mengikuti garis. R² rendah berarti labanya naik-turun tidak beraturan, walaupun arah umumnya naik.</li>
          <li><b>Residual (ε)</b> adalah selisih laba aktual dengan garis tren. Tahun dengan selisih sangat besar ditandai merah.</li>
          <li>Regresi hanya menilai <b>masa lalu</b>. Ini tidak menjamin laba atau harga saham ke depan.</li>
        </ul></details>
      {r.notes.map((n) => <p key={n} className="muted small">Catatan: {n}</p>)}
    </section>
  );
}

function BeneishCard({ r }) {
    if (!r.ok) return <section className="card"><h2>Beneish M-Score</h2><p className="muted">{r.message}</p></section>;
    const at = (v) => `${Math.min(100, Math.max(0, ((v + 5) / 5) * 100))}%`;
    return (
      <section className="card">
        <div className="cardhead"><h2>Beneish M-Score (deteksi laba dipoles)</h2><span className={`badge ${BADGE[r.verdict.tone]}`}>{r.verdict.label}</span></div>
        <p className="muted small">Skor tahun {r.year}: <b>{num(r.score, 2)}</b>. Makin tinggi, makin besar kemungkinan laba dipoles. Di atas -1,78 risiko tinggi, antara -2,22 dan -1,78 waspada, di bawah -2,22 rendah.</p>
        <div style={{ position: "relative", height: 12, margin: "14px 0 6px", display: "flex" }}>
          <div style={{ width: at(-2.22), background: "var(--buy)" }} />
          <div style={{ width: `calc(${at(-1.78)} - ${at(-2.22)})`, background: "var(--warn)" }} />
          <div style={{ flex: 1, background: "#f3d6d3" }} />
          <div style={{ position: "absolute", left: at(r.score), top: -4, width: 4, height: 20, background: "var(--ink)", transform: "translateX(-2px)" }} />
        </div>
        <div className="muted small" style={{ display: "flex", justifyContent: "space-between" }}><span>-5</span><span>-2,22</span><span>-1,78</span><span>0</span></div>
        <p className="muted small">Riwayat skor: {r.history.map((h) => `${h.year}: ${num(h.score, 2)}`).join("  |  ")}</p>
  
        <h3>Cek cepat</h3>
        {r.extra.map((e) => <div key={e.name} className={`ans ${e.flag ? "warn" : "good"}`}><b>{e.name}</b>{e.flag && <span className="badge warn" style={{ marginLeft: 8 }}>Waspada</span>}<p>{e.detail}</p></div>)}
  
        <h3>8 variabel pembentuk skor</h3>
        <table className="mini"><tbody>
          {r.variables.map((v) => <tr key={v.key}>
            <td><b>{v.key}</b> {v.name}<div className="muted small">{v.explain}</div></td>
            <td className="num">{v.value == null ? "-" : num(v.value, v.key === "TATA" ? 3 : 2)}</td>
            <td>{v.flag && <span className="badge warn">Waspada</span>}</td>
          </tr>)}
        </tbody></table>
        <details><summary>Cara membaca hasil ini</summary>
          <ul className="guide">
            <li>Skor adalah gabungan 8 rasio yang membandingkan tahun ini dengan tahun lalu. Angka 1 pada rasio berarti tidak ada perubahan.</li>
            <li>Satu bendera belum tentu masalah. Perhatikan bila beberapa bendera menyala sekaligus, terutama DSRI, AQI, dan TATA.</li>
            <li>Jika skor tinggi, buka laporan keuangan dan baca catatan tentang pengakuan pendapatan, piutang, dan biaya yang dikapitalisasi.</li>
          </ul></details>
        {r.notes.map((n) => <p key={n} className="muted small">Catatan: {n}</p>)}
      </section>
    );
  }

  function PiotroskiCard({ r }) {
    if (!r.ok) return <section className="card"><h2>Piotroski F-Score</h2><p className="muted">{r.message}</p></section>;
    const cells = r.groups.flatMap((g) => g.items);
    return (
      <section className="card">
        <div className="cardhead"><h2>Piotroski F-Score (kesehatan fundamental)</h2><span className={`badge ${BADGE[r.verdict.tone]}`}>{r.verdict.label}</span></div>
        <p className="muted small">Skor tahun {r.year}: <b style={{ fontSize: 22, color: "var(--ink)" }}>{r.score}</b> dari {r.computed} kriteria{r.computed < 9 ? ` (setara ${r.scaled} dari 9)` : ""}. Hijau = lolos, merah = gagal, abu-abu = data kosong.</p>
        <div style={{ display: "flex", gap: 4, margin: "10px 0" }}>
          {cells.map((c) => <div key={c.key} title={c.name} style={{ flex: 1, height: 14, borderRadius: 2, background: c.ok === true ? "var(--up)" : c.ok === false ? "var(--down)" : "var(--line)" }} />)}
        </div>
        <p className="muted small">Riwayat skor: {r.history.map((h) => `${h.year}: ${h.score}/${h.computed}`).join("  |  ")}</p>
        {r.groups.map((g) => (
          <div key={g.name}>
            <h3>{g.name}</h3>
            <ul className="checks">{g.items.map((i) => (
              <li key={i.key} className={i.ok === true ? "ok" : i.ok === false ? "no" : ""}>
                <span>{i.ok === true ? "Lolos" : i.ok === false ? "Gagal" : "Kosong"}</span> {i.name}
                <em>{i.detail}. {i.explain}</em>
              </li>))}
            </ul>
          </div>
        ))}
        <details><summary>Cara membaca hasil ini</summary>
          <table className="mini"><tbody>
            <tr><td>0 sampai 2</td><td>Fundamental relatif lemah</td></tr>
            <tr><td>3 sampai 4</td><td>Perlu perhatian</td></tr>
            <tr><td>5 sampai 6</td><td>Cukup baik</td></tr>
            <tr><td>7 sampai 9</td><td>Fundamental relatif kuat</td></tr>
          </tbody></table>
          <ul className="guide">
            <li>Tiap kriteria bernilai 1 (lolos) atau 0 (gagal). Skor adalah jumlahnya.</li>
            <li>Lihat juga kriteria mana yang gagal, bukan hanya totalnya. Gagal di arus kas operasi lebih serius daripada gagal di perputaran aset.</li>
            <li>Skor rendah pada perusahaan yang sedang ekspansi besar bisa wajar sementara, misalnya karena menerbitkan saham atau menambah utang untuk investasi.</li>
          </ul></details>
        {r.notes.map((n) => <p key={n} className="muted small">Catatan: {n}</p>)}
      </section>
    );
  }

  function DcfCard({ r }) {
    if (!r.ok) return <section className="card"><h2>DCF (nilai intrinsik)</h2><p className="muted">{r.message}</p></section>;
    const s = r.scenarios, px = r.price;
    const ps = (n) => (n == null ? "-" : Math.round(n).toLocaleString("id-ID"));
    const p = (n, d = 1) => (n == null ? "-" : `${(n * 100).toFixed(d).replace(".", ",")}%`);
    const lo = Math.max(0, Math.min(s.bear.per_share, px ?? Infinity) * 0.9), hi = Math.max(s.bull.per_share, px ?? 0) * 1.1;
    const at = (v) => `${((v - lo) / (hi - lo)) * 100}%`;
    const names = { bear: "Bear", base: "Base", bull: "Bull" };
    return (
      <section className="card">
        <div className="cardhead"><h2>DCF (nilai intrinsik arus kas)</h2><span className={`badge ${BADGE[r.verdict.tone]}`}>{r.verdict.label}</span></div>
        <p className="muted small">Model: V<sub>0</sub> = Σ FCF<sub>t</sub> / (1 + r)<sup>t</sup> selama 10 tahun, ditambah nilai terminal.</p>
        {r.summary.map((t) => <p key={t}>{t}</p>)}
  
        <div className="range" style={{ margin: "22px 0 6px" }} title="Pita = bear sampai bull, garis biru = base, penanda hitam = harga pasar">
          <div className="band" style={{ left: at(s.bear.per_share), width: `calc(${at(s.bull.per_share)} - ${at(s.bear.per_share)})` }} />
          <div className="base" style={{ left: at(s.base.per_share) }} />
          {px && <div className="px" style={{ left: at(px) }} />}
        </div>
        <p className="muted small">Pita biru = rentang nilai intrinsik bear sampai bull, garis biru tua = base, penanda hitam = harga pasar sekarang.</p>
  
        <h3>Tiga skenario</h3>
        <div style={{ overflowX: "auto" }}><table className="mini"><thead><tr className="muted small"><td>Skenario</td><td className="num">Discount rate</td><td className="num">Growth awal</td><td className="num">Growth terminal</td><td className="num">Nilai per saham</td><td className="num">Dibanding harga</td></tr></thead>
          <tbody>{Object.keys(names).map((k) => (
            <tr key={k}><td><b>{names[k]}</b></td><td className="num">{p(s[k].r)}</td><td className="num">{p(s[k].g0)}</td><td className="num">{p(s[k].tg)}</td>
              <td className="num"><b>{r.symbol}{ps(s[k].per_share)}</b></td><td className={`num ${s[k].mos > 0 ? "up" : "down"}`}>{s[k].mos == null ? "-" : `${s[k].mos > 0 ? "diskon " : "premium "}${p(Math.abs(s[k].mos))}`}</td></tr>))}
          </tbody></table></div>
  
        <h3>Sensitivitas nilai per saham (base)</h3>
        <p className="muted small">Baris = discount rate, kolom = pertumbuhan terminal. Hijau berarti nilai di atas harga pasar.</p>
        <div style={{ overflowX: "auto" }}><table className="mini"><thead><tr className="muted small"><td />{r.grid.tg.map((t) => <td key={t} className="num">{p(t)}</td>)}</tr></thead>
          <tbody>{r.grid.values.map((row, i) => (
            <tr key={i}><td className="muted small">{p(r.grid.r[i])}</td>{row.map((v, j) => (
              <td key={j} className={`num ${px && v != null && v > px ? "up" : ""}`} style={i === 2 && j === 2 ? { fontWeight: 600 } : null}>{ps(v)}</td>))}</tr>))}
          </tbody></table></div>
  
        <h3>Proyeksi arus kas bebas (base)</h3>
        <div style={{ overflowX: "auto" }}><table className="mini"><thead><tr className="muted small"><td>Tahun</td><td className="num">Growth</td><td className="num">FCF</td><td className="num">Nilai sekarang</td></tr></thead>
          <tbody>{s.base.rows.map((x) => <tr key={x.t}><td>{x.t}</td><td className="num">{p(x.growth)}</td><td className="num">{short(x.fcf)}</td><td className="num">{short(x.pv)}</td></tr>)}</tbody></table></div>
        <p className="muted small">Nilai terminal menyumbang {p(s.base.tv_share, 0)} dari nilai perusahaan. Utang bersih {short(r.net_debt)} dikurangkan untuk mendapat nilai ekuitas.</p>
  
        <h3>Riwayat arus kas bebas</h3>
        <table className="mini"><thead><tr className="muted small"><td>Tahun</td><td className="num">Arus kas operasi</td><td className="num">Capex</td><td className="num">FCF</td></tr></thead>
          <tbody>{r.history.map((h) => <tr key={h.year}><td>{h.year}</td><td className="num">{short(h.cfo)}</td><td className="num">{short(h.capex)}</td><td className="num">{short(h.fcf)}</td></tr>)}</tbody></table>
  
        <details><summary>Cara membaca hasil ini</summary>
          <ul className="guide">
            <li><b>Nilai intrinsik</b> adalah perkiraan nilai bisnis dari seluruh arus kas masa depan yang dibawa ke nilai sekarang. Bukan harga yang pasti akan tercapai.</li>
            <li><b>Discount rate</b> adalah imbal hasil minimal yang Anda tuntut. Makin tinggi, nilai makin kecil.</li>
            <li><b>Tabel sensitivitas</b> menunjukkan seberapa goyah hasilnya. Kalau nilainya berubah drastis hanya dengan menggeser asumsi 1%, jangan percaya satu angka saja.</li>
            <li>Beli di diskon besar terhadap <b>bear</b>, bukan hanya terhadap base, memberi ruang bagi kesalahan estimasi.</li>
          </ul></details>
        {r.notes.map((n) => <p key={n} className="muted small">Catatan: {n}</p>)}
      </section>
    );
  }

// Tambah analisis baru di sini: [kunci dari backend REGISTRY, komponen]
const PAGES = [["regression", RegressionCard], ["beneish", BeneishCard], ["piotroski", PiotroskiCard], ["dcf", DcfCard]];

export default function Analysis({ ticker, stock }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState(false);
  useEffect(() => { setData(null); setErr(false); fetch(`/api/analysis/${ticker}`).then((r) => (r.ok ? r.json() : Promise.reject())).then(setData).catch(() => setErr(true)); }, [ticker]);
  return (
    <div className="app page">
      <a href="#/" className="back">← Kembali ke dashboard</a>
      <h1>{ticker.replace(".JK", "")} <span className="muted">{stock?.name}</span></h1>
      {err && <p className="alert">Data belum tersedia. Tunggu worker selesai mengambil data, atau unggah riwayat laba lewat CSV.</p>}
      {!data && !err && <p className="muted">Memuat analisis...</p>}
      {data && PAGES.map(([k, C]) => data[k] && <C key={k} r={data[k]} />)}
      <p className="muted small">Alat bantu analisis, bukan nasihat investasi.</p>
    </div>
  );
}
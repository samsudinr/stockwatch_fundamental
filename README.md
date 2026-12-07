# StockWatch

Monitor saham blue chip dengan harga wajar (bear/base/bull), margin of safety, filter kualitas ala Buffett, dan analisis ML.
Stack: React (Vite) + FastAPI + worker APScheduler + PostgreSQL, semua lewat Docker.

## Menjalankan
```
cp .env.example .env
docker compose up --build
```
- Dashboard: http://localhost:3000 | API docs: http://localhost:8000/docs
- Saat pertama jalan, worker menarik data 15 saham (beberapa menit). Pantau: `docker compose logs -f worker`.
- Harga di-poll tiap 60 detik (`PRICE_INTERVAL`), fundamental dan ML dihitung ulang tiap 12 jam.

## Konfigurasi
Edit `config/watchlist.yaml` (daftar saham, model per saham, ke, g, ambang sinyal), lalu `docker compose restart api worker`.

## Model valuasi
`ddm`, `pbv_justified`, `per_reversion`, `pbv_reversion`, `graham`, `dcf` (owner earnings). Base = rata-rata model yang tersedia.
Bear/bull = ke ±1%, g ±1,5% (model non-parametrik ±10%).
Sinyal beli hanya keluar jika MoS >= 10% **dan** skor kualitas >= `min_quality`. Data mencurigakan menahan sinyal (status "Cek data").

## Koreksi data (penting)
yfinance untuk saham IDX sering bolong. Override lewat dashboard, `PUT /api/fundamentals/{ticker}`, atau upload CSV ke `POST /api/fundamentals/upload`:
```
ticker,eps,bvps,roe_avg,dps_last,dps_avg3,per_avg,pbv_avg,verified
BBCA.JK,480,2400,0.20,250,230,24,4.5,1
```
Field lain yang dikenali: shares, ni_last, eps_cagr, debt, cash, capex, da, mcap_change, retained. `verified=1` menghapus flag data mencurigakan.

## Catatan ML
- Anomali: Isolation Forest + z-score return 5 hari, untuk membedakan panic selling dari penurunan biasa.
- Peluang kembali: frekuensi historis harga kembali ke 95% rata-rata 252 hari dalam 6 bulan setelah diskon serupa. Ini proxy, bukan prediksi; sampel saling tumpang tindih dan jumlahnya kecil.
- Lakukan backtest sebelum memakai sinyal untuk uang sungguhan. Bukan nasihat investasi.

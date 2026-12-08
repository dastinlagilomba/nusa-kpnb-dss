# Panduan Publish NUSA ke Internet (Streamlit Community Cloud — Gratis)

Panduan singkat (< 5 menit) agar dashboard **NUSA — KPNB Network DSS** punya link publik permanen (`https://<nama-app>.streamlit.app`) yang bisa langsung dibuka juri dan tim dari laptop maupun HP, **tetap aktif 24/7 meskipun laptop kamu mati**.

---

## Persiapan Awal
1. Extract file **`nusa-deploy-ready.zip`** ke sebuah folder di laptop kamu (misalnya `nusa-deploy-ready`).
2. Pastikan kamu punya akun **GitHub** ([github.com](https://github.com) — gratis).

---

## Langkah 1 — Upload Proyek ke GitHub (Tanpa Coding / Tanpa Git CLI)

1. Login ke [github.com](https://github.com), klik tombol **`+`** di kanan atas → **New repository**.
2. Isi **Repository name**, misalnya: `nusa-kpnb-dss`.
3. Pilih **Public** *(agar gratis di Streamlit Community Cloud; juri tetap hanya melihat link website-nya)*, lalu klik **Create repository**.
4. Di halaman repository baru yang masih kosong, klik link **"uploading an existing file"**.
5. Buka folder hasil extract **`nusa-deploy-ready`** di File Explorer, **seleksi semua isi di dalamnya** (`app`, `src`, `data`, `.streamlit`, `requirements.txt`, `pyproject.toml`, `.python-version`, `.gitignore`, `README.md`, `DEPLOY.md`, `ARCHITECTURE.md`) lalu **drag-and-drop** ke kotak upload GitHub.
   > **Penting:** Yang di-drag adalah **isi di dalam folder** `nusa-deploy-ready` sehingga di root repo GitHub terlihat langsung folder `app/`, `src/`, `data/`, `.streamlit/`, dan file `requirements.txt` (bukan terbungkus satu folder lagi).
   >
   > *(Jika folder `.streamlit` atau file `.python-version` tidak terlihat di Windows Explorer, nyalakan centang **View → Show → Hidden items** terlebih dahulu.)*
6. Klik tombol hijau **Commit changes**.

---

## Langkah 2 — Publish di Streamlit Community Cloud

1. Buka [share.streamlit.io](https://share.streamlit.io) lalu klik **Continue with GitHub**.
2. Klik **Create app** → pilih **Yup, I have an app**.
3. Isi 4 kolom berikut:
   - **Repository:** `<username-github-kamu>/nusa-kpnb-dss`
   - **Branch:** `main`
   - **Main file path:** `app/main.py`
   - **App URL (opsional):** ganti sesuai keinginan, misalnya `nusa-kpnb-dss` → URL publik menjadi `https://nusa-kpnb-dss.streamlit.app`
4. Klik **Advanced settings** → pastikan **Python version** = **`3.12`** → klik **Save**.
5. Klik tombol **Deploy!**.

Tunggu ~1–2 menit saat server cloud menginstal dependensi (`requirements.txt`). Setelah selesai, dashboard **NUSA** langsung live dan bisa dibagikan ke siapa saja!

---

## Tips Penting Sebelum Presentasi ke Juri

- **Bangunkan server 10 menit sebelum presentasi:** Streamlit Community Cloud versi gratis menidurkan aplikasi setelah ~24 jam tidak dibuka. Cukup buka link aplikasimu sekali 5–10 menit sebelum presentasi (tunggu ~10–12 detik sampai halaman Overview selesai memuat rekomendasi #1)—setelah itu cache aktif selama 2 jam, sehingga saat juri membuka link bersamaan tampilannya **instan (< 1 detik)**!
- **Isolasi multi-user otomatis:** Jika 5 juri membuka link yang sama bersamaan dan salah satu mengubah angka di *Input Data* atau *Sensitivity*, data juri lain **tidak akan terganggu** karena setiap pengunjung memiliki sesi terpisah.
- **Update di kemudian hari:** Jika ada revisi kode, cukup upload/timpa file yang berubah di GitHub → Streamlit Community Cloud akan otomatis memperbarui website dalam ~30 detik.

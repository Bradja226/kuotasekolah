"""Dashboard Kuota Sekolah SNBP: cari sekolah berdasarkan nama (atau NPSN), lihat kuota siswa eligible.
Jalankan:  streamlit run kuota_sekolah.py
Data: data/kuota_sekolah.csv (diisi dari snpmb.id lewat tombol 'Perbarui data' atau `python kuota_data.py`)."""
import json

import pandas as pd
import streamlit as st

import kuota_data as K

st.set_page_config(page_title="Kuota Sekolah SNBP", page_icon="🏫", layout="wide")


@st.cache_data(show_spinner=False)
def data(_versi):
    return K.muat()


def versi():
    return K.CSV.stat().st_mtime if K.CSV.exists() else 0


st.title("🏫 Kuota Sekolah SNBP")
st.caption("Cari sekolah dengan nama atau NPSN. Sumber: snpmb.id (kuota sekolah SNBP).")

df = data(versi())

with st.expander("🔄 Perbarui data dari SNPMB", expanded=df.empty):
    if df.empty:
        st.info("Data belum ada. Pilih provinsi lalu klik **Ambil data**. Mengambil satu provinsi butuh beberapa menit, "
                "seluruh Indonesia bisa lebih dari 30 menit. Untuk seluruh Indonesia, lebih nyaman menjalankan "
                "`python kuota_data.py` di komputer sendiri lalu mengunggah `data/kuota_sekolah.csv`.")
    sudah = sorted(df["provinsi"].unique()) if not df.empty else []
    if sudah:
        st.caption("Provinsi yang sudah ada datanya: " + ", ".join(sudah))
    pilih = st.multiselect("Provinsi yang diambil", [f"{k} {v}" for k, v in K.PROVINSI.items()],
                           placeholder="Kosong = semua provinsi")
    if st.button("Ambil data", type="primary"):
        kode = [p.split()[0] + "0000" for p in pilih] or None
        bar = st.progress(0.0, text="Menyiapkan daftar kabupaten/kota…")
        try:
            baru, gagal = K.ambil_semua(kode, progres=lambda i, n, t: bar.progress(i / n, text=f"{i}/{n} · {t}"))
            gab = pd.concat([df, baru], ignore_index=True) if not df.empty else baru
            K.simpan(gab)
            data.clear()
            st.success(f"Selesai: {len(baru)} sekolah diambil" + (f", {len(gagal)} kabupaten gagal" if gagal else "") + ".")
            for g in gagal:
                st.warning(f"Gagal: {g[0]} ({g[1]})")
            st.rerun()
        except Exception as e:  # noqa: BLE001
            st.error(f"Gagal mengambil data: {e}")

if df.empty:
    st.stop()

# ------------------------------------------------------------------ filter
c1, c2, c3, c4, c5 = st.columns([3, 2, 2, 1.3, 1.5])
q = c1.text_input("Cari nama sekolah / NPSN", placeholder="mis. cibungbulang, SMAN 1, 20231324")
prov = c2.selectbox("Provinsi", ["Semua"] + sorted(df["provinsi"].unique()))
d1 = df if prov == "Semua" else df[df["provinsi"] == prov]
kab = c3.selectbox("Kabupaten/Kota", ["Semua"] + sorted(d1["kabupaten"].unique()))
jen = c4.selectbox("Jenjang", ["Semua"] + sorted(df["jenjang"].unique()))
akr = c5.selectbox("Akreditasi", ["Semua"] + sorted(a for a in df["akreditasi"].unique() if a))

hasil = d1 if kab == "Semua" else d1[d1["kabupaten"] == kab]
if jen != "Semua":
    hasil = hasil[hasil["jenjang"] == jen]
if akr != "Semua":
    hasil = hasil[hasil["akreditasi"] == akr]
for kata in q.lower().split():
    hasil = hasil[hasil["nama"].str.lower().str.contains(kata, regex=False) | (hasil["npsn"] == kata)]

m1, m2, m3 = st.columns(3)
m1.metric("Sekolah ditemukan", f"{len(hasil):,}".replace(",", "."))
m2.metric("Total siswa", f"{int(hasil['jumlah_siswa'].sum()):,}".replace(",", "."))
m3.metric("Total kuota eligible", f"{int(hasil['kuota_siswa'].sum()):,}".replace(",", "."))

tampil = hasil.rename(columns={"npsn": "NPSN", "nama": "Nama sekolah", "jenjang": "Jenjang", "provinsi": "Provinsi",
                               "kabupaten": "Kabupaten/Kota", "akreditasi": "Akreditasi", "persen_kuota": "Persen kuota",
                               "kadaluarsa": "Akreditasi berlaku s.d.", "jumlah_siswa": "Jumlah siswa",
                               "kuota_siswa": "Kuota siswa (eligible)"}).drop(columns=["rincian"])
st.dataframe(tampil, hide_index=True, use_container_width=True, height=420,
             column_config={"Jumlah siswa": st.column_config.NumberColumn(format="%d"),
                            "Kuota siswa (eligible)": st.column_config.NumberColumn(format="%d")})
st.download_button("⬇️ Unduh hasil (CSV)", tampil.to_csv(index=False).encode("utf-8-sig"), "kuota_sekolah.csv", "text/csv")

# ------------------------------------------------------------------ detail
st.subheader("Detail sekolah")
if hasil.empty:
    st.info("Tidak ada sekolah yang cocok.")
else:
    pilihan = hasil.head(300)
    if len(hasil) > 300:
        st.caption("Menampilkan 300 sekolah pertama untuk dipilih; persempit pencarian untuk hasil lain.")
    idx = st.selectbox("Pilih sekolah", pilihan.index, format_func=lambda i: f"{pilihan.loc[i, 'nama']} · {pilihan.loc[i, 'kabupaten']} · {pilihan.loc[i, 'npsn']}")
    s = pilihan.loc[idx]
    a, b, c, d = st.columns(4)
    a.metric("Akreditasi", s["akreditasi"] or "-")
    b.metric("Persen kuota", s["persen_kuota"] or "-")
    c.metric("Jumlah siswa", "-" if pd.isna(s["jumlah_siswa"]) else int(s["jumlah_siswa"]))
    d.metric("Kuota siswa (eligible)", "-" if pd.isna(s["kuota_siswa"]) else int(s["kuota_siswa"]))
    st.caption(f"NPSN {s['npsn']} · {s['jenjang']} · {s['kabupaten']}, {s['provinsi']}"
               + (f" · akreditasi berlaku s.d. {s['kadaluarsa']}" if s["kadaluarsa"] else ""))
    rinci = json.loads(s["rincian"] or "{}")
    if rinci:
        st.markdown("**Per jurusan / program**")
        st.dataframe(pd.DataFrame([{"Jurusan / program": j, "Jumlah siswa": v["siswa"], "Kuota siswa (eligible)": v["kuota"]}
                                   for j, v in rinci.items()]), hide_index=True, use_container_width=True)
    else:
        st.info("SNPMB belum mencantumkan jumlah siswa dan kuota untuk sekolah ini.")

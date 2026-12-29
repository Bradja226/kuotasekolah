"""Dashboard Kuota Sekolah SNBP: cari sekolah berdasarkan nama (atau NPSN), lihat akreditasi dan persen kuota eligible.
Jalankan:  streamlit run kuota_sekolah.py
Data: data/kuota_sekolah.csv (seluruh Indonesia, dari snpmb.id). Jumlah siswa & kuota siswa per sekolah diambil
langsung dari SNPMB lewat tombol di bagian Detail."""
import json

import pandas as pd
import streamlit as st

import kuota_data as K

st.set_page_config(page_title="Kuota Sekolah SNBP", page_icon="🏫", layout="wide")


@st.cache_data(show_spinner=False)
def data(versi_file):
    return K.muat()


@st.cache_data(ttl=3600, show_spinner=False)
def detail_live(npsn):
    """Jumlah siswa & kuota siswa (per jurusan) satu sekolah langsung dari SNPMB."""
    j = K.ambil(npsn, 3, coba=3)
    if isinstance(j, dict) and isinstance(j.get("data"), dict):
        j = j["data"]
    return K.baris_sekolah(j, "", "")


df = data(K.CSV.stat().st_mtime if K.CSV.exists() else 0)

st.title("🏫 Kuota Sekolah SNBP")
if df.empty:
    st.error("File data/kuota_sekolah.csv tidak ditemukan.")
    st.stop()
st.caption(f"{len(df):,} sekolah/madrasah di {df['provinsi'].nunique()} wilayah. Sumber: snpmb.id (kuota sekolah SNBP).".replace(",", "."))

# ------------------------------------------------------------------ filter & pencarian
q = st.text_input("🔍 Cari sekolah", placeholder="Ketik nama sekolah, NPSN, kabupaten, atau provinsi. Contoh: sman 1 cibungbulang",
                  label_visibility="collapsed")


@st.cache_data(show_spinner=False)
def jerami(versi_file):
    """Teks gabungan per sekolah (nama, NPSN, jenjang, kabupaten, provinsi) untuk pencarian umum."""
    return (df["nama"] + " " + df["npsn"] + " " + df["jenjang"] + " " + df["kabupaten"] + " " + df["provinsi"]).str.lower()


hasil = df
for kata in q.lower().split():
    hasil = hasil[jerami(K.CSV.stat().st_mtime).loc[hasil.index].str.contains(kata, regex=False)]

with st.expander("Filter tambahan (opsional)"):
    c2, c3 = st.columns(2)
    prov = c2.selectbox("Provinsi", ["Semua"] + sorted(hasil["provinsi"].unique()))
    if prov != "Semua":
        hasil = hasil[hasil["provinsi"] == prov]
    kab = c3.selectbox("Kabupaten/Kota", ["Semua"] + sorted(hasil["kabupaten"].unique()))
    if kab != "Semua":
        hasil = hasil[hasil["kabupaten"] == kab]
    c4, c5, c6 = st.columns(3)
    jen = c4.selectbox("Jenjang", ["Semua"] + sorted(hasil["jenjang"].unique()))
    akr = c5.selectbox("Akreditasi", ["Semua"] + sorted(a for a in hasil["akreditasi"].unique() if a) + ["(belum ada)"])
    kp = c6.selectbox("Persen kuota", ["Semua"] + sorted(p for p in hasil["persen_kuota"].unique() if p))
    if jen != "Semua":
        hasil = hasil[hasil["jenjang"] == jen]
    if akr == "(belum ada)":
        hasil = hasil[hasil["akreditasi"] == ""]
    elif akr != "Semua":
        hasil = hasil[hasil["akreditasi"] == akr]
    if kp != "Semua":
        hasil = hasil[hasil["persen_kuota"] == kp]

n = len(hasil)
m1, m2, m3, m4 = st.columns(4)
m1.metric("Sekolah ditemukan", f"{n:,}".replace(",", "."))
for col, a in zip((m2, m3, m4), ("A", "B", "C")):
    col.metric(f"Akreditasi {a}", f"{int((hasil['akreditasi'] == a).sum()):,}".replace(",", "."))

tampil = hasil.rename(columns={"npsn": "NPSN", "nama": "Nama sekolah", "jenjang": "Jenjang", "provinsi": "Provinsi",
                               "kabupaten": "Kabupaten/Kota", "akreditasi": "Akreditasi", "persen_kuota": "Persen kuota",
                               "kadaluarsa": "Akreditasi berlaku s.d.", "jumlah_siswa": "Jumlah siswa",
                               "kuota_siswa": "Kuota siswa (eligible)"}).drop(columns=["rincian"])
if tampil["Jumlah siswa"].isna().all():
    tampil = tampil.drop(columns=["Jumlah siswa", "Kuota siswa (eligible)", "Akreditasi berlaku s.d."])
st.dataframe(tampil, hide_index=True, use_container_width=True, height=420)
st.download_button("⬇️ Unduh hasil (CSV)", tampil.to_csv(index=False).encode("utf-8-sig"), "kuota_sekolah.csv", "text/csv")

# ------------------------------------------------------------------ detail
st.subheader("Detail sekolah")
if hasil.empty:
    st.info("Tidak ada sekolah yang cocok.")
    st.stop()
pilihan = hasil.head(300)
if n > 300:
    st.caption("Menampilkan 300 sekolah pertama untuk dipilih; ketik lebih spesifik untuk hasil lain.")
idx = st.selectbox("Pilih sekolah", pilihan.index, format_func=lambda i: f"{pilihan.loc[i, 'nama']} · {pilihan.loc[i, 'kabupaten']} · {pilihan.loc[i, 'npsn']}")
s = pilihan.loc[idx].copy()
st.markdown(f"**{s['nama']}**  \nNPSN {s['npsn']} · {s['jenjang']} · {s['kabupaten']}, {s['provinsi']}")

if pd.isna(s["jumlah_siswa"]):
    if st.button("Ambil jumlah siswa & kuota siswa dari SNPMB", type="primary", key=f"live_{s['npsn']}"):
        try:
            with st.spinner("Mengambil dari SNPMB…"):
                st.session_state[f"live_{s['npsn']}"] = detail_live(s["npsn"])
        except Exception as e:  # noqa: BLE001
            st.error(f"Gagal mengambil dari SNPMB: {e}")
    live = st.session_state.get(f"live_{s['npsn']}")
    if live:
        for k in ("jumlah_siswa", "kuota_siswa", "kadaluarsa", "rincian", "akreditasi", "persen_kuota"):
            s[k] = live[k]
a, b, c, d = st.columns(4)
a.metric("Akreditasi", s["akreditasi"] or "-")
b.metric("Persen kuota", s["persen_kuota"] or "-")
c.metric("Jumlah siswa", "-" if pd.isna(s["jumlah_siswa"]) else int(s["jumlah_siswa"]))
d.metric("Kuota siswa (eligible)", "-" if pd.isna(s["kuota_siswa"]) else int(s["kuota_siswa"]))
if s["kadaluarsa"]:
    st.caption(f"Akreditasi berlaku sampai {s['kadaluarsa']}")
rinci = json.loads(s["rincian"] or "{}") if isinstance(s["rincian"], str) else {}
if rinci:
    st.markdown("**Per jurusan / program**")
    st.dataframe(pd.DataFrame([{"Jurusan / program": j, "Jumlah siswa": v["siswa"], "Kuota siswa (eligible)": v["kuota"]}
                               for j, v in rinci.items()]), hide_index=True, use_container_width=True)
elif pd.isna(s["jumlah_siswa"]):
    st.caption("Klik tombol di atas untuk melihat jumlah siswa dan kuota siswa sekolah ini.")

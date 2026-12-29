"""Dashboard Kuota Sekolah SNBP: ketik nama sekolah, langsung tampil detail (ringan & cepat)."""
import json
import re

import pandas as pd
import streamlit as st

import kuota_data as K

st.set_page_config(page_title="Kuota Sekolah SNBP", page_icon="🏫", layout="centered")


def normalisasi(teks: str) -> str:
    teks = str(teks).lower()
    teks = re.sub(r"[.\-,/]+", " ", teks)
    teks = teks.replace("sma negeri", "sman").replace("sma n ", "sman ")
    teks = teks.replace("smas ", "sma ").replace("smks ", "smk ")
    teks = teks.replace("smk negeri", "smkn").replace("smk n ", "smkn ")
    teks = teks.replace("ma negeri", "man").replace("ma n ", "man ")
    return " ".join(teks.split())


@st.cache_data(show_spinner=False)
def load_data(versi_file):
    df = K.muat()
    if not df.empty:
        # Hanya cocokkan nama sekolah (tanpa NPSN, kabupaten, atau provinsi)
        df["_cari_nama"] = df["nama"].astype(str).map(normalisasi)
        df["_label"] = (
            df["nama"].astype(str)
            + " · "
            + df["kabupaten"].astype(str)
            + " · "
            + df["npsn"].astype(str)
        )
    return df


versi = K.CSV.stat().st_mtime if K.CSV.exists() else 0
df = load_data(versi)

st.title("🏫 Kuota Sekolah SNBP")
if df.empty:
    st.error("File data/kuota_sekolah.csv tidak ditemukan.")
    st.stop()

st.caption(
    f"{len(df):,} sekolah/madrasah di {df['provinsi'].nunique()} wilayah. Sumber: snpmb.id.".replace(",", ".")
)

# 1 kotak pencarian ringan (langsung ketik & Enter, tidak bikin browser lag/blank)
q = st.text_input(
    "Cari Nama Sekolah",
    placeholder="Ketik nama sekolah lalu tekan Enter. Contoh: sman 2 bandar lampung",
).strip()

if not q:
    st.info("Ketik nama sekolah lalu tekan **Enter** untuk melihat detail kuota.")
    st.stop()

kata_list = normalisasi(q).split()
hasil = df
for kata in kata_list:
    hasil = hasil[hasil["_cari_nama"].str.contains(kata, regex=False)]
    if hasil.empty:
        break

if hasil.empty:
    st.warning(f"Sekolah dengan nama '{q}' tidak ditemukan di data.")
    st.stop()

# Jika hanya 1 hasil cocok, langsung tampil detailnya.
# Jika ada beberapa yang mirip, tampilkan dropdown kecil (maks 15) tanpa list/tabel panjang.
if len(hasil) == 1:
    s = hasil.iloc[0].copy()
else:
    pilihan = hasil.head(15)
    idx = st.selectbox(
        f"Ditemukan {len(hasil)} sekolah cocok (pilih salah satu):",
        options=pilihan.index,
        format_func=lambda i: pilihan.loc[i, "_label"],
    )
    s = pilihan.loc[idx].copy()

st.divider()
st.subheader(s["nama"])
st.caption(f"NPSN {s['npsn']} · {s['jenjang']} · {s['kabupaten']}, {s['provinsi']}")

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
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Jurusan / program": j,
                    "Jumlah siswa": v["siswa"],
                    "Kuota siswa (eligible)": v["kuota"],
                }
                for j, v in rinci.items()
            ]
        ),
        hide_index=True,
        use_container_width=True,
    )
elif pd.isna(s["jumlah_siswa"]):
    if st.button("Ambil jumlah siswa & kuota dari SNPMB", type="primary"):
        with st.spinner("Mengambil…"):
            try:
                j = K.ambil(s["npsn"], 3, coba=1, timeout=6)
                if isinstance(j, dict) and isinstance(j.get("data"), dict):
                    j = j["data"]
                live = K.baris_sekolah(j, "", "")
                st.success(
                    f"Jumlah siswa: {live['jumlah_siswa']} | Kuota siswa: {live['kuota_siswa']}"
                )
            except Exception:
                st.error("Server SNPMB sedang lambat/tidak merespons. Coba lagi nanti.")

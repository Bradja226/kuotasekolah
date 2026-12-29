"""Dashboard Kuota Sekolah SNBP: 1 kotak pencarian live (ringan, akurat, tanpa lag dengan streamlit-searchbox).
Jalankan:  streamlit run kuota_sekolah.py
Data: data/kuota_sekolah.csv (seluruh Indonesia, dari snpmb.id)."""
import json

import pandas as pd
import streamlit as st
from streamlit_searchbox import st_searchbox

import kuota_data as K

st.set_page_config(page_title="Kuota Sekolah SNBP", page_icon="🏫", layout="centered")


@st.cache_data(show_spinner=False)
def load_data(versi_file):
    df = K.muat()
    if not df.empty:
        # Pisahkan kolom pencarian nama/lokasi dan NPSN agar angka di nama sekolah
        # (mis. "sman 8 bogor") tidak salah menangkap NPSN yang mengandung angka "8"
        df["_cari_nama"] = (
            df["nama"].astype(str)
            + " "
            + df["kabupaten"].astype(str)
            + " "
            + df["provinsi"].astype(str)
        ).str.lower()
        df["_cari_npsn"] = df["npsn"].astype(str).str.lower()
        df["_label"] = (
            df["nama"].astype(str)
            + " · "
            + df["kabupaten"].astype(str)
            + " · "
            + df["npsn"].astype(str)
        )
    return df


@st.cache_data(ttl=3600, show_spinner=False)
def detail_live(npsn):
    """Jumlah siswa & kuota siswa (per jurusan) satu sekolah langsung dari SNPMB."""
    j = K.ambil(npsn, 3, coba=3)
    if isinstance(j, dict) and isinstance(j.get("data"), dict):
        j = j["data"]
    return K.baris_sekolah(j, "", "")


versi = K.CSV.stat().st_mtime if K.CSV.exists() else 0
df = load_data(versi)

st.title("🏫 Kuota Sekolah SNBP")
if df.empty:
    st.error("File data/kuota_sekolah.csv tidak ditemukan.")
    st.stop()

st.caption(
    f"{len(df):,} sekolah/madrasah di {df['provinsi'].nunique()} wilayah. Sumber: snpmb.id.".replace(",", ".")
)


def cari_sekolah(searchterm: str):
    """Filter di server Python dan kembalikan maksimal 10 hasil paling cocok."""
    if not searchterm or len(searchterm.strip()) < 2:
        return []
    q = searchterm.strip().lower()
    if q.isdigit():
        hasil = df[df["_cari_npsn"].str.contains(q, regex=False)]
    else:
        hasil = df
        for kata in q.split():
            hasil = hasil[hasil["_cari_nama"].str.contains(kata, regex=False)]
            if hasil.empty:
                return []
    top = hasil.head(10)
    return list(zip(top["_label"].tolist(), top.index.tolist()))


# 1 kotak pencarian langsung tanpa lag & tanpa fuzzy ngaco
idx = st_searchbox(
    cari_sekolah,
    placeholder="Ketik nama sekolah, kabupaten, atau NPSN. Contoh: sman 8 bogor",
    key="search_sekolah",
    clear_on_submit=False,
)

if idx is None:
    st.info("Ketik minimal 2 huruf nama sekolah atau NPSN lalu pilih dari daftar.")
    st.stop()

# Langsung tampilkan detail sekolah yang dipilih
s = df.loc[idx].copy()

if pd.isna(s["jumlah_siswa"]):
    with st.spinner("Mengambil detail jumlah siswa & kuota siswa dari SNPMB…"):
        try:
            live = detail_live(s["npsn"])
            for k in ("jumlah_siswa", "kuota_siswa", "kadaluarsa", "rincian", "akreditasi", "persen_kuota"):
                if live.get(k) not in (None, ""):
                    s[k] = live[k]
        except Exception as e:  # noqa: BLE001
            st.warning(f"Gagal mengambil detail terbaru dari SNPMB: {e}")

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
                {"Jurusan / program": j, "Jumlah siswa": v["siswa"], "Kuota siswa (eligible)": v["kuota"]}
                for j, v in rinci.items()
            ]
        ),
        hide_index=True,
        use_container_width=True,
    )

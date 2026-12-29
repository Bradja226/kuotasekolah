"""Dashboard Kuota Sekolah SNBP: ketik nama sekolah atau NPSN, langsung tampil detailnya (ringan & cepat).
Jalankan:  streamlit run kuota_sekolah.py
Data: data/kuota_sekolah.csv (seluruh Indonesia, dari snpmb.id)."""
import json

import pandas as pd
import streamlit as st

import kuota_data as K

st.set_page_config(page_title="Kuota Sekolah SNBP", page_icon="🏫", layout="centered")


@st.cache_data(show_spinner=False)
def load_data(versi_file):
    df = K.muat()
    if not df.empty:
        # Simpan teks pencarian di kolom tersembunyi agar filter di Python instan
        df["_cari"] = (
            df["nama"].astype(str)
            + " "
            + df["npsn"].astype(str)
            + " "
            + df["kabupaten"].astype(str)
            + " "
            + df["provinsi"].astype(str)
        ).str.lower()
    return df


@st.cache_data(ttl=3600, show_spinner=False)
def detail_live(npsn):
    """Jumlah siswa & kuota siswa (per jurusan) satu sekolah langsung dari SNPMB."""
    j = K.ambil(npsn, 3, coba=3)
    if isinstance(j, dict) and isinstance(j.get("data"), dict):
        j = j["data"]
    return K.baris_sekolah(j, "", "")


df = load_data(K.CSV.stat().st_mtime if K.CSV.exists() else 0)

st.title("🏫 Kuota Sekolah SNBP")
if df.empty:
    st.error("File data/kuota_sekolah.csv tidak ditemukan.")
    st.stop()
st.caption(
    f"{len(df):,} sekolah/madrasah di {df['provinsi'].nunique()} wilayah. Sumber: snpmb.id.".replace(",", ".")
)

# ------------------------------------------------------------------ pencarian ringan (tanpa lag)
q = st.text_input(
    "Cari Nama Sekolah atau NPSN",
    placeholder="Contoh: sman 1 cibungbulang  atau  20200690",
).strip()

if not q:
    st.info("Ketik nama sekolah atau NPSN lalu tekan **Enter** untuk melihat detail kuota.")
    st.stop()

# Filter instan di Python (tidak mengirim 38.000 baris ke browser)
hasil = df
for kata in q.lower().split():
    hasil = hasil[hasil["_cari"].str.contains(kata, regex=False)]

if hasil.empty:
    st.warning(f"Tidak ada sekolah yang cocok dengan '{q}'.")
    st.stop()

# ------------------------------------------------------------------ langsung pilih sekolah teratas
if len(hasil) == 1:
    s = hasil.iloc[0].copy()
else:
    pilihan = hasil.head(15)
    idx = st.selectbox(
        f"Ditemukan {len(hasil)} sekolah (menampilkan {len(pilihan)} teratas). Pilih salah satu:",
        options=pilihan.index,
        format_func=lambda i: f"{pilihan.loc[i, 'nama']} · {pilihan.loc[i, 'kabupaten']} · {pilihan.loc[i, 'npsn']}",
    )
    s = pilihan.loc[idx].copy()

# Ambil detail live jika belum ada di CSV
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

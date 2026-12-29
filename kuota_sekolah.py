"""Dashboard Kuota Sekolah SNBP: cari sekolah berdasarkan nama (atau NPSN), lihat kuota siswa eligible.
Jalankan:  streamlit run kuota_sekolah.py
Data: data/kuota_sekolah.csv (diisi dari snpmb.id lewat tombol 'Perbarui data' atau `python kuota_data.py`)."""
import json

import pandas as pd
import streamlit as st

import kuota_data as K

st.set_page_config(page_title="Kuota Sekolah SNBP", page_icon="🏫", layout="wide")


@st.cache_data(show_spinner=False)
def data(versi_file):
    return K.muat()


def versi():
    return K.CSV.stat().st_mtime if K.CSV.exists() else 0


@st.cache_data(ttl=86400, show_spinner=False)
def kab_provinsi(kode):
    return K.daftar_kab(kode)


NAMA2KODE = {v: f"{k}0000" for k, v in K.PROVINSI.items()}

st.title("🏫 Kuota Sekolah SNBP")
st.caption("Cari sekolah dengan nama atau NPSN, lihat kuota siswa eligible. Sumber: snpmb.id. "
           "Pilih provinsi dan kabupaten/kota; datanya diambil sekali (beberapa detik) lalu tersimpan.")

df = data(versi())

# ------------------------------------------------------------------ pilih wilayah (data diambil seperlunya)
w1, w2 = st.columns(2)
daftar_prov = ["Semua (data yang sudah tersimpan)"] + list(K.PROVINSI.values())
prov = w1.selectbox("Provinsi", daftar_prov, index=(daftar_prov.index("Jawa Barat") if df.empty else 0))
semua_data = prov.startswith("Semua")
kab = "Semua"
if not semua_data:
    kode_prov = NAMA2KODE[prov]
    try:
        kabs = kab_provinsi(kode_prov)
    except Exception as e:  # noqa: BLE001
        kabs = []
        w2.error(f"Daftar kabupaten/kota gagal diambil: {e}")
    sudah_kab = set(df.loc[df["provinsi"] == prov, "kabupaten"]) if not df.empty else set()
    kab = w2.selectbox("Kabupaten/Kota", ["Semua"] + [f"{n}{' ✓' if n in sudah_kab else ''}" for _, n in kabs],
                       help="✓ = datanya sudah tersimpan (langsung tampil).").replace(" ✓", "")
    peta = {n: k for k, n in kabs}
    if kab != "Semua" and kab not in sudah_kab and kab in peta:
        with st.spinner(f"Mengambil data {kab}…"):
            try:
                baru = K.ambil_kabupaten(peta[kab], prov, kab)
                K.simpan(K.gabung(df, pd.DataFrame(baru, columns=K.KOLOM)))
                data.clear()
                st.rerun()
            except RuntimeError as e:
                st.error(f"Gagal mengambil data {kab}: {e}")
    if kab == "Semua" and kabs:
        belum = [(k, n) for k, n in kabs if n not in sudah_kab]
        if belum:
            if st.button(f"Ambil {len(belum)} kabupaten/kota {prov} yang belum tersimpan", type="primary"):
                bar = st.progress(0.0, text="Mengambil…")
                baru, gagal = K.ambil_banyak([(k, prov, n) for k, n in belum],
                                             progres=lambda i, n_, t: bar.progress(i / n_, text=f"{i}/{n_} · {t}"))
                K.simpan(K.gabung(df, baru))
                data.clear()
                for g in gagal:
                    st.warning(f"Gagal: {g[0]} ({g[1]})")
                st.rerun()
if df.empty:
    st.info("Pilih provinsi dan kabupaten/kota di atas untuk mulai.")
    st.stop()

# ------------------------------------------------------------------ filter & pencarian
c1, c3, c4, c5 = st.columns([3, 2, 1.3, 1.5])
q = c1.text_input("Cari nama sekolah / NPSN", placeholder="mis. cibungbulang, SMAN 1, 20231324")
hasil = df if semua_data else df[df["provinsi"] == prov]
if kab != "Semua":
    hasil = hasil[hasil["kabupaten"] == kab]
elif semua_data:
    kb = c3.selectbox("Kabupaten/Kota", ["Semua"] + sorted(hasil["kabupaten"].unique()))
    if kb != "Semua":
        hasil = hasil[hasil["kabupaten"] == kb]
jen = c4.selectbox("Jenjang", ["Semua"] + sorted(df["jenjang"].unique()))
akr = c5.selectbox("Akreditasi", ["Semua"] + sorted(a for a in df["akreditasi"].unique() if a))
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
with st.expander("💾 Simpan seluruh data agar tidak hilang"):
    st.write(f"Data tersimpan saat ini: **{len(df):,}** sekolah dari **{df['kabupaten'].nunique()}** kabupaten/kota.".replace(",", "."))
    st.caption("Di Streamlit Cloud, data yang diambil bisa hilang saat aplikasi restart. Unduh file ini, lalu unggah ke GitHub "
               "(Add file → Upload files) dengan nama `data/kuota_sekolah.csv`, menimpa yang lama. Setelah itu data selalu ada.")
    st.download_button("⬇️ Unduh seluruh data (kuota_sekolah.csv)", K.CSV.read_bytes() if K.CSV.exists() else b"",
                       "kuota_sekolah.csv", "text/csv", type="primary", key="dl_semua")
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

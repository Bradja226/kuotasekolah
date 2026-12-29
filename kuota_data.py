"""Pengambilan & pengolahan data kuota sekolah SNBP dari snpmb.id (tanpa Streamlit, bisa dipakai dari terminal).

Alamat data (diamati dari situs SNPMB; isi respons berupa JSON yang di-Base64):
  https://snpmb.id/ajax/id:{kode_provinsi}/master:1   -> daftar kabupaten/kota di satu provinsi
  https://snpmb.id/ajax/id:{kode_kabupaten}/master:2  -> SEMUA sekolah di kabupaten itu (NPSN, nama, akreditasi, kuota, per jurusan)
  https://snpmb.id/ajax/id:{npsn}/master:3            -> detail satu sekolah
Kode provinsi berbentuk 020000 (Jawa Barat); kode kabupaten 020500 (Kab. Bogor).
"""
import base64
import json
import random
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

BASE = "https://snpmb.id/ajax/id:{id}/master:{n}"
CSV = Path(__file__).parent / "data" / "kuota_sekolah.csv"
KOLOM = ["npsn", "nama", "jenjang", "provinsi", "kabupaten", "akreditasi", "persen_kuota", "kadaluarsa",
         "jumlah_siswa", "kuota_siswa", "rincian"]

# Kode provinsi sistem SNPMB (sama dengan kode wilayah Kemendikbud). Kode di luar daftar tetap diambil,
# hanya diberi nama "Provinsi kode NN".
PROVINSI = {
    "01": "DKI Jakarta", "02": "Jawa Barat", "03": "Jawa Tengah", "04": "DI Yogyakarta", "05": "Jawa Timur",
    "06": "Aceh", "07": "Sumatera Utara", "08": "Sumatera Barat", "09": "Riau", "10": "Jambi",
    "11": "Sumatera Selatan", "12": "Lampung", "13": "Kalimantan Barat", "14": "Kalimantan Tengah",
    "15": "Kalimantan Selatan", "16": "Kalimantan Timur", "17": "Sulawesi Utara", "18": "Sulawesi Tengah",
    "19": "Sulawesi Selatan", "20": "Sulawesi Tenggara", "21": "Maluku", "22": "Bali",
    "23": "Nusa Tenggara Barat", "24": "Nusa Tenggara Timur", "25": "Papua", "26": "Bengkulu",
    "27": "Maluku Utara", "28": "Banten", "29": "Kepulauan Bangka Belitung", "30": "Gorontalo",
    "31": "Kepulauan Riau", "32": "Papua Barat", "33": "Sulawesi Barat", "34": "Kalimantan Utara"}


def ambil(id_, n, coba=5, jeda=1.5, timeout=40):
    """Ambil & urai satu respons. Respons kosong (server membatasi permintaan) diulang dengan jeda yang makin lama."""
    url = BASE.format(id=id_, n=n)
    err = None
    for i in range(coba):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
                "X-Requested-With": "XMLHttpRequest", "Referer": "https://snpmb.id/snbp/kuota-sekolah",
                "Accept": "*/*", "Accept-Language": "id,en;q=0.8"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status = r.status
                mentah = r.read().strip()
            if not mentah:
                raise ValueError(f"respons kosong (HTTP {status})")
            return urai(mentah)
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(jeda * (2 ** i) + random.random())
    raise RuntimeError(f"Gagal mengambil {url}: {err}")


def urai(mentah):
    if isinstance(mentah, bytes):
        mentah = mentah.decode("utf-8", "replace")
    mentah = mentah.strip()
    try:
        return json.loads(mentah)                       # sudah JSON biasa
    except ValueError:
        return json.loads(base64.b64decode(mentah + "=" * (-len(mentah) % 4)).decode("utf-8"))


def jenjang_dari_nama(nama):
    t = re.split(r"[\s.]+", str(nama).strip().upper())[0] if str(nama).strip() else ""
    if t.startswith("SMK"):
        return "SMK"
    if t.startswith("SMA") or t.startswith("SMTA"):
        return "SMA"
    if t in ("MAN", "MAS", "MA", "MAK", "MAKN", "MAKS") or t.startswith("MA"):
        return "MA"
    if t.startswith("SLB") or t.startswith("SMALB"):
        return "SLB"
    return "Lainnya"


def _int(v):
    try:
        return int(re.sub(r"\D", "", str(v)) or 0)
    except ValueError:
        return 0


def baris_sekolah(info, prov, kab):
    """Satu entri master:2/master:3 -> satu baris tabel."""
    siswa = info.get("jumlah total siswa") or {}
    kuota = info.get("kuota siswa") or {}
    if not isinstance(siswa, dict):
        siswa = {"Umum": siswa}
    if not isinstance(kuota, dict):
        kuota = {"Umum": kuota}
    rinci = {j: {"siswa": _int(siswa.get(j)), "kuota": _int(kuota.get(j))} for j in {*siswa, *kuota}}
    nama = str(info.get("nama sekolah", "")).strip()
    return {"npsn": str(info.get("npsn", "")).strip(), "nama": nama, "jenjang": jenjang_dari_nama(nama),
            "provinsi": prov, "kabupaten": kab, "akreditasi": str(info.get("akreditasi", "")).strip(),
            "persen_kuota": str(info.get("persen kuota", "")).strip(), "kadaluarsa": str(info.get("tanggal kadaluarsa", "")).strip(),
            "jumlah_siswa": sum(v["siswa"] for v in rinci.values()) if rinci else None,
            "kuota_siswa": sum(v["kuota"] for v in rinci.values()) if rinci else None,
            "rincian": json.dumps(rinci, ensure_ascii=False)}


def daftar_kab(kode_prov):
    """[(kode_kab, nama_kab)] untuk satu provinsi (1 permintaan, ringan)."""
    j = ambil(kode_prov, 1)
    data = j.get("data") if isinstance(j, dict) else j
    return [(d["Kode_Kab"], d["Nama_Kab"]) for d in (data or []) if "Kode_Kab" in d]


def ambil_kabupaten(kode_kab, prov, nama_kab):
    j = ambil(kode_kab, 2)
    if isinstance(j, dict) and isinstance(j.get("data"), dict):
        j = j["data"]
    return [baris_sekolah(v, prov, nama_kab) for v in j.values() if isinstance(v, dict) and v.get("npsn")]


def _tugas(t):
    time.sleep(random.uniform(0.1, 0.5))          # jeda kecil agar tidak memicu pembatasan server
    return ambil_kabupaten(*t)


def ambil_banyak(tugas, pekerja=3, progres=None, per_hasil=None):
    """tugas = [(kode_kab, nama_provinsi, nama_kab)]. Paralel secukupnya (default 3). per_hasil(DataFrame_sebagian)
    dipanggil tiap kabupaten selesai (untuk menyimpan bertahap). Mengembalikan (DataFrame, [(nama_kab, pesan_error)])."""
    baris, gagal = [], []
    with ThreadPoolExecutor(max_workers=pekerja) as ex:
        fut = {ex.submit(_tugas, t): t for t in tugas}
        for i, f in enumerate(as_completed(fut), 1):
            t = fut[f]
            try:
                hasil = f.result()
                baris += hasil
                if per_hasil:
                    per_hasil(pd.DataFrame(hasil, columns=KOLOM))
            except Exception as e:  # noqa: BLE001
                gagal.append((t[2], str(e)))
            if progres:
                progres(i, len(tugas), t[2] + ("" if not gagal or gagal[-1][0] != t[2] else "  (GAGAL)"))
    return pd.DataFrame(baris, columns=KOLOM), gagal


def ambil_semua(kode_provinsi=None, pekerja=3, progres=None, lewati=None, per_hasil=None):
    """Seluruh sekolah di provinsi tertentu (mis. ['020000']) atau semua provinsi. Tanpa menebak kode: memakai PROVINSI."""
    kodes = kode_provinsi or [f"{k}0000" for k in PROVINSI]
    tugas, gagal = [], []
    for kode in kodes:
        nama = PROVINSI.get(kode[:2], f"Provinsi kode {kode[:2]}")
        try:
            tugas += [(kab, nama, nk) for kab, nk in daftar_kab(kode) if (nama, nk) not in (lewati or set())]
        except RuntimeError as e:
            gagal.append((nama, str(e)))
    df, g2 = ambil_banyak(tugas, pekerja, progres, per_hasil)
    return df, gagal + g2


def gabung(lama, baru):
    """Gabungkan; data baru menggantikan data lama dengan NPSN sama."""
    if lama is None or lama.empty:
        return baru
    return pd.concat([lama, baru], ignore_index=True).drop_duplicates("npsn", keep="last")


def simpan(df, path=CSV):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.drop_duplicates("npsn").sort_values(["provinsi", "kabupaten", "nama"]).to_csv(path, index=False, encoding="utf-8-sig")


def muat(path=CSV):
    if not Path(path).exists():
        return pd.DataFrame(columns=KOLOM)
    df = pd.read_csv(path, dtype={"npsn": str}, keep_default_na=False)
    for c in ("jumlah_siswa", "kuota_siswa"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


if __name__ == "__main__":
    import sys

    kode = [x for x in sys.argv[1:] if x.isdigit()] or None     # contoh: python kuota_data.py 020000 030000
    ulang = "--ulang" in sys.argv                                # ambil ulang semuanya (default: lanjutkan yang belum ada)
    ada = muat()
    lewati = set() if ulang or ada.empty else set(zip(ada["provinsi"], ada["kabupaten"]))
    gudang = {"df": ada, "n": 0}

    def simpan_bertahap(part):
        gudang["df"] = gabung(gudang["df"], part)
        gudang["n"] += 1
        if gudang["n"] % 10 == 0:
            simpan(gudang["df"])

    df, gagal = ambil_semua(kode, progres=lambda i, n, t: print(f"[{i}/{n}] {t}", flush=True),
                            lewati=lewati, per_hasil=simpan_bertahap)
    simpan(gudang["df"])
    print(f"Selesai. Total tersimpan: {len(gudang['df'])} sekolah di {CSV}. Kabupaten gagal: {len(gagal)}")
    for g in gagal:
        print("  gagal:", g[0], "-", g[1][-120:])
    if gagal:
        print("Jalankan perintah yang sama lagi untuk mengulang hanya yang gagal (yang sudah berhasil dilewati).")

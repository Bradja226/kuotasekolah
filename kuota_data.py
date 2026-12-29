"""Pengambilan & pengolahan data kuota sekolah SNBP dari snpmb.id (tanpa Streamlit, bisa dipakai dari terminal).

Alamat data (diamati dari situs SNPMB; isi respons berupa JSON yang di-Base64):
  https://snpmb.id/ajax/id:{kode_provinsi}/master:1   -> daftar kabupaten/kota di satu provinsi
  https://snpmb.id/ajax/id:{kode_kabupaten}/master:2  -> SEMUA sekolah di kabupaten itu (NPSN, nama, akreditasi, kuota, per jurusan)
  https://snpmb.id/ajax/id:{npsn}/master:3            -> detail satu sekolah
Kode provinsi berbentuk 020000 (Jawa Barat); kode kabupaten 020500 (Kab. Bogor).
"""
import base64
import json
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


def ambil(id_, n, coba=3, jeda=1.5, timeout=60):
    """Ambil & urai satu respons. Mengembalikan objek JSON (dict/list)."""
    url = BASE.format(id=id_, n=n)
    err = None
    for i in range(coba):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                mentah = r.read().strip()
            return urai(mentah)
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(jeda * (i + 1))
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


def daftar_provinsi(kode_maks=45, progres=None):
    """[(kode_provinsi, nama_provinsi, [(kode_kab, nama_kab), ...])] untuk provinsi yang ada datanya."""
    hasil = []
    for k in range(1, kode_maks + 1):
        kode = f"{k:02d}0000"
        try:
            j = ambil(kode, 1, coba=2)
        except RuntimeError:
            continue
        data = j.get("data") if isinstance(j, dict) else j
        if not data:
            continue
        kab = [(d["Kode_Kab"], d["Nama_Kab"]) for d in data if "Kode_Kab" in d]
        if kab:
            hasil.append((kode, PROVINSI.get(f"{k:02d}", f"Provinsi kode {k:02d}"), kab))
            if progres:
                progres(f"Provinsi {hasil[-1][1]}: {len(kab)} kabupaten/kota")
    return hasil


def ambil_kabupaten(kode_kab, prov, nama_kab):
    j = ambil(kode_kab, 2)
    if isinstance(j, dict) and isinstance(j.get("data"), dict):
        j = j["data"]
    return [baris_sekolah(v, prov, nama_kab) for v in j.values() if isinstance(v, dict) and v.get("npsn")]


def ambil_semua(kode_provinsi=None, pekerja=4, progres=None):
    """Ambil seluruh sekolah (atau hanya provinsi tertentu, mis. ['020000']). progres(selesai, total, teks)."""
    daftar = [p for p in daftar_provinsi() if not kode_provinsi or p[0] in kode_provinsi]
    tugas = [(kab, prov, nama_kab) for _, prov, kabs in daftar for kab, nama_kab in kabs]
    baris, gagal = [], []
    with ThreadPoolExecutor(max_workers=pekerja) as ex:
        fut = {ex.submit(ambil_kabupaten, *t): t for t in tugas}
        for i, f in enumerate(as_completed(fut), 1):
            t = fut[f]
            try:
                baris += f.result()
            except Exception as e:  # noqa: BLE001
                gagal.append((t[2], str(e)))
            if progres:
                progres(i, len(tugas), t[2])
    return pd.DataFrame(baris, columns=KOLOM), gagal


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

    kode = sys.argv[1:] or None     # contoh: python kuota_data.py 020000 030000
    df, gagal = ambil_semua(kode, progres=lambda i, n, t: print(f"[{i}/{n}] {t}", flush=True))
    if CSV.exists() and kode:       # gabungkan dengan data lama bila hanya sebagian provinsi
        df = pd.concat([muat(), df], ignore_index=True)
    simpan(df)
    print(f"Tersimpan {len(df)} sekolah ke {CSV}. Gagal: {len(gagal)}")
    for g in gagal:
        print("  gagal:", g)

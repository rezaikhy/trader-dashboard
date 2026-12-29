"""Uji tanpa internet: python test_app.py"""
import datetime as dt
import json
import os
import tempfile

os.environ["TRADER_DATA"] = tempfile.mkdtemp()
import app  # noqa: E402

HARGA = {"BBCA.JK": (6000, "IDR", "EQUITY"), "AAPL": (200, "USD", "EQUITY"), "BTC-USD": (50000, "USD", "CRYPTOCURRENCY"),
         "^JKSE": (5000, "IDR", "INDEX"), "TLKM.JK": (2000, "IDR", "EQUITY"), app.KURS: (18000, "IDR", "CURRENCY")}
MATI = set()


def palsu(s):
    if s not in HARGA or s in MATI:
        raise app.Salah("tidak ditemukan")
    h, m, j = HARGA[s]
    return {"harga": h, "persen": 25.0, "mata_uang": m, "jenis": j, "nama": s, "waktu": 0}


app.harga_satu = palsu
HARI = app.hari_ini()


def tolak(f, *a):
    try:
        f(*a)
    except app.Salah as e:
        return str(e)
    raise AssertionError("seharusnya ditolak: %r" % (a,))


def beli(s, n, h, **k):
    return dict({"jenis": "beli", "simbol": s, "jumlah": n, "harga": h, "tanggal": HARI, "biaya": 0}, **k)


# alamat dan penguraian harga
assert "BBCA.JK?" in app.url_harga("BBCA.JK") and "%5EJKSE" in app.url_harga("^JKSE")
q = app.urai_harga(json.dumps({"chart": {"result": [{"meta": {"symbol": "X", "currency": "USD", "regularMarketPrice": 110,
                                                               "chartPreviousClose": 100}}]}}))
assert abs(q["persen"] - 10) < 1e-9
assert app.simbol("bbca", "idx") == "BBCA.JK" and app.simbol("btc", "kripto") == "BTC-USD"
tolak(app.simbol, "../x")

# buku asli: IDR + USD, rata-rata, jual sebagian, biaya
tolak(app.tambah, "asli", beli("BBCA.JK", 100, 5000))  # belum ada kas
app.tambah("asli", {"jenis": "setor", "jumlah_rp": 10_000_000, "tanggal": HARI, "dari_saldo": True})
app.tambah("asli", beli("BBCA.JK", 100, 5000, biaya=1000))
app.tambah("asli", beli("BBCA.JK", 100, 7000, biaya=1000))
app.tambah("asli", beli("AAPL", 2, 100, kurs=17000, tanpa_kas=True))
app.tambah("asli", dict(beli("BBCA.JK", 50, 8000, biaya=500), jenis="jual"))
app.tambah("asli", {"jenis": "dividen", "simbol": "BBCA.JK", "jumlah_rp": 25_000, "tanggal": HARI})
d = app.isi_dashboard("asli")
assert d["kas"] == 10_000_000 - 501_000 - 701_000 + 399_500 + 25_000
assert d["realisasi"] == 399_500 - 1_202_000 / 4
assert d["total"] == d["kas"] + 150 * 6000 + 2 * 200 * 18000
assert abs(d["harian"] - (900_000 + 7_200_000) / 5) < 1e-6  # naik 25% berarti seperlima nilai sekarang
h = app.hitung(app.baca("asli")["transaksi"])
assert abs(d["total"] - (h["setoran"] + h["modal_awal"] + d["laba_buka"] + d["realisasi"] + d["dividen"])) < 1e-6
tolak(app.tambah, "asli", dict(beli("BBCA.JK", 151, 8000), jenis="jual"))
tolak(app.tambah, "asli", beli("^JKSE", 1, 5000))
tolak(app.tambah, "asli", beli("BBCA.JK", 1.5, 5000))
tolak(app.tambah, "asli", beli("BBCA.JK", float("nan"), 5000))
tolak(app.tambah, "asli", beli("BBCA.JK", 1, 5000, tanggal=(dt.date.today() + dt.timedelta(1)).isoformat()))
tolak(app.ubah, "asli", "transaksi-hapus", {"id": 1})  # menghapus setoran membuat kas minus
assert len(app.baca("asli")["transaksi"]) == 6

# harga gagal: pakai harga lama, jangan catat riwayat, jangan bunyikan alarm
app.ubah("asli", "alarm", {"simbol": "BBCA.JK", "arah": "atas", "harga": 5500})
MATI.add("BBCA.JK")
d = app.isi_dashboard("asli")
assert d["usang"] == ["BBCA.JK"] and not d["alarm"][0]["bunyi"] and d["total"] > 17_000_000
MATI.clear()
assert app.isi_dashboard("asli")["alarm"][0]["bunyi"]

# usulan: kelipatan lot, tidak terpotong batas dolar, cadangan kas terjaga
u = app.usulan({}, 100_000_000, {"BBCA.JK": 6000, "TLKM.JK": 2000}, {"BBCA.JK": 50, "TLKM.JK": 50},
               {"kas": 10, "maks": 60, "band": 5})
assert {o["simbol"]: o["jumlah"] for o in u["order"]} == {"BBCA.JK": 7500, "TLKM.JK": 22500}
assert u["kas_sesudah"] == 10_000_000
u = app.usulan({"BBCA.JK": {"jumlah": 1000}}, 500_000, {"BBCA.JK": 6000, "TLKM.JK": 2000}, {"BBCA.JK": 50, "TLKM.JK": 50},
               {"kas": 10, "maks": 60, "band": 5})
assert all(o["jumlah"] % 100 == 0 for o in u["order"]) and u["kas_sesudah"] >= 650_000, u
assert "Harga belum" in app.usulan({}, 1, {}, {"X": 1}, {})["pesan"]

# simulasi terpisah, harga pasar, biaya otomatis, tidak bisa setor
app.tambah("simulasi", beli("BBCA.JK", 1000, 1))
s = app.isi_dashboard("simulasi")
assert s["kas"] == 100_000_000 - 6_000_000 - 9_000 and s["posisi"][0]["jumlah"] == 1000
tolak(app.tambah, "simulasi", {"jenis": "setor", "jumlah_rp": 1})
tolak(app.ubah, "asli", "ulang", {})
app.ubah("simulasi", "ulang", {})
assert app.isi_dashboard("simulasi")["total"] == 100_000_000 and len(app.baca("asli")["transaksi"]) == 6

# uji ke depan: tidak bisa diisi mundur, tidak dobel, dan tidak hilang saat simulasi diulang
mundur = (dt.date.today() - dt.timedelta(days=30)).isoformat()
app.ubah("simulasi", "tren-catat", {"daftar": [{"simbol": "AAPL", "tanggal": t, "tren": "naik", "harga": 5} for t in (mundur, HARI, HARI)]})
app.ubah("simulasi", "ulang", {})
assert [c["tanggal"] for c in app.baca("simulasi")["tren"]] == [HARI]

# keuangan: pindah ke investasi hanya sekali tercatat
app.ubah_keuangan("catat", {"jenis": "awal", "jumlah": 15_000_000, "tanggal": HARI})
app.ubah_keuangan("catat", {"jenis": "masuk", "jumlah": 5_000_000, "kategori": "Gaji", "tanggal": HARI})
app.ubah_keuangan("catat", {"jenis": "keluar", "jumlah": 1_000_000, "kategori": "Makan", "tanggal": HARI})
k = app.isi_keuangan()
assert k["saldo"] == 9_000_000 and k["investasi"] == round(app.isi_dashboard("asli")["total"])
tolak(app.ubah_keuangan, "catat", {"jenis": "keluar", "jumlah": -5, "tanggal": HARI})

# beli rutin: harga 100 lalu 200, setor 100 -> 1 + 0,5 unit
assert app.hitung_rutin([("a", 100), ("b", 200)], 100)[-1] == ["b", 200, 300]
asli_titik, bln = app.titik_grafik, [(dt.date.today().replace(day=1) - dt.timedelta(days=30 * i)).isoformat() for i in (2, 1, 0)]
app.titik_grafik = lambda s, r, i: list(zip(bln, [18000, 1.35, 18000] if s == app.KURS else [100, 100, 100]))
r = app.rutin("AAPL", 500_000, 1)  # titik kurs rusak memakai kurs bulan sebelumnya
assert r["titik"][-1][2] == 1_500_000, r
app.titik_grafik = asli_titik
assert app.rata([1, 2, 3], 2) == [None, 1.5, 2.5]

# file rusak tidak ditimpa
with open(os.path.join(app.DATA, "keuangan.json"), "w") as f:
    f.write("{rusak")
tolak(app.ubah_keuangan, "catat", {"jenis": "masuk", "jumlah": 1, "tanggal": HARI})
assert open(os.path.join(app.DATA, "keuangan.json")).read() == "{rusak"
print("Semua uji lulus.")

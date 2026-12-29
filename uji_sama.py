"""Membandingkan hitungan app.py dengan situs/mesin.js memakai ratusan langkah acak (tanpa internet)."""
import datetime as dt
import json
import os
import random
import subprocess
import tempfile

os.environ["TRADER_DATA"] = tempfile.mkdtemp()
import app  # noqa: E402

HARGA = {"^JKSE": (5000, "IDR", "INDEX", -1), app.KURS: (18000, "IDR", "CURRENCY", 0.2), "BBCA.JK": (6000, "IDR", "EQUITY", 1.5),
         "TLKM.JK": (2140, "IDR", "EQUITY", -2), "GOTO.JK": (61, "IDR", "EQUITY", 0), "AAPL": (343.76, "USD", "EQUITY", -0.5),
         "BTC-USD": (49176.39, "USD", "CRYPTOCURRENCY", 3)}
Q = {s: dict(zip(("harga", "mata_uang", "jenis", "persen"), v), nama=s, waktu=0) for s, v in HARGA.items()}


def palsu(s):
    if s not in Q:
        raise app.Salah("tidak ada")
    return dict(Q[s])


app.harga_satu = palsu
acak = random.Random(7)
hari = [(dt.date.today() - dt.timedelta(days=i)).isoformat() for i in range(40)]


def langkah():
    s, m = acak.choice(["BBCA.JK", "TLKM.JK", "GOTO.JK", "AAPL", "BTC-USD", "^JKSE", "SALAH.JK"]), acak.choice(["asli", "asli", "simulasi"])
    j = acak.choice(["setor", "setor", "beli", "beli", "beli", "jual", "jual", "tarik", "dividen", "hapus", "target", "alarm",
                     "pantau", "rencana", "tren", "tren", "keu", "keu", "keu-hapus", "anggaran"] + (["ulang"] if acak.random() < .1 else []))
    t, rp = acak.choice(hari), acak.choice([1, 250_000, 7_500_000, 90_000_000, 0, -5])
    if j in ("beli", "jual"):
        n = acak.choice([100, 300, 1500, 1, 0.5]) if s.endswith(".JK") else acak.choice([0.01, 0.5, 3])
        return m, "transaksi", {"jenis": j, "simbol": s, "jumlah": n, "harga": (Q.get(s) or {"harga": 9})["harga"] * acak.uniform(.6, 1.4),
                                "biaya": acak.choice([0, 1000.5]), "kurs": acak.choice([None, 16500]), "tanggal": t, "tanpa_kas": acak.random() < .2}
    if j in ("setor", "tarik", "dividen"):
        return m, "transaksi", {"jenis": j, "simbol": s, "jumlah_rp": rp, "tanggal": t, "dari_saldo": acak.random() < .5}
    if j == "hapus":
        return m, "transaksi-hapus", {"id": acak.randint(1, 60)}
    if j == "target":
        return m, "target", {"target": {x: acak.choice([1, 2, 5.5]) for x in acak.sample(["BBCA.JK", "TLKM.JK", "GOTO.JK", "AAPL", "BTC-USD"], 3)},
                             "aturan": {"kas": acak.choice([0, 10, 35]), "maks": acak.choice([20, 40, 100, 0]), "band": acak.choice([0, 2, 5])}}
    if j == "rencana":
        return m, "rencana", {"modal": abs(rp), "setoran": rp, "bulan": acak.choice([12, 12, 60, 0, 1.5]), "min": 50000, "cadangan": acak.choice([0, 10, 95]),
                              "aset": {x: acak.choice([1, 2.5]) for x in acak.sample(["BBCA.JK", "AAPL", "BTC-USD"], 2)}}
    if j == "alarm":
        return m, "alarm", {"simbol": "AAPL", "arah": acak.choice(["atas", "bawah", "x"]), "harga": acak.choice([100, 500])}
    if j == "pantau":
        return m, "pantau", {"simbol": s}
    if j == "tren":
        return "simulasi", "tren-catat", {"daftar": [{"simbol": acak.choice(["AAPL", "BBCA.JK", "TLKM.JK"]), "tanggal": t, "harga": 5,
                                                        "tren": acak.choice(["naik", "turun", "mendatar", "mendatar", "x"])} for _ in range(2)]}
    if j == "ulang":
        return m, "ulang", {}
    if j == "keu-hapus":
        return "keuangan", "hapus", {"id": acak.randint(1, 60)}
    if j == "anggaran":
        return "keuangan", "anggaran", {"kategori": acak.choice(["Makan", "", "Rumah"]), "jumlah": abs(rp)}
    return "keuangan", "catat", {"jenis": acak.choice(["masuk", "keluar", "awal"]), "jumlah": rp, "kategori": "Makan", "tanggal": t}


JS = r"""
const {buatMesin,isiBaru}=require(process.argv[1]);const {q,langkah}=JSON.parse(require('fs').readFileSync(0,'utf8'));
let isi=isiBaru();const m=buatMesin({baca:()=>isi,tulis:async x=>{isi=x},harga:async()=>q});
(async()=>{const out=[];for(const [b,a,d] of langkah){let g=null;try{await m(`/api/${b}/${a}`,d)}catch(e){if(e.constructor.name!=='Salah')throw e;g=e.message}
out.push([g,await m('/api/dashboard?mode=asli'),await m('/api/dashboard?mode=simulasi'),await m('/api/keuangan'),await m('/api/tren')])}console.log(JSON.stringify(out))})();
"""


def sama(a, b, jalur):
    if jalur.endswith(("bunyi", "harga_rp")) or (jalur.endswith("usang") and not a and not b):
        return
    if isinstance(a, dict):
        for k in set(a) | set(b):
            sama(a.get(k), b.get(k), jalur + "." + k)
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), (jalur, a, b)
        for i, (x, y) in enumerate(zip(a, b)):
            sama(x, y, "%s[%d]" % (jalur, i))
    elif isinstance(a, (int, float)) and not isinstance(a, bool) and b is not None:
        # app.py membulatkan persen ke 2 desimal; beda pembulatan Rp1 pada biaya simulasi juga wajar
        beda = 0.0051 if jalur.endswith((".kini", ".target", ".selisih")) else max(1.01, abs(a) * 1e-9)
        assert abs(a - b) <= beda, (jalur, a, b)
    else:
        assert a == b, (jalur, a, b)


semua = [langkah() for _ in range(300)]
harap, tolak, usul = [], 0, 0
for bagian, aksi, d in semua:
    galat = None
    try:
        app.ubah_keuangan(aksi, d) if bagian == "keuangan" else app.ubah(bagian, aksi, d)
    except app.Salah as e:
        galat, tolak = str(e), tolak + 1
    harap.append((galat, app.isi_dashboard("asli"), app.isi_dashboard("simulasi"), app.isi_keuangan(), app.baca("simulasi").get("tren", [])))
    usul += bool((harap[-1][1]["usulan"] or {}).get("order"))
r = subprocess.run(["node", "-e", JS, os.path.join(app.SINI, "situs", "mesin.js")], input=json.dumps({"q": Q, "langkah": semua}),
                   capture_output=True, text=True, encoding="utf-8")
assert r.returncode == 0, r.stderr
for i, (h, j) in enumerate(zip(harap, json.loads(r.stdout))):
    assert bool(h[0]) == bool(j[0]), (i, semua[i], h[0], j[0])
    sama(h[1:], j[1:], "langkah%d %s" % (i, semua[i][:2]))
assert len(harap[-1][4]) >= 2, harap[-1][4]
assert any(h[1]["rencana"] for h in harap)
assert 30 < tolak < 270 and usul > 30, (tolak, usul)
print("300 langkah sama di app.py dan mesin.js (%d ditolak keduanya, %d dengan usulan)." % (tolak, usul))

"""Dashboard trading, investasi, dan keuangan pribadi. Lokal, hanya pustaka standar Python.

Jalankan: python app.py   (lalu buka http://localhost:8790)
Data ada di folder data/. Harga dari Yahoo Finance, berita dari Google News (keduanya gratis, tanpa key).
"""
import datetime as dt
import email.utils
import json
import math
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import rebalance  # dari trader-skill (MIT)

SINI = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("TRADER_DATA") or os.path.join(SINI, "data")
PORT = int(os.environ.get("TRADER_PORT") or 8790)
KURS = "USDIDR=X"
MODAL_SIMULASI = 100_000_000
BIAYA_SIMULASI = {"beli": 0.0015, "jual": 0.0025}
KUNCI = threading.RLock()
EPS = 1e-9


class Salah(Exception):
    """Kesalahan yang pesannya boleh tampil ke pengguna."""


# ---------------------------------------------------------------- simpan data

def buku_baru():
    return {"id": 0, "transaksi": [], "pantau": ["^JKSE", KURS, "BBCA.JK", "TLKM.JK"], "alarm": [],
            "target": {}, "aturan": {"kas": 10, "maks": 25, "band": 5}, "riwayat": {}, "tren": []}


def buku_simulasi():
    b = buku_baru()
    b["id"] = 1
    b["transaksi"] = [{"id": 1, "tanggal": hari_ini(), "jenis": "setor", "jumlah_rp": MODAL_SIMULASI,
                       "catatan": "Modal virtual"}]
    return b


def alamat_online():
    """Alamat Tailscale (host:port) dari alamat_online.txt; file itu tidak ikut ke GitHub."""
    try:
        with open(os.path.join(SINI, "alamat_online.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


ONLINE = alamat_online()
BARU = {"asli": buku_baru, "simulasi": buku_simulasi,
        "keuangan": lambda: {"id": 0, "catatan": [], "anggaran": {}}, "harga": dict}


def baca(nama):
    path = os.path.join(DATA, nama + ".json")
    if not os.path.exists(path):
        return BARU[nama]()
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except ValueError:
        raise Salah("File %s rusak. Data tidak ditimpa; pulihkan dari %s.bak." % (path, path))


def tulis(nama, isi):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, nama + ".json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(isi, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(path):
        shutil.copyfile(path, path + ".bak")
    os.replace(path + ".tmp", path)


# ---------------------------------------------------------------- periksa masukan

def hari_ini():
    return dt.date.today().isoformat()


def angka(x, nama, nol=False):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 or (x == 0 and not nol):
        raise Salah("%s harus angka lebih dari 0." % nama if not nol else "%s harus angka 0 atau lebih." % nama)
    return float(x)


def tanggal(x):
    try:
        d = dt.date.fromisoformat(str(x))
    except ValueError:
        raise Salah("Tanggal tidak valid.")
    if d > dt.date.today():
        raise Salah("Tanggal tidak boleh di masa depan.")
    return d.isoformat()


def simbol(teks, pasar=""):
    s = str(teks or "").strip().upper()
    if pasar == "idx" and not s.startswith("^") and not s.endswith(".JK"):
        s += ".JK"
    if pasar == "kripto" and not s.endswith("-USD"):
        s += "-USD"
    if not re.fullmatch(r"\^?[A-Z0-9][A-Z0-9.\-=]{0,18}", s):
        raise Salah("Kode %r tidak valid. Contoh: BBCA, AAPL, BTC." % s)
    return s


def koma(x, desimal=1):
    return ("%g" % round(x, desimal)).replace(".", ",")


def teks(x, maks=200):
    return str(x or "").strip()[:maks]


# ---------------------------------------------------------------- hitungan

def hitung(transaksi):
    """Putar ulang semua transaksi (rata-rata tertimbang, seperti aplikasi broker Indonesia), semua Rupiah."""
    kas = realisasi = dividen = setoran = modal_awal = 0.0
    posisi, jual = {}, []
    for t in sorted(transaksi, key=lambda t: (t["tanggal"], t["id"])):
        j = t["jenis"]
        if j == "setor":
            kas += t["jumlah_rp"]
            setoran += t["jumlah_rp"]
        elif j == "tarik":
            kas -= t["jumlah_rp"]
            setoran -= t["jumlah_rp"]
        elif j == "dividen":
            kas += t["jumlah_rp"]
            dividen += t["jumlah_rp"]
        else:
            nilai = t["jumlah"] * t["harga"] * t["kurs"]
            p = posisi.setdefault(t["simbol"], {"jumlah": 0.0, "modal": 0.0})
            if j == "beli":
                p["jumlah"] += t["jumlah"]
                p["modal"] += nilai + t["biaya"]
                if t.get("tanpa_kas"):
                    modal_awal += nilai + t["biaya"]
                else:
                    kas -= nilai + t["biaya"]
            else:
                if t["jumlah"] > p["jumlah"] * (1 + EPS):
                    raise Salah("Jual %s tanggal %s melebihi yang dimiliki (%g)." % (t["simbol"], t["tanggal"], p["jumlah"]))
                pokok = p["modal"] * min(1.0, t["jumlah"] / p["jumlah"])
                p["jumlah"] -= t["jumlah"]
                p["modal"] -= pokok
                hasil = nilai - t["biaya"]
                kas += hasil
                realisasi += hasil - pokok
                jual.append({"id": t["id"], "laba": hasil - pokok, "pokok": pokok})
            if p["jumlah"] <= EPS:
                del posisi[t["simbol"]]
        if kas < -1:
            raise Salah("Kas investasi tidak cukup pada %s, kurang Rp%s." % (
                t["tanggal"], "{:,.0f}".format(-kas).replace(",", ".")))
    return {"kas": kas, "posisi": posisi, "realisasi": realisasi, "dividen": dividen,
            "setoran": setoran, "modal_awal": modal_awal, "jual": jual}


def unit(s):
    """Pecahan terkecil yang wajar untuk usulan: 1 lot IDX, 0,0001 saham AS, 0,000001 kripto."""
    return 100 if s.endswith(".JK") else 0.000001 if s.endswith("-USD") else 0.0001


def ke_unit(s, jumlah):
    u = unit(s)
    return round(math.floor(jumlah / u + 1e-6) * u, 6)


def usulan(posisi, kas, harga_rp, target, aturan):
    """Hitung selisih terhadap target memakai plan() dari trader-skill, lalu bulatkan ke lot."""
    if not target:
        return None
    hilang = [s for s in set(posisi) | set(target) if not harga_rp.get(s)]
    if hilang:
        return {"pesan": "Harga belum tersedia untuk: " + ", ".join(sorted(hilang))}
    if kas + sum(p["jumlah"] * harga_rp[s] for s, p in posisi.items()) <= 0:
        return {"pesan": "Portofolio masih kosong. Catat setoran atau posisi dulu."}
    r = rebalance.plan({"cash": kas, "positions": [{"ticker": s, "shares": p["jumlah"]} for s, p in posisi.items()]},
                       harga_rp, rebalance.parse_targets(target),
                       {"cash_buffer_pct": aturan["kas"], "max_position_pct": aturan["maks"],
                        "max_order_usd": 0, "min_order_usd": 1}, band=aturan["band"])
    order, sisa = [], kas
    for o in r["orders"]:
        if o["side"] == "sell":
            n = ke_unit(o["symbol"], float(o["qty"]))
            if n > 0:
                order.append({"simbol": o["symbol"], "aksi": "jual", "jumlah": n, "nilai": n * harga_rp[o["symbol"]]})
                sisa += order[-1]["nilai"]
    beli = [(o["symbol"], float(o["notional"])) for o in r["orders"] if o["side"] == "buy"]
    boleh, mau = max(0.0, sisa - r["cash_buffer"]), sum(v for _, v in beli)
    skala, kecil = (min(1.0, boleh / mau) if mau else 1.0), []
    for s, v in beli:
        n = ke_unit(s, v * skala / harga_rp[s])
        if n > 0:
            order.append({"simbol": s, "aksi": "beli", "jumlah": n, "nilai": n * harga_rp[s]})
            sisa -= order[-1]["nilai"]
        else:
            kecil.append(s)
    return {"baris": [{"simbol": x["ticker"], "kini": x["current_pct"], "target": x["target_pct"],
                       "selisih": x["drift"], "dilacak": x["tracked"]} for x in r["rows"]],
            "order": order, "kas_sesudah": sisa, "terlalu_kecil": kecil}


def hitung_keuangan(k, transaksi_asli):
    """Saldo tabungan. Pindah dana ke/dari investasi hanya dicatat sekali, di transaksi investasi."""
    saldo = 0.0
    for c in k["catatan"]:
        saldo += c["jumlah"] if c["jenis"] in ("masuk", "awal") else -c["jumlah"]
    pindah = [t for t in transaksi_asli if t.get("dari_saldo")]
    for t in pindah:
        saldo += t["jumlah_rp"] if t["jenis"] == "tarik" else -t["jumlah_rp"]
    return saldo, pindah


def hitung_rutin(titik, setoran, kurs_titik=None):
    """Beli rutin tiap bulan pada harga penutupan bulan itu. titik: [(tanggal, harga)]"""
    unit_total, modal, hasil = 0.0, 0.0, []
    for i, (tgl, harga) in enumerate(titik):
        h = harga * (kurs_titik[i] if kurs_titik else 1.0)
        unit_total += setoran / h
        modal += setoran
        hasil.append([tgl, round(modal), round(unit_total * h)])
    return hasil


# ---------------------------------------------------------------- jaringan

_cache = {}


def ambil(url, detik):
    """GET dengan cache singkat; kegagalan ikut di-cache supaya server gratis tidak dibanjiri."""
    simpan = _cache.get(url)
    if not simpan or time.time() - simpan[0] > (detik if simpan[1] is not None else 60):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as r:
                isi, sebab = r.read(), ""
        except urllib.error.HTTPError as e:
            isi, sebab = None, "tidak ditemukan" if e.code == 404 else "server menjawab %d" % e.code
        except OSError:
            isi, sebab = None, "internet atau server tidak terjangkau"
        simpan = _cache[url] = (time.time(), isi, sebab)
    if simpan[1] is None:
        raise Salah(simpan[2])
    return simpan[1]


def url_harga(s, rentang="1d", selang="1d"):
    return "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s" % (
        urllib.parse.quote(s, safe=""), rentang, selang)


def urai_harga(isi):
    m = json.loads(isi)["chart"]["result"][0]["meta"]
    harga, persen = m.get("regularMarketPrice"), m.get("regularMarketChangePercent")
    if not harga:
        raise Salah("harga kosong")
    if persen is None:  # chartPreviousClose hanya benar untuk range=1d
        lalu = m.get("previousClose") or m.get("chartPreviousClose")
        persen = (harga / lalu - 1) * 100 if lalu else 0.0
    return {"harga": harga, "persen": persen, "mata_uang": m.get("currency"), "jenis": m.get("instrumentType"),
            "nama": m.get("longName") or m.get("shortName") or m["symbol"], "waktu": m.get("regularMarketTime")}


def harga_satu(s):
    try:
        return urai_harga(ambil(url_harga(s), 60))
    except (KeyError, IndexError, TypeError, ValueError):
        raise Salah("data harga tidak terbaca")


def harga_banyak(daftar):
    """Harga terbaru; kalau gagal pakai harga terakhir yang tersimpan dan tandai usang."""
    daftar = sorted(set(daftar) | {KURS})

    def coba(s):
        try:
            return s, harga_satu(s)
        except Salah:
            return s, None
    with ThreadPoolExecutor(4) as ex:
        baru = dict(ex.map(coba, daftar))
    with KUNCI:
        lama = baca("harga")
        segar = {s: q for s, q in baru.items() if q}
        if any(lama.get(s) != q for s, q in segar.items()):
            lama.update(segar)
            tulis("harga", lama)
    return {s: dict(baru[s], usang=False) if baru[s] else dict(lama[s], usang=True)
            for s in daftar if baru[s] or s in lama}


def titik_grafik(s, rentang, selang):
    try:
        r = json.loads(ambil(url_harga(s, rentang, selang), 300))["chart"]["result"][0]
        # +1 jam: gmtoffset memakai jam hari ini, padahal lilin musim panas AS/Eropa mulai 1 jam lebih awal
        geser = r["meta"].get("gmtoffset", 0) + 3600
        tutup = r["indicators"]["quote"][0]["close"]
        return [((dt.datetime(1970, 1, 1) + dt.timedelta(seconds=t + geser)).date().isoformat(), c)
                for t, c in zip(r["timestamp"], tutup) if c]
    except (KeyError, IndexError, TypeError, ValueError):
        raise Salah("data grafik tidak terbaca")


def riwayat(s):
    """Penutupan harian 10 tahun untuk agen tren. utuh = jumlah hari yang bursanya pasti sudah selesai."""
    titik = sorted(dict(titik_grafik(s, "10y", "1d")).items())
    kini = dt.datetime.now(dt.timezone.utc).date().isoformat()
    return {"d": [int(d.replace("-", "")) for d, _ in titik], "c": [float("%.7g" % c) for _, c in titik],
            "utuh": sum(d < kini for d, _ in titik)}


def catat_tren(b, daftar):
    """Uji ke depan: satu ramalan per aset per 28 hari, hanya untuk tanggal terbaru supaya tidak bisa diisi mundur."""
    catatan = b.setdefault("tren", [])
    for x in (daftar if isinstance(daftar, list) else [])[:60]:
        s, tgl = simbol(x.get("simbol")), tanggal(x.get("tanggal"))
        if x.get("tren") not in ("naik", "turun", "mendatar"):
            raise Salah("Tren tidak dikenal.")
        d = dt.date.fromisoformat(tgl)
        akhir = max((c["tanggal"] for c in catatan if c["simbol"] == s), default=None)
        if (dt.date.today() - d).days > 10 or (akhir and (d - dt.date.fromisoformat(akhir)).days < 28):
            continue
        catatan.append({"simbol": s, "tanggal": tgl, "tren": x["tren"], "harga": angka(x.get("harga"), "Harga")})


def rata(nilai, n):
    return [round(sum(nilai[i - n + 1:i + 1]) / n, 6) if i >= n - 1 else None for i in range(len(nilai))]


def grafik(s, rentang):
    # ambil lebih panjang dari yang tampil supaya rata-rata 50 hari sudah terisi di awal grafik
    pilihan = {"1b": ("6mo", "1d", 31), "6b": ("1y", "1d", 183), "1t": ("2y", "1d", 366), "5t": ("5y", "1wk", 0)}
    if rentang not in pilihan:
        raise Salah("Rentang tidak dikenal.")
    r, selang, hari = pilihan[rentang]
    titik = titik_grafik(s, r, selang)
    if not titik:
        raise Salah("Belum ada data grafik.")
    nilai = [c for _, c in titik]
    seri = [{"nama": "Harga", "nilai": nilai}]
    if hari:
        seri += [{"nama": "Rata-rata 20 hari", "nilai": rata(nilai, 20)},
                 {"nama": "Rata-rata 50 hari", "nilai": rata(nilai, 50)}]
    batas = (dt.date.today() - dt.timedelta(days=hari)).isoformat() if hari else ""
    mulai = next((i for i, (d, _) in enumerate(titik) if d >= batas), 0)
    return {"tanggal": [d for d, _ in titik[mulai:]], "seri": [dict(x, nilai=x["nilai"][mulai:]) for x in seri]}


def rutin(s, setoran, tahun):
    setoran = angka(setoran, "Setoran")
    if tahun not in (1, 3, 5, 10):
        raise Salah("Lama investasi tidak dikenal.")
    q = harga_satu(s)
    if q["mata_uang"] not in ("IDR", "USD"):
        raise Salah("Baru mendukung aset Rupiah dan dolar AS.")
    batas = (dt.date.today().replace(day=1) - dt.timedelta(days=tahun * 365 + 5)).strftime("%Y-%m")

    def bulanan(kode):  # satu titik per bulan: yang terakhir menang (Yahoo menambah titik hari ini)
        return {d[:7]: c for d, c in titik_grafik(kode, "10y", "1mo") if d[:7] > batas}
    harga = bulanan(s)
    # Yahoo punya titik kurs rusak (Sep 2017 = 1,35), jadi kurs di bawah Rp1.000 dianggap kosong
    kurs = {b: k for b, k in bulanan(KURS).items() if k > 1000} if q["mata_uang"] == "USD" else None
    if kurs:  # bulan tanpa data kurs memakai kurs bulan sebelumnya
        akhir = None
        for b in sorted(set(harga) | set(kurs)):
            akhir = kurs[b] = kurs.get(b, akhir)
    bulan = sorted(b for b in harga if not kurs or kurs[b])[-tahun * 12:]
    if len(bulan) < 2:
        raise Salah("Riwayat harga tidak cukup.")
    return {"titik": hitung_rutin([(b, harga[b]) for b in bulan], setoran, [kurs[b] for b in bulan] if kurs else None),
            "nama": q["nama"], "bulan": len(bulan), "diminta": tahun * 12}


def urai_berita(isi, s):
    out = []
    for it in ET.fromstring(isi).iter("item"):
        link = it.findtext("link") or ""
        try:
            waktu = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "").timestamp()
        except (TypeError, ValueError):
            continue
        if link.startswith("https://"):
            out.append({"simbol": s, "judul": it.findtext("title") or "", "link": link, "waktu": waktu})
    return out


def berita(daftar):
    def satu(s):
        if s == "^JKSE":
            q = "IHSG"
        elif s == KURS:
            q = "kurs rupiah dolar"
        elif s.endswith(".JK"):
            q = "saham " + s[:-3]
        elif s.endswith("-USD"):
            q = "kripto " + s[:-4]
        else:
            q = "saham " + s.lstrip("^")
        try:
            isi = ambil("https://news.google.com/rss/search?" + urllib.parse.urlencode(
                {"q": q + " when:7d", "hl": "id", "gl": "ID", "ceid": "ID:id"}), 900)
            return sorted(urai_berita(isi, s), key=lambda b: -b["waktu"])[:8]
        except (Salah, ET.ParseError):
            return None
    with ThreadPoolExecutor(4) as ex:
        hasil = list(ex.map(satu, daftar))
    unik = {b["link"]: b for h in hasil if h for b in h}
    return {"berita": sorted(unik.values(), key=lambda b: -b["waktu"]),
            "gagal": [s for s, h in zip(daftar, hasil) if h is None]}


# ---------------------------------------------------------------- isi dashboard

def isi_dashboard(mode):
    with KUNCI:
        b = baca(mode)
        h = hitung(b["transaksi"])
    q = harga_banyak(list(h["posisi"]) + b["pantau"] + list(b["target"]) + [a["simbol"] for a in b["alarm"]])
    kurs = q.get(KURS, {}).get("harga")

    def rp(s):
        x = q.get(s)
        k = 1.0 if x and x["mata_uang"] == "IDR" else kurs if x and x["mata_uang"] == "USD" else None
        return x["harga"] * k if k else None
    harga_rp = {s: rp(s) for s in q}
    posisi, harian, lengkap = [], 0.0, True
    for s, p in h["posisi"].items():
        x, hr = q.get(s), harga_rp.get(s)
        nilai = p["jumlah"] * hr if hr else p["modal"]  # tanpa harga: pakai modal, ditandai di layar
        lengkap = lengkap and bool(hr) and not x["usang"]
        ubah = nilai - nilai / (1 + x["persen"] / 100) if hr else 0.0
        harian += ubah
        posisi.append({"simbol": s, "nama": x["nama"] if x else s, "jumlah": p["jumlah"], "modal": p["modal"],
                       "harga": x and x["harga"], "mata_uang": x and x["mata_uang"], "persen": x and x["persen"],
                       "nilai": nilai, "laba": nilai - p["modal"], "ada_harga": bool(hr), "usang": bool(x and x["usang"])})
    total = h["kas"] + sum(p["nilai"] for p in posisi)
    for p in posisi:
        p["porsi"] = 100 * p["nilai"] / total if total > 0 else 0
    posisi.sort(key=lambda p: -p["nilai"])

    with KUNCI:  # baca ulang: pengguna bisa saja menyimpan sesuatu selama harga diambil
        b2 = baca(mode)
        ubah_buku = False
        for a in b2["alarm"]:
            x = q.get(a["simbol"])
            if x and not x["usang"] and not a["bunyi"] and (
                    x["harga"] >= a["harga"] if a["arah"] == "atas" else x["harga"] <= a["harga"]):
                a["bunyi"] = dt.datetime.now().isoformat(timespec="minutes")
                ubah_buku = True
        if b2["transaksi"] and lengkap and b2["transaksi"] == b["transaksi"] and b2["riwayat"].get(hari_ini()) != round(total):
            b2["riwayat"][hari_ini()] = round(total)
            ubah_buku = True
        if ubah_buku:
            tulis(mode, b2)

    aturan, ingat = b["aturan"], []
    for p in posisi:
        if p["porsi"] > aturan["maks"]:
            ingat.append("%s mencapai %s%% dari portofolio, di atas batas Anda %s%%." % (p["simbol"], koma(p["porsi"]), koma(aturan["maks"], 2)))
        if not p["ada_harga"]:
            ingat.append("%s belum ada harganya, sementara dihitung sebesar modal." % p["simbol"])
    if posisi and total > 0 and 100 * h["kas"] / total < aturan["kas"]:
        ingat.append("Kas %s%% dari portofolio, di bawah cadangan Anda %s%%." % (koma(100 * h["kas"] / total), koma(aturan["kas"], 2)))
    laba_jual = {j["id"]: j["laba"] for j in h["jual"]}
    return {
        "mode": mode, "total": total, "kas": h["kas"], "harian": harian, "posisi": posisi, "ingat": ingat,
        "laba_buka": sum(p["laba"] for p in posisi), "realisasi": h["realisasi"], "dividen": h["dividen"],
        "jual_total": len(h["jual"]), "jual_untung": sum(j["laba"] > 0 for j in h["jual"]),
        "transaksi": [dict(t, laba=laba_jual.get(t["id"])) for t in
                      sorted(b["transaksi"], key=lambda t: (t["tanggal"], t["id"]), reverse=True)],
        "pantau": [dict(q.get(s) or {"nama": s, "harga": None}, simbol=s) for s in b["pantau"]],
        "alarm": [dict(a, kini=q.get(a["simbol"], {}).get("harga"), mata_uang=q.get(a["simbol"], {}).get("mata_uang"))
                  for a in b2["alarm"]],
        "target": b["target"], "aturan": aturan, "rencana": b.get("rencana"), "riwayat": sorted(b2["riwayat"].items()), "kurs": kurs,
        "harga_rp": harga_rp, "usulan": usulan(h["posisi"], h["kas"], harga_rp, b["target"], aturan),
        "usang": sorted(s for s, x in q.items() if x["usang"])}


def isi_keuangan():
    with KUNCI:
        k, asli = baca("keuangan"), baca("asli")
        saldo, pindah = hitung_keuangan(k, asli["transaksi"])
        riwayat = asli["riwayat"]
    return {"saldo": saldo, "anggaran": k["anggaran"], "catatan": sorted(
        [dict(c, sumber="keuangan") for c in k["catatan"]] +
        [{"id": t["id"], "tanggal": t["tanggal"], "jenis": "ke_investasi" if t["jenis"] == "setor" else "dari_investasi",
          "jumlah": t["jumlah_rp"], "kategori": "Investasi", "catatan": t.get("catatan", ""), "sumber": "asli"} for t in pindah],
        key=lambda c: (c["tanggal"], c["id"]), reverse=True),
        "investasi": riwayat[max(riwayat)] if riwayat else hitung(asli["transaksi"])["kas"]}


# ---------------------------------------------------------------- perubahan data

def tambah(mode, d):
    """Tambah transaksi investasi. Mode simulasi selalu memakai harga pasar dan tanggal sekarang."""
    j, sim = d.get("jenis"), mode == "simulasi"
    t = {"jenis": j, "tanggal": hari_ini() if sim else tanggal(d.get("tanggal")), "catatan": teks(d.get("catatan"))}
    if j in ("beli", "jual"):
        s = simbol(d.get("simbol"), d.get("pasar"))
        try:
            q = harga_satu(s)
        except Salah as e:
            raise Salah("%s: %s." % (s, e))
        if q["jenis"] in ("INDEX", "CURRENCY") or q["mata_uang"] not in ("IDR", "USD"):
            raise Salah("%s tidak bisa dicatat sebagai aset. Baru mendukung saham, ETF, dan kripto Rupiah/dolar AS." % s)
        kurs = 1.0
        if q["mata_uang"] == "USD":
            kurs = harga_satu(KURS)["harga"] if sim or not d.get("kurs") else angka(d["kurs"], "Kurs")
        jumlah = angka(d.get("jumlah"), "Jumlah")
        if s.endswith(".JK") and jumlah != int(jumlah):
            raise Salah("Jumlah saham IDX harus bulat.")
        harga = float(q["harga"]) if sim else angka(d.get("harga"), "Harga")
        t.update(simbol=s, jumlah=jumlah, harga=harga, kurs=kurs, mata_uang=q["mata_uang"],
                 biaya=round(jumlah * harga * kurs * BIAYA_SIMULASI[j]) if sim else angka(d.get("biaya", 0), "Biaya", True))
        if j == "beli" and d.get("tanpa_kas") and not sim:
            t["tanpa_kas"] = True
    elif j in ("setor", "tarik", "dividen") and not sim:
        t["jumlah_rp"] = angka(d.get("jumlah_rp"), "Jumlah")
        if j == "dividen":
            t["simbol"] = simbol(d.get("simbol"), d.get("pasar"))
        elif d.get("dari_saldo"):
            t["dari_saldo"] = True
    else:
        raise Salah("Jenis transaksi tidak dikenal.")
    with KUNCI:
        b = baca(mode)
        b["id"] += 1
        t["id"] = b["id"]
        b["transaksi"].append(t)
        hitung(b["transaksi"])  # menolak kas minus atau jual berlebih sebelum disimpan
        tulis(mode, b)


def ubah(mode, aksi, d):
    if aksi == "transaksi":
        return tambah(mode, d)
    if aksi == "pantau":
        s = simbol(d.get("simbol"), d.get("pasar"))
        try:
            harga_satu(s)
        except Salah as e:
            raise Salah("%s: %s." % (s, e))
    with KUNCI:
        b = baca(mode)
        if aksi == "transaksi-hapus":
            b["transaksi"] = [t for t in b["transaksi"] if t["id"] != d.get("id")]
            hitung(b["transaksi"])
        elif aksi == "pantau":
            if s not in b["pantau"]:
                b["pantau"].append(s)
        elif aksi == "pantau-hapus":
            b["pantau"] = [s for s in b["pantau"] if s != d.get("simbol")]
        elif aksi == "alarm":
            if d.get("arah") not in ("atas", "bawah"):
                raise Salah("Arah alarm tidak dikenal.")
            b["id"] += 1
            b["alarm"].append({"id": b["id"], "simbol": simbol(d.get("simbol")), "arah": d["arah"],
                               "harga": angka(d.get("harga"), "Harga alarm"), "bunyi": None})
        elif aksi == "alarm-hapus":
            b["alarm"] = [a for a in b["alarm"] if a["id"] != d.get("id")]
        elif aksi == "alarm-ulang":
            for a in b["alarm"]:
                if a["id"] == d.get("id"):
                    a["bunyi"] = None
        elif aksi == "target":
            a = d.get("aturan") or {}
            aturan = {k: angka(a.get(k), n, True) for k, n in
                      (("kas", "Cadangan kas"), ("maks", "Batas per aset"), ("band", "Toleransi"))}
            if max(aturan.values()) > 100 or not aturan["maks"]:
                raise Salah("Persentase harus 0 sampai 100, dan batas per aset lebih dari 0.")
            b["target"] = {simbol(s): angka(w, "Bobot " + str(s)) for s, w in (d.get("target") or {}).items()}
            b["aturan"] = aturan
        elif aksi == "rencana":
            aset, bulan, cadangan = d.get("aset") or {}, d.get("bulan"), angka(d.get("cadangan"), "Cadangan kas", True)
            if not isinstance(bulan, int) or isinstance(bulan, bool) or not 1 <= bulan <= 60:
                raise Salah("Lama rencana harus 1 sampai 60 bulan.")
            if cadangan > 90:
                raise Salah("Cadangan kas paling besar 90%.")
            if len(aset) > 20:
                raise Salah("Paling banyak 20 aset dalam satu rencana.")
            b["rencana"] = {"modal": angka(d.get("modal"), "Modal awal", True), "setoran": angka(d.get("setoran"), "Setoran", True),
                            "bulan": bulan, "min": angka(d.get("min"), "Pembelian minimal"), "cadangan": cadangan,
                            "aset": {simbol(s): angka(w, "Bobot " + str(s)) for s, w in aset.items()}}
        elif aksi == "ulang" and mode == "simulasi":
            b = dict(buku_simulasi(), tren=b.get("tren", []))  # rapor uji ke depan tidak ikut terhapus
        elif aksi == "tren-catat" and mode == "simulasi":
            catat_tren(b, d.get("daftar"))
        else:
            raise Salah("Aksi tidak dikenal.")
        tulis(mode, b)


def ubah_keuangan(aksi, d):
    with KUNCI:
        k = baca("keuangan")
        if aksi == "catat":
            if d.get("jenis") not in ("masuk", "keluar", "awal"):
                raise Salah("Jenis catatan tidak dikenal.")
            k["id"] += 1
            k["catatan"].append({"id": k["id"], "tanggal": tanggal(d.get("tanggal")), "jenis": d["jenis"],
                                 "jumlah": angka(d.get("jumlah"), "Jumlah"),
                                 "kategori": "Saldo awal" if d["jenis"] == "awal" else teks(d.get("kategori"), 40) or "Lainnya",
                                 "catatan": teks(d.get("catatan"))})
        elif aksi == "hapus":
            k["catatan"] = [c for c in k["catatan"] if c["id"] != d.get("id")]
        elif aksi == "anggaran":
            kat, n = teks(d.get("kategori"), 40), angka(d.get("jumlah"), "Anggaran", True)
            if not kat:
                raise Salah("Pilih kategori.")
            k["anggaran"].pop(kat, None)
            if n:
                k["anggaran"][kat] = n
        else:
            raise Salah("Aksi tidak dikenal.")
        tulis("keuangan", k)


# ---------------------------------------------------------------- server

class Halaman(BaseHTTPRequestHandler):
    def kirim(self, kode, isi, tipe="application/json; charset=utf-8"):
        if not isinstance(isi, bytes):
            isi = json.dumps(isi, ensure_ascii=False).encode("utf-8")
        self.send_response(kode)
        self.send_header("Content-Type", tipe)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(isi)

    def tamu_asing(self):
        """Tolak situs lain di browser yang mencoba membaca atau mengubah data lokal ini."""
        sah = {"localhost:%d" % PORT: "http://", "127.0.0.1:%d" % PORT: "http://"}
        if ONLINE:
            sah[ONLINE] = "https://"
        host, asal = self.headers.get("Host"), self.headers.get("Origin")
        return host not in sah or (asal is not None and asal != sah[host] + host)

    def jalankan(self, kerja):
        if self.tamu_asing():
            return self.kirim(403, {"salah": "Ditolak."})
        try:
            self.kirim(200, kerja())
        except Salah as e:
            self.kirim(400, {"salah": str(e)})
        except ConnectionError:
            pass
        except Exception as e:
            print("KESALAHAN %s: %r" % (self.path, e), file=sys.stderr)  # aman tanpa jendela (pythonw)
            self.kirim(500, {"salah": "Kesalahan di aplikasi: %r" % e})

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        p = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/" and not self.tamu_asing():
            with open(os.path.join(SINI, "index.html"), "rb") as f:
                return self.kirim(200, f.read(), "text/html; charset=utf-8")

        if u.path in ("/tren.js", "/rencana.js") and not self.tamu_asing():
            with open(os.path.join(SINI, "situs", u.path[1:]), "rb") as f:
                return self.kirim(200, f.read(), "text/javascript; charset=utf-8")

        def kerja():
            mode = p.get("mode", "asli")
            if mode not in ("asli", "simulasi"):
                raise Salah("Mode tidak dikenal.")
            if u.path == "/api/dashboard":
                return isi_dashboard(mode)
            if u.path == "/api/keuangan":
                return isi_keuangan()
            if u.path == "/api/grafik":
                return grafik(simbol(p.get("simbol")), p.get("rentang"))
            if u.path == "/api/riwayat":
                return riwayat(simbol(p.get("simbol")))
            if u.path == "/api/tren":
                with KUNCI:
                    return baca("simulasi").get("tren", [])
            if u.path in ("/api/rapor", "/api/prioritas"):
                return None  # hitungan atas semua aset di daftar hanya dihitung untuk situs online
            if u.path == "/api/rutin":
                try:
                    return rutin(simbol(p.get("simbol"), p.get("pasar")), float(p["setoran"]), int(p["tahun"]))
                except (KeyError, ValueError):
                    raise Salah("Isi setoran dan lama investasi.")
            if u.path == "/api/berita":
                with KUNCI:
                    b = baca(mode)
                daftar = list(dict.fromkeys(list(hitung(b["transaksi"])["posisi"]) + b["pantau"]))
                return berita(daftar[:12])
            raise Salah("Alamat tidak dikenal.")
        self.jalankan(kerja)

    def do_POST(self):
        def kerja():
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                raise Salah("Format tidak didukung.")
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100_000:
                raise Salah("Data terlalu besar.")
            try:
                d = json.loads(self.rfile.read(n))
            except ValueError:
                raise Salah("Data tidak terbaca.")
            bagian = self.path.strip("/").split("/")
            if not isinstance(d, dict) or len(bagian) != 3 or bagian[0] != "api":
                raise Salah("Alamat tidak dikenal.")
            if bagian[1] == "keuangan":
                ubah_keuangan(bagian[2], d)
            elif bagian[1] in ("asli", "simulasi"):
                ubah(bagian[1], bagian[2], d)
            else:
                raise Salah("Alamat tidak dikenal.")
            return {"ok": True}
        self.jalankan(kerja)

    def log_message(self, *a):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # di Windows, True membolehkan dua aplikasi memakai port yang sama
    daemon_threads = True


if __name__ == "__main__":
    alamat = "http://localhost:%d" % PORT
    try:
        server = Server(("127.0.0.1", PORT), Halaman)
    except OSError:
        print("Port %d sudah dipakai; kemungkinan dashboard sudah berjalan. Membuka %s" % (PORT, alamat))
        webbrowser.open(alamat)
        sys.exit()
    print("Dashboard berjalan di %s\nBiarkan jendela ini terbuka. Tutup jendela untuk mematikan." % alamat)
    if "--tanpa-browser" not in sys.argv:
        webbrowser.open(alamat)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

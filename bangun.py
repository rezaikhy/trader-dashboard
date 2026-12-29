"""Menyusun situs GitHub Pages ke _situs/: halaman, mesin, dan data harga publik. Tidak pernah membaca folder data/.

python bangun.py            lengkap
python bangun.py --halaman  halaman saja, harga dibiarkan
"""
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import app

SINI = os.path.dirname(os.path.abspath(__file__))
HASIL = os.path.join(SINI, "_situs")
SITUS = "https://rezaikhy.github.io/trader-dashboard/"
CSP = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'")


def tulis(nama, isi):
    path = os.path.join(HASIL, nama)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(isi if isinstance(isi, str) else json.dumps(isi, ensure_ascii=False, separators=(",", ":")))


def baca(*nama):
    with open(os.path.join(SINI, *nama), encoding="utf-8") as f:
        return f.read()


def ganti(teks, lama, baru):
    assert teks.count(lama) == 1, "penanda berubah di index.html: %r" % lama
    return teks.replace(lama, baru)


def halaman():
    h = baca("index.html")
    h = ganti(h, '<script src="tren.js"></script>\n<script src="rencana.js"></script>\n', "")
    awal, akhir = h.rindex("<script>"), h.rindex("</script>")
    tulis("app.js", h[awal + 8:akhir])
    for f in ("tren.js", "rencana.js", "mesin.js", "gembok.js"):
        shutil.copyfile(os.path.join(SINI, "situs", f), os.path.join(HASIL, f))

    def versi(f):  # isi berubah = alamat berubah, supaya cache browser tidak memadukan versi lama dan baru
        with open(os.path.join(HASIL, f), "rb") as b:
            return "%s?v=%s" % (f, hashlib.sha256(b.read()).hexdigest()[:10])
    daftar = "".join('<option value="%s">' % s.replace(".JK", "") for s in simbol())
    h = h[:awal] + '<datalist id="kode">%s</datalist>' % daftar + "".join(
        '<script src="%s"></script>\n' % versi(f) for f in ("tren.js", "rencana.js", "mesin.js", "gembok.js", "app.js")) + h[akhir + 9:]
    h = ganti(h, '<meta charset="utf-8">', '<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="%s">\n'
              '<meta name="robots" content="noindex">\n<meta name="referrer" content="no-referrer">' % CSP)
    h = ganti(h, "</style>", "body.terkunci>header,body.terkunci>main,body.terkunci>footer{display:none}\n"
              "#gembok{min-height:100vh;display:grid;place-items:center;padding:16px}#gembok form{display:grid;gap:12px;width:min(420px,100%)}"
              "#gembok input{width:100%}#gembok p{margin:0}\n</style>")
    h = ganti(h, "<body>", '<body class="terkunci">\n' + baca("situs", "gembok.html"))
    h = ganti(h, '<div class="pilih" role="group" aria-label="Mode investasi"',
              '<button class="kecil" id="b-unduh">Unduh cadangan</button><button class="kecil" id="b-kunci">Kunci</button>\n    '
              '<div class="pilih" role="group" aria-label="Mode investasi"')
    h = ganti(h, "<footer>", "<footer>Data Anda terenkripsi dan hanya ada di browser ini. Unduh cadangan secara berkala, karena menghapus "
              "data browser juga menghapus catatan Anda. Harga online diperbarui berkala, bukan langsung. ")
    h = h.replace('autocomplete="off"', 'autocomplete="off" list="kode"')
    tulis("index.html", h)


def simbol():
    return [b.split("#")[0].strip() for b in baca("situs", "daftar.txt").splitlines() if b.split("#")[0].strip()]


def berkas(s):
    return "riwayat/%s.json" % s.replace("^", "_")


def terbitan_lama(nama):
    try:
        with urllib.request.urlopen(SITUS + nama.replace("=", "%3D"), timeout=20) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def satu(s):
    """(kutipan, riwayat 10 tahun) dari satu permintaan."""
    for coba in range(2):
        try:
            isi = app.ambil(app.url_harga(s, "10y", "1d"), 600)
            titik = sorted(dict(app.titik_grafik(s, "10y", "1d")).items())
            q, kini = app.urai_harga(isi), dt.datetime.now(dt.timezone.utc).date().isoformat()
            if json.loads(isi)["chart"]["result"][0]["meta"].get("regularMarketChangePercent") is None:
                q["persen"] = (titik[-1][1] / titik[-2][1] - 1) * 100
            return s, q, {"d": [int(d.replace("-", "")) for d, _ in titik], "c": [float("%.7g" % c) for _, c in titik],
                          "utuh": sum(d < kini for d, _ in titik)}
        except (app.Salah, KeyError, IndexError, ValueError) as e:
            sebab = e
            app._cache.clear() if coba == 0 else None
            time.sleep(1)
    print("gagal %s: %s" % (s, sebab))
    return s, None, None


def data():
    daftar, lama = simbol(), None
    with ThreadPoolExecutor(4) as ex:
        hasil = list(ex.map(satu, daftar))
    gagal = [s for s, q, _ in hasil if not q]
    if len(gagal) > len(daftar) * 0.3 or app.KURS in gagal:
        sys.exit("Terlalu banyak harga gagal (%d dari %d); situs lama dibiarkan." % (len(gagal), len(daftar)))
    harga = {}
    for s, q, r in hasil:
        if not q:  # pakai terbitan sebelumnya dan tandai usang
            lama = lama or terbitan_lama("harga.json") or {"harga": {}}
            q, r = lama["harga"].get(s), terbitan_lama(berkas(s))
            if not q or not r:
                continue
            q["usang"] = True
        harga[s] = q
        tulis(berkas(s), r)
    tulis("harga.json", {"waktu": int(time.time()), "harga": harga})
    berita = terbitan_lama("berita.json") if dt.datetime.now().minute >= 30 else None
    if berita is None:  # berita cukup sejam sekali
        berita = {}
        for b in app.berita(list(harga))["berita"]:
            berita.setdefault(b["simbol"], []).append(b)
    tulis("berita.json", berita)
    subprocess.run(["node", os.path.join(SINI, "rapor_semua.js"), HASIL], check=True)
    print("harga %d, gagal %d, berita %d aset" % (len(harga), len(gagal), len(berita)))


if __name__ == "__main__":
    halaman()
    if "--halaman" not in sys.argv:
        data()

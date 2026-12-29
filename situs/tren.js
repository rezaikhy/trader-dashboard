"use strict";
/* Agen tren. Aturan ditetapkan di awal dan sama untuk semua aset; jangan disetel supaya rapor terlihat bagus.
   Naik  : harga > rata-rata 50 hari > rata-rata 200 hari, dan harga lebih tinggi dari 3 bulan (63 hari bursa) lalu.
   Turun : kebalikannya. Selain itu: mendatar.
   Hanya memakai hari bursa yang sudah selesai (r.utuh). */
const TREN = (() => {
  const JANGKA = [5, 20, 60], UJI = 20, BIAYA = {beli: .0015, jual: .0025};

  /* Yahoo kadang memuat harga pecahan saham yang salah selama beberapa hari. Kripto dilewati: lonjakannya bisa asli. */
  function bersih(r, simbol = "") {
    const n = r.utuh ?? r.c.length, d = [], c = [];
    for (let i = 0; i < n; i++) {
      if (!simbol.endsWith("-USD") && i >= 5 && i < n - 5) {
        const m = r.c.slice(i - 5, i + 6).sort((a, b) => a - b)[5], x = r.c[i] / m;
        if (x > 1 / .6 || x < .6) continue;
      }
      d.push(r.d[i]); c.push(r.c[i]);
    }
    return {d, c};
  }
  function status(c) { // status[i] hanya bergantung pada c[0..i]
    const p = [0]; for (const x of c) p.push(p.at(-1) + x);
    const ma = (i, n) => (p[i + 1] - p[i + 1 - n]) / n;
    return c.map((x, i) => {
      if (i < 199) return null;
      const a = ma(i, 50), b = ma(i, 200), m = x / c[i - 63];
      return x > a && a > b && m > 1 ? "naik" : x < a && a < b && m < 1 ? "turun" : "mendatar";
    });
  }
  function wilson(k, n) { // rentang keyakinan 95%
    if (!n) return [0, 1];
    const z = 1.96, p = k / n, t = 1 + z * z / n, a = (p + z * z / (2 * n)) / t, b = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / t;
    return [a - b, a + b];
  }
  /* Tiap sampel berjarak H hari bursa supaya tidak saling tumpang tindih. */
  function sampel(c, s, H) {
    const out = [];
    for (let i = 199; i + H < c.length; i += H) out.push([s[i], c[i + H] / c[i] - 1]);
    return out;
  }
  function nilai(sam, tren) {
    const kena = x => tren === "naik" ? x > 0 : x < 0, pilih = sam.filter(x => x[0] === tren), n = pilih.length;
    const benar = pilih.filter(x => kena(x[1])).length, biasa = sam.length ? sam.filter(x => kena(x[1])).length / sam.length : 0, [lo, hi] = wilson(benar, n);
    return {tren, n, benar, tepat: n ? benar / n : null, biasa, lo, hi, rata: n ? pilih.reduce((a, x) => a + x[1], 0) / n : null,
      putusan: n < 20 ? "kurang" : lo > biasa + 1e-9 ? "lebih" : hi < biasa - 1e-9 ? "buruk" : "sama"};
  }
  const rapor = (c, s) => JANGKA.map(H => { const sam = sampel(c, s, H); return {hari: H, naik: nilai(sam, "naik"), turun: nilai(sam, "turun")}; });

  /* Ikut tren: pegang saat "naik", selain itu tunai. Sinyal penutupan hari ini baru dijalankan di penutupan besok. */
  function strategi(d, c, s) {
    let a = 1, b = 1 - BIAYA.beli, pegang = false, kali = 0, pa = 1, pb = 1, ta = 0, tb = 0;
    const jalur = [];
    for (let i = 200; i < c.length; i++) {
      const g = c[i] / c[i - 1];
      if (i > 200) { if (pegang) a *= g; b *= g; }
      const mau = s[i - 1] === "naik";
      if (mau !== pegang) { a *= 1 - (mau ? BIAYA.beli : BIAYA.jual); pegang = mau; kali++; }
      pa = Math.max(pa, a); pb = Math.max(pb, b); ta = Math.max(ta, 1 - a / pa); tb = Math.max(tb, 1 - b / pb);
      if ((i - 200) % 10 === 0 || i === c.length - 1) jalur.push([d[i], a, b]);
    }
    return {ikut: a - 1, simpan: b - 1, turunIkut: ta, turunSimpan: tb, transaksi: kali, jalur};
  }
  function analisa(r, simbol) {
    const {d, c} = bersih(r, simbol), n = c.length;
    if (n < 280) return null;
    const s = status(c), i = n - 1, ma = k => c.slice(-k).reduce((x, y) => x + y, 0) / k, balik = k => c[i] / c[i - k] - 1;
    let j = i; while (j > 199 && s[j - 1] === s[i]) j--;
    const lr = c.slice(-61).map((x, k, a) => k ? Math.log(x / a[k - 1]) : 0).slice(1), mu = lr.reduce((x, y) => x + y, 0) / 60;
    const vol = Math.sqrt(lr.reduce((x, y) => x + (y - mu) ** 2, 0) / 59) * Math.sqrt(simbol.endsWith("-USD") ? 365 : 252);
    return {tren: s[i], sejak: d[j], tanggal: d[i], harga: c[i], ma50: ma(50), ma200: ma(200), bln1: balik(21), bln3: balik(63), bln6: balik(126), vol,
      bawah: Math.min(...c.slice(-60)), atas: Math.max(...c.slice(-60)), dariPuncak: c[i] / Math.max(...c.slice(-252)) - 1,
      mulai: d[199], rapor: rapor(c, s), strategi: strategi(d, c, s)};
  }
  /* Uji ke depan: ramalan yang dicatat pada tanggal t dinilai UJI hari bursa kemudian, dari deret harga yang sama. */
  function nilaiCatatan(x, r) {
    const {d, c} = bersih(r, x.simbol), i = d.indexOf(+x.tanggal.replaceAll("-", ""));
    if (i < 0) return {...x, hasil: null, sisa: null};
    if (i + UJI >= c.length) return {...x, hasil: null, sisa: i + UJI - c.length + 1};
    const h = c[i + UJI] / c[i] - 1;
    return {...x, hasil: h, benar: x.tren === "naik" ? h > 0 : x.tren === "turun" ? h < 0 : null};
  }
  return {JANGKA, UJI, bersih, status, wilson, sampel, nilai, rapor, strategi, analisa, nilaiCatatan};
})();
if (typeof module !== "undefined") module.exports = TREN;

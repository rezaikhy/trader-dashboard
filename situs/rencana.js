"use strict";
/* Prioritas dan rencana investasi. Skor mengurutkan RISIKO dengan aturan tetap yang sama untuk semua orang;
   skor tidak meramal keuntungan dan bukan saran beli. Jangan menyetel bobotnya supaya aset tertentu naik. */
const RENCANA = (() => {
  const BIAYA = .0015, BOBOT = {gejolak: 40, penurunan: 40, tren: 20};
  const kelompok = s => s.endsWith(".JK") ? "id" : s.endsWith("-USD") ? "kripto" : "as";
  const skala = (x, baik, jelek) => Math.min(1, Math.max(0, (jelek - x) / (jelek - baik)));

  /* a = TREN.analisa. diam = bagian dari 60 hari terakhir yang harganya sama sekali tidak bergerak. */
  function ringkas(simbol, a, harian) {
    const c = harian.slice(-61);
    return {simbol, tren: a.tren, vol: a.vol, turun: a.strategi.turunSimpan, bln3: a.bln3, diam: c.slice(1).filter((x, i) => x === c[i]).length / (c.length - 1)};
  }
  const skor = x => Math.round(BOBOT.gejolak * skala(x.vol, .15, .8) + BOBOT.penurunan * skala(x.turun, .2, .9) + BOBOT.tren * {naik: 1, mendatar: .5, turun: 0}[x.tren]);
  /* Tidak diberi peringkat karena tampak stabil secara semu: saham yang jarang bergerak (sulit dijual) dan kripto yang dipatok ke dolar. */
  const urutkan = daftar => daftar.filter(x => x.diam <= .4 && x.harga > 0 && !(kelompok(x.simbol) === "kripto" && x.vol < .05)).map(x => ({...x, skor: skor(x)})).sort((a, b) => b.skor - a.skor || a.vol - b.vol);

  /* Pembelian terkecil dalam Rupiah, belum termasuk biaya: 1 lot untuk IDX, nominal minimal aplikasi untuk lainnya. */
  const satuan = (x, min) => x.harga_rp * (kelompok(x.simbol) === "id" ? 100 : min / x.harga_rp);

  /* p = {modal, setoran, bulan, min, cadangan (%), aset: {simbol: bobot}}; data = {simbol: {simbol, harga_rp, turun}}.
     Harga dianggap tetap. Beli dulu satu satuan tiap aset dari yang termurah, lalu tambah aset yang paling jauh di bawah bobotnya. */
  function hitung(p, data) {
    const pilih = Object.keys(p.aset).filter(s => data[s]?.harga_rp > 0), jumlahBobot = pilih.reduce((n, s) => n + p.aset[s], 0), sisih = p.cadangan / 100;
    const a = pilih.map(s => ({simbol: s, bobot: p.aset[s] / jumlahBobot, minimal: satuan(data[s], p.min), harga: data[s].harga_rp, turun: data[s].turun, nilai: 0, pertama: null}));
    const jadwal = []; let kas = 0, setor = 0;
    for (let b = 1; b <= p.bulan; b++) {
      const masuk = (b === 1 ? p.modal : 0) + (b > 1 ? p.setoran : 0), beli = {};
      kas += masuk; setor += masuk;
      for (let i = 0; i < 1000 && a.length; i++) {
        const ada = kas - sisih * setor, pool = ada + a.reduce((n, x) => n + x.nilai, 0), belum = a.filter(x => !x.nilai);
        const celah = x => x.bobot * pool - x.nilai;
        const x = belum.length ? belum.reduce((m, y) => y.minimal < m.minimal ? y : m) : a.reduce((m, y) => celah(y) > celah(m) ? y : m);
        if (x.minimal * (1 + BIAYA) > ada + 1e-6) break;
        const batas = ada / (1 + BIAYA), mau = belum.length ? x.minimal : Math.min(batas, Math.max(x.minimal, celah(x)));
        const nilai = kelompok(x.simbol) === "id" ? Math.max(1, Math.floor(mau / x.minimal + 1e-9)) * x.minimal : mau;
        x.nilai += nilai; x.pertama ??= b; kas -= nilai * (1 + BIAYA); beli[x.simbol] = (beli[x.simbol] || 0) + nilai;
      }
      jadwal.push({bulan: b, masuk, beli: Object.entries(beli).map(([simbol, nilai]) => ({simbol, nilai, jumlah: nilai / data[simbol].harga_rp})), kas});
    }
    const nilai = a.reduce((n, x) => n + x.nilai, 0);
    return {minimal: a.reduce((n, x) => n + x.minimal * (1 + BIAYA), 0) / (1 - sisih), lengkap: a.length && a.every(x => x.pertama) ? Math.max(...a.map(x => x.pertama)) : null,
      setor, kas, nilai, rugi: a.reduce((n, x) => n + x.nilai * x.turun, 0), jadwal, aset: a.map(x => ({...x, jumlah: x.nilai / x.harga, porsi: nilai ? x.nilai / nilai : 0}))};
  }
  return {BOBOT, kelompok, ringkas, skor, urutkan, satuan, hitung};
})();
if (typeof module !== "undefined") module.exports = RENCANA;

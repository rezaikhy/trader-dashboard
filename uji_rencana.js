/* node uji_rencana.js : uji prioritas dan rencana investasi */
const A = require("assert"), R = require("./situs/rencana.js"), x = (o = {}) => ({simbol: "A.JK", harga: 1, tren: "naik", vol: .2, turun: .3, diam: 0, ...o});
A(R.skor(x({vol: .1, turun: .1})) === 100 && R.skor(x({vol: 2, turun: 1, tren: "turun"})) === 0);
A(R.skor(x()) > R.skor(x({vol: .4})) && R.skor(x()) > R.skor(x({turun: .6})) && R.skor(x()) > R.skor(x({tren: "mendatar"})));
A.deepStrictEqual(R.urutkan([x({simbol: "B", vol: .5}), x({simbol: "MATI", vol: 0, diam: .9}), x({simbol: "C"}), x({simbol: "USDT-USD", vol: .01})]).map(y => y.simbol), ["C", "B"]);
A(R.ringkas("Z", {tren: "naik", vol: 0, bln3: 0, strategi: {turunSimpan: 0}}, Array(61).fill(50)).diam === 1);

const data = {"A.JK": {simbol: "A.JK", harga_rp: 6000, turun: .5}, "B.JK": {simbol: "B.JK", harga_rp: 100, turun: .8}, AAPL: {simbol: "AAPL", harga_rp: 6e6, turun: .4}};
const p = o => ({modal: 1e6, setoran: 0, bulan: 1, min: 5e4, cadangan: 10, aset: {"A.JK": 1, "B.JK": 1, AAPL: 1}, ...o});
const m = R.hitung(p(), data).minimal;                                    // 600.000 + 10.000 + 50.000, biaya, cadangan 10%
A(Math.abs(m - 660000 * 1.0015 / .9) < 1);
A(R.hitung(p({modal: m + 1}), data).lengkap === 1 && R.hitung(p({modal: m - 100}), data).lengkap === null); // batas minimalnya tepat
A(R.hitung(p({modal: 1e5, setoran: 1e5, bulan: 12}), data).lengkap === 8);                                   // menabung dulu untuk lot yang mahal
A(R.hitung(p({aset: {}}), data).nilai === 0 && R.hitung(p({aset: {HILANG: 1}}), data).aset.length === 0);

const acak = (a, b) => a + Math.random() * (b - a);
for (let i = 0; i < 3000; i++) {
  const q = p({modal: acak(0, 5e7), setoran: acak(0, 5e6), bulan: 1 + i % 60, min: acak(1e4, 2e5), cadangan: acak(0, 90), aset: {"A.JK": acak(.1, 5), "B.JK": acak(.1, 5), AAPL: acak(.1, 5)}}), h = R.hitung(q, data);
  A(Math.abs(h.setor - h.kas - h.nilai * 1.0015) < 1, "uang tidak boleh hilang");
  A(h.kas >= h.setor * q.cadangan / 100 - 1, "cadangan tidak boleh terpakai");
  for (const b of h.jadwal) for (const y of b.beli) if (y.simbol.endsWith(".JK")) A(Math.abs(y.jumlah / 100 - Math.round(y.jumlah / 100)) < 1e-6 && y.jumlah > 99); else A(y.nilai >= q.min - 1);
  if (h.nilai > 3e7) for (const y of h.aset) A(Math.abs(y.porsi - y.bobot) < .06, "porsi mendekati bobot");
}
console.log("Uji rencana lulus (3000 rencana acak).");

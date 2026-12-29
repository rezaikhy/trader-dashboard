/* node uji_tren.js : uji agen tren dengan data buatan */
const T = require("./situs/tren.js"), assert = require("assert");
let benih = 5; const acak = () => (benih = (benih * 1103515245 + 12345) % 2147483648) / 2147483648;
const normal = () => Math.sqrt(-2 * Math.log(acak() + 1e-12)) * Math.cos(2 * Math.PI * acak());
const jalan = (n, mu = 0, sd = .015) => { let x = 100; return Array.from({length: n}, () => x *= Math.exp(mu + sd * normal())); };
const deret = c => ({d: c.map((_, i) => 20000000 + i), c});

// harga naik terus: tren naik, 100% tepat, tetapi TIDAK dianggap lebih baik karena kebiasaannya juga 100%
let a = T.analisa(deret(Array.from({length: 1500}, (_, i) => 100 * 1.001 ** i)), "X");
assert.equal(a.tren, "naik"); assert.equal(a.rapor[1].naik.tepat, 1); assert.equal(a.rapor[1].naik.putusan, "sama");
a = T.analisa(deret(Array.from({length: 1500}, (_, i) => 100 * .999 ** i)), "X");
assert.equal(a.tren, "turun"); assert.equal(a.strategi.transaksi, 0); assert.equal(a.strategi.ikut, 0);

// tidak mengintip masa depan: mengacak harga setelah hari ke-700 tidak mengubah sinyal sebelumnya
const c = jalan(1000), s1 = T.status(c), s2 = T.status(c.map((x, i) => i > 700 ? x * 3 : x));
assert.deepEqual(s1.slice(0, 701), s2.slice(0, 701));
// strategi: lonjakan satu hari pada hari sinyal pertama muncul tidak boleh ikut dinikmati
const L = Array.from({length: 400}, () => 100).concat([500, 500, 500, 500]), sl = T.status(L), g = T.strategi(L.map((_, i) => i), L, sl);
assert.equal(sl[400], "naik"); assert(g.ikut <= 0, "strategi mengintip: " + g.ikut);

// data acak murni: putusan "lebih baik" harus jarang (sekitar 2,5% per uji)
let lebih = 0, uji = 0;
for (let k = 0; k < 400; k++) for (const r of T.rapor(...(x => [x, T.status(x)])(jalan(1500)))) for (const x of [r.naik, r.turun]) if (x.putusan !== "kurang") { uji++; lebih += x.putusan === "lebih"; }
assert(lebih / uji < .05, `terlalu mudah memuji: ${lebih}/${uji}`);
// data yang benar-benar bertren harus dikenali
let kenal = 0; for (let k = 0; k < 40; k++) { let mu = .002; const x = []; let h = 100; for (let i = 0; i < 2500; i++) { if (i % 300 === 0) mu = -mu; x.push(h *= Math.exp(mu + .008 * normal())); } kenal += T.rapor(x, T.status(x))[1].naik.putusan === "lebih"; }
assert(kenal > 30, "tren asli tidak dikenali: " + kenal);

// penyaring harga rusak, hari yang belum selesai, dan penilaian catatan
const rusak = Array(600).fill(0).map((_, i) => 800 + i % 7); rusak[300] = 80; rusak[302] = 81;
assert.equal(T.bersih(deret(rusak), "MAPI.JK").c.length, 598); assert.equal(T.bersih({...deret(rusak), utuh: 599}, "A-USD").c.length, 599);
const r = {d: Array.from({length: 30}, (_, i) => 20260101 + i), c: Array.from({length: 30}, (_, i) => 100 + i)};
assert.equal(T.nilaiCatatan({simbol: "A", tanggal: "2026-01-05", tren: "naik"}, r).benar, true);
assert.equal(T.nilaiCatatan({simbol: "A", tanggal: "2026-01-05", tren: "turun"}, r).benar, false);
assert.equal(T.nilaiCatatan({simbol: "A", tanggal: "2026-01-20", tren: "naik"}, r).sisa, 10);
console.log(`Uji tren lulus. Pujian palsu pada data acak ${(100 * lebih / uji).toFixed(1)}% dari ${uji} uji; tren asli dikenali ${kenal}/40.`);

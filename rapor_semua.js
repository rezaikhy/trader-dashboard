/* node rapor_semua.js <folder> : dari <folder>/riwayat, tulis rapor gabungan (rapor.json) dan ringkasan tiap aset (ringkas.json) */
const fs = require("fs"), path = require("path"), T = require("./situs/tren.js"), R = require("./situs/rencana.js"), F = process.argv[2];
const harga = JSON.parse(fs.readFileSync(path.join(F, "harga.json"), "utf8")).harga, grup = {}, ringkas = [];
for (const s in harga) {
  if (!["EQUITY", "ETF", "CRYPTOCURRENCY"].includes(harga[s].jenis)) continue;
  const r = JSON.parse(fs.readFileSync(path.join(F, "riwayat", s.replace("^", "_") + ".json"), "utf8")), {c} = T.bersih(r, s), a = T.analisa(r, s);
  if (!a) continue;
  ringkas.push(R.ringkas(s, a, c));
  const g = grup[s.endsWith(".JK") ? "Saham Indonesia" : s.endsWith("-USD") ? "Kripto" : "Saham & ETF Amerika"] ??= {aset: 0, menang: 0, redam: 0, sampel: {}}, st = T.status(c), x = a.strategi;
  g.aset++; g.menang += x.ikut > x.simpan; g.redam += x.turunIkut < x.turunSimpan;
  for (const H of T.JANGKA) (g.sampel[H] ??= []).push(...T.sampel(c, st, H));
}
const out = Object.entries(grup).map(([nama, g]) => ({nama, aset: g.aset, menang: g.menang, redam: g.redam, rapor: T.JANGKA.map(H => ({hari: H, naik: T.nilai(g.sampel[H], "naik"), turun: T.nilai(g.sampel[H], "turun")}))}));
if (!out.length) throw Error("rapor kosong");
fs.writeFileSync(path.join(F, "rapor.json"), JSON.stringify(out));
fs.writeFileSync(path.join(F, "ringkas.json"), JSON.stringify(ringkas));
for (const g of out) { console.log(`${g.nama}: ${g.aset} aset, ikut tren mengalahkan simpan ${g.menang}, penurunan terdalam lebih kecil ${g.redam}`); for (const r of g.rapor) for (const x of [r.naik, r.turun]) console.log(`  ${r.hari} hari ${x.tren}: ${(100 * x.tepat).toFixed(1)}% dari ${x.n}, biasanya ${(100 * x.biasa).toFixed(1)}%, rata ${(100 * x.rata).toFixed(2)}% -> ${x.putusan}`); }

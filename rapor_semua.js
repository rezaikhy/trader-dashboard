/* node rapor_semua.js <folder> : rapor gabungan semua aset di <folder>/riwayat, ditulis ke <folder>/rapor.json */
const fs = require("fs"), path = require("path"), T = require("./situs/tren.js"), F = process.argv[2];
const harga = JSON.parse(fs.readFileSync(path.join(F, "harga.json"), "utf8")).harga, grup = {};
for (const s in harga) {
  if (!["EQUITY", "ETF", "CRYPTOCURRENCY"].includes(harga[s].jenis)) continue;
  const {c, d} = T.bersih(JSON.parse(fs.readFileSync(path.join(F, "riwayat", s.replace("^", "_") + ".json"), "utf8")), s);
  if (c.length < 280) continue;
  const g = grup[s.endsWith(".JK") ? "Saham Indonesia" : s.endsWith("-USD") ? "Kripto" : "Saham & ETF Amerika"] ??= {aset: 0, menang: 0, redam: 0, sampel: {}}, st = T.status(c), x = T.strategi(d, c, st);
  g.aset++; g.menang += x.ikut > x.simpan; g.redam += x.turunIkut < x.turunSimpan;
  for (const H of T.JANGKA) (g.sampel[H] ??= []).push(...T.sampel(c, st, H));
}
const out = Object.entries(grup).map(([nama, g]) => ({nama, aset: g.aset, menang: g.menang, redam: g.redam, rapor: T.JANGKA.map(H => ({hari: H, naik: T.nilai(g.sampel[H], "naik"), turun: T.nilai(g.sampel[H], "turun")}))}));
if (!out.length) throw Error("rapor kosong");
fs.writeFileSync(path.join(F, "rapor.json"), JSON.stringify(out));
for (const g of out) { console.log(`${g.nama}: ${g.aset} aset, ikut tren mengalahkan simpan ${g.menang}, penurunan terdalam lebih kecil ${g.redam}`); for (const r of g.rapor) for (const x of [r.naik, r.turun]) console.log(`  ${r.hari} hari ${x.tren}: ${(100 * x.tepat).toFixed(1)}% dari ${x.n}, biasanya ${(100 * x.biasa).toFixed(1)}%, rata ${(100 * x.rata).toFixed(2)}% -> ${x.putusan}`); }

"use strict";
/* Hitungan versi online. Aturannya harus sama dengan app.py; uji_sama.py membandingkan keduanya. */
class Salah extends Error {}
const KURS = "USDIDR=X", MODAL_SIMULASI = 1e8, BIAYA_SIMULASI = {beli: .0015, jual: .0025}, EPS = 1e-9;
const hariKini = () => new Date().toLocaleDateString("sv");
const jumlahkan = a => a.reduce((x, y) => x + y, 0);
const ribuan = n => Math.round(n).toString().replace(/\B(?=(\d{3})+$)/g, ".");

const bukuBaru = () => ({id: 0, transaksi: [], pantau: ["^JKSE", KURS, "BBCA.JK", "TLKM.JK"], alarm: [], target: {}, aturan: {kas: 10, maks: 25, band: 5}, riwayat: {}, tren: []});
const bukuSimulasi = () => ({...bukuBaru(), id: 1, transaksi: [{id: 1, tanggal: hariKini(), jenis: "setor", jumlah_rp: MODAL_SIMULASI, catatan: "Modal virtual"}]});
const isiBaru = () => ({asli: bukuBaru(), simulasi: bukuSimulasi(), keuangan: {id: 0, catatan: [], anggaran: {}}});

function cekAngka(x, nama, nol) {
  if (typeof x !== "number" || !Number.isFinite(x) || x < 0 || (x === 0 && !nol)) throw new Salah(nama + (nol ? " harus angka 0 atau lebih." : " harus angka lebih dari 0."));
  return x;
}
function cekTanggal(x) {
  const d = new Date(x + "T00:00:00Z");
  if (!/^\d{4}-\d\d-\d\d$/.test(x) || isNaN(d) || d.toISOString().slice(0, 10) !== x) throw new Salah("Tanggal tidak valid.");
  if (x > hariKini()) throw new Salah("Tanggal tidak boleh di masa depan.");
  return x;
}
function cekSimbol(t, pasar) {
  let s = String(t || "").trim().toUpperCase();
  if (pasar === "idx" && !s.startsWith("^") && !s.endsWith(".JK")) s += ".JK";
  if (pasar === "kripto" && !s.endsWith("-USD")) s += "-USD";
  if (!/^\^?[A-Z0-9][A-Z0-9.\-=]{0,18}$/.test(s)) throw new Salah(`Kode '${s}' tidak valid. Contoh: BBCA, AAPL, BTC.`);
  return s;
}
const cekTeks = (x, maks = 200) => String(x || "").trim().slice(0, maks);

function hitung(transaksi) {
  let kas = 0, realisasi = 0, dividen = 0;
  const posisi = {}, jual = [];
  for (const t of [...transaksi].sort((a, b) => a.tanggal < b.tanggal ? -1 : a.tanggal > b.tanggal ? 1 : a.id - b.id)) {
    if (t.jenis === "setor") kas += t.jumlah_rp;
    else if (t.jenis === "tarik") kas -= t.jumlah_rp;
    else if (t.jenis === "dividen") { kas += t.jumlah_rp; dividen += t.jumlah_rp; }
    else {
      const nilai = t.jumlah * t.harga * t.kurs, p = posisi[t.simbol] ??= {jumlah: 0, modal: 0};
      if (t.jenis === "beli") {
        p.jumlah += t.jumlah; p.modal += nilai + t.biaya;
        if (!t.tanpa_kas) kas -= nilai + t.biaya;
      } else {
        if (t.jumlah > p.jumlah * (1 + EPS)) throw new Salah(`Jual ${t.simbol} tanggal ${t.tanggal} melebihi yang dimiliki (${+p.jumlah.toFixed(6)}).`);
        const pokok = p.modal * Math.min(1, t.jumlah / p.jumlah), hasil = nilai - t.biaya;
        p.jumlah -= t.jumlah; p.modal -= pokok; kas += hasil; realisasi += hasil - pokok;
        jual.push({id: t.id, laba: hasil - pokok});
      }
      if (p.jumlah <= EPS) delete posisi[t.simbol];
    }
    if (kas < -1) throw new Salah(`Kas investasi tidak cukup pada ${t.tanggal}, kurang Rp${ribuan(-kas)}.`);
  }
  return {kas, posisi, realisasi, dividen, jual};
}

const satuan = s => s.endsWith(".JK") ? 100 : s.endsWith("-USD") ? .000001 : .0001;
const keSatuan = (s, n) => +(Math.floor(n / satuan(s) + 1e-6) * satuan(s)).toFixed(6);

function sasaran(bobot, dana, batas) { // capped_targets di rebalance.py
  const hasil = {}, aktif = {...bobot};
  while (Object.keys(aktif).length) {
    const w = jumlahkan(Object.values(aktif)), coba = Object.fromEntries(Object.entries(aktif).map(([s, v]) => [s, dana * v / w]));
    const lewat = Object.keys(coba).filter(s => coba[s] > batas + EPS);
    if (!lewat.length) return Object.assign(hasil, coba);
    for (const s of lewat) { hasil[s] = batas; dana -= batas; delete aktif[s]; }
    if (dana <= EPS) { for (const s in aktif) hasil[s] = 0; break; }
  }
  return hasil;
}
function usulan(posisi, kas, harga, target, aturan) { // plan() di rebalance.py + pembulatan lot
  if (!Object.keys(target).length) return null;
  const jml = Object.values(target).reduce((a, b) => a + b, 0), semua = [...new Set([...Object.keys(posisi), ...Object.keys(target)])]
    .sort((a, b) => (target[b] || 0) - (target[a] || 0) || (a < b ? -1 : 1));
  const hilang = semua.filter(s => !harga[s]);
  if (hilang.length) return {pesan: "Harga belum tersedia untuk: " + hilang.sort().join(", ")};
  const nilai = Object.fromEntries(semua.map(s => [s, (posisi[s]?.jumlah || 0) * harga[s]])), total = kas + jumlahkan(Object.values(nilai));
  if (total <= 0) return {pesan: "Portofolio masih kosong. Catat setoran atau posisi dulu."};
  const cadangan = total * aturan.kas / 100, tuju = sasaran(Object.fromEntries(Object.entries(target).map(([s, w]) => [s, 100 * w / jml])), total - cadangan, total * aturan.maks / 100);
  const baris = [], order = [], beli = [], kecil = [];
  let sisa = kas;
  for (const s of semua) {
    const kini = 100 * nilai[s] / total, t = 100 * (tuju[s] || 0) / total, dilacak = s in target;
    baris.push({simbol: s, kini, target: t, selisih: kini - t, dilacak});
    if (!dilacak || Math.abs(kini - t) <= aturan.band + EPS) continue;
    const beda = tuju[s] - nilai[s];
    if (beda > 0) { beli.push([s, beda]); continue; }
    const n = keSatuan(s, Math.min(Math.floor(-beda / harga[s] * 1e4 + EPS) / 1e4, posisi[s].jumlah));
    if (n > 0) { order.push({simbol: s, aksi: "jual", jumlah: n, nilai: n * harga[s]}); sisa += n * harga[s]; }
  }
  const boleh = Math.max(0, sisa - cadangan), mau = jumlahkan(beli.map(b => b[1])), skala = mau ? Math.min(1, boleh / mau) : 1;
  for (const [s, v] of beli) {
    const n = keSatuan(s, Math.floor(v * skala + EPS) / harga[s]);
    if (n > 0) { order.push({simbol: s, aksi: "beli", jumlah: n, nilai: n * harga[s]}); sisa -= n * harga[s]; } else kecil.push(s);
  }
  return {baris, order, kas_sesudah: sisa, terlalu_kecil: kecil};
}

function catatTren(b, daftar) { // satu ramalan per aset per 28 hari, hanya tanggal terbaru
  const catatan = b.tren ??= [], hari = t => Date.parse(t) / 864e5;
  for (const x of (Array.isArray(daftar) ? daftar : []).slice(0, 60)) {
    const simbol = cekSimbol(x.simbol), tanggal = cekTanggal(x.tanggal);
    if (!["naik", "turun", "mendatar"].includes(x.tren)) throw new Salah("Tren tidak dikenal.");
    const akhir = catatan.filter(c => c.simbol === simbol).map(c => c.tanggal).sort().at(-1);
    if (hari(hariKini()) - hari(tanggal) > 10 || (akhir && hari(tanggal) - hari(akhir) < 28)) continue;
    catatan.push({simbol, tanggal, tren: x.tren, harga: cekAngka(x.harga, "Harga")});
  }
}

function hitungRutin(titik, setoran) {
  let unit = 0, modal = 0;
  return titik.map(([b, h]) => { unit += setoran / h; modal += setoran; return [b, Math.round(modal), Math.round(unit * h)]; });
}
const rata = (v, n) => v.map((_, i) => i >= n - 1 ? jumlahkan(v.slice(i - n + 1, i + 1)) / n : null);

/* sumber: {baca() -> isi, tulis(isi), harga() -> {simbol: kutipan}, riwayat(simbol) -> {d, c}, berita() -> {simbol: []}} */
function buatMesin(sumber) {
  let antre = Promise.resolve();
  const kutip = (q, s) => { if (!q[s]) throw new Salah(`${s} belum ada di daftar harga online.`); return q[s]; };
  const titik = async s => { const r = await sumber.riwayat(s); return r.d.map((d, i) => { d = String(d); return [`${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6)}`, r.c[i]]; }); };

  async function dashboard(mode) {
    const semua = structuredClone(sumber.baca()), b = semua[mode], h = hitung(b.transaksi), q = await sumber.harga(), kurs = q[KURS]?.harga;
    const harga_rp = {};
    for (const s in q) { const k = q[s].mata_uang === "IDR" ? 1 : q[s].mata_uang === "USD" ? kurs : null; if (k) harga_rp[s] = q[s].harga * k; }
    let harian = 0, lengkap = true;
    const posisi = Object.entries(h.posisi).map(([s, p]) => {
      const x = q[s], hr = harga_rp[s], nilai = hr ? p.jumlah * hr : p.modal;
      lengkap &&= !!hr && !x.usang;
      if (hr) harian += nilai - nilai / (1 + x.persen / 100);
      return {simbol: s, nama: x?.nama ?? s, jumlah: p.jumlah, modal: p.modal, harga: x?.harga, mata_uang: x?.mata_uang, persen: x?.persen, nilai, laba: nilai - p.modal, ada_harga: !!hr, usang: !!x?.usang};
    }).sort((x, y) => y.nilai - x.nilai);
    const total = h.kas + jumlahkan(posisi.map(p => p.nilai));
    for (const p of posisi) p.porsi = total > 0 ? 100 * p.nilai / total : 0;
    let ubah = false;
    for (const a of b.alarm) {
      const x = q[a.simbol];
      if (x && !x.usang && !a.bunyi && (a.arah === "atas" ? x.harga >= a.harga : x.harga <= a.harga)) { a.bunyi = new Date().toISOString(); ubah = true; }
    }
    if (b.transaksi.length && lengkap && b.riwayat[hariKini()] !== Math.round(total)) { b.riwayat[hariKini()] = Math.round(total); ubah = true; }
    if (ubah) await sumber.tulis(semua);
    const ingat = [], a = b.aturan, id = (n, d = 1) => String(+n.toFixed(d)).replace(".", ",");
    for (const p of posisi) {
      if (p.porsi > a.maks) ingat.push(`${p.simbol} mencapai ${id(p.porsi)}% dari portofolio, di atas batas Anda ${id(a.maks, 2)}%.`);
      if (!p.ada_harga) ingat.push(`${p.simbol} belum ada harganya, sementara dihitung sebesar modal.`);
    }
    if (posisi.length && total > 0 && 100 * h.kas / total < a.kas) ingat.push(`Kas ${id(100 * h.kas / total)}% dari portofolio, di bawah cadangan Anda ${id(a.kas, 2)}%.`);
    const laba = Object.fromEntries(h.jual.map(j => [j.id, j.laba]));
    const dipakai = new Set([...Object.keys(h.posisi), ...b.pantau, ...Object.keys(b.target), ...b.alarm.map(x => x.simbol), KURS]);
    return {mode, total, kas: h.kas, harian, posisi, ingat, laba_buka: jumlahkan(posisi.map(p => p.laba)), realisasi: h.realisasi, dividen: h.dividen,
      jual_total: h.jual.length, jual_untung: h.jual.filter(j => j.laba > 0).length,
      transaksi: b.transaksi.map(t => ({...t, laba: laba[t.id] ?? null})).sort((x, y) => x.tanggal < y.tanggal ? 1 : x.tanggal > y.tanggal ? -1 : y.id - x.id),
      pantau: b.pantau.map(s => ({...(q[s] ?? {nama: s, harga: null}), simbol: s})), alarm: b.alarm.map(x => ({...x, kini: q[x.simbol]?.harga, mata_uang: q[x.simbol]?.mata_uang})),
      target: b.target, aturan: a, rencana: b.rencana ?? null, riwayat: Object.entries(b.riwayat).sort(), kurs, usulan: usulan(h.posisi, h.kas, harga_rp, b.target, a),
      usang: [...dipakai].filter(s => q[s]?.usang).sort()};
  }

  function keuangan() {
    const {keuangan: k, asli} = sumber.baca(), pindah = asli.transaksi.filter(t => t.dari_saldo), r = Object.keys(asli.riwayat).sort();
    const saldo = jumlahkan(k.catatan.map(c => c.jenis === "keluar" ? -c.jumlah : c.jumlah)) + jumlahkan(pindah.map(t => t.jenis === "tarik" ? t.jumlah_rp : -t.jumlah_rp));
    return {saldo, anggaran: k.anggaran, investasi: r.length ? asli.riwayat[r.at(-1)] : hitung(asli.transaksi).kas,
      catatan: [...k.catatan.map(c => ({...c, sumber: "keuangan"})), ...pindah.map(t => ({id: t.id, tanggal: t.tanggal, jenis: t.jenis === "setor" ? "ke_investasi" : "dari_investasi", jumlah: t.jumlah_rp, kategori: "Investasi", catatan: t.catatan || "", sumber: "asli"}))]
        .sort((x, y) => x.tanggal < y.tanggal ? 1 : x.tanggal > y.tanggal ? -1 : y.id - x.id)};
  }

  async function grafik(s, rentang) {
    const hari = {"1b": 31, "6b": 183, "1t": 366, "5t": 1827}[rentang];
    if (!hari) throw new Salah("Rentang tidak dikenal.");
    kutip(await sumber.harga(), s);
    const semua = await titik(s), d = new Date(); d.setDate(d.getDate() - hari);
    const batas = d.toLocaleDateString("sv"), v = semua.map(t => t[1]);
    let seri = [{nama: "Harga", nilai: v}], tgl = semua.map(t => t[0]);
    if (rentang !== "5t") seri.push({nama: "Rata-rata 20 hari", nilai: rata(v, 20)}, {nama: "Rata-rata 50 hari", nilai: rata(v, 50)});
    const minggu = t => Math.floor((Date.parse(t) / 864e5 + 3) / 7); // pekan mulai Senin
    const pakai = tgl.map((_, i) => i).filter(i => tgl[i] >= batas && (rentang !== "5t" || i === tgl.length - 1 || minggu(tgl[i]) !== minggu(tgl[i + 1])));
    return {tanggal: pakai.map(i => tgl[i]), seri: seri.map(x => ({...x, nilai: pakai.map(i => x.nilai[i])}))};
  }

  async function rutin(s, setoran, tahun) {
    cekAngka(setoran, "Setoran");
    if (![1, 3, 5, 10].includes(tahun)) throw new Salah("Lama investasi tidak dikenal.");
    const q = kutip(await sumber.harga(), s);
    if (!["IDR", "USD"].includes(q.mata_uang)) throw new Salah("Baru mendukung aset Rupiah dan dolar AS.");
    const bulanan = async k => Object.fromEntries((await titik(k)).filter(t => k !== KURS || t[1] > 1000).map(([d, c]) => [d.slice(0, 7), c]));
    const harga = await bulanan(s), kurs = q.mata_uang === "USD" ? await bulanan(KURS) : null;
    if (kurs) { let akhir; for (const b of [...new Set([...Object.keys(harga), ...Object.keys(kurs)])].sort()) akhir = kurs[b] = kurs[b] ?? akhir; }
    const bulan = Object.keys(harga).filter(b => !kurs || kurs[b]).sort().slice(-tahun * 12);
    if (bulan.length < 2) throw new Salah("Riwayat harga tidak cukup.");
    return {titik: hitungRutin(bulan.map(b => [b, harga[b] * (kurs ? kurs[b] : 1)]), setoran), nama: q.nama, bulan: bulan.length, diminta: tahun * 12};
  }

  async function tambah(semua, mode, d) {
    const j = d.jenis, sim = mode === "simulasi", b = semua[mode];
    const t = {jenis: j, tanggal: sim ? hariKini() : cekTanggal(d.tanggal), catatan: cekTeks(d.catatan)};
    if (j === "beli" || j === "jual") {
      const s = cekSimbol(d.simbol, d.pasar), daftar = await sumber.harga(), q = kutip(daftar, s);
      if (["INDEX", "CURRENCY"].includes(q.jenis) || !["IDR", "USD"].includes(q.mata_uang)) throw new Salah(`${s} tidak bisa dicatat sebagai aset. Baru mendukung saham, ETF, dan kripto Rupiah/dolar AS.`);
      const kurs = q.mata_uang !== "USD" ? 1 : sim || !d.kurs ? kutip(daftar, KURS).harga : cekAngka(d.kurs, "Kurs"), jumlah = cekAngka(d.jumlah, "Jumlah");
      if (s.endsWith(".JK") && !Number.isInteger(jumlah)) throw new Salah("Jumlah saham IDX harus bulat.");
      const harga = sim ? q.harga : cekAngka(d.harga, "Harga");
      Object.assign(t, {simbol: s, jumlah, harga, kurs, mata_uang: q.mata_uang, biaya: sim ? Math.round(jumlah * harga * kurs * BIAYA_SIMULASI[j]) : cekAngka(d.biaya ?? 0, "Biaya", true)});
      if (j === "beli" && d.tanpa_kas && !sim) t.tanpa_kas = true;
    } else if (["setor", "tarik", "dividen"].includes(j) && !sim) {
      t.jumlah_rp = cekAngka(d.jumlah_rp, "Jumlah");
      if (j === "dividen") t.simbol = cekSimbol(d.simbol, d.pasar); else if (d.dari_saldo) t.dari_saldo = true;
    } else throw new Salah("Jenis transaksi tidak dikenal.");
    t.id = ++b.id; b.transaksi.push(t); hitung(b.transaksi);
  }

  async function ubah(mode, aksi, d) {
    const semua = structuredClone(sumber.baca()), b = semua[mode];
    if (aksi === "transaksi") await tambah(semua, mode, d);
    else if (aksi === "transaksi-hapus") { b.transaksi = b.transaksi.filter(t => t.id !== d.id); hitung(b.transaksi); }
    else if (aksi === "pantau") { const s = cekSimbol(d.simbol, d.pasar); kutip(await sumber.harga(), s); if (!b.pantau.includes(s)) b.pantau.push(s); }
    else if (aksi === "pantau-hapus") b.pantau = b.pantau.filter(s => s !== d.simbol);
    else if (aksi === "alarm") {
      if (!["atas", "bawah"].includes(d.arah)) throw new Salah("Arah alarm tidak dikenal.");
      b.alarm.push({id: ++b.id, simbol: cekSimbol(d.simbol), arah: d.arah, harga: cekAngka(d.harga, "Harga alarm"), bunyi: null});
    } else if (aksi === "alarm-hapus") b.alarm = b.alarm.filter(a => a.id !== d.id);
    else if (aksi === "alarm-ulang") { for (const a of b.alarm) if (a.id === d.id) a.bunyi = null; }
    else if (aksi === "target") {
      const a = d.aturan || {}, aturan = {kas: cekAngka(a.kas, "Cadangan kas", true), maks: cekAngka(a.maks, "Batas per aset", true), band: cekAngka(a.band, "Toleransi", true)};
      if (Math.max(...Object.values(aturan)) > 100 || !aturan.maks) throw new Salah("Persentase harus 0 sampai 100, dan batas per aset lebih dari 0.");
      b.target = Object.fromEntries(Object.entries(d.target || {}).map(([s, w]) => [cekSimbol(s), cekAngka(w, "Bobot " + s)])); b.aturan = aturan;
    } else if (aksi === "rencana") {
      const aset = Object.entries(d.aset || {}), bulan = d.bulan, cadangan = cekAngka(d.cadangan, "Cadangan kas", true);
      if (!Number.isInteger(bulan) || bulan < 1 || bulan > 60) throw new Salah("Lama rencana harus 1 sampai 60 bulan.");
      if (cadangan > 90) throw new Salah("Cadangan kas paling besar 90%.");
      if (aset.length > 20) throw new Salah("Paling banyak 20 aset dalam satu rencana.");
      b.rencana = {modal: cekAngka(d.modal, "Modal awal", true), setoran: cekAngka(d.setoran, "Setoran", true), bulan, min: cekAngka(d.min, "Pembelian minimal"), cadangan,
        aset: Object.fromEntries(aset.map(([s, w]) => [cekSimbol(s), cekAngka(w, "Bobot " + s)]))};
    } else if (aksi === "ulang" && mode === "simulasi") semua.simulasi = {...bukuSimulasi(), tren: b.tren || []}; // rapor uji ke depan tidak ikut terhapus
    else if (aksi === "tren-catat" && mode === "simulasi") catatTren(b, d.daftar);
    else throw new Salah("Aksi tidak dikenal.");
    await sumber.tulis(semua);
  }

  async function ubahKeuangan(aksi, d) {
    const semua = structuredClone(sumber.baca()), k = semua.keuangan;
    if (aksi === "catat") {
      if (!["masuk", "keluar", "awal"].includes(d.jenis)) throw new Salah("Jenis catatan tidak dikenal.");
      k.catatan.push({id: ++k.id, tanggal: cekTanggal(d.tanggal), jenis: d.jenis, jumlah: cekAngka(d.jumlah, "Jumlah"), kategori: d.jenis === "awal" ? "Saldo awal" : cekTeks(d.kategori, 40) || "Lainnya", catatan: cekTeks(d.catatan)});
    } else if (aksi === "hapus") k.catatan = k.catatan.filter(c => c.id !== d.id);
    else if (aksi === "anggaran") {
      const kat = cekTeks(d.kategori, 40), n = cekAngka(d.jumlah, "Anggaran", true);
      if (!kat) throw new Salah("Pilih kategori.");
      delete k.anggaran[kat]; if (n) k.anggaran[kat] = n;
    } else throw new Salah("Aksi tidak dikenal.");
    await sumber.tulis(semua);
  }

  async function jalankan(alamat, data) {
    const u = new URL(alamat, "http://x"), p = Object.fromEntries(u.searchParams), [, , bagian, aksi] = u.pathname.split("/"), mode = p.mode || "asli";
    if (data) {
      if (bagian === "keuangan") await ubahKeuangan(aksi, data);
      else if (bagian === "asli" || bagian === "simulasi") await ubah(bagian, aksi, data);
      else throw new Salah("Alamat tidak dikenal.");
      return {ok: true};
    }
    if (mode !== "asli" && mode !== "simulasi") throw new Salah("Mode tidak dikenal.");
    if (bagian === "dashboard") return dashboard(mode);
    if (bagian === "keuangan") return keuangan();
    if (bagian === "tren") return sumber.baca().simulasi.tren || [];
    if (bagian === "rapor") return sumber.rapor();
    if (bagian === "prioritas") {
      const q = await sumber.harga(), kurs = q[KURS]?.harga;
      return (await sumber.ringkas()).filter(x => q[x.simbol]).map(x => ({...x, nama: q[x.simbol].nama, harga: q[x.simbol].harga, mata_uang: q[x.simbol].mata_uang, harga_rp: q[x.simbol].harga * (q[x.simbol].mata_uang === "USD" ? kurs : 1)}));
    }
    if (bagian === "riwayat") { const s = cekSimbol(p.simbol); kutip(await sumber.harga(), s); return sumber.riwayat(s); }
    if (bagian === "grafik") return grafik(cekSimbol(p.simbol), p.rentang);
    if (bagian === "rutin") return rutin(cekSimbol(p.simbol, p.pasar), +p.setoran, +p.tahun);
    if (bagian === "berita") {
      const b = sumber.baca()[mode], n = await sumber.berita(), daftar = [...new Set([...Object.keys(hitung(b.transaksi).posisi), ...b.pantau])];
      return {berita: [...new Map(daftar.flatMap(s => n[s] || []).map(x => [x.link, x])).values()].sort((x, y) => y.waktu - x.waktu), gagal: []};
    }
    throw new Salah("Alamat tidak dikenal.");
  }
  /* satu per satu: dua perubahan bersamaan tidak boleh saling menimpa */
  return (alamat, data) => { const hasil = antre.then(() => jalankan(alamat, data)); antre = hasil.catch(() => {}); return hasil; };
}
if (typeof module !== "undefined") module.exports = {buatMesin, isiBaru, Salah, hitungRutin};

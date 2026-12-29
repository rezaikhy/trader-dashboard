"use strict";
/* Data dienkripsi AES-256-GCM. Kunci diturunkan dari kata sandi (PBKDF2) dan hanya ada di memori halaman ini. */
const LACI = "trader_dashboard_terkunci", PUTARAN = 600000, DIAM = 15 * 60e3;
const b64 = u => { let s = ""; for (const x of new Uint8Array(u)) s += String.fromCharCode(x); return btoa(s); };
const dariB64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
const sandiSalah = () => new Salah("Kata sandi salah, atau datanya rusak.");

async function buatKunci(sandi, garam, putaran) {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(sandi.normalize("NFC")), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({name: "PBKDF2", hash: "SHA-256", salt: garam, iterations: putaran}, k, {name: "AES-GCM", length: 256}, false, ["encrypt", "decrypt"]);
}
async function bungkus(kunci, garam, putaran, isi) {
  const iv = crypto.getRandomValues(new Uint8Array(12)); // baru setiap kali simpan
  return JSON.stringify({format: "trader-dashboard-1", putaran, garam: b64(garam), iv: b64(iv), isi: b64(await crypto.subtle.encrypt({name: "AES-GCM", iv}, kunci, new TextEncoder().encode(JSON.stringify(isi))))});
}
function bacaBungkus(teks) {
  let b; try { b = JSON.parse(teks); } catch { b = null; }
  if (b?.format !== "trader-dashboard-1" || !(b.putaran >= 1e5 && b.putaran <= 5e6) || [b.garam, b.iv, b.isi].some(x => typeof x !== "string")) throw new Salah("Ini bukan file cadangan dashboard, atau filenya rusak.");
  return b;
}
async function bukaBungkus(teks, sandi) {
  const b = bacaBungkus(teks), garam = dariB64(b.garam), kunci = await buatKunci(sandi, garam, b.putaran);
  let isi;
  try { isi = JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name: "AES-GCM", iv: dariB64(b.iv)}, kunci, dariB64(b.isi)))); } catch { throw sandiSalah(); }
  if (!isi?.asli?.transaksi || !isi?.simulasi?.transaksi || !isi?.keuangan?.catatan) throw sandiSalah();
  return {isi, kunci, garam, putaran: b.putaran};
}

window.MESIN = (() => {
  let buka = null, mentah = null, tunda = {}, mulai = null, cadangan = null;
  const $ = s => document.querySelector(s);
  async function ambil(nama, detik) {
    const t = tunda[nama];
    if (t && Date.now() - t.jam < detik * 1e3) return t.isi;
    try {
      const r = await fetch(nama, {cache: "no-cache"});
      if (!r.ok) throw 0;
      return (tunda[nama] = {jam: Date.now(), isi: await r.json()}).isi;
    } catch { if (t) return t.isi; throw new Salah("Harga belum bisa diambil. Periksa internet Anda."); }
  }
  const mesin = buatMesin({
    baca: () => buka.isi,
    async tulis(isi) {
      const teks = await bungkus(buka.kunci, buka.garam, buka.putaran, isi);
      if (localStorage.getItem(LACI) !== mentah) throw new Salah("Data sudah diubah di tab lain. Muat ulang halaman ini dulu.");
      try { localStorage.setItem(LACI, teks); } catch { throw new Salah("Penyimpanan browser penuh atau dimatikan. Perubahan tidak tersimpan."); }
      mentah = teks; buka.isi = isi;
    },
    harga: async () => (await ambil("harga.json", 50)).harga,
    riwayat: s => ambil("riwayat/" + encodeURIComponent(s.replace("^", "_")) + ".json", 600),
    berita: () => ambil("berita.json", 600),
    rapor: () => ambil("rapor.json", 3600),
    ringkas: () => ambil("ringkas.json", 600)
  });

  function layar() {
    const ada = localStorage.getItem(LACI), baru = !ada && !cadangan;
    $("#g-judul").textContent = cadangan ? "Pulihkan dari file cadangan" : baru ? "Buat kata sandi" : "Buka dashboard";
    $("#g-ket").textContent = cadangan ? "Masukkan kata sandi yang dipakai saat cadangan ini dibuat." + (ada ? " Data di browser ini akan diganti isi cadangan." : "")
      : baru ? "Data Anda dienkripsi dan hanya tersimpan di browser ini. Kata sandi tidak dikirim ke mana pun dan tidak bisa dipulihkan. Kalau lupa, data tidak bisa dibuka lagi."
      : "Masukkan kata sandi untuk membuka data di browser ini.";
    $("#g-ulang").hidden = $("#g-ulang input").disabled = !baru;
    $("#g-sandi").autocomplete = baru ? "new-password" : "current-password";
    $("#g-tombol").textContent = cadangan ? "Pulihkan" : baru ? "Buat dan buka" : "Buka";
    $("#g-batal").hidden = !cadangan; $("#g-hapus").hidden = !ada || !!cadangan; $("#g-salah").textContent = ""; $("#g-sandi").value = $("#g-ulang input").value = ""; $("#g-sandi").focus();
  }
  async function kirim(e) {
    e.preventDefault();
    const sandi = $("#g-sandi").value, ada = localStorage.getItem(LACI), tombol = $("#g-tombol");
    $("#g-salah").textContent = ""; tombol.disabled = true;
    try {
      if (cadangan) {
        const b = await bukaBungkus(cadangan, sandi);
        if (ada && !confirm("Ganti semua data di browser ini dengan isi file cadangan?")) return;
        localStorage.setItem(LACI, cadangan); mentah = cadangan; buka = b;
      } else if (ada) { buka = await bukaBungkus(ada, sandi); mentah = ada; }
      else {
        if (sandi.length < 10) throw new Salah("Pakai minimal 10 karakter. Beberapa kata acak lebih kuat dan mudah diingat.");
        if (sandi !== $("#g-ulang input").value) throw new Salah("Kedua kata sandi belum sama.");
        const garam = crypto.getRandomValues(new Uint8Array(16)), kunci = await buatKunci(sandi, garam, PUTARAN), isi = isiBaru(), teks = await bungkus(kunci, garam, PUTARAN, isi);
        localStorage.setItem(LACI, teks); mentah = teks; buka = {isi, kunci, garam, putaran: PUTARAN};
      }
      navigator.storage?.persist?.();
      $("#g-sandi").value = $("#g-ulang input").value = "";
      $("#gembok").hidden = true; document.body.classList.remove("terkunci"); jagaDiam(); mulai();
    } catch (x) { $("#g-salah").textContent = x instanceof Salah ? x.message : "Browser ini tidak mendukung penyimpanan terenkripsi: " + x.message; }
    finally { tombol.disabled = false; }
  }
  const kunci = () => location.reload(); // memuat ulang menghapus kunci dan data dari memori
  function jagaDiam() {
    let akhir = Date.now();
    for (const n of ["pointerdown", "keydown"]) addEventListener(n, () => { if (Date.now() - akhir > DIAM) kunci(); akhir = Date.now(); }, true);
    setInterval(() => Date.now() - akhir > DIAM && kunci(), 20e3);
    document.addEventListener("visibilitychange", () => !document.hidden && Date.now() - akhir > DIAM && kunci());
  }
  function unduh() {
    const u = URL.createObjectURL(new Blob([mentah], {type: "application/json"})), a = document.createElement("a");
    a.href = u; a.download = `cadangan-dashboard-${hariKini()}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(u), 1e4);
  }
  return {
    api: (alamat, data) => mesin(alamat, data),
    waktuHarga: () => tunda["harga.json"]?.isi.waktu,
    siap(f) {
      mulai = f;
      if (top !== self) { document.body.replaceChildren("Buka halaman ini langsung, bukan di dalam situs lain."); return; }
      $("#f-gembok").onsubmit = kirim; $("#g-batal").onclick = () => { cadangan = null; $("#g-file").value = ""; layar(); };
      $("#g-file").onchange = async e => { const f = e.target.files[0]; if (!f) return; const t = await f.text(); try { bacaBungkus(t); cadangan = t; layar(); } catch (x) { cadangan = null; layar(); $("#g-salah").textContent = x.message; } };
      $("#g-hapus").onclick = () => { if (confirm("Hapus SEMUA data dashboard di browser ini? Ini tidak bisa dibatalkan, kecuali Anda punya file cadangan dan kata sandinya.")) { localStorage.removeItem(LACI); layar(); } };
      $("#b-unduh").onclick = unduh; $("#b-kunci").onclick = kunci; layar();
    }
  };
})();

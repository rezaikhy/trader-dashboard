# Dashboard Trader & Keuangan

Catatan trading, investasi, keuangan pribadi, dan mode simulasi. Situs: https://rezaikhy.github.io/trader-dashboard/

- **Data pengguna tidak ada di repo ini dan tidak dikirim ke mana pun.** Data dienkripsi AES-256-GCM dengan kata sandi pengguna dan disimpan di browser.
- Harga (Yahoo Finance) dan judul berita (Google News) diambil berkala oleh GitHub Actions untuk daftar umum di `situs/daftar.txt`. Harga bisa tertunda.
- Versi laptop: `python app.py`, hanya pustaka standar Python.
- Uji: `python test_app.py` dan `python uji_sama.py`.

Aplikasi ini mencatat dan menghitung. Bukan nasihat investasi, dan tidak mengirim order. `rebalance.py` dari [trader-skill](https://github.com/Jakeschincariol/trader-skill) (MIT).

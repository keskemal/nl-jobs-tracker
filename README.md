# Hollanda akademik ilan takibi (GitHub Actions)

Her sabah 08:00'de (Istanbul) AcademicTransfer'da lecturer / assistant professor / universitair docent
ilanlarini tarar, sadece yenileri e-posta ile gonderir.

## Kurulum (yaklasik 10 dakika)

1. **GitHub'da yeni bir repo ac** (Private onerilir). Bu klasordeki tum dosyalari yukle
   (`.github/workflows/daily.yml` yolu aynen korunmali).
2. **Apify token**: https://console.apify.com/settings/integrations adresinden kopyala.
3. **Gmail uygulama sifresi** (e-posta icin): Google Hesabi > Guvenlik > 2 adimli dogrulamayi ac >
   "Uygulama sifreleri" > yeni sifre olustur (16 haneli).
4. Repo > **Settings > Secrets and variables > Actions > Secrets** altina ekle:
   - `APIFY_TOKEN`
   - `SMTP_USER` (Gmail adresin)
   - `SMTP_PASS` (16 haneli uygulama sifresi)
   - `MAIL_TO` (ilanlarin gidecegi adres, ayni olabilir)
5. (Opsiyonel) **Variables** sekmesine:
   - `KEYWORDS` -> `assistant professor,lecturer,universitair docent`
   - `FIELD_FILTER` -> `economics,finance` (bos birakirsan tum alanlar)
6. **Actions** sekmesi > "Daily NL academic jobs" > **Run workflow** ile hemen bir kez calistir.
   Ilk calisma o an acik olan tum eslesen ilanlari gonderir; sonraki gunler sadece yeniler gelir.

## Notlar

- Gorulen ilanlar `seen_jobs.json` icinde tutulur; workflow bunu her gun repoya commit'ler.
- E-posta ayari yoksa ilanlar yine de calismanin **Summary** sayfasinda gorunur.
- Public repoda 60 gun hic aktivite olmazsa GitHub zamanlanmis workflow'lari durdurabilir; private repo
  kullanirsan bu olmaz, durdurulursa Actions sekmesinden tekrar acabilirsin.
- Apify ucretsiz planinin aylik kredisi sinirlidir. Kredi hizli bitiyorsa `KEYWORDS` listesini kisalt
  veya `MAX_RESULTS_PER_KEYWORD` degiskenini dusur.

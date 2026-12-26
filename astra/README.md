# 🌌 Astra

Slash komutlu, PixRouter destekli, sadece unicode emoji kullanan Discord botu. Ana bottan (Lawliet) tamamen bağımsızdır: ayrı token, ayrı veritabanı, ayrı kod.

## Kurulum
1. Developer Portal'da **yeni bir uygulama/bot** oluştur → token'ı al.
   *Bot → Privileged Gateway Intents*: **Server Members** ve **Message Content** aç
   (kapatmak istersen `.env`'de `ASTRA_MEMBERS=0` / `ASTRA_MESSAGE_CONTENT=0`).
2. Davet: OAuth2 → URL Generator → scopes: `bot` + `applications.commands`. Yetkiler: Administrator ya da
   Manage Roles/Channels/Messages, Kick/Ban/Moderate Members, Send Messages, Embed Links, Add Reactions, Read Message History.
3. ```bash
   pip install -r requirements.txt
   cp .env.example .env     # ASTRA_TOKEN ve PIXAPI'yi doldur
   python bot.py
   ```
   Slash komutları global senkronlanır (ilk seferde ~1 saate kadar sürebilir). Hemen görmek için `.env`'de `ASTRA_DEV_GUILD` ver.

> Önemli: Astra'nın rolü, yönettiği rollerin/üyelerin rolünden **üstte** olmalı (otorol, seviye ödülü, moderasyon için).

## Komutlar
| Kategori | Komutlar |
|---|---|
| 🧠 AI | `/sor` `/cevir` `/ozetle` `/ilham` `/ara` (kaynaklı web arama) `/ciz` (görsel) `/arena` (iki modeli karşılaştır) `/model liste·sec·sifirla` `/premium` `/ai-sifirla` · `@Astra` ile sohbet · `/ai-ayar kanal·kapat·kisilik·model·durum` |
| 🛡️ Moderasyon | `/at` `/yasakla` `/yasak-kaldir` `/sustur` `/susturma-kaldir` `/uyar` `/uyarilar` `/uyari-sil` `/temizle` `/snipe` `/yavas-mod` `/kilitle` `/kilit-ac` |
| 🔒 Guard | `/guard panel` (flood, link, davet, kelime, caps, toplu etiket) `flood-ayar` `kelime-ekle·sil` `link-izin` `muaf-rol·kanal` `toplu-yasak` `toplu-at` `yedek-al` `yedek-yukle` · `/log-panel` · `/komut kapat·ac·liste` |
| 🌠 Seviye (canvas) | `/profil` `/seviye` `/siralama` `/seviye-duyuru` `/seviye-odul` · seviye atlayınca otomatik kart |
| 🎨 Görünüm | `/arkaplan yukle·tema·animasyon·sifirla·onizle` · `/sunucu-gorunum yukle·tema·sifirla·onizle` |
| 🪙 Yıldız Tozu | `/gunluk` `/bakiye` (cüzdan kartı) `/gonder` `/yazitura` `/piyango al·durum` `/zenginler` `/oy` |
| 🪐 Topluluk | `/cekilis baslat·bitir·yeniden-cek` `/dogumgunu` `/sayisay` `/afk` `/satranc meydan-oku·hamle·tahta·teslim` |
| 📝 Kayıt | `/kayit` `/kayit-top` `/kayit-ayar roller·kanal·etiket` |
| 🔭 Araçlar | `/anket` `/hatirlat` `/hatirlatmalar` `/avatar` `/kullanici` `/sunucu` `/zar` `/8top` `/sec` |
| 🛰️ Kurulum | `/kurulum karsilama·otorol·log·durum` |
| 👑 Sahip | `/yonetici bilgi·premium-ver·premium-al·toz·model-ekle·model-sil·model-liste·pix-test·bot-yasak·sunucudan-cik·duyuru` |

## Canvas kartları ve özel görünüm
Profil, seviye atlama, sıralama, cüzdan, karşılama ve satranç tahtası Pillow ile çizilen görsellerdir (yazı tipi `assets/fonts` içinde, ek kurulum gerekmez).
* **Temalar:** Gece Mavisi, Nebula, Aurora, Gün Batımı, Okyanus (`/arkaplan tema`).
* **Özel arka plan:** `/arkaplan yukle` ile png/jpg/webp. **GIF** yüklemek ve parıldayan yıldız animasyonu (`/arkaplan animasyon`) **Premium**'a özeldir; kartlar o zaman GIF olarak gelir. Premium biterse saklı GIF'in ilk karesi kullanılır.
* **Sunucu görünümü:** yönetici `/sunucu-gorunum yukle` ile seviye atlama, sıralama ve karşılama kartlarının arka planını (GIF dahil) ayarlar. Öncelik: kişinin kendi görünümü > sunucu > varsayılan.
* Yüklenen resimler doğrulanır, 1000×400'e kırpılıp `data/arkaplan/` içinde saklanır (en fazla 8 MB yükleme, GIF'ler 40 kareye ve ~6,5 MB'a indirilir).
* Kart çizilemezse ya da kanalda dosya gönderme izni yoksa bot düz embed'e geri düşer.

## Premium, Pro+ ve Yıldız Tozu
* **Yıldız Tozu (✨)** Astra'nın parasıdır: `/gunluk`, oyunlar, piyango, sayı sayma, doğum günü ve oy ile kazanılır.
* **Model kataloğu:** sahip `/yonetici model-ekle` ile model ekler. `pro=True` olan **Pro+** modeller, Premium olmayanlara istek başına
  belirlenen Yıldız Tozu'na mal olur; Premium'a ücretsizdir. Katalog boşsa PixRouter'ın tüm modelleri ücretsiz listelenir.
* **Premium:** sahip `/yonetici premium-ver` ile gün ekler. Premium: Pro+ ücretsiz, günlük AI hakkı ×4, `/ciz` ücretsiz.
* `/ciz` Premium olmayanlara `ASTRA_CIZIM_UCRET` (varsayılan 150 ✨). Hata olursa ücret iade edilir.
* **Sahip yetkisi:** `ASTRA_OWNER_IDS`'e kendi kimliğini yaz (boşsa uygulamanın sahibi otomatik sahip sayılır).

## Notlar
* Arayüz metinleri Türkçe; AI, kullanıcının yazdığı dilde cevap verir.
* Satranç kendi motoruyla çalışır (ek kütüphane yok). Devam eden oyunlar bot yeniden başlayınca kaybolur.
* `/guard yedek-yukle` sadece sunucu sahibi içindir ve yalnızca **eksik** rol/kanalları oluşturur; hiçbir şeyi silmez.
* `/oy` için `ASTRA_OY_URL` ve (ödül doğrulaması için) `TOPGG_TOKEN` gerekir; yoksa komut "kapalı" der.

## AI notları
* Anahtar: `PIXAPI` (ana botla aynı değişken adı). Adres: `https://pixrouter.com/v1` (OpenAI uyumlu `/chat/completions`).
* Model seçimi `/ai-ayar model` ile sunucu bazında; öneriler PixRouter'ın canlı model listesinden gelir.
* Günlük sınır `ASTRA_GUNLUK_LIMIT`; hata olursa hak iade edilir. Yanıtlar `@everyone`/rol etiketleyemez.
* Sohbet kanalında mesajın başına `//` ya da `.` koyarsan Astra görmezden gelir.

## Test
`python -m unittest discover -s tests` (veritabanı, süre ayrıştırma, PixRouter yanıt çözümleme, satranç motoru).

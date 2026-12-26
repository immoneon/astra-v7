# 🌌 Astra v7

<p align="center">
  <strong>Modern, çok özellikli ve yapay zekâ destekli Discord botu.</strong>
  <br>
  Topluluk yönetimi, moderasyon, ekonomi, eğlence ve yapay zekâ tek bir çatı altında.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v7-blueviolet?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Python-3.x-blue?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Discord.py-2.x-5865F2?style=for-the-badge&logo=discord&logoColor=white" />
  <img src="https://img.shields.io/badge/AI-PixRouter-black?style=for-the-badge" />
  <img src="https://img.shields.io/badge/License-Not%20Specified-lightgrey?style=for-the-badge" />
</p>

---

## ✨ Astra Hakkında

**Astra**, Discord sunucuları için geliştirilmiş, kapsamlı özelliklere sahip çok amaçlı bir Discord botudur.

Yapay zekâ entegrasyonundan gelişmiş moderasyon sistemine, ekonomi mekaniklerinden görsel profil kartlarına kadar birçok farklı özelliği tek bir bot içerisinde birleştirir.

Bu depoda, Astra'nın daha önce paylaşılmış olan **v7 sürümü** bulunmaktadır.

Projenin geliştirilmesi devam etmiş ve güncel sürüm **v9.8.8** seviyesine ulaşmıştır. Ancak bu depoda, geçmişteki sürümün kaynak kodlarını açık şekilde paylaşmak istedim.

> 🚀 Bu proje, Astra'nın gelişim sürecindeki eski sürümlerinden birini temsil etmektedir. Güncel sürümle birebir aynı özelliklere sahip olmayabilir.

## 🚀 Özellikler

Astra, farklı ihtiyaçlara yönelik modüler bir yapıda geliştirilmiştir.

### 🧠 Yapay Zekâ
- PixRouter API entegrasyonu.
- Birden fazla AI modeli arasında seçim yapabilme.
- Yapay zekâ ile sohbet edebilme.
- Metin çevirisi ve özetleme.
- İnternet üzerinden kaynaklı arama.
- Yapay zekâ destekli görsel üretimi.
- İki farklı modeli karşılaştırabilme (AI Arena).
- Sunucu bazlı AI yapılandırması.
- Günlük kullanım limitleri.
- Premium ve Pro+ model desteği.

### 🛡️ Moderasyon ve Güvenlik
- Kullanıcı atma ve yasaklama.
- Susturma ve susturma kaldırma.
- Toplu mesaj temizleme.
- Kullanıcı uyarı sistemi.
- Mesaj yakalama (Snipe).
- Yavaş mod yönetimi.
- Kanal kilitleme ve kilit açma.
- Flood koruması.
- Link ve davet kontrolü.
- Yasaklı kelime filtreleme.
- Caps ve toplu etiket koruması.
- Sunucu yedekleme ve geri yükleme.
- Moderasyon kayıt sistemi.

### 🌠 Seviye Sistemi
- Mesaj tabanlı XP sistemi.
- Otomatik seviye yükseltme.
- Kullanıcı profil kartları.
- Sunucu seviye sıralaması.
- Özelleştirilebilir seviye ödülleri.
- Seviye atlama duyuruları.
- Görsel tabanlı profil kartları.

### 🎨 Görsel Özelleştirme
- Kişisel profil arka planları.
- Sunucuya özel görsel temalar.
- Birden fazla hazır tema.
- Özel PNG, JPG ve WEBP arka planları.
- Premium GIF arka plan desteği.
- Animasyonlu yıldız efektleri.
- Özelleştirilebilir karşılama ve seviye kartları.

### 🪙 Ekonomi Sistemi
Astra'nın kendine ait bir sanal para birimi bulunmaktadır:

**Yıldız Tozu (✨)**

- Günlük ödül sistemi.
- Kullanıcı bakiyeleri.
- Kullanıcılar arası para transferi.
- Yazı-tura oyunu.
- Piyango sistemi.
- Zenginler sıralaması.
- Oylama ödülleri.
- Oyun ve etkinliklerden kazanç.

### 🪐 Topluluk ve Eğlence
- Çekiliş sistemi.
- Doğum günü sistemi.
- AFK sistemi.
- Sayı sayma etkinliği.
- Satranç sistemi.
- Kullanıcı avatarı ve profil bilgileri.
- Zar ve rastgele seçim araçları.
- 8Ball sistemi.
- Anket sistemi.
- Hatırlatıcı sistemi.

### 📝 Kayıt Sistemi
- Özelleştirilebilir kayıt sistemi.
- Kayıt rolleri.
- Kayıt kanalı yapılandırması.
- Kullanıcı etiketleri.
- Kayıt istatistikleri ve sıralaması.

### 👑 Yönetim Sistemi
- Sunucu yapılandırması.
- Karşılama sistemi.
- Otomatik rol sistemi.
- Log kanalı yapılandırması.
- Komutları sunucu bazında açma ve kapatma.
- Premium yönetimi.
- AI model kataloğu yönetimi.
- Kullanıcı ve sunucu erişim kontrolleri.

---

## 🛠️ Kullanılan Teknolojiler

| Teknoloji | Kullanım amacı |
|---|---|
| Python | Ana programlama dili |
| discord.py | Discord API entegrasyonu |
| SQLite | Veritabanı yönetimi |
| aiohttp | Asenkron HTTP istekleri |
| Pillow | Görsel ve kart oluşturma |
| PixRouter | Yapay zekâ entegrasyonu |
| python-dotenv | Ortam değişkenleri |

## 📦 Kurulum

### Gereksinimler

- Python 3.x
- Discord Bot Token
- PixRouter API Key (AI özellikleri için)
- Gerekli Python paketleri

### 1. Depoyu klonla

```bash
git clone https://github.com/KULLANICI_ADIN/astra-v7.git
cd astra-v7/astra
```

### 2. Gerekli paketleri yükle

```bash
pip install -r requirements.txt
```

### 3. Ortam değişkenlerini yapılandır

`.env.example` dosyasını `.env` olarak kopyala.

```bash
cp .env.example .env
```

Ardından gerekli bilgileri doldur:

```env
ASTRA_TOKEN=DISCORD_BOT_TOKEN
PIXAPI=PIXROUTER_API_KEY

ASTRA_MODEL=openai/gpt-4o-mini
ASTRA_GUNLUK_LIMIT=60

ASTRA_MESSAGE_CONTENT=1
ASTRA_MEMBERS=1
```

### 4. Discord Developer Portal

Botunun Discord Developer Portal ayarlarından aşağıdaki Privileged Gateway Intents seçeneklerini etkinleştir:

- Server Members Intent
- Message Content Intent

### 5. Botu başlat

```bash
python bot.py
```

Astra artık hazır!

---

## ⚙️ Yapılandırma

Astra, yapılandırma işlemlerini `.env` dosyası üzerinden gerçekleştirir.

| Değişken | Açıklama |
|---|---|
| `ASTRA_TOKEN` | Discord bot tokeni |
| `PIXAPI` | PixRouter API anahtarı |
| `PIXROUTER_BASE_URL` | PixRouter API adresi |
| `ASTRA_MODEL` | Varsayılan AI modeli |
| `ASTRA_GUNLUK_LIMIT` | Günlük AI kullanım limiti |
| `ASTRA_OWNER_IDS` | Bot sahiplerinin Discord ID'leri |
| `ASTRA_DEV_GUILD` | Geliştirme sunucusu ID'si |
| `ASTRA_MESSAGE_CONTENT` | Mesaj içeriği izni |
| `ASTRA_MEMBERS` | Sunucu üyeleri izni |
| `ASTRA_DB` | Veritabanı dosya yolu |
| `ASTRA_CIZIM_MODEL` | Görsel üretim modeli |
| `ASTRA_CIZIM_UCRET` | Görsel üretim ücreti |
| `ASTRA_PREMIUM_CARPAN` | Premium AI limit çarpanı |

## 💎 Premium Sistemi

Astra'da ücretsiz kullanımın yanında Premium ve Pro+ model sistemi de bulunmaktadır.

**Premium avantajları:**
- Pro+ AI modellerini ücretsiz kullanabilme.
- Günlük AI kullanım limitinin artırılması.
- Görsel üretim komutunu ücretsiz kullanabilme.
- Premium GIF arka plan ve animasyon özellikleri.

**Pro+ Model Sistemi:**

Bot sahibi tarafından tanımlanan Pro+ modeller, Premium üyeliği bulunmayan kullanıcılardan belirlenen miktarda Yıldız Tozu harcar.

Premium kullanıcılar bu modelleri ücretsiz kullanabilir.

## 🧩 Proje Yapısı

```text
astra/
│
├── bot.py
├── config.py
├── requirements.txt
├── .env.example
│
├── cogs/
│   ├── genel.py
│   ├── yapayzeka.py
│   ├── moderasyon.py
│   ├── guard.py
│   ├── seviye.py
│   ├── ekonomi.py
│   ├── satranc.py
│   ├── gorsel.py
│   ├── gorunum.py
│   ├── kayit.py
│   ├── cekilis.py
│   ├── arena.py
│   ├── sosyal.py
│   ├── sunucu.py
│   ├── yonetici.py
│   └── ...
│
├── core/
│   ├── db.py
│   ├── pix.py
│   ├── satranc.py
│   ├── kartlar.py
│   ├── gorunum.py
│   ├── ui.py
│   └── utils.py
│
├── assets/
│   └── fonts/
│
├── data/
│
└── tests/
```

**Mimari hakkında:**
- `cogs/`: Botun modüler komut ve özellikleri.
- `core/`: Temel sistemler ve yardımcı bileşenler.
- `assets/`: Görsel kaynaklar ve yazı tipleri.
- `data/`: Veritabanı ve kullanıcı verileri.
- `tests/`: Otomatik testler.

## 🧪 Testler

Projenin testlerini çalıştırmak için:

```bash
python -m unittest discover -s tests
```

Test kapsamına veritabanı işlemleri, yardımcı fonksiyonlar, görsel kart sistemleri ve satranç motoru dahildir.

## 🔐 Güvenlik

- Bot tokeninizi ve API anahtarlarınızı asla herkese açık şekilde paylaşmayın.
- `.env` dosyanızı GitHub'a yüklemeyin.
- Botun rolünü, yönettiği rollerin üzerinde tutun.
- Gereksiz Discord yetkileri vermekten kaçının.
- Veritabanınızı düzenli olarak yedekleyin.

## 📌 Önemli Notlar

- Astra, ana bottan bağımsız çalışacak şekilde tasarlanmıştır.
- Kendi Discord tokenini ve veritabanını kullanır.
- Slash komutları Discord üzerinden senkronize edilir.
- İlk global komut senkronizasyonu zaman alabilir.
- Satranç sistemi kendi motorunu kullanır.
- Devam eden satranç oyunları bot yeniden başlatıldığında korunmaz.
- Bazı özellikler için harici API anahtarları gereklidir.

## 📜 Lisans

Bu depoda henüz bir açık kaynak lisansı belirtilmemiştir. Kullanım, değiştirme ve yeniden dağıtım izinleri için depo sahibinin belirlediği koşullar geçerlidir.

---

<p align="center">
  <strong>🌌 Astra v7</strong>
  <br>
  <sub>Bir Discord botundan çok daha fazlası.</sub>
  <br><br>
  Geliştirilirken emek verilen Astra projesine göz attığın için teşekkürler!
</p>

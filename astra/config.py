"""Astra yapılandırması — her şey ortam değişkenlerinden (.env) okunur."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv()


def _temiz(deger: str | None) -> str | None:
    if deger is None:
        return None
    deger = deger.strip().strip('"').strip("'").strip()
    return deger or None


def _bool(ad: str, varsayilan: bool) -> bool:
    v = _temiz(os.getenv(ad))
    if v is None:
        return varsayilan
    return v.lower() in {"1", "true", "yes", "on", "evet", "acik", "açık"}


def _int(ad: str, varsayilan: int) -> int:
    try:
        return int(_temiz(os.getenv(ad)) or varsayilan)
    except ValueError:
        return varsayilan


def _idler(ad: str) -> set[int]:
    sonuc: set[int] = set()
    for parca in (_temiz(os.getenv(ad)) or "").replace(";", ",").split(","):
        parca = parca.strip()
        if parca.isdigit():
            sonuc.add(int(parca))
    return sonuc


def _pix_anahtar(deger: str | None) -> str | None:
    deger = _temiz(deger)
    if deger and deger.lower().startswith("bearer "):
        deger = deger[7:].strip()
    return deger or None


def _taban_url(deger: str | None) -> str:
    deger = (_temiz(deger) or "https://pixrouter.com/v1").rstrip("/")
    for ek in ("/chat/completions", "/completions"):
        if deger.lower().endswith(ek):
            deger = deger[: -len(ek)].rstrip("/")
    return deger or "https://pixrouter.com/v1"


# --- Discord -----------------------------------------------------------------
# Ana botun token'ıyla karışmasın diye bilerek "TOKEN" değil ASTRA_TOKEN okunur.
TOKEN = _temiz(os.getenv("ASTRA_TOKEN")) or _temiz(os.getenv("DISCORD_TOKEN"))
OWNER_IDS = _idler("ASTRA_OWNER_IDS")
DEV_GUILD_ID = _int("ASTRA_DEV_GUILD", 0)       # doluysa komutlar sadece bu sunucuya anında yüklenir
SYNC_COMMANDS = _bool("ASTRA_SYNC", True)
INTENT_MESSAGE_CONTENT = _bool("ASTRA_MESSAGE_CONTENT", True)   # AI kanalı için gerekli
INTENT_MEMBERS = _bool("ASTRA_MEMBERS", True)                   # karşılama / otorol için gerekli

# --- PixRouter (AI) --------------------------------------------------------------
PIXAPI = _pix_anahtar(os.getenv("PIXAPI"))
PIXROUTER_BASE_URL = _taban_url(os.getenv("PIXROUTER_BASE_URL"))
AI_MODEL = _temiz(os.getenv("ASTRA_MODEL")) or "openai/gpt-4o-mini"
AI_GUNLUK_LIMIT = _int("ASTRA_GUNLUK_LIMIT", 60)   # kullanıcı başına günlük AI isteği (0 = sınırsız)
AI_ZAMAN_ASIMI = _int("ASTRA_AI_TIMEOUT", 90)

# --- Veri ----------------------------------------------------------------------
DB_PATH = _temiz(os.getenv("ASTRA_DB")) or str(BASE_DIR / "data" / "astra.db")

# --- Premium / ekonomi / ek özellikler ------------------------------------------------------
CIZIM_MODEL = _temiz(os.getenv("ASTRA_CIZIM_MODEL")) or "google/gemini-3.1-flash-image"
CIZIM_UCRET = _int("ASTRA_CIZIM_UCRET", 150)          # Yıldız Tozu; Premium'a ücretsiz
PREMIUM_LIMIT_CARPAN = _int("ASTRA_PREMIUM_CARPAN", 4)  # Premium günlük AI hakkı = limit × bu
ARAMA_URL = _temiz(os.getenv("SEARXNG_URL")) or "https://search.pixrouter.com/search"
TOPGG_TOKEN = _temiz(os.getenv("TOPGG_TOKEN"))         # /oy ödül doğrulaması için (isteğe bağlı)
OY_URL = _temiz(os.getenv("ASTRA_OY_URL"))             # örn. https://top.gg/bot/<id>/vote

KORUNAN_KOMUTLAR = {"komut", "yonetici", "yardim"}   # sunucuda kapatılamayan komutlar

"""Küçük, bağımsız yardımcılar (Discord'a bağımlı olmayanlar test edilebilir)."""
from __future__ import annotations

import re
import time

_BIRIMLER = {
    "s": 1, "sn": 1,
    "m": 60, "dk": 60,
    "h": 3600, "sa": 3600,
    "d": 86400, "g": 86400,
    "w": 604800, "hf": 604800,
}
_TOKEN = r"\d+\s*(?:sn|dk|sa|hf|s|m|h|d|g|w)"
_TAM_ESLESME = re.compile(rf"^\s*(?:{_TOKEN}\s*)+$", re.IGNORECASE)
_PARCA = re.compile(r"(\d+)\s*(sn|dk|sa|hf|s|m|h|d|g|w)", re.IGNORECASE)


def sure_ayristir(metin: str) -> int | None:
    """'1sa30dk', '2g', '45 sn', '1h 30m' → saniye. Geçersizse None."""
    if not metin or not _TAM_ESLESME.match(metin):
        return None
    toplam = 0
    for sayi, birim in _PARCA.findall(metin):
        toplam += int(sayi) * _BIRIMLER[birim.lower()]
    return toplam or None


def sure_yaz(saniye: int) -> str:
    """90 → '1 dk 30 sn'"""
    saniye = int(saniye)
    if saniye <= 0:
        return "0 sn"
    parcalar = []
    for ad, deger in (("g", 86400), ("sa", 3600), ("dk", 60), ("sn", 1)):
        if saniye >= deger:
            parcalar.append(f"{saniye // deger} {ad}")
            saniye %= deger
    return " ".join(parcalar[:3])


def kes(metin: str, limit: int) -> str:
    metin = metin or ""
    return metin if len(metin) <= limit else metin[: limit - 1].rstrip() + "…"


def parcala(metin: str, limit: int = 1900) -> list[str]:
    """Uzun metni satır/boşluk sınırlarından, limit'i aşmayacak parçalara böler."""
    metin = (metin or "").strip()
    if not metin:
        return []
    parcalar: list[str] = []
    while len(metin) > limit:
        kesim = metin.rfind("\n", 0, limit)
        if kesim < limit // 2:
            kesim = metin.rfind(" ", 0, limit)
        if kesim < limit // 2:
            kesim = limit
        parcalar.append(metin[:kesim].rstrip())
        metin = metin[kesim:].lstrip()
    if metin:
        parcalar.append(metin)
    return parcalar


def bugun_utc() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def sayi_yaz(n: int) -> str:
    """12345 → '12.345' (Türkçe binlik ayracı)"""
    return f"{int(n):,}".replace(",", ".")


def hiyerarsi_hatasi(guild, moderator, hedef) -> str | None:
    """Moderasyon için rol sıralaması kontrolü. Sorun yoksa None, varsa kullanıcıya gösterilecek metin."""
    if hedef.id == guild.owner_id:
        return "Sunucu sahibine bu işlem uygulanamaz."
    if hedef.id == moderator.id:
        return "Bu işlemi kendine uygulayamazsın."
    if guild.me is not None and hedef.id == guild.me.id:
        return "Bunu bana yapamazsın."
    if moderator.id != guild.owner_id and moderator.top_role <= hedef.top_role:
        return "Bu üyenin rolü seninkiyle aynı ya da senden yüksek."
    if guild.me is not None and guild.me.top_role <= hedef.top_role:
        return "Bu üyenin rolü benim rolümden yüksek ya da eşit; rolümü yukarı taşı."
    return None

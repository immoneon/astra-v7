"""Astra görsel dili: renkler, unicode emojiler ve embed yardımcıları.

Hiçbir özel (custom) emoji kullanılmaz — hepsi standart unicode, her sunucuda çalışır.
"""
from __future__ import annotations

import io

import discord


class Renk:
    """Lawliet renk standardı: hata kırmızı, tamamlanan işlem yeşil, ödül sarı, yardım/bilgi koyu gri."""
    ANA = 0x23272A
    BASARI = 0x2ECC71
    HATA = 0xE74C3C
    UYARI = 0xF1C40F
    BILGI = 0x23272A
    ODUL = 0xFFD400
    YARDIM = 0x23272A
    KICK = 0xE67E22


class E:
    """Unicode emoji sözlüğü."""
    ASTRA = "🌌"
    YILDIZ = "✨"
    YILDIZ2 = "⭐"
    KAYAN = "🌠"
    GEZEGEN = "🪐"
    AY = "🌙"
    ROKET = "🚀"
    UYDU = "🛰️"
    TELESKOP = "🔭"
    KOMET = "☄️"
    TAMAM = "✅"
    HATA = "❌"
    UYARI = "⚠️"
    BILGI = "💡"
    KILIT = "🔒"
    ACIK_KILIT = "🔓"
    SAAT = "⏳"
    ZIL = "🔔"
    KALKAN = "🛡️"
    CEKIC = "🔨"
    BOT = "🤖"
    BEYIN = "🧠"
    DEFTER = "📜"
    TAC = "👑"
    HEDIYE = "🎁"
    ZAR = "🎲"
    TOP8 = "🎱"
    ANKET = "📊"
    PARA = "🪙"
    KUL = "🧹"
    ISIN = "⚡"
    OK = "➤"
    KULLANICI = "👤"
    YETKILI = "🛡️"
    SEBEP = "💬"
    SURE = "⏳"
    BITIS = "⏰"
    KICK = "👢"
    MUTE = "🔇"
    KITAP = ("📕", "📗", "📘", "📙")
    MADALYA = ("🥇", "🥈", "🥉")
    RAKAMLAR = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣")


_IKON = {"ana": "", "basari": E.TAMAM, "hata": E.UYARI, "uyari": E.UYARI, "bilgi": "", "odul": ""}
_RENK = {"ana": Renk.ANA, "basari": Renk.BASARI, "hata": Renk.HATA, "uyari": Renk.UYARI,
         "bilgi": Renk.BILGI, "odul": Renk.ODUL}

FOOTER = ""   # Lawliet gibi: altbilgi ve saat yazısı yok


def embed(tur: str = "ana", baslik: str | None = None, aciklama: str | None = None, *, ikon: bool = True) -> discord.Embed:
    """Lawliet tarzı embed: sol renk şeridi + tek gövde. Başlık '## başlık' satırı olarak gövdeye girer."""
    ikon_s = f"{_IKON.get(tur, '')} " if ikon and _IKON.get(tur) else ""
    parcalar = []
    if baslik:
        parcalar.append(f"## {ikon_s}{baslik}")
    if aciklama:
        parcalar.append(aciklama if baslik else f"{ikon_s}{aciklama}")
    govde = "\n".join(parcalar)
    if len(govde) > 4096:
        govde = govde[:4093] + "..."
    return discord.Embed(description=govde or "\u200b", color=_RENK.get(tur, Renk.ANA))


def basari(aciklama: str, baslik: str | None = None) -> discord.Embed:
    """İşlem tamam → YEŞİL"""
    return embed("basari", baslik, aciklama)


def hata(aciklama: str, baslik: str | None = None) -> discord.Embed:
    """Hata / reddedilen işlem → KIRMIZI"""
    return embed("hata", baslik, aciklama)


def uyari(aciklama: str, baslik: str | None = None) -> discord.Embed:
    return embed("uyari", baslik, aciklama)


def bilgi(aciklama: str, baslik: str | None = None) -> discord.Embed:
    return embed("bilgi", baslik, aciklama, ikon=False)


def odul(aciklama: str, baslik: str | None = None) -> discord.Embed:
    """Ödül / kazanç / bonus → SARI"""
    return embed("odul", baslik, aciklama, ikon=False)


# --- Lawliet'in ceza çıktısı (mute / kick / ban / warn ve geri almalar) ----------------
CEZA_TURLERI = {
    "mute": (E.MUTE, Renk.UYARI, "Kullanıcı Susturuldu:"),
    "kick": (E.KICK, Renk.KICK, "Kullanıcı Atıldı:"),
    "ban": (E.CEKIC, Renk.HATA, "Kullanıcı Yasaklandı:"),
    "warn": (E.UYARI, Renk.UYARI, "Kullanıcı Uyarıldı:"),
    "botban": (E.CEKIC, Renk.HATA, "Kullanıcı Bottan Banlandı:"),
    "unmute": (E.TAMAM, Renk.BASARI, "Susturma Kaldırıldı:"),
    "unban": (E.TAMAM, Renk.BASARI, "Yasak Kaldırıldı:"),
    "unwarn": (E.TAMAM, Renk.BASARI, "Uyarı Kaldırıldı:"),
}
CEZA_NUMARALI = {"mute", "kick", "ban", "warn", "botban"}   # geri almalarda "Ceza #" yok


def ceza_embed(tur: str, hedef_id: int, yetkili_mention: str, sebep: str | None = None, saniye: int | None = None,
               ekstra: list[tuple[str, str, str]] | None = None, no: int | None = None, avatar_url: str | None = None) -> discord.Embed:
    """Satır düzeni birebir Lawliet'inki: '➤ 👤 **Kullanıcı:** ...'. ekstra: [(etiket, değer, emoji)]"""
    import time
    from core.utils import sure_yaz
    emoji, renk, baslik = CEZA_TURLERI[tur]
    satirlar = [
        f"## {emoji} {baslik}",
        f"{E.OK} {E.KULLANICI} **Kullanıcı:** <@{hedef_id}>",
        f"{E.OK} {E.YETKILI} **Yetkili:** {yetkili_mention}",
    ]
    if sebep:
        satirlar.append(f"{E.OK} {E.SEBEP} **Sebep:** {sebep}")
    for etiket, deger, emj in ekstra or []:
        satirlar.append(f"{E.OK} {emj} **{etiket}:** {deger}")
    if saniye:
        satirlar.append(f"{E.OK} {E.SURE} **Süre:** **{sure_yaz(saniye)}**")
        satirlar.append(f"{E.OK} {E.BITIS} **Bitiş:** <t:{int(time.time()) + int(saniye)}:R>")
    e = discord.Embed(description="\n".join(satirlar), color=renk)
    if avatar_url:
        e.set_thumbnail(url=avatar_url)
    if no and tur in CEZA_NUMARALI:
        e.set_footer(text=f"Ceza #{no}")
    return e


def kart_dosya(sonuc: tuple[bytes, str], ad: str = "astra") -> tuple[discord.File, str]:
    """kartlar.* çıktısı (bayt, 'png'|'gif') → (discord.File, ek_adı)"""
    veri, uzanti = sonuc
    dosya_adi = f"{ad}.{uzanti}"
    return discord.File(io.BytesIO(veri), filename=dosya_adi), dosya_adi


def ilerleme_cubugu(oran: float, uzunluk: int = 10) -> str:
    oran = max(0.0, min(1.0, oran))
    dolu = round(oran * uzunluk)
    return "▰" * dolu + "▱" * (uzunluk - dolu)


async def yanitla(interaction: discord.Interaction, *, embed: discord.Embed | None = None, icerik: str | None = None,
                  gizli: bool = False, view: discord.ui.View | None = None) -> None:
    """Etkileşime, cevap verilmiş/verilmemiş olmasına bakmadan yanıt verir."""
    kwargs: dict = {"ephemeral": gizli}
    if embed is not None:
        kwargs["embed"] = embed
    if icerik is not None:
        kwargs["content"] = icerik
    if view is not None:
        kwargs["view"] = view
    if interaction.response.is_done():
        await interaction.followup.send(**kwargs)
    else:
        await interaction.response.send_message(**kwargs)

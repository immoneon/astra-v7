"""Kart servisi: avatarları çeker, kullanıcı/sunucu tema ve arka planını çözer, kartları thread'de çizer."""
from __future__ import annotations

import asyncio
from pathlib import Path

import discord

from core import kartlar
from core.db import seviye_hesapla, seviye_xp

GIF_AVATAR_BOYUT = 256


class GorunumDeposu:
    def __init__(self, bot, dizin: Path):
        self.bot = bot
        self.dizin = dizin
        self.dizin.mkdir(parents=True, exist_ok=True)

    # -- depolama --------------------------------------------------------------------
    def _yol(self, tur: str, hid: int) -> list[Path]:
        return [self.dizin / f"{tur}_{hid}.{u}" for u in ("gif", "png")]

    def _kaydet_sync(self, tur: str, hid: int, veri: bytes, uzanti: str) -> None:
        for p in self._yol(tur, hid):
            p.unlink(missing_ok=True)
        (self.dizin / f"{tur}_{hid}.{uzanti}").write_bytes(veri)

    async def yukle(self, tur: str, hid: int, ham: bytes, gif_izin: bool) -> str:
        """Resmi doğrulayıp saklar. tur: 'u' (kullanıcı) | 'g' (sunucu). Döner: 'png' | 'gif'. Geçersizse ValueError."""
        veri, uzanti = await asyncio.to_thread(kartlar.arka_isle, ham, gif_izin)
        await asyncio.to_thread(self._kaydet_sync, tur, hid, veri, uzanti)
        return uzanti

    async def sifirla(self, tur: str, hid: int) -> bool:
        def fn():
            var = False
            for p in self._yol(tur, hid):
                if p.exists():
                    p.unlink()
                    var = True
            return var
        return await asyncio.to_thread(fn)

    def ozel_var(self, tur: str, hid: int) -> bool:
        return any(p.exists() for p in self._yol(tur, hid))

    # -- tema / animasyon ayarı ---------------------------------------------------------
    async def tema_adi(self, tur: str, hid: int) -> str | None:
        return await self.bot.db.kv_getir(f"tema:{tur}{hid}")

    async def tema_yaz(self, tur: str, hid: int, ad: str) -> None:
        await self.bot.db.kv_yaz(f"tema:{tur}{hid}", ad)

    async def animasyon_acik(self, uid: int) -> bool:
        return await self.bot.db.kv_getir(f"anim:u{uid}") == "1"

    async def animasyon_yaz(self, uid: int, acik: bool) -> None:
        await self.bot.db.kv_yaz(f"anim:u{uid}", "1" if acik else "0")

    # -- çözümleme ---------------------------------------------------------------------
    async def _ozel_kareler(self, tur: str, hid: int, gif_izin: bool):
        def fn():
            for p in self._yol(tur, hid):
                if p.exists():
                    return kartlar.dosyadan_kareler(p.read_bytes(), gif_izin)
            return None
        try:
            return await asyncio.to_thread(fn)
        except Exception:  # noqa: BLE001  (bozuk dosya → varsayılan görünüm)
            return None

    async def coz(self, uid: int | None, gid: int | None, premium: bool, W: int, H: int):
        """Öncelik: kullanıcının özeti (özel arka plan / tema / animasyon) > sunucu > varsayılan.
        Döner: (tema_dict, arka_kareleri | None). Çağıran, kare listesini kartlar.* fonksiyonuna verir."""
        for tur, hid in (("u", uid), ("g", gid)):
            if not hid:
                continue
            kareler = await self._ozel_kareler(tur, hid, premium)
            tema_ad = await self.tema_adi(tur, hid)
            tema = kartlar.tema_al(tema_ad)
            if kareler:
                return tema, kartlar.OzelArka(kartlar.kareleri_boyutla(kareler, W, H))
            if tur == "u" and premium and await self.animasyon_acik(hid):
                return tema, kartlar.varsayilan_arka(W, H, tema, tohum=hid % 1000, animasyon=True)
            if tema_ad:
                return tema, None
        return kartlar.tema_al(None), None

    # -- avatar ------------------------------------------------------------------------
    @staticmethod
    async def avatar(uye, boy: int = 256) -> bytes | None:
        try:
            return await uye.display_avatar.replace(size=boy, format="png", static_format="png").read()
        except (discord.HTTPException, AttributeError):
            return None

    # -- kart üreticileri (her biri (bayt, uzantı) döner) -----------------------------------
    async def profil(self, uye: discord.Member):
        db = self.bot.db
        xp, sira = await db.xp_getir(uye.guild.id, uye.id)
        sv = seviye_hesapla(xp)
        alt, ust = seviye_xp(sv), seviye_xp(sv + 1)
        cuzdan = await db.cuzdan(uye.id)
        premium = await self.bot.premium_mi(uye.id)
        tema, arka = await self.coz(uye.id, uye.guild.id, premium, 900, 320)
        av = await self.avatar(uye)
        return await asyncio.to_thread(kartlar.profil_karti, uye.display_name, av, sv, xp - alt, ust - alt, sira,
                                       cuzdan["toz"], cuzdan["seri"], premium, tema, arka)

    async def levelup(self, uye: discord.Member, eski: int, yeni: int):
        premium = await self.bot.premium_mi(uye.id)
        tema, arka = await self.coz(uye.id, uye.guild.id, premium, 900, 280)
        av = await self.avatar(uye)
        return await asyncio.to_thread(kartlar.levelup_karti, uye.display_name, av, eski, yeni, uye.guild.name, tema, arka)

    async def siralama(self, guild: discord.Guild, satirlar: list[tuple[int, int]]):
        gerekli = []
        for uid, xp in satirlar:
            uye = guild.get_member(uid)
            gerekli.append((uid, xp, uye))
        avatarlar = await asyncio.gather(*(self.avatar(u, 64) if u else asyncio.sleep(0, None) for _, _, u in gerekli))
        liste = [{"isim": (u.display_name if u else f"Ayrılmış üye"), "avatar": av, "seviye": seviye_hesapla(xp), "xp": xp}
                 for (uid, xp, u), av in zip(gerekli, avatarlar)]
        tema, arka = await self.coz(None, guild.id, False, 900, 120 + 66 * len(liste) + 24)
        return await asyncio.to_thread(kartlar.siralama_karti, guild.name, liste, tema, arka)

    async def cuzdan(self, uye, gid: int | None):
        c = await self.bot.db.cuzdan(uye.id)
        premium = await self.bot.premium_mi(uye.id)
        sira = 0
        for i, (uid, _) in enumerate(await self.bot.db.zenginler(1000)):
            if uid == uye.id:
                sira = i + 1
                break
        tema, arka = await self.coz(uye.id, gid, premium, 900, 280)
        av = await self.avatar(uye)
        return await asyncio.to_thread(kartlar.cuzdan_karti, uye.display_name, av, c["toz"], c["seri"], sira, premium, tema, arka)

    async def karsilama(self, uye: discord.Member, mesaj: str | None):
        tema, arka = await self.coz(None, uye.guild.id, False, 1000, 380)
        av = await self.avatar(uye)
        return await asyncio.to_thread(kartlar.karsilama_karti, uye.display_name, av, uye.guild.name,
                                       uye.guild.member_count or 0, mesaj, tema, arka)

    async def satranc(self, tahta: list, son, cevir: bool, sah_kare, beyaz_ad: str, siyah_ad: str, sira_beyaz: bool, bitti: bool):
        return await asyncio.to_thread(kartlar.satranc_karti, tahta, son, cevir, sah_kare, beyaz_ad, siyah_ad,
                                       sira_beyaz, bitti, kartlar.tema_al(None))

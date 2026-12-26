"""👑 Modeller, Premium durumu ve sunucuda komut kapatma."""
from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

import config
from core import ui
from core.utils import kes, sure_yaz

E = ui.E


class Modeller(commands.Cog, name="Modeller"):
    def __init__(self, bot):
        self.bot = bot

    model = app_commands.Group(name="model", description="AI modellerini gör ve kendi modelini seç.")

    async def _oneri(self, interaction: discord.Interaction, aranan: str):
        aranan = aranan.lower()
        cikti = []
        for m in await self.bot.model_secenekleri():
            if aranan in m["model_id"].lower() or aranan in m["ad"].lower():
                cikti.append(app_commands.Choice(name=f"{'👑 ' if m['pro'] else ''}{m['ad']}"[:100], value=m["model_id"][:100]))
        return cikti[:25]

    @model.command(name="liste", description="Kullanılabilir modelleri listele.")
    async def liste(self, interaction: discord.Interaction):
        secenekler = await self.bot.model_secenekleri()
        if not secenekler:
            await ui.yanitla(interaction, embed=ui.uyari("Model listesi şu an alınamadı. Varsayılan: " + f"`{config.AI_MODEL}`"), gizli=True)
            return
        serbest = [f"• {m['ad']}" for m in secenekler if not m["pro"]]
        pro = [f"• {m['ad']} — {E.YILDIZ} {m['fiyat']}/istek" for m in secenekler if m["pro"]]
        e = ui.embed("ana", "AI modelleri")
        if serbest:
            e.add_field(name=f"{E.TAMAM} Ücretsiz", value=kes("\n".join(serbest[:25]), 1000), inline=False)
        if pro:
            e.add_field(name=f"{E.TAC} Pro+ (Premium'a ücretsiz)", value=kes("\n".join(pro[:25]), 1000), inline=False)
        e.set_footer(text=f"/model sec ile kişisel modelini seç")
        await ui.yanitla(interaction, embed=e)

    @model.command(name="sec", description="Sadece senin isteklerinde kullanılacak modeli seç.")
    @app_commands.describe(model="Model (yazarken öneriler çıkar)")
    async def sec(self, interaction: discord.Interaction, model: str):
        kayit = next((m for m in await self.bot.model_secenekleri() if m["model_id"] == model), None)
        if kayit is None:
            await ui.yanitla(interaction, embed=ui.hata("Bu model listede yok. Yazarken çıkan önerilerden seç."), gizli=True)
            return
        await self.bot.db.kullanici_model_yaz(interaction.user.id, model)
        ek = ""
        if kayit["pro"] and not await self.bot.premium_mi(interaction.user.id):
            ek = f"\n{E.UYARI} Bu bir **Pro+** model: her istek {E.YILDIZ} **{kayit['fiyat']}** Yıldız Tozu tutar."
        await ui.yanitla(interaction, embed=ui.basari(f"Kişisel modelin: **{kayit['ad']}**{ek}", "Model seçildi"), gizli=True)

    @sec.autocomplete("model")
    async def sec_oneri(self, interaction: discord.Interaction, current: str):
        return await self._oneri(interaction, current)

    @model.command(name="sifirla", description="Kişisel modelini kaldır (sunucu/varsayılan modele dön).")
    async def sifirla(self, interaction: discord.Interaction):
        await self.bot.db.kullanici_model_yaz(interaction.user.id, None)
        await ui.yanitla(interaction, embed=ui.basari("Kişisel model kaldırıldı."), gizli=True)

    @app_commands.command(name="premium", description="Premium durumunu göster.")
    async def premium(self, interaction: discord.Interaction):
        bitis = await self.bot.db.premium_bitis(interaction.user.id)
        if self.bot.sahip_mi(interaction.user.id):
            govde = f"{E.TAC} Bot sahibisin: tüm sınırlardan muafsın."
        elif bitis:
            govde = f"{E.TAC} Premium aktif · bitiş: <t:{bitis}:D> (<t:{bitis}:R>)"
        else:
            govde = ("Premium yok.\n"
                     f"{E.YILDIZ} Pro+ modeller ücretsiz\n{E.YILDIZ} Günlük AI hakkı **{config.PREMIUM_LIMIT_CARPAN}×**\n"
                     f"{E.YILDIZ} `/ciz` görsel üretimi ücretsiz\n\nPremium için bot sahibiyle iletişime geç.")
        await ui.yanitla(interaction, embed=ui.embed("ana", "Premium", govde), gizli=True)

    # -- sunucuda komut kapatma ----------------------------------------------------------
    komut = app_commands.Group(name="komut", description="Komutları bu sunucuda aç/kapat (yönetici).",
                               guild_only=True, default_permissions=discord.Permissions(manage_guild=True))

    def _kok_komutlar(self) -> list[str]:
        return sorted(c.name for c in self.bot.tree.get_commands() if c.name not in config.KORUNAN_KOMUTLAR)

    async def _komut_oneri(self, interaction: discord.Interaction, current: str):
        return [app_commands.Choice(name=k, value=k) for k in self._kok_komutlar() if current.lower() in k][:25]

    @komut.command(name="kapat", description="Bir komutu bu sunucuda kapat.")
    @app_commands.describe(komut="Kapatılacak komut (grup ise tüm alt komutlar kapanır)")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def kapat(self, interaction: discord.Interaction, komut: str):
        if komut not in self._kok_komutlar():
            await ui.yanitla(interaction, embed=ui.hata("Böyle bir komut yok ya da korumalı. Önerilerden seç."), gizli=True)
            return
        await self.bot.db.komut_kapali_yaz(interaction.guild_id, komut, True)
        self.bot.kapali.setdefault(interaction.guild_id, set()).add(komut)
        await ui.yanitla(interaction, embed=ui.basari(f"`/{komut}` bu sunucuda kapatıldı."))

    @komut.command(name="ac", description="Kapatılmış komutu yeniden aç.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ac(self, interaction: discord.Interaction, komut: str):
        await self.bot.db.komut_kapali_yaz(interaction.guild_id, komut, False)
        self.bot.kapali.get(interaction.guild_id, set()).discard(komut)
        await ui.yanitla(interaction, embed=ui.basari(f"`/{komut}` yeniden açıldı."))

    @komut.command(name="liste", description="Kapatılmış komutları göster.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def liste_kapali(self, interaction: discord.Interaction):
        k = sorted(self.bot.kapali.get(interaction.guild_id, ()))
        await ui.yanitla(interaction, embed=ui.bilgi(", ".join(f"`/{x}`" for x in k) if k else "Kapalı komut yok."), gizli=True)

    @kapat.autocomplete("komut")
    async def _k1(self, interaction: discord.Interaction, current: str):
        return await self._komut_oneri(interaction, current)

    @ac.autocomplete("komut")
    async def _k2(self, interaction: discord.Interaction, current: str):
        kapali = sorted(self.bot.kapali.get(interaction.guild_id, ()))
        return [app_commands.Choice(name=k, value=k) for k in kapali if current.lower() in k][:25]


async def setup(bot):
    await bot.add_cog(Modeller(bot))

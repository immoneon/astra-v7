"""👑 Bot sahibi paneli: premium, model kataloğu, Toz, bot yasağı, duyuru, istatistik."""
from __future__ import annotations

import asyncio
import os
import time

import discord
from discord import app_commands
from discord.ext import commands

import config
from cogs.guard import OnayGorunumu
from core import ui
from core.pix import PixHatasi
from core.utils import kes, sayi_yaz

E = ui.E


def sahip_mi():
    async def kontrol(interaction: discord.Interaction) -> bool:
        return interaction.client.sahip_mi(interaction.user.id)
    return app_commands.check(kontrol)


class Yonetici(commands.Cog, name="Yönetici"):
    def __init__(self, bot):
        self.bot = bot

    grup = app_commands.Group(name="yonetici", description="Bot sahibi paneli.",
                              default_permissions=discord.Permissions(administrator=True))

    @grup.command(name="bilgi", description="Bot istatistikleri.")
    @sahip_mi()
    async def bilgi(self, interaction: discord.Interaction):
        boyut = os.path.getsize(config.DB_PATH) / 1024 if os.path.exists(config.DB_PATH) else 0
        e = ui.embed("bilgi", "Yönetici • istatistik")
        e.add_field(name="Sunucu", value=sayi_yaz(len(self.bot.guilds)), inline=True)
        e.add_field(name="Üye (toplam)", value=sayi_yaz(sum(g.member_count or 0 for g in self.bot.guilds)), inline=True)
        e.add_field(name="Gecikme", value=f"{round(self.bot.latency * 1000)} ms", inline=True)
        e.add_field(name="Veritabanı", value=f"{boyut:.0f} KB", inline=True)
        e.add_field(name="Yasaklı", value=f"{len(self.bot.yasakli['kullanici'])} kişi · {len(self.bot.yasakli['sunucu'])} sunucu", inline=True)
        e.add_field(name="PixRouter", value="anahtar var ✅" if self.bot.pix.hazir else "anahtar yok ❌", inline=True)
        await ui.yanitla(interaction, embed=e, gizli=True)

    # -- premium / toz -------------------------------------------------------------------
    @grup.command(name="premium-ver", description="Kullanıcıya Premium süre ekle.")
    @app_commands.describe(kullanici="Kullanıcı", gun="Gün sayısı")
    @sahip_mi()
    async def premium_ver(self, interaction: discord.Interaction, kullanici: discord.User, gun: app_commands.Range[int, 1, 3650]):
        bitis = await self.bot.db.premium_ver(kullanici.id, gun)
        await ui.yanitla(interaction, embed=ui.basari(f"{kullanici.mention} → Premium, bitiş <t:{bitis}:D> (+{gun} gün)"), gizli=True)

    @grup.command(name="premium-al", description="Kullanıcının Premium'unu kaldır.")
    @sahip_mi()
    async def premium_al(self, interaction: discord.Interaction, kullanici: discord.User):
        await self.bot.db.premium_ver(kullanici.id, 0)
        await ui.yanitla(interaction, embed=ui.basari(f"{kullanici.mention} kullanıcısının Premium'u kaldırıldı."), gizli=True)

    @grup.command(name="toz", description="Kullanıcının Yıldız Tozu'nu artır/azalt.")
    @app_commands.describe(miktar="Negatif sayı düşürür")
    @sahip_mi()
    async def toz(self, interaction: discord.Interaction, kullanici: discord.User, miktar: app_commands.Range[int, -1_000_000, 1_000_000]):
        yeni = await self.bot.db.toz_degistir(kullanici.id, miktar)
        if yeni is None:
            await ui.yanitla(interaction, embed=ui.hata("Bakiye eksiye düşeceği için işlem yapılmadı."), gizli=True)
        else:
            await ui.yanitla(interaction, embed=ui.basari(f"{kullanici.mention} yeni bakiye: ✨ **{sayi_yaz(yeni)}**"), gizli=True)

    # -- model kataloğu ------------------------------------------------------------------
    @grup.command(name="model-ekle", description="Model kataloğuna model ekle/güncelle.")
    @app_commands.describe(model_id="PixRouter model kimliği", ad="Görünen ad", pro="Pro+ mu (Premium'a ücretsiz, diğerlerine ücretli)",
                           fiyat="Pro+ ise istek başına Yıldız Tozu")
    @sahip_mi()
    async def model_ekle(self, interaction: discord.Interaction, model_id: app_commands.Range[str, 3, 100], ad: app_commands.Range[str, 1, 60],
                         pro: bool = False, fiyat: app_commands.Range[int, 0, 100000] = 25):
        await self.bot.db.model_ekle(model_id.strip(), ad.strip(), pro, fiyat if pro else 0)
        await ui.yanitla(interaction, embed=ui.basari(f"`{model_id}` → **{ad}** " + (f"(👑 Pro+, ✨ {fiyat}/istek)" if pro else "(ücretsiz)")), gizli=True)

    @grup.command(name="model-sil", description="Modeli katalogdan kaldır.")
    @sahip_mi()
    async def model_sil(self, interaction: discord.Interaction, model_id: str):
        ok = await self.bot.db.model_sil(model_id)
        await ui.yanitla(interaction, embed=ui.basari("Model kaldırıldı.") if ok else ui.hata("Katalogda böyle bir model yok."), gizli=True)

    @model_sil.autocomplete("model_id")
    async def _model_oneri(self, interaction: discord.Interaction, current: str):
        return [app_commands.Choice(name=m["ad"][:100], value=m["model_id"][:100]) for m in await self.bot.db.model_listele()
                if current.lower() in m["ad"].lower() or current.lower() in m["model_id"].lower()][:25]

    @grup.command(name="model-liste", description="Katalogdaki modeller.")
    @sahip_mi()
    async def model_liste(self, interaction: discord.Interaction):
        liste = await self.bot.db.model_listele()
        satir = [f"{'👑' if m['pro'] else '🤖'} **{m['ad']}** — `{m['model_id']}`" + (f" · ✨ {m['fiyat']}" if m["pro"] else "") for m in liste]
        await ui.yanitla(interaction, embed=ui.bilgi(kes("\n".join(satir) or "Katalog boş: tüm PixRouter modelleri ücretsiz listelenir.", 3800), "Model kataloğu"), gizli=True)

    @grup.command(name="pix-test", description="PixRouter anahtarını ve modeli dene.")
    @sahip_mi()
    async def pix_test(self, interaction: discord.Interaction, model: str = ""):
        await interaction.response.defer(ephemeral=True)
        t = time.monotonic()
        try:
            yanit = await self.bot.pix.sohbet([{"role": "user", "content": "Sadece 'pong' yaz."}], model=model or None, max_token=20, sicaklik=0)
        except PixHatasi as e:
            await interaction.followup.send(embed=ui.hata(f"{e.kullanici_mesaji}\n```{kes(e.detay, 300)}```", "PixRouter testi başarısız"), ephemeral=True)
            return
        await interaction.followup.send(embed=ui.basari(f"Yanıt: `{kes(yanit, 100)}`\nSüre: **{time.monotonic() - t:.1f} sn** · Model: `{model or config.AI_MODEL}`", "PixRouter çalışıyor"), ephemeral=True)

    # -- yasaklar ------------------------------------------------------------------------
    @grup.command(name="bot-yasak", description="Kullanıcıyı ya da sunucuyu Astra'dan yasakla / yasağı kaldır.")
    @app_commands.describe(tur="Hedef türü", kimlik="Kullanıcı veya sunucu kimliği", sebep="Sebep", kaldir="Yasağı kaldır")
    @app_commands.choices(tur=[app_commands.Choice(name="Kullanıcı", value="kullanici"), app_commands.Choice(name="Sunucu", value="sunucu")])
    @sahip_mi()
    async def bot_yasak(self, interaction: discord.Interaction, tur: app_commands.Choice[str], kimlik: str, sebep: str = "", kaldir: bool = False):
        if not kimlik.strip().isdigit():
            await ui.yanitla(interaction, embed=ui.hata("Kimlik sadece rakamlardan oluşmalı."), gizli=True)
            return
        hid = int(kimlik)
        if tur.value == "kullanici" and self.bot.sahip_mi(hid):
            await ui.yanitla(interaction, embed=ui.hata("Bot sahibi yasaklanamaz."), gizli=True)
            return
        await self.bot.db.yasakli_yaz(hid, tur.value, sebep or None, not kaldir)
        await self.bot.onbellek_yenile()
        if tur.value == "sunucu" and not kaldir and (g := self.bot.get_guild(hid)):
            await g.leave()
        await ui.yanitla(interaction, embed=ui.basari(f"`{hid}` ({tur.name}) " + ("yasağı kaldırıldı." if kaldir else "Astra'dan yasaklandı.")), gizli=True)

    @grup.command(name="sunucudan-cik", description="Botu bir sunucudan çıkar.")
    @sahip_mi()
    async def sunucudan_cik(self, interaction: discord.Interaction, sunucu_id: str):
        g = self.bot.get_guild(int(sunucu_id)) if sunucu_id.strip().isdigit() else None
        if g is None:
            await ui.yanitla(interaction, embed=ui.hata("Bu kimlikte bir sunucuda değilim."), gizli=True)
            return
        await g.leave()
        await ui.yanitla(interaction, embed=ui.basari(f"**{g.name}** sunucusundan ayrıldım."), gizli=True)

    # -- duyuru --------------------------------------------------------------------------
    @grup.command(name="duyuru", description="Tüm sunucuların sistem kanalına duyuru gönder.")
    @sahip_mi()
    async def duyuru(self, interaction: discord.Interaction, metin: app_commands.Range[str, 5, 1500]):
        v = OnayGorunumu(interaction.user.id)
        await interaction.response.send_message(embed=ui.uyari(f"**{len(self.bot.guilds)}** sunucuya şu duyuru gönderilecek:\n\n{metin}", "Duyuru onayı"), view=v, ephemeral=True)
        await v.wait()
        if not v.onay:
            await interaction.edit_original_response(embed=ui.bilgi("Vazgeçildi."), view=None)
            return
        await interaction.edit_original_response(embed=ui.bilgi(f"{E.SAAT} Gönderiliyor…"), view=None)
        e = ui.embed("ana", "Astra duyurusu", metin)
        ok = 0
        for g in list(self.bot.guilds):
            kanal = g.system_channel
            if kanal is None or not kanal.permissions_for(g.me).send_messages:
                kanal = next((c for c in g.text_channels if c.permissions_for(g.me).send_messages), None)
            if kanal:
                try:
                    await kanal.send(embed=e)
                    ok += 1
                except discord.HTTPException:
                    pass
            await asyncio.sleep(0.6)
        await interaction.edit_original_response(embed=ui.basari(f"**{ok}** / {len(self.bot.guilds)} sunucuya gönderildi."))


async def setup(bot):
    await bot.add_cog(Yonetici(bot))

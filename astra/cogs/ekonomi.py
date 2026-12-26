"""🪙 Yıldız Tozu ekonomisi: günlük ödül, bakiye, gönderme, yazı-tura."""
from __future__ import annotations

import random

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.utils import sayi_yaz, sure_yaz

TOZ = "✨"


class Ekonomi(commands.Cog, name="Ekonomi"):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="gunluk", description="Günlük Yıldız Tozu ödülünü al.")
    async def gunluk(self, interaction: discord.Interaction):
        r = await self.bot.db.gunluk_al(interaction.user.id)
        if r["durum"] == "bekle":
            await ui.yanitla(interaction, embed=ui.uyari(
                f"Bir sonraki ödülüne **{sure_yaz(r['kalan'])}** var {ui.E.SAAT}", "Henüz erken"), gizli=True)
            return
        e = ui.odul(f"{TOZ} **+{r['miktar']}** Yıldız Tozu kazandın!\n"
                    f"{ui.E.ISIN} Seri: **{r['seri']}** gün · Bakiye: **{sayi_yaz(r['toz'])}**", "Günlük ödül")
        await ui.yanitla(interaction, embed=e)

    @app_commands.command(name="bakiye", description="Yıldız Tozu cüzdan kartını göster.")
    @app_commands.describe(uye="Bakılacak üye")
    async def bakiye(self, interaction: discord.Interaction, uye: discord.User | None = None):
        uye = uye or interaction.user
        if uye.bot:
            await ui.yanitla(interaction, embed=ui.hata("Botların cüzdanı yok."), gizli=True)
            return
        await interaction.response.defer()
        dosya, _ = ui.kart_dosya(await self.bot.gorunum.cuzdan(uye, interaction.guild_id), "cuzdan")
        await interaction.followup.send(file=dosya)

    @app_commands.command(name="gonder", description="Başka birine Yıldız Tozu gönder.")
    @app_commands.describe(uye="Alıcı", miktar="Miktar")
    async def gonder(self, interaction: discord.Interaction, uye: discord.User, miktar: app_commands.Range[int, 1, 1_000_000]):
        if uye.bot or uye.id == interaction.user.id:
            await ui.yanitla(interaction, embed=ui.hata("Bu kişiye gönderemezsin."), gizli=True)
            return
        if await self.bot.db.toz_gonder(interaction.user.id, uye.id, miktar):
            await ui.yanitla(interaction, embed=ui.basari(f"{uye.mention} kişisine {TOZ} **{sayi_yaz(miktar)}** gönderdin.", "Gönderildi"))
        else:
            await ui.yanitla(interaction, embed=ui.hata("Bakiyen yetersiz."), gizli=True)

    @app_commands.command(name="yazitura", description="Yıldız Tozu ile yazı-tura oyna (kazanırsan 2 katı).")
    @app_commands.describe(miktar="Bahis", secim="Yazı mı tura mı?")
    @app_commands.choices(secim=[app_commands.Choice(name="Yazı", value="yazı"), app_commands.Choice(name="Tura", value="tura")])
    async def yazitura(self, interaction: discord.Interaction, miktar: app_commands.Range[int, 1, 5000], secim: app_commands.Choice[str]):
        sonuc = random.choice(["yazı", "tura"])
        kazandi = sonuc == secim.value
        yeni = await self.bot.db.toz_degistir(interaction.user.id, miktar if kazandi else -miktar)
        if yeni is None:
            await ui.yanitla(interaction, embed=ui.hata("Bu bahis için bakiyen yetersiz."), gizli=True)
            return
        if kazandi:
            e = ui.embed("basari", "Kazandın!", f"🪙 Sonuç: **{sonuc}**\n{TOZ} **+{sayi_yaz(miktar)}** · Bakiye: **{sayi_yaz(yeni)}**")
        else:
            e = ui.embed("hata", "Kaybettin", f"🪙 Sonuç: **{sonuc}**\n{TOZ} **-{sayi_yaz(miktar)}** · Bakiye: **{sayi_yaz(yeni)}**")
        await ui.yanitla(interaction, embed=e)

    @app_commands.command(name="zenginler", description="En çok Yıldız Tozu olanlar.")
    async def zenginler(self, interaction: discord.Interaction):
        liste = await self.bot.db.zenginler(10)
        if not liste:
            await ui.yanitla(interaction, embed=ui.bilgi("Henüz kimsenin tozu yok. `/gunluk` ile başla!"), gizli=True)
            return
        satir = [f"{ui.E.MADALYA[i] if i < 3 else f'`{i + 1}.`'} <@{u}> — {TOZ} {sayi_yaz(t)}" for i, (u, t) in enumerate(liste)]
        await ui.yanitla(interaction, embed=ui.embed("ana", "Yıldız Tozu liderleri", "\n".join(satir)))


async def setup(bot):
    await bot.add_cog(Ekonomi(bot))

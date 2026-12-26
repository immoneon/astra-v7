"""🗳️ Oy ödülü: bot sayfasına oy ver, Yıldız Tozu kazan (top.gg doğrulamalı)."""
from __future__ import annotations

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

import config
from core import ui
from core.utils import sure_yaz

E = ui.E
ODUL = 250
BEKLEME = 12 * 3600


class OyGorunumu(discord.ui.View):
    def __init__(self, cog: "Oy"):
        super().__init__(timeout=300)
        self.cog = cog
        self.add_item(discord.ui.Button(label="Oy ver", emoji="🗳️", url=config.OY_URL))

    @discord.ui.button(label="Ödülümü al", emoji="🎁", style=discord.ButtonStyle.success)
    async def al(self, interaction: discord.Interaction, _):
        await interaction.response.defer(ephemeral=True)
        oyladi = await self.cog.oyladi_mi(interaction.user.id)
        if oyladi is None:
            await interaction.followup.send(embed=ui.hata("Oy doğrulaması şu an yapılamıyor. Biraz sonra tekrar dene."), ephemeral=True)
        elif not oyladi:
            await interaction.followup.send(embed=ui.uyari("Henüz oy vermemişsin ya da oyun sisteme yansımadı. Oy verdikten bir dakika sonra tekrar dene."), ephemeral=True)
        else:
            kalan = await self.cog.bot.db.oy_odul_dene(interaction.user.id, BEKLEME)
            if kalan:
                await interaction.followup.send(embed=ui.uyari(f"Ödülünü zaten aldın. Yeni ödül **{sure_yaz(kalan)}** sonra."), ephemeral=True)
            else:
                yeni = await self.cog.bot.db.toz_degistir(interaction.user.id, ODUL)
                await interaction.followup.send(embed=ui.odul(f"Teşekkürler! {E.YILDIZ} **+{ODUL}** Yıldız Tozu · Bakiye: **{yeni}**"), ephemeral=True)


class Oy(commands.Cog, name="Oy"):
    def __init__(self, bot):
        self.bot = bot
        self.oturum: aiohttp.ClientSession | None = None

    async def cog_unload(self):
        if self.oturum and not self.oturum.closed:
            await self.oturum.close()

    async def oyladi_mi(self, user_id: int) -> bool | None:
        """True/False, doğrulanamazsa None."""
        if not config.TOPGG_TOKEN or self.bot.user is None:
            return None
        if self.oturum is None or self.oturum.closed:
            self.oturum = aiohttp.ClientSession()
        try:
            async with self.oturum.get(f"https://top.gg/api/bots/{self.bot.user.id}/check", params={"userId": user_id},
                                       headers={"Authorization": config.TOPGG_TOKEN}, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status != 200:
                    return None
                return bool((await r.json(content_type=None)).get("voted"))
        except (aiohttp.ClientError, ValueError, TimeoutError):
            return None

    @app_commands.command(name="oy", description="Astra'ya oy ver, Yıldız Tozu kazan.")
    async def oy(self, interaction: discord.Interaction):
        if not config.OY_URL:
            await ui.yanitla(interaction, embed=ui.bilgi("Oy sistemi şu an kapalı."), gizli=True)
            return
        aciklama = f"Astra'ya oy ver ve {E.YILDIZ} **{ODUL}** Yıldız Tozu kazan! Her **{sure_yaz(BEKLEME)}** bir alabilirsin."
        if not config.TOPGG_TOKEN:
            aciklama += "\n\n_Otomatik ödül doğrulaması bu botta kapalı._"
        await ui.yanitla(interaction, embed=ui.odul(aciklama, "Oy ödülü"), view=OyGorunumu(self) if config.TOPGG_TOKEN else None)


async def setup(bot):
    await bot.add_cog(Oy(bot))

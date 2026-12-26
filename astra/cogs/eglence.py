"""🎲 Eğlence: zar, 8top, seçim."""
from __future__ import annotations

import random

import discord
from discord import app_commands
from discord.ext import commands

from core import ui

E = ui.E

SEKIZ_TOP = [
    "Yıldızlar evet diyor.", "Kesinlikle.", "Büyük ihtimalle.", "İşaretler olumlu.", "Bence de.",
    "Şimdilik belirsiz, tekrar sor.", "Daha sonra tekrar dene.", "Şu an söylemesem iyi olur.",
    "Pek sanmıyorum.", "Kaynaklarım hayır diyor.", "Yıldızlar hizalanmamış, hayır.", "Kesinlikle hayır.",
]


class Eglence(commands.Cog, name="Eğlence"):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="zar", description="Zar at.")
    @app_commands.describe(adet="Kaç zar (1-10)", yuzey="Kaç yüzlü (2-1000)")
    async def zar(self, interaction: discord.Interaction, adet: app_commands.Range[int, 1, 10] = 1, yuzey: app_commands.Range[int, 2, 1000] = 6):
        atislar = [random.randint(1, yuzey) for _ in range(adet)]
        govde = f"{E.ZAR} " + " + ".join(f"**{a}**" for a in atislar)
        if adet > 1:
            govde += f" = **{sum(atislar)}**"
        await ui.yanitla(interaction, embed=ui.embed("ana", f"{adet}d{yuzey}", govde, ikon=False))

    @app_commands.command(name="8top", description="Sihirli 8 topa soru sor.")
    @app_commands.describe(soru="Evet/hayır sorusu")
    async def sekiztop(self, interaction: discord.Interaction, soru: app_commands.Range[str, 2, 200]):
        e = ui.embed("ana", f"{E.TOP8} Sihirli 8 Top", f"**Soru:** {soru}\n**Cevap:** {random.choice(SEKIZ_TOP)}", ikon=False)
        await ui.yanitla(interaction, embed=e)

    @app_commands.command(name="sec", description="Seçenekler arasından Astra seçsin.")
    @app_commands.describe(secenekler="Virgülle ayır: pizza, kebap, sushi")
    async def sec(self, interaction: discord.Interaction, secenekler: app_commands.Range[str, 3, 500]):
        liste = [s.strip() for s in secenekler.split(",") if s.strip()]
        if len(liste) < 2:
            await ui.yanitla(interaction, embed=ui.hata("En az iki seçenek gir (virgülle ayır)."), gizli=True)
            return
        await ui.yanitla(interaction, embed=ui.embed("ana", f"{E.KAYAN} Seçimim", f"**{random.choice(liste)}**", ikon=False))


async def setup(bot):
    await bot.add_cog(Eglence(bot))

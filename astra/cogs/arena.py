"""⚔️ Model Arenası: aynı soruyu iki modele sor, yanıtları yan yana karşılaştır."""
from __future__ import annotations

import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.pix import PixHatasi
from core.utils import kes

E = ui.E
YANIT_LIMIT = 1800


class SoruModal(discord.ui.Modal, title="Arena sorusu"):
    soru = discord.ui.TextInput(label="Her iki modele sorulacak soru", style=discord.TextStyle.paragraph,
                                min_length=3, max_length=1000)

    def __init__(self, panel: "ArenaPaneli"):
        super().__init__()
        self.panel = panel
        if panel.soru:
            self.soru.default = panel.soru

    async def on_submit(self, interaction: discord.Interaction):
        self.panel.soru = str(self.soru.value).strip()
        await interaction.response.edit_message(embed=self.panel.embed_olustur(), view=self.panel)


class ModelSecimi(discord.ui.Select):
    def __init__(self, sira: int, secenekler: list[dict]):
        opts = [discord.SelectOption(label=m["ad"][:100], value=m["model_id"][:100], emoji="👑" if m["pro"] else "🤖",
                                     description=(f"{m['fiyat']} Yıldız Tozu / istek" if m["pro"] else "Ücretsiz")[:100])
                for m in secenekler[:25]]
        super().__init__(placeholder=f"{sira}. modeli seç…", options=opts, row=sira - 1)
        self.sira = sira

    async def callback(self, interaction: discord.Interaction):
        self.view.modeller[self.sira - 1] = self.values[0]
        await interaction.response.edit_message(embed=self.view.embed_olustur(), view=self.view)


class ArenaPaneli(discord.ui.View):
    def __init__(self, cog: "Arena", sahip_id: int, guild_id: int | None, secenekler: list[dict]):
        super().__init__(timeout=300)
        self.cog, self.sahip_id, self.guild_id = cog, sahip_id, guild_id
        self.secenekler = {m["model_id"]: m for m in secenekler}
        self.modeller: list[str | None] = [None, None]
        self.soru = ""
        self.calisiyor = False
        self.mesaj: discord.Message | None = None
        self.add_item(ModelSecimi(1, secenekler))
        self.add_item(ModelSecimi(2, secenekler))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.sahip_id:
            await interaction.response.send_message(embed=ui.uyari("Bu arena sana ait değil. `/arena` ile kendi arenanı aç."), ephemeral=True)
            return False
        return True

    def _ad(self, mid: str | None) -> str:
        if not mid:
            return "_seçilmedi_"
        m = self.secenekler.get(mid)
        return f"{'👑 ' if m and m['pro'] else ''}{m['ad'] if m else mid}"

    def embed_olustur(self) -> discord.Embed:
        e = ui.embed("ana", "Model Arenası", (
            f"{E.ROKET} **1. model:** {self._ad(self.modeller[0])}\n"
            f"{E.GEZEGEN} **2. model:** {self._ad(self.modeller[1])}\n\n"
            f"{E.DEFTER} **Soru:** {kes(self.soru, 400) if self.soru else '_henüz yazılmadı_'}"))
        e.set_footer(text=f"Pro+ modeller Premium olmayanlara istek başına Yıldız Tozu tutar")
        return e

    @discord.ui.button(label="Soru yaz", emoji="✏️", style=discord.ButtonStyle.secondary, row=2)
    async def soru_yaz(self, interaction: discord.Interaction, _):
        await interaction.response.send_modal(SoruModal(self))

    @discord.ui.button(label="Başlat", emoji="⚔️", style=discord.ButtonStyle.success, row=2)
    async def baslat(self, interaction: discord.Interaction, dugme: discord.ui.Button):
        if self.calisiyor:
            await interaction.response.send_message(embed=ui.uyari("Arena zaten çalışıyor."), ephemeral=True)
            return
        if not all(self.modeller) or not self.soru:
            await interaction.response.send_message(embed=ui.uyari("Önce iki modeli seç ve soruyu yaz."), ephemeral=True)
            return
        if self.modeller[0] == self.modeller[1]:
            await interaction.response.send_message(embed=ui.uyari("İki farklı model seçmelisin."), ephemeral=True)
            return
        self.calisiyor = True
        for c in self.children:
            c.disabled = True
        await interaction.response.edit_message(embed=ui.embed("ana", "Arena başladı", f"{E.SAAT} İki model yanıt üretiyor…"), view=self)
        sonuclar = await asyncio.gather(*(self.cog.sor(interaction.user.id, self.guild_id, m, self.soru) for m in self.modeller))
        renkler = (ui.Renk.ANA, ui.Renk.BILGI)
        embedler = []
        for i, (mid, (yanit, hata)) in enumerate(zip(self.modeller, sonuclar)):
            e = discord.Embed(title=f"{(E.ROKET, E.GEZEGEN)[i]}  {self._ad(mid)}", color=renkler[i],
                              description=kes(yanit, YANIT_LIMIT) if yanit else f"{E.UYARI} {hata}")
            embedler.append(e)
        baslik = ui.embed("ana", "Arena sonucu", f"{E.DEFTER} **Soru:** {kes(self.soru, 500)}")
        await interaction.edit_original_response(embeds=[baslik, *embedler], view=None)
        self.stop()

    async def on_timeout(self):
        if self.mesaj and not self.calisiyor:
            try:
                await self.mesaj.edit(view=None)
            except discord.HTTPException:
                pass


class Arena(commands.Cog, name="Arena"):
    def __init__(self, bot):
        self.bot = bot

    async def sor(self, user_id: int, guild_id: int | None, model: str, soru: str) -> tuple[str | None, str | None]:
        ai = self.bot.get_cog("Yapay Zeka")
        mesajlar = [{"role": "system", "content": "Sen Astra'sın. Soruyu net ve kısa yanıtla; kullanıcının dilinde yaz."},
                    {"role": "user", "content": soru}]
        try:
            return await ai.calistir(user_id, guild_id, mesajlar, sicaklik=0.6, max_token=900, model=model), None
        except PixHatasi as e:
            return None, ai._hata_embed(e).description or e.kullanici_mesaji

    @app_commands.command(name="arena", description="Aynı soruyu iki AI modeline sor, yanıtları karşılaştır.")
    async def arena(self, interaction: discord.Interaction):
        secenekler = await self.bot.model_secenekleri()
        if len(secenekler) < 2:
            await ui.yanitla(interaction, embed=ui.hata("Arena için en az iki model gerekli. Sahip `/yonetici model-ekle` ile ekleyebilir."), gizli=True)
            return
        panel = ArenaPaneli(self, interaction.user.id, interaction.guild_id, secenekler)
        await interaction.response.send_message(embed=panel.embed_olustur(), view=panel)
        panel.mesaj = await interaction.original_response()


async def setup(bot):
    await bot.add_cog(Arena(bot))

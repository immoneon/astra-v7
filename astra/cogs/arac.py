"""🔭 Araçlar: anket ve hatırlatıcılar."""
from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import ui
from core.utils import kes, sure_ayristir, sure_yaz

E = ui.E
MAX_HATIRLATICI = 15
MAX_SURE = 365 * 86400


class Arac(commands.Cog, name="Araçlar"):
    def __init__(self, bot):
        self.bot = bot
        self.dongu.start()

    def cog_unload(self):
        self.dongu.cancel()

    # -- anket ---------------------------------------------------------------------
    @app_commands.command(name="anket", description="Tepkili anket oluştur (2-5 seçenek).")
    @app_commands.describe(soru="Anket sorusu", secenekler="Seçenekleri | ile ayır. Örn: Evet | Hayır | Belki")
    @app_commands.guild_only()
    async def anket(self, interaction: discord.Interaction, soru: app_commands.Range[str, 3, 250], secenekler: app_commands.Range[str, 3, 600]):
        liste = [s.strip() for s in secenekler.split("|") if s.strip()]
        if not 2 <= len(liste) <= 5:
            await ui.yanitla(interaction, embed=ui.hata("2 ile 5 arasında seçenek gir. Örn: `Evet | Hayır`"), gizli=True)
            return
        govde = "\n".join(f"{E.RAKAMLAR[i]}  {kes(s, 100)}" for i, s in enumerate(liste))
        e = ui.embed("ana", soru, govde, ikon=False).set_author(name=f"{E.ANKET} Anket")
        e.set_footer(text=f"{interaction.user.display_name} başlattı")
        await interaction.response.send_message(embed=e)
        mesaj = await interaction.original_response()
        for i in range(len(liste)):
            try:
                await mesaj.add_reaction(E.RAKAMLAR[i])
            except discord.HTTPException:
                break

    # -- hatırlatıcı -----------------------------------------------------------------
    @app_commands.command(name="hatirlat", description="Belirli süre sonra seni hatırlatayım.")
    @app_commands.describe(sure="Örn: 10dk, 2sa, 1g, 1sa30dk", metin="Neyi hatırlatayım?")
    async def hatirlat(self, interaction: discord.Interaction, sure: str, metin: app_commands.Range[str, 1, 300]):
        saniye = sure_ayristir(sure)
        if not saniye or saniye < 10 or saniye > MAX_SURE:
            await ui.yanitla(interaction, embed=ui.hata("Süre geçersiz. En az `10sn`, en fazla `365g`. Örnek: `45dk`, `2sa`, `1g`"), gizli=True)
            return
        if await self.bot.db.hatirlatici_sayisi(interaction.user.id) >= MAX_HATIRLATICI:
            await ui.yanitla(interaction, embed=ui.hata(f"En fazla {MAX_HATIRLATICI} aktif hatırlatıcın olabilir."), gizli=True)
            return
        vakit = int(time.time()) + saniye
        hid = await self.bot.db.hatirlatici_ekle(interaction.user.id, interaction.channel_id if interaction.guild_id else None, metin, vakit)
        await ui.yanitla(interaction, embed=ui.basari(f"**{sure_yaz(saniye)}** sonra (<t:{vakit}:R>) hatırlatacağım:\n> {kes(metin, 300)}\n\nNumara: `#{hid}`", "Hatırlatıcı kuruldu"))

    @app_commands.command(name="hatirlatmalar", description="Aktif hatırlatıcılarını listele / sil.")
    @app_commands.describe(sil="Silinecek hatırlatıcı numarası")
    async def hatirlatmalar(self, interaction: discord.Interaction, sil: int | None = None):
        if sil is not None:
            ok = await self.bot.db.hatirlatici_sil(interaction.user.id, sil)
            await ui.yanitla(interaction, embed=ui.basari(f"`#{sil}` silindi.") if ok else ui.hata("Böyle bir hatırlatıcın yok."), gizli=True)
            return
        liste = await self.bot.db.hatirlatici_listele(interaction.user.id)
        if not liste:
            await ui.yanitla(interaction, embed=ui.bilgi("Aktif hatırlatıcın yok."), gizli=True)
            return
        satir = [f"`#{h['id']}` · <t:{h['vakit']}:R> · {kes(h['metin'], 80)}" for h in liste]
        await ui.yanitla(interaction, embed=ui.embed("bilgi", "Hatırlatıcılarım", "\n".join(satir)), gizli=True)

    @tasks.loop(seconds=15)
    async def dongu(self):
        try:
            gelenler = await self.bot.db.vakti_gelenler()
        except Exception as e:  # noqa: BLE001
            print(f"[hatirlatici] okunamadı: {e}")
            return
        for h in gelenler:
            e = ui.embed("ana", "Hatırlatma", f"{E.ZIL} {h['metin']}")
            hedef = None
            if h["kanal_id"]:
                hedef = self.bot.get_channel(h["kanal_id"])
            try:
                if hedef is not None:
                    await hedef.send(content=f"<@{h['user_id']}>", embed=e,
                                     allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=h["user_id"])]))
                    continue
            except discord.HTTPException:
                pass
            try:
                kullanici = self.bot.get_user(h["user_id"]) or await self.bot.fetch_user(h["user_id"])
                await kullanici.send(embed=e)
            except discord.HTTPException:
                pass

    @dongu.before_loop
    async def _bekle(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Arac(bot))

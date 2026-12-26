"""🎁 Çekiliş: düğmeyle katılım, süre dolunca otomatik çekim, yeniden çekme."""
from __future__ import annotations

import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import ui
from core.utils import kes, sure_ayristir, sure_yaz

E = ui.E


def cekilis_embed(c: dict, katilim: int, bitti: bool = False, kazananlar: list[int] | None = None) -> discord.Embed:
    if bitti:
        kaz = ", ".join(f"<@{u}>" for u in kazananlar or []) or "katılımcı yok"
        e = ui.embed("basari", f"{E.HEDIYE} {kes(c['odul'], 200)}", f"**Çekiliş bitti!**\n{E.TAC} Kazanan: {kaz}", ikon=False)
    else:
        e = ui.embed("ana", f"{E.HEDIYE} {kes(c['odul'], 200)}",
                     f"Katılmak için aşağıdaki düğmeye bas!\n\n{E.SAAT} Bitiş: <t:{c['bitis']}:R> (<t:{c['bitis']}:f>)\n"
                     f"{E.TAC} Kazanan sayısı: **{c['kazanan']}**\n{E.GEZEGEN} Düzenleyen: <@{c['host_id']}>", ikon=False)
    e.add_field(name="Katılımcı", value=str(katilim), inline=True)
    e.set_footer(text=f"çekiliş #{c['id']}")
    return e


class CekilisGorunumu(discord.ui.View):
    def __init__(self, cog: "Cekilis"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Katıl", emoji="🎁", style=discord.ButtonStyle.primary, custom_id="astra:cekilis:katil")
    async def katil(self, interaction: discord.Interaction, _):
        c = await self.cog.bot.db.cekilis_getir(mesaj_id=interaction.message.id)
        if c is None or c["bitti"] or c["bitis"] <= time.time():
            await interaction.response.send_message(embed=ui.uyari("Bu çekiliş sona erdi."), ephemeral=True)
            return
        yeni, toplam = await self.cog.bot.db.cekilis_katil(c["id"], interaction.user.id)
        await interaction.response.edit_message(embed=cekilis_embed(c, toplam))
        await interaction.followup.send(embed=ui.basari("Çekilişe katıldın, bol şans! 🍀") if yeni else ui.bilgi("Katılımını geri çektin."), ephemeral=True)


class Cekilis(commands.Cog, name="Çekiliş"):
    def __init__(self, bot):
        self.bot = bot
        self.dongu.start()

    async def cog_load(self):
        self.bot.add_view(CekilisGorunumu(self))

    def cog_unload(self):
        self.dongu.cancel()

    grup = app_commands.Group(name="cekilis", description="Çekiliş yönetimi.", guild_only=True,
                              default_permissions=discord.Permissions(manage_guild=True))

    @grup.command(name="baslat", description="Yeni çekiliş başlat.")
    @app_commands.describe(odul="Ödül", sure="Süre: 30dk, 2sa, 1g ...", kazanan="Kazanan sayısı (1-20)", kanal="Boş = bu kanal")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def baslat(self, interaction: discord.Interaction, odul: app_commands.Range[str, 2, 200], sure: str,
                     kazanan: app_commands.Range[int, 1, 20] = 1, kanal: discord.TextChannel | None = None):
        sn = sure_ayristir(sure)
        if not sn or sn < 30 or sn > 60 * 86400:
            await ui.yanitla(interaction, embed=ui.hata("Süre geçersiz (en az 30 sn, en fazla 60 gün). Örn: `2sa`, `1g`"), gizli=True)
            return
        kanal = kanal or interaction.channel
        izin = kanal.permissions_for(interaction.guild.me)
        if not (izin.send_messages and izin.embed_links):
            await ui.yanitla(interaction, embed=ui.hata(f"{kanal.mention} kanalına mesaj/embed gönderemiyorum."), gizli=True)
            return
        bitis = int(time.time()) + sn
        cid = await self.bot.db.cekilis_olustur(interaction.guild_id, kanal.id, odul, kazanan, bitis, interaction.user.id)
        c = await self.bot.db.cekilis_getir(cid)
        mesaj = await kanal.send(embed=cekilis_embed(c, 0), view=CekilisGorunumu(self))
        await self.bot.db.cekilis_mesaj(cid, mesaj.id)
        await ui.yanitla(interaction, embed=ui.basari(f"Çekiliş #{cid} başlatıldı: {mesaj.jump_url}"), gizli=True)

    async def _bitir(self, c: dict, yeniden: bool = False) -> list[int]:
        kanal = self.bot.get_channel(c["kanal_id"])
        guild = self.bot.get_guild(c["guild_id"])
        adaylar = await self.bot.db.cekilis_katilimcilar(c["id"])
        if guild:
            adaylar = [u for u in adaylar if guild.get_member(u)]
        kazananlar = random.sample(adaylar, min(c["kazanan"], len(adaylar)))
        if kanal is None:
            return kazananlar
        try:
            mesaj = await kanal.fetch_message(c["mesaj_id"])
            v = CekilisGorunumu(self)
            for d in v.children:
                d.disabled = True
            await mesaj.edit(embed=cekilis_embed(c, len(adaylar), True, kazananlar), view=v)
        except discord.HTTPException:
            pass
        if kazananlar:
            govde = f"{E.KAYAN} Tebrikler " + ", ".join(f"<@{u}>" for u in kazananlar) + f"! **{kes(c['odul'], 200)}** kazandınız."
        else:
            govde = f"**{kes(c['odul'], 200)}** çekilişine kimse katılmadı {E.AY}"
        try:
            await kanal.send(govde, allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=u) for u in kazananlar]),
                             reference=discord.MessageReference(message_id=c["mesaj_id"], channel_id=c["kanal_id"], fail_if_not_exists=False))
        except discord.HTTPException:
            pass
        return kazananlar

    @tasks.loop(seconds=20)
    async def dongu(self):
        try:
            for c in await self.bot.db.cekilis_bitenler():
                if await self.bot.db.cekilis_bitir(c["id"]):
                    await self._bitir(c)
        except Exception as e:  # noqa: BLE001
            print(f"[cekilis] döngü hatası: {e}")

    @dongu.before_loop
    async def _bekle(self):
        await self.bot.wait_until_ready()

    @grup.command(name="bitir", description="Çekilişi şimdi bitir.")
    @app_commands.describe(numara="Çekiliş numarası")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def bitir(self, interaction: discord.Interaction, numara: int):
        c = await self.bot.db.cekilis_getir(numara)
        if not c or c["guild_id"] != interaction.guild_id:
            await ui.yanitla(interaction, embed=ui.hata("Bu sunucuda böyle bir çekiliş yok."), gizli=True)
            return
        if not await self.bot.db.cekilis_bitir(numara):
            await ui.yanitla(interaction, embed=ui.uyari("Bu çekiliş zaten bitmiş. `/cekilis yeniden-cek` kullanabilirsin."), gizli=True)
            return
        await interaction.response.defer(ephemeral=True)
        await self._bitir(c)
        await interaction.followup.send(embed=ui.basari("Çekiliş bitirildi."), ephemeral=True)

    @grup.command(name="yeniden-cek", description="Biten çekilişte yeni kazanan seç.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def yeniden(self, interaction: discord.Interaction, numara: int):
        c = await self.bot.db.cekilis_getir(numara)
        if not c or c["guild_id"] != interaction.guild_id or not c["bitti"]:
            await ui.yanitla(interaction, embed=ui.hata("Bitmiş böyle bir çekiliş bulamadım."), gizli=True)
            return
        await interaction.response.defer(ephemeral=True)
        await self._bitir(c, yeniden=True)
        await interaction.followup.send(embed=ui.basari("Yeni kazananlar seçildi."), ephemeral=True)


async def setup(bot):
    await bot.add_cog(Cekilis(bot))

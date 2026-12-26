"""🌠 Seviye sistemi: mesaj başına XP, sıralama, rol ödülleri."""
from __future__ import annotations

import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.db import seviye_hesapla, seviye_xp
from core.utils import sayi_yaz

XP_BEKLEME = 45  # saniye


class Seviye(commands.Cog, name="Seviye"):
    def __init__(self, bot):
        self.bot = bot
        self.son: dict[tuple[int, int], float] = {}

    @commands.Cog.listener()
    async def on_message(self, mesaj: discord.Message):
        if mesaj.author.bot or mesaj.guild is None or mesaj.webhook_id:
            return
        anahtar = (mesaj.guild.id, mesaj.author.id)
        simdi = time.monotonic()
        if simdi - self.son.get(anahtar, 0) < XP_BEKLEME:
            return
        self.son[anahtar] = simdi
        if len(self.son) > 20000:
            self.son = {k: v for k, v in self.son.items() if simdi - v < XP_BEKLEME}
        eski, yeni, _ = await self.bot.db.xp_ekle(mesaj.guild.id, mesaj.author.id, random.randint(12, 24))
        if yeni <= eski:
            return
        await self._oduller(mesaj.author, yeni)
        ayar = await self.bot.db.ayarlar(mesaj.guild.id)
        if ayar.get("seviye_duyuru", 1):
            try:
                dosya, _ = ui.kart_dosya(await self.bot.gorunum.levelup(mesaj.author, eski, yeni), "seviye")
                await mesaj.channel.send(content=f"{ui.E.KAYAN} {mesaj.author.mention}", file=dosya,
                                         allowed_mentions=discord.AllowedMentions(users=[mesaj.author]))
            except Exception:  # noqa: BLE001  (kart çizilemedi / dosya izni yok → düz embed)
                e = ui.embed("ana", aciklama=f"{ui.E.KAYAN} {mesaj.author.mention} **{yeni}. seviyeye** yükseldi! {ui.E.ROKET}", ikon=False)
                try:
                    await mesaj.channel.send(embed=e)
                except discord.HTTPException:
                    pass

    async def _oduller(self, uye: discord.Member, seviye: int) -> None:
        if not isinstance(uye, discord.Member):
            return
        verilecek = []
        for sv, rol_id in await self.bot.db.oduller(uye.guild.id):
            rol = uye.guild.get_role(rol_id)
            if sv <= seviye and rol and rol not in uye.roles and not rol.managed and rol < uye.guild.me.top_role:
                verilecek.append(rol)
        if verilecek:
            try:
                await uye.add_roles(*verilecek, reason="Astra seviye ödülü")
            except discord.HTTPException:
                pass

    @app_commands.command(name="seviye", description="Seviye kartını göster.")
    @app_commands.describe(uye="Bakılacak üye (boş = sen)")
    @app_commands.guild_only()
    async def seviye(self, interaction: discord.Interaction, uye: discord.Member | None = None):
        uye = uye or interaction.user
        if uye.bot:
            await ui.yanitla(interaction, embed=ui.hata("Botların seviyesi yok."), gizli=True)
            return
        await interaction.response.defer()
        dosya, _ = ui.kart_dosya(await self.bot.gorunum.profil(uye), "seviye")
        await interaction.followup.send(file=dosya)

    @app_commands.command(name="siralama", description="Sunucunun seviye sıralaması.")
    @app_commands.guild_only()
    async def siralama(self, interaction: discord.Interaction):
        satirlar = await self.bot.db.siralama(interaction.guild_id, 10)
        if not satirlar:
            await ui.yanitla(interaction, embed=ui.bilgi("Henüz kimse XP kazanmadı. İlk yıldız sen ol! " + ui.E.YILDIZ), gizli=True)
            return
        await interaction.response.defer()
        dosya, _ = ui.kart_dosya(await self.bot.gorunum.siralama(interaction.guild, satirlar), "siralama")
        await interaction.followup.send(file=dosya)

    @app_commands.command(name="seviye-duyuru", description="Seviye atlama duyurusunu aç/kapat (yönetici).")
    @app_commands.describe(acik="Duyuru açık olsun mu?")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def duyuru(self, interaction: discord.Interaction, acik: bool):
        await self.bot.db.ayar_yaz(interaction.guild_id, "seviye_duyuru", 1 if acik else 0)
        await ui.yanitla(interaction, embed=ui.basari("Seviye duyuruları " + ("**açık**." if acik else "**kapalı**.")))

    odul = app_commands.Group(name="seviye-odul", description="Seviye rol ödülleri (yönetici).",
                              guild_only=True, default_permissions=discord.Permissions(manage_roles=True))

    @odul.command(name="ekle", description="Bir seviyeye rol ödülü bağla.")
    @app_commands.describe(seviye="Hangi seviyede", rol="Verilecek rol")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def odul_ekle(self, interaction: discord.Interaction, seviye: app_commands.Range[int, 1, 500], rol: discord.Role):
        if rol.managed or rol.is_default() or rol >= interaction.guild.me.top_role:
            await ui.yanitla(interaction, embed=ui.hata("Bu rolü veremem (bot/entegrasyon rolü ya da benim rolümden yüksek)."), gizli=True)
            return
        if interaction.user.id != interaction.guild.owner_id and rol >= interaction.user.top_role:
            await ui.yanitla(interaction, embed=ui.hata("Kendi en yüksek rolünden yüksek bir rolü ödül yapamazsın."), gizli=True)
            return
        await self.bot.db.odul_ekle(interaction.guild_id, seviye, rol.id)
        await ui.yanitla(interaction, embed=ui.basari(f"Seviye **{seviye}** → {rol.mention}"))

    @odul.command(name="sil", description="Bir seviyenin rol ödülünü kaldır.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def odul_sil(self, interaction: discord.Interaction, seviye: app_commands.Range[int, 1, 500]):
        ok = await self.bot.db.odul_sil(interaction.guild_id, seviye)
        await ui.yanitla(interaction, embed=ui.basari("Ödül kaldırıldı.") if ok else ui.hata("Bu seviyede ödül yok."), gizli=not ok)

    @odul.command(name="liste", description="Rol ödüllerini listele.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def odul_liste(self, interaction: discord.Interaction):
        liste = await self.bot.db.oduller(interaction.guild_id)
        if not liste:
            await ui.yanitla(interaction, embed=ui.bilgi("Tanımlı rol ödülü yok."), gizli=True)
            return
        await ui.yanitla(interaction, embed=ui.embed("ana", "Seviye ödülleri", "\n".join(f"{ui.E.KAYAN} Seviye **{s}** → <@&{r}>" for s, r in liste)), gizli=True)


async def setup(bot):
    await bot.add_cog(Seviye(bot))

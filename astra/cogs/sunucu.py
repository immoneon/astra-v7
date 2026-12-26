"""🪐 Sunucu kurulumu: karşılama, otorol, log kanalı."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.utils import kes

E = ui.E
VARSAYILAN_KARSILAMA = "Hoş geldin {kullanici}! {sunucu} artık {sayi} yıldızlı bir gökyüzü 🌠"


def doldur(sablon: str, uye: discord.Member) -> str:
    return (sablon.replace("{kullanici}", uye.mention).replace("{isim}", uye.display_name)
            .replace("{sunucu}", uye.guild.name).replace("{sayi}", str(uye.guild.member_count)))


class Sunucu(commands.Cog, name="Sunucu"):
    def __init__(self, bot):
        self.bot = bot

    grup = app_commands.Group(name="kurulum", description="Astra sunucu kurulumu (yönetici).",
                              guild_only=True, default_permissions=discord.Permissions(manage_guild=True))

    @grup.command(name="karsilama", description="Yeni üyeleri karşılayacak kanalı ve mesajı ayarla.")
    @app_commands.describe(kanal="Karşılama kanalı", mesaj="{kullanici} {isim} {sunucu} {sayi} kullanılabilir")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def karsilama(self, interaction: discord.Interaction, kanal: discord.TextChannel, mesaj: app_commands.Range[str, 0, 400] = ""):
        izin = kanal.permissions_for(interaction.guild.me)
        if not (izin.view_channel and izin.send_messages and izin.embed_links):
            await ui.yanitla(interaction, embed=ui.hata(f"{kanal.mention} kanalında mesaj/embed gönderme iznim yok."), gizli=True)
            return
        await self.bot.db.ayar_yaz(interaction.guild_id, "karsilama_kanal", kanal.id)
        await self.bot.db.ayar_yaz(interaction.guild_id, "karsilama_mesaj", mesaj.strip() or None)
        ornek = doldur(mesaj.strip() or VARSAYILAN_KARSILAMA, interaction.user)
        await ui.yanitla(interaction, embed=ui.basari(f"Karşılama {kanal.mention} kanalına gönderilecek.\n\n**Önizleme:**\n{ornek}", "Karşılama ayarlandı"))

    @grup.command(name="karsilama-kapat", description="Karşılama mesajını kapat.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def karsilama_kapat(self, interaction: discord.Interaction):
        await self.bot.db.ayar_yaz(interaction.guild_id, "karsilama_kanal", None)
        await ui.yanitla(interaction, embed=ui.basari("Karşılama kapatıldı."))

    @grup.command(name="otorol", description="Sunucuya girene otomatik verilecek rolü seç.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def otorol(self, interaction: discord.Interaction, rol: discord.Role):
        if rol.managed or rol.is_default() or rol >= interaction.guild.me.top_role:
            await ui.yanitla(interaction, embed=ui.hata("Bu rolü veremem (bot rolü ya da benim rolümden yüksek)."), gizli=True)
            return
        if interaction.user.id != interaction.guild.owner_id and rol >= interaction.user.top_role:
            await ui.yanitla(interaction, embed=ui.hata("Kendi en yüksek rolünden yüksek bir rolü otorol yapamazsın."), gizli=True)
            return
        await self.bot.db.ayar_yaz(interaction.guild_id, "otorol", rol.id)
        await ui.yanitla(interaction, embed=ui.basari(f"Yeni üyelere {rol.mention} verilecek."))

    @grup.command(name="otorol-kapat", description="Otorolü kapat.")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def otorol_kapat(self, interaction: discord.Interaction):
        await self.bot.db.ayar_yaz(interaction.guild_id, "otorol", None)
        await ui.yanitla(interaction, embed=ui.basari("Otorol kapatıldı."))

    @grup.command(name="log", description="Moderasyon kayıtlarının gönderileceği kanalı seç.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def log(self, interaction: discord.Interaction, kanal: discord.TextChannel):
        izin = kanal.permissions_for(interaction.guild.me)
        if not (izin.view_channel and izin.send_messages and izin.embed_links):
            await ui.yanitla(interaction, embed=ui.hata(f"{kanal.mention} kanalında mesaj/embed gönderme iznim yok."), gizli=True)
            return
        await self.bot.db.ayar_yaz(interaction.guild_id, "log_kanal", kanal.id)
        await ui.yanitla(interaction, embed=ui.basari(f"Moderasyon kayıtları {kanal.mention} kanalına yazılacak."))

    @grup.command(name="log-kapat", description="Log kanalını kapat.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def log_kapat(self, interaction: discord.Interaction):
        await self.bot.db.ayar_yaz(interaction.guild_id, "log_kanal", None)
        await ui.yanitla(interaction, embed=ui.basari("Log kanalı kapatıldı."))

    @grup.command(name="durum", description="Mevcut kurulum ayarlarını göster.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def durum(self, interaction: discord.Interaction):
        a = await self.bot.db.ayarlar(interaction.guild_id)
        def k(x): return f"<#{x}>" if x else "kapalı"
        e = ui.embed("bilgi", "Kurulum durumu")
        e.add_field(name=f"{E.ZIL} Karşılama", value=k(a.get("karsilama_kanal")), inline=True)
        e.add_field(name=f"{E.KALKAN} Log", value=k(a.get("log_kanal")), inline=True)
        e.add_field(name=f"{E.BEYIN} AI kanalı", value=k(a.get("ai_kanal")), inline=True)
        e.add_field(name=f"{E.HEDIYE} Otorol", value=f"<@&{a['otorol']}>" if a.get("otorol") else "kapalı", inline=True)
        e.add_field(name=f"{E.KAYAN} Seviye duyurusu", value="açık" if a.get("seviye_duyuru", 1) else "kapalı", inline=True)
        if a.get("karsilama_mesaj"):
            e.add_field(name="Karşılama metni", value=kes(a["karsilama_mesaj"], 300), inline=False)
        await interaction.response.send_message(embed=e, ephemeral=True)

    @commands.Cog.listener()
    async def on_member_join(self, uye: discord.Member):
        if uye.bot:
            return
        a = await self.bot.db.ayarlar(uye.guild.id)
        if a.get("otorol"):
            rol = uye.guild.get_role(a["otorol"])
            if rol and rol < uye.guild.me.top_role and not rol.managed:
                try:
                    await uye.add_roles(rol, reason="Astra otorol")
                except discord.HTTPException:
                    pass
        if a.get("karsilama_kanal"):
            kanal = uye.guild.get_channel(a["karsilama_kanal"])
            if isinstance(kanal, discord.TextChannel):
                metin = doldur(a.get("karsilama_mesaj") or VARSAYILAN_KARSILAMA, uye)
                izin = discord.AllowedMentions(users=[uye])
                try:
                    dosya, _ = ui.kart_dosya(await self.bot.gorunum.karsilama(uye, None), "hosgeldin")
                    await kanal.send(content=metin, file=dosya, allowed_mentions=izin)
                except Exception:  # noqa: BLE001  (kart çizilemedi / dosya izni yok → embed)
                    e = ui.embed("ana", f"{E.KAYAN} Yeni bir yıldız doğdu", metin, ikon=False)
                    e.set_thumbnail(url=uye.display_avatar.url)
                    try:
                        await kanal.send(content=uye.mention, embed=e, allowed_mentions=izin)
                    except discord.HTTPException:
                        pass


async def setup(bot):
    await bot.add_cog(Sunucu(bot))

"""🎨 Görünüm: kartlar için özel arka plan (.png/.jpg/.gif), tema ve animasyon ayarları."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from core import kartlar, ui

E = ui.E
MAX_DOSYA = 8_000_000
TEMA_SECENEKLERI = [app_commands.Choice(name=t["ad"], value=k) for k, t in kartlar.TEMALAR.items()]


class Gorunum(commands.Cog, name="Görünüm"):
    def __init__(self, bot):
        self.bot = bot

    # ---------------------------------------------------------------- ortak
    async def _yukle(self, interaction: discord.Interaction, tur: str, hid: int, dosya: discord.Attachment, gif_izin: bool) -> None:
        if not (dosya.content_type or "").startswith("image/"):
            await ui.yanitla(interaction, embed=ui.hata("Lütfen bir resim yükle (png, jpg, webp ya da gif)."), gizli=True)
            return
        if dosya.size > MAX_DOSYA:
            await ui.yanitla(interaction, embed=ui.hata("Dosya çok büyük (en fazla 8 MB)."), gizli=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            uzanti = await self.bot.gorunum.yukle(tur, hid, await dosya.read(), gif_izin)
        except ValueError as e:
            await interaction.followup.send(embed=ui.hata(str(e)), ephemeral=True)
            return
        not_ = ""
        if (dosya.content_type or "").endswith("gif") and uzanti == "png":
            not_ = f"\n{E.UYARI} Animasyonlu GIF için **Premium** gerekir; GIF'in ilk karesi kullanıldı."
        elif uzanti == "gif":
            not_ = f"\n{E.YILDIZ} Animasyon korundu: kartların artık **GIF** olarak gelecek."
        await interaction.followup.send(embed=ui.basari(f"Arka plan kaydedildi (`{uzanti}`).{not_}\nÖnizleme için ilgili `önizle` komutunu kullan.", "Arka plan ayarlandı"), ephemeral=True)

    # ---------------------------------------------------------------- kullanıcı
    arka = app_commands.Group(name="arkaplan", description="Kartların için kişisel görünüm (profil, seviye, cüzdan).")

    @arka.command(name="yukle", description="Kartların için özel arka plan yükle (png/jpg/webp; GIF = Premium).")
    @app_commands.describe(dosya="Arka plan resmi")
    @app_commands.checks.cooldown(1, 20.0, key=lambda i: i.user.id)
    async def yukle(self, interaction: discord.Interaction, dosya: discord.Attachment):
        await self._yukle(interaction, "u", interaction.user.id, dosya, await self.bot.premium_mi(interaction.user.id))

    @arka.command(name="tema", description="Kartların için renk teması seç.")
    @app_commands.choices(tema=TEMA_SECENEKLERI)
    async def tema(self, interaction: discord.Interaction, tema: app_commands.Choice[str]):
        await self.bot.gorunum.tema_yaz("u", interaction.user.id, tema.value)
        await ui.yanitla(interaction, embed=ui.basari(f"Tema: **{tema.name}**"), gizli=True)

    @arka.command(name="animasyon", description="Parıldayan yıldızlı animasyonlu kartlar (Premium).")
    @app_commands.describe(acik="Açık mı?")
    async def animasyon(self, interaction: discord.Interaction, acik: bool):
        if acik and not await self.bot.premium_mi(interaction.user.id):
            await ui.yanitla(interaction, embed=ui.uyari("Animasyonlu kartlar **Premium** üyelere özel. Durumun için `/premium`.", "Premium gerekli"), gizli=True)
            return
        await self.bot.gorunum.animasyon_yaz(interaction.user.id, acik)
        await ui.yanitla(interaction, embed=ui.basari("Animasyonlu kartlar " + ("**açık** (özel arka planın yoksa)." if acik else "**kapalı**.")), gizli=True)

    @arka.command(name="sifirla", description="Özel arka planı kaldır ve varsayılan görünüme dön.")
    async def sifirla(self, interaction: discord.Interaction):
        var = await self.bot.gorunum.sifirla("u", interaction.user.id)
        await self.bot.gorunum.tema_yaz("u", interaction.user.id, "")
        await self.bot.gorunum.animasyon_yaz(interaction.user.id, False)
        await ui.yanitla(interaction, embed=ui.basari("Görünümün sıfırlandı." if var else "Özel arka planın yoktu; tema ve animasyon varsayılana döndü."), gizli=True)

    @arka.command(name="onizle", description="Profil kartında nasıl göründüğüne bak.")
    @app_commands.guild_only()
    async def onizle(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        dosya, _ = ui.kart_dosya(await self.bot.gorunum.profil(interaction.user), "onizleme")
        await interaction.followup.send(file=dosya, ephemeral=True)

    # ---------------------------------------------------------------- sunucu
    sunucu = app_commands.Group(name="sunucu-gorunum", description="Sunucu kartları (seviye atlama, sıralama, karşılama) için görünüm.",
                                guild_only=True, default_permissions=discord.Permissions(manage_guild=True))

    @sunucu.command(name="yukle", description="Sunucu kartları için özel arka plan yükle (png/jpg/webp/gif).")
    @app_commands.describe(dosya="Arka plan resmi")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.checks.cooldown(1, 20.0, key=lambda i: i.guild_id)
    async def s_yukle(self, interaction: discord.Interaction, dosya: discord.Attachment):
        # sunucu görünümünde GIF serbest: yükleyen yönetici, kart herkese aynı görünür
        await self._yukle(interaction, "g", interaction.guild_id, dosya, True)

    @sunucu.command(name="tema", description="Sunucu kartları için renk teması.")
    @app_commands.choices(tema=TEMA_SECENEKLERI)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def s_tema(self, interaction: discord.Interaction, tema: app_commands.Choice[str]):
        await self.bot.gorunum.tema_yaz("g", interaction.guild_id, tema.value)
        await ui.yanitla(interaction, embed=ui.basari(f"Sunucu teması: **{tema.name}**"), gizli=True)

    @sunucu.command(name="sifirla", description="Sunucu görünümünü varsayılana döndür.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def s_sifirla(self, interaction: discord.Interaction):
        await self.bot.gorunum.sifirla("g", interaction.guild_id)
        await self.bot.gorunum.tema_yaz("g", interaction.guild_id, "")
        await ui.yanitla(interaction, embed=ui.basari("Sunucu görünümü sıfırlandı."), gizli=True)

    @sunucu.command(name="onizle", description="Seviye atlama ve karşılama kartını önizle.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def s_onizle(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        uye = interaction.user
        lv, hs = await self.bot.gorunum.levelup(uye, 4, 5), await self.bot.gorunum.karsilama(uye, "Önizleme kartı")
        await interaction.followup.send(files=[ui.kart_dosya(lv, "seviye")[0], ui.kart_dosya(hs, "hosgeldin")[0]], ephemeral=True)


async def setup(bot):
    await bot.add_cog(Gorunum(bot))

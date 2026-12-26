"""📝 Kayıt sistemi: kayıtsız rol, isim | yaş takma adı, yetkili sayacı."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from core import ui

E = ui.E
VARSAYILAN = {"kanal": None, "kayitsiz": None, "uye": None, "yetkili": None, "etiket": "{isim} | {yas}"}


class Kayit(commands.Cog, name="Kayıt"):
    def __init__(self, bot):
        self.bot = bot

    grup = app_commands.Group(name="kayit-ayar", description="Kayıt sistemi ayarları (yönetici).", guild_only=True,
                              default_permissions=discord.Permissions(manage_guild=True))

    async def _ayar(self, guild_id: int) -> dict:
        return await self.bot.db.json_getir(guild_id, "kayit", VARSAYILAN)

    async def _yaz(self, interaction: discord.Interaction, **kw) -> dict:
        a = await self._ayar(interaction.guild_id)
        a.update(kw)
        await self.bot.db.json_yaz(interaction.guild_id, "kayit", a)
        return a

    @grup.command(name="roller", description="Kayıtsız ve üye rollerini seç.")
    @app_commands.describe(kayitsiz="Yeni girenlere verilen rol", uye="Kayıttan sonra verilen rol", yetkili="Kayıt yapabilecek rol")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def roller(self, interaction: discord.Interaction, kayitsiz: discord.Role, uye: discord.Role, yetkili: discord.Role):
        for r in (kayitsiz, uye):
            if r.managed or r.is_default() or r >= interaction.guild.me.top_role:
                await ui.yanitla(interaction, embed=ui.hata(f"{r.mention} rolünü yönetemem (benim rolümden yüksek ya da bot rolü)."), gizli=True)
                return
        await self._yaz(interaction, kayitsiz=kayitsiz.id, uye=uye.id, yetkili=yetkili.id)
        await ui.yanitla(interaction, embed=ui.basari(f"Kayıtsız: {kayitsiz.mention}\nÜye: {uye.mention}\nYetkili: {yetkili.mention}", "Roller ayarlandı"), gizli=True)

    @grup.command(name="kanal", description="Yeni üyelerin karşılanacağı kayıt kanalı (boş = kapat).")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def kanal(self, interaction: discord.Interaction, kanal: discord.TextChannel | None = None):
        await self._yaz(interaction, kanal=kanal.id if kanal else None)
        await ui.yanitla(interaction, embed=ui.basari(f"Kayıt kanalı: {kanal.mention if kanal else 'kapalı'}"), gizli=True)

    @grup.command(name="etiket", description="Takma ad biçimi. {isim} ve {yas} kullanılabilir.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def etiket(self, interaction: discord.Interaction, bicim: app_commands.Range[str, 3, 40]):
        if "{isim}" not in bicim:
            await ui.yanitla(interaction, embed=ui.hata("Biçimde en az `{isim}` bulunmalı."), gizli=True)
            return
        await self._yaz(interaction, etiket=bicim)
        await ui.yanitla(interaction, embed=ui.basari(f"Takma ad biçimi: `{bicim}`"), gizli=True)

    @commands.Cog.listener()
    async def on_member_join(self, uye: discord.Member):
        if uye.bot:
            return
        a = await self._ayar(uye.guild.id)
        if a["kayitsiz"]:
            rol = uye.guild.get_role(a["kayitsiz"])
            if rol and rol < uye.guild.me.top_role:
                try:
                    await uye.add_roles(rol, reason="Astra kayıtsız rolü")
                except discord.HTTPException:
                    pass
        kanal = uye.guild.get_channel(a["kanal"] or 0)
        if isinstance(kanal, discord.TextChannel):
            yetkili = f"<@&{a['yetkili']}>" if a["yetkili"] else "yetkililer"
            e = ui.embed("ana", f"{E.ZIL} Kayıt bekleniyor", f"{uye.mention} aramıza hoş geldin!\n{yetkili} seni kaydedecek: `/kayit isim yas`", ikon=False)
            try:
                await kanal.send(embed=e, allowed_mentions=discord.AllowedMentions(users=[uye], roles=True))
            except discord.HTTPException:
                pass

    @app_commands.command(name="kayit", description="Bir üyeyi kaydet (isim, yaş, rol).")
    @app_commands.describe(uye="Kaydedilecek üye", isim="İsim", yas="Yaş")
    @app_commands.guild_only()
    async def kayit(self, interaction: discord.Interaction, uye: discord.Member, isim: app_commands.Range[str, 2, 20], yas: app_commands.Range[int, 5, 99]):
        a = await self._ayar(interaction.guild_id)
        if not (a["uye"] and a["yetkili"]):
            await ui.yanitla(interaction, embed=ui.hata("Kayıt sistemi kurulu değil. Yönetici `/kayit-ayar roller` ile kursun."), gizli=True)
            return
        p = interaction.user.guild_permissions
        if not (p.administrator or p.manage_guild or any(r.id == a["yetkili"] for r in interaction.user.roles)):
            await ui.yanitla(interaction, embed=ui.hata("Kayıt yapma yetkin yok."), gizli=True)
            return
        if uye.bot:
            await ui.yanitla(interaction, embed=ui.hata("Botlar kaydedilemez."), gizli=True)
            return
        sorun = None
        if uye.id == interaction.user.id and not p.administrator:
            sorun = "Kendini kaydedemezsin."
        elif uye.top_role >= interaction.guild.me.top_role:
            sorun = "Bu üyenin rolü benimkinden yüksek."
        if sorun:
            await ui.yanitla(interaction, embed=ui.hata(sorun), gizli=True)
            return
        uye_rol = interaction.guild.get_role(a["uye"])
        kayitsiz = interaction.guild.get_role(a["kayitsiz"] or 0)
        if uye_rol is None or uye_rol >= interaction.guild.me.top_role:
            await ui.yanitla(interaction, embed=ui.hata("Üye rolü bulunamadı ya da benim rolümden yüksek."), gizli=True)
            return
        isim = isim.strip().title()
        takma = a["etiket"].replace("{isim}", isim).replace("{yas}", str(yas))[:32]
        notlar = []
        try:
            await uye.add_roles(uye_rol, reason=f"Kayıt: {interaction.user}")
            if kayitsiz and kayitsiz in uye.roles:
                await uye.remove_roles(kayitsiz, reason="Kayıt tamamlandı")
        except discord.HTTPException:
            await ui.yanitla(interaction, embed=ui.hata("Roller verilemedi. Rol sıralamamı ve izinlerimi kontrol et."), gizli=True)
            return
        try:
            await uye.edit(nick=takma, reason="Astra kayıt")
        except discord.HTTPException:
            notlar.append("takma ad değiştirilemedi")
        toplam = await self.bot.db.kayit_say(interaction.guild_id, interaction.user.id)
        e = ui.embed("basari", "Kayıt tamamlandı", f"{uye.mention} → **{takma}**\n{E.TAC} Kaydeden: {interaction.user.mention} (toplam **{toplam}**)")
        if notlar:
            e.set_footer(text=f"" + ", ".join(notlar))
        await ui.yanitla(interaction, embed=e)

    @app_commands.command(name="kayit-top", description="En çok kayıt yapan yetkililer.")
    @app_commands.guild_only()
    async def kayit_top(self, interaction: discord.Interaction):
        liste = await self.bot.db.kayit_siralama(interaction.guild_id)
        if not liste:
            await ui.yanitla(interaction, embed=ui.bilgi("Henüz kayıt yapılmamış."), gizli=True)
            return
        satir = [f"{E.MADALYA[i] if i < 3 else f'`{i + 1}.`'} <@{u}> — **{n}** kayıt" for i, (u, n) in enumerate(liste)]
        await ui.yanitla(interaction, embed=ui.embed("ana", "Kayıt liderleri", "\n".join(satir)))


async def setup(bot):
    await bot.add_cog(Kayit(bot))

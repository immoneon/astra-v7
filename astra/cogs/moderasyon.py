"""🛡️ Moderasyon: at, yasakla, sustur, uyar, temizle, kilitle ..."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.utils import hiyerarsi_hatasi, kes, sure_ayristir, sure_yaz

MAX_SUSTURMA = 28 * 86400


def _izinler(**kw):
    return app_commands.default_permissions(**kw)


class Moderasyon(commands.Cog, name="Moderasyon"):
    def __init__(self, bot):
        self.bot = bot

    # -- yardımcılar -------------------------------------------------------------
    async def _kontrol(self, interaction: discord.Interaction, uye: discord.Member) -> bool:
        sorun = hiyerarsi_hatasi(interaction.guild, interaction.user, uye)
        if sorun:
            await ui.yanitla(interaction, embed=ui.hata(sorun), gizli=True)
            return False
        return True

    async def _dm(self, uye: discord.abc.User, baslik: str, guild: discord.Guild, sebep: str) -> None:
        try:
            e = ui.uyari(f"**Sunucu:** {guild.name}\n**Sebep:** {kes(sebep, 500)}", baslik)
            await uye.send(embed=e)
        except (discord.Forbidden, discord.HTTPException):
            pass

    async def _log(self, interaction: discord.Interaction, eylem: str, hedef, sebep: str, ekstra: str = "") -> None:
        e = ui.embed("uyari", eylem)
        e.add_field(name="Hedef", value=f"{hedef.mention} (`{hedef.id}`)", inline=True)
        e.add_field(name="Yetkili", value=interaction.user.mention, inline=True)
        e.add_field(name="Sebep", value=kes(sebep, 900), inline=False)
        if ekstra:
            e.add_field(name="Ayrıntı", value=ekstra, inline=False)
        await self.bot.sunucu_logu(interaction.guild, e)

    async def _ceza(self, interaction, tur: str, uye, sebep: str | None, saniye: int | None = None, ekstra=None, kayit=True):
        no = await self.bot.db.ceza_kaydet(interaction.guild_id, uye.id, interaction.user.id, tur, sebep, saniye) if kayit else None
        av = getattr(getattr(uye, "display_avatar", None), "url", None)
        await ui.yanitla(interaction, embed=ui.ceza_embed(tur, uye.id, interaction.user.mention, kes(sebep, 500) if sebep else None,
                                                          saniye, ekstra, no, av))

    # -- komutlar ----------------------------------------------------------------
    @app_commands.command(name="at", description="Üyeyi sunucudan at.")
    @app_commands.describe(uye="Atılacak üye", sebep="Sebep")
    @app_commands.guild_only()
    @_izinler(kick_members=True)
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.checks.bot_has_permissions(kick_members=True)
    async def at(self, interaction: discord.Interaction, uye: discord.Member, sebep: str = "Sebep belirtilmedi"):
        if not await self._kontrol(interaction, uye):
            return
        await self._dm(uye, f"{ui.E.CEKIC} Sunucudan atıldın", interaction.guild, sebep)
        await uye.kick(reason=f"{interaction.user} • {sebep}"[:512])
        await self._ceza(interaction, "kick", uye, sebep)
        await self._log(interaction, f"{ui.E.CEKIC} Üye atıldı", uye, sebep)

    @app_commands.command(name="yasakla", description="Üyeyi sunucudan yasakla.")
    @app_commands.describe(uye="Yasaklanacak üye", sebep="Sebep", mesaj_sil="Kaç günlük mesajı silinsin (0-7)")
    @app_commands.guild_only()
    @_izinler(ban_members=True)
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.checks.bot_has_permissions(ban_members=True)
    async def yasakla(self, interaction: discord.Interaction, uye: discord.Member,
                      sebep: str = "Sebep belirtilmedi", mesaj_sil: app_commands.Range[int, 0, 7] = 0):
        if not await self._kontrol(interaction, uye):
            return
        await self._dm(uye, f"{ui.E.CEKIC} Sunucudan yasaklandın", interaction.guild, sebep)
        await uye.ban(reason=f"{interaction.user} • {sebep}"[:512], delete_message_seconds=mesaj_sil * 86400)
        await self._ceza(interaction, "ban", uye, sebep)
        await self._log(interaction, f"{ui.E.CEKIC} Üye yasaklandı", uye, sebep)

    @app_commands.command(name="yasak-kaldir", description="Kullanıcı kimliğiyle yasağı kaldır.")
    @app_commands.describe(kullanici_id="Yasaklı kullanıcının kimliği", sebep="Sebep")
    @app_commands.guild_only()
    @_izinler(ban_members=True)
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.checks.bot_has_permissions(ban_members=True)
    async def yasak_kaldir(self, interaction: discord.Interaction, kullanici_id: str, sebep: str = "Sebep belirtilmedi"):
        if not kullanici_id.strip().isdigit():
            await ui.yanitla(interaction, embed=ui.hata("Geçerli bir kullanıcı kimliği (sadece rakam) gir."), gizli=True)
            return
        kullanici = discord.Object(id=int(kullanici_id.strip()))
        try:
            await interaction.guild.unban(kullanici, reason=f"{interaction.user} • {sebep}"[:512])
        except discord.NotFound:
            await ui.yanitla(interaction, embed=ui.hata("Bu kimlikle yasaklı bir kullanıcı bulamadım."), gizli=True)
            return
        await ui.yanitla(interaction, embed=ui.ceza_embed("unban", kullanici.id, interaction.user.mention, sebep))
        await self._log(interaction, f"{ui.E.ACIK_KILIT} Yasak kaldırıldı", _Kimlik(kullanici.id), sebep)

    @app_commands.command(name="sustur", description="Üyeyi süreli sustur (timeout).")
    @app_commands.describe(uye="Susturulacak üye", sure="Süre: 10dk, 2sa, 1g, 1sa30dk ... (en fazla 28g)", sebep="Sebep")
    @app_commands.guild_only()
    @_izinler(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.checks.bot_has_permissions(moderate_members=True)
    async def sustur(self, interaction: discord.Interaction, uye: discord.Member, sure: str, sebep: str = "Sebep belirtilmedi"):
        saniye = sure_ayristir(sure)
        if not saniye:
            await ui.yanitla(interaction, embed=ui.hata("Süreyi anlayamadım. Örnekler: `10dk`, `2sa`, `1g`, `1sa30dk`"), gizli=True)
            return
        if saniye > MAX_SUSTURMA:
            await ui.yanitla(interaction, embed=ui.hata("En fazla **28 gün** susturabilirim."), gizli=True)
            return
        if not await self._kontrol(interaction, uye):
            return
        await uye.timeout(timedelta(seconds=saniye), reason=f"{interaction.user} • {sebep}"[:512])
        await self._dm(uye, f"{ui.E.SAAT} Susturuldun ({sure_yaz(saniye)})", interaction.guild, sebep)
        await self._ceza(interaction, "mute", uye, sebep, saniye)
        await self._log(interaction, f"{ui.E.SAAT} Üye susturuldu", uye, sebep, f"Süre: {sure_yaz(saniye)}")

    @app_commands.command(name="susturma-kaldir", description="Üyenin susturmasını kaldır.")
    @app_commands.describe(uye="Üye")
    @app_commands.guild_only()
    @_izinler(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.checks.bot_has_permissions(moderate_members=True)
    async def susturma_kaldir(self, interaction: discord.Interaction, uye: discord.Member):
        if not uye.is_timed_out():
            await ui.yanitla(interaction, embed=ui.uyari(f"{uye.mention} zaten susturulmamış."), gizli=True)
            return
        if not await self._kontrol(interaction, uye):
            return
        await uye.timeout(None, reason=f"{interaction.user} susturmayı kaldırdı")
        await ui.yanitla(interaction, embed=ui.ceza_embed("unmute", uye.id, interaction.user.mention,
                                                          avatar_url=uye.display_avatar.url))
        await self._log(interaction, f"{ui.E.ACIK_KILIT} Susturma kaldırıldı", uye, "—")

    @app_commands.command(name="uyar", description="Üyeye uyarı ver.")
    @app_commands.describe(uye="Uyarılacak üye", sebep="Sebep")
    @app_commands.guild_only()
    @_izinler(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def uyar(self, interaction: discord.Interaction, uye: discord.Member, sebep: app_commands.Range[str, 2, 500]):
        if not await self._kontrol(interaction, uye):
            return
        uid, toplam = await self.bot.db.uyari_ekle(interaction.guild_id, uye.id, interaction.user.id, sebep)
        await self._dm(uye, f"{ui.E.UYARI} Uyarı aldın", interaction.guild, sebep)
        await self._ceza(interaction, "warn", uye, sebep, ekstra=[("Toplam Uyarı", f"**{toplam}**", ui.E.DEFTER)])
        await self._log(interaction, f"{ui.E.UYARI} Uyarı verildi", uye, sebep, f"Uyarı #{uid} · toplam {toplam}")

    @app_commands.command(name="uyarilar", description="Üyenin uyarılarını listele.")
    @app_commands.describe(uye="Üye")
    @app_commands.guild_only()
    @_izinler(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def uyarilar(self, interaction: discord.Interaction, uye: discord.Member):
        liste = await self.bot.db.uyarilar(interaction.guild_id, uye.id)
        if not liste:
            await ui.yanitla(interaction, embed=ui.bilgi(f"{uye.mention} için kayıtlı uyarı yok {ui.E.YILDIZ}"), gizli=True)
            return
        satirlar = [f"**#{u['id']}** · <t:{u['zaman']}:d> · <@{u['mod_id']}>\n└ {kes(u['sebep'], 150)}" for u in liste[:10]]
        e = ui.embed("uyari", f"{uye.display_name} • uyarılar", "\n".join(satirlar))
        if len(liste) > 10:
            e.set_footer(text=f"son 10 / {len(liste)}")
        await ui.yanitla(interaction, embed=e, gizli=True)

    @app_commands.command(name="sicil", description="Üyenin ceza geçmişini göster.")
    @app_commands.describe(uye="Üye")
    @app_commands.guild_only()
    @_izinler(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def sicil(self, interaction: discord.Interaction, uye: discord.User):
        kayitlar = await self.bot.db.sicil_listele(interaction.guild_id, uye.id)
        if not kayitlar:
            await ui.yanitla(interaction, embed=ui.bilgi(f"<@{uye.id}> için kayıtlı ceza yok."), gizli=True)
            return
        satirlar = []
        for k in kayitlar:
            emoji, _, _ = ui.CEZA_TURLERI[k["tur"]] if k["tur"] in ui.CEZA_TURLERI else (ui.E.UYARI, 0, "")
            sure = f" · **{sure_yaz(k['saniye'])}**" if k["saniye"] else ""
            satirlar.append(f"{ui.E.OK} {emoji} **#{k['id']}** <t:{k['zaman']}:d> — {kes(k['sebep'] or '—', 80)}{sure}")
        e = ui.embed("bilgi", f"Ceza Sicili — {uye.display_name}", "\n".join(satirlar))
        e.set_thumbnail(url=uye.display_avatar.url)
        await ui.yanitla(interaction, embed=e, gizli=True)

    @app_commands.command(name="uyari-sil", description="Bir uyarıyı numarasıyla sil.")
    @app_commands.describe(numara="Uyarı numarası (/uyarilar'da görünür)")
    @app_commands.guild_only()
    @_izinler(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def uyari_sil(self, interaction: discord.Interaction, numara: app_commands.Range[int, 1, 2_000_000_000]):
        if await self.bot.db.uyari_sil(interaction.guild_id, numara):
            await ui.yanitla(interaction, embed=ui.basari(f"Uyarı **#{numara}** silindi."))
        else:
            await ui.yanitla(interaction, embed=ui.hata("Bu numarayla bu sunucuda bir uyarı bulamadım."), gizli=True)

    @app_commands.command(name="temizle", description="Kanaldaki son mesajları toplu sil.")
    @app_commands.describe(adet="Taranacak mesaj sayısı (1-100)", uye="Sadece bu üyenin mesajları")
    @app_commands.guild_only()
    @_izinler(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.checks.bot_has_permissions(manage_messages=True, read_message_history=True)
    async def temizle(self, interaction: discord.Interaction, adet: app_commands.Range[int, 1, 100], uye: discord.Member | None = None):
        await interaction.response.defer(ephemeral=True)
        kontrol = (lambda m: m.author.id == uye.id) if uye else None
        silinen = await interaction.channel.purge(limit=adet, check=kontrol, reason=f"{interaction.user} temizle")
        await interaction.followup.send(embed=ui.basari(f"**{len(silinen)}** mesaj süpürüldü {ui.E.KUL}\n(14 günden eski mesajlar silinemez.)"), ephemeral=True)

    @app_commands.command(name="yavas-mod", description="Kanalın yavaş modunu ayarla (0 = kapalı).")
    @app_commands.describe(saniye="0 - 21600")
    @app_commands.guild_only()
    @_izinler(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.checks.bot_has_permissions(manage_channels=True)
    async def yavas_mod(self, interaction: discord.Interaction, saniye: app_commands.Range[int, 0, 21600]):
        await interaction.channel.edit(slowmode_delay=saniye, reason=f"{interaction.user} yavaş mod")
        mesaj = "Yavaş mod kapatıldı." if saniye == 0 else f"Yavaş mod: **{sure_yaz(saniye)}**"
        await ui.yanitla(interaction, embed=ui.basari(mesaj, "Yavaş mod"))

    @app_commands.command(name="kilitle", description="Bu kanalı herkese kapat.")
    @app_commands.guild_only()
    @_izinler(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.checks.bot_has_permissions(manage_channels=True)
    async def kilitle(self, interaction: discord.Interaction):
        await self._kilit(interaction, False)

    @app_commands.command(name="kilit-ac", description="Kilitli kanalı yeniden aç.")
    @app_commands.guild_only()
    @_izinler(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.checks.bot_has_permissions(manage_channels=True)
    async def kilit_ac(self, interaction: discord.Interaction):
        await self._kilit(interaction, True)

    async def _kilit(self, interaction: discord.Interaction, acik: bool):
        kanal = interaction.channel
        if not isinstance(kanal, (discord.TextChannel, discord.Thread, discord.VoiceChannel, discord.StageChannel)) or isinstance(kanal, discord.Thread):
            await ui.yanitla(interaction, embed=ui.hata("Bu kanal türü kilitlenemez."), gizli=True)
            return
        herkes = interaction.guild.default_role
        yazma = kanal.overwrites_for(herkes)
        yazma.send_messages = None if acik else False
        await kanal.set_permissions(herkes, overwrite=yazma, reason=f"{interaction.user} kilit")
        if acik:
            await ui.yanitla(interaction, embed=ui.basari(f"{ui.E.ACIK_KILIT} Kanal yeniden açıldı.", "Kilit açıldı"))
        else:
            await ui.yanitla(interaction, embed=ui.uyari(f"{ui.E.KILIT} Bu kanal kilitlendi. Açmak için `/kilit-ac`.", "Kanal kilitlendi"))


class _Kimlik:
    """Sunucuda olmayan kullanıcı için log satırında kullanılan minimal nesne."""
    def __init__(self, uid: int):
        self.id = uid
        self.mention = f"<@{uid}>"


async def setup(bot):
    await bot.add_cog(Moderasyon(bot))

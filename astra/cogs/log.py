"""📜 Log sistemi: mesaj, üye, rol/kanal, ses ve yasak olayları — kategori kategori açılıp kapanır."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.utils import kes

E = ui.E
KATEGORILER = {
    "mesaj": ("Mesajlar", "💬", "Silinen ve düzenlenen mesajlar"),
    "uye": ("Üyeler", "👥", "Giriş, çıkış, takma ad ve rol değişimi"),
    "sunucu": ("Sunucu", "🏛️", "Rol ve kanal oluşturma/silme"),
    "ses": ("Ses", "🔊", "Ses kanalına giriş/çıkış/geçiş"),
    "ceza": ("Cezalar", "🔨", "Yasaklama ve yasak kaldırma"),
}
VARSAYILAN = {k: True for k in KATEGORILER}


class LogPaneli(discord.ui.View):
    def __init__(self, cog: "Log", sahip_id: int, guild_id: int, ayar: dict):
        super().__init__(timeout=300)
        self.cog, self.sahip_id, self.guild_id, self.ayar = cog, sahip_id, guild_id, ayar
        for i, (k, (ad, ik, _)) in enumerate(KATEGORILER.items()):
            self.add_item(LogDugme(k, ad, ik, ayar.get(k, True), i // 3))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.sahip_id:
            await interaction.response.send_message(embed=ui.uyari("Bu panel sana ait."), ephemeral=True)
            return False
        return True

    def embed(self, kanal_id: int | None) -> discord.Embed:
        satir = [f"{'🟢' if self.ayar.get(k, True) else '⚫'} {ik} **{ad}** — {acik}" for k, (ad, ik, acik) in KATEGORILER.items()]
        e = ui.embed("ana", "Log paneli", "\n".join(satir))
        e.add_field(name="Log kanalı", value=f"<#{kanal_id}>" if kanal_id else "ayarlı değil · `/kurulum log`", inline=False)
        return e


class LogDugme(discord.ui.Button):
    def __init__(self, k: str, ad: str, ik: str, acik: bool, row: int):
        super().__init__(label=ad, emoji=ik, row=row, style=discord.ButtonStyle.success if acik else discord.ButtonStyle.secondary)
        self.k = k

    async def callback(self, interaction: discord.Interaction):
        v: LogPaneli = self.view
        v.ayar[self.k] = not v.ayar.get(self.k, True)
        await v.cog.bot.db.json_yaz(v.guild_id, "log", v.ayar)
        self.style = discord.ButtonStyle.success if v.ayar[self.k] else discord.ButtonStyle.secondary
        ayar = await v.cog.bot.db.ayarlar(v.guild_id)
        await interaction.response.edit_message(embed=v.embed(ayar.get("log_kanal")), view=v)


class Log(commands.Cog, name="Log"):
    def __init__(self, bot):
        self.bot = bot
        self.onbellek: dict[int, dict] = {}

    async def _acik(self, guild: discord.Guild, kategori: str) -> bool:
        if guild.id not in self.onbellek:
            self.onbellek[guild.id] = await self.bot.db.json_getir(guild.id, "log", VARSAYILAN)
        return self.onbellek[guild.id].get(kategori, True)

    async def _gonder(self, guild: discord.Guild, kategori: str, e: discord.Embed) -> None:
        if await self._acik(guild, kategori):
            await self.bot.sunucu_logu(guild, e)

    @app_commands.command(name="log-panel", description="Hangi olayların loglanacağını ayarla (yönetici).")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def panel(self, interaction: discord.Interaction):
        ayar = await self.bot.db.json_getir(interaction.guild_id, "log", VARSAYILAN)
        v = LogPaneli(self, interaction.user.id, interaction.guild_id, ayar)
        self.onbellek[interaction.guild_id] = ayar
        s = await self.bot.db.ayarlar(interaction.guild_id)
        await interaction.response.send_message(embed=v.embed(s.get("log_kanal")), view=v, ephemeral=True)

    # -- mesajlar ----------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_message_delete(self, m: discord.Message):
        if m.guild is None or m.author.bot:
            return
        s = await self.bot.db.ayarlar(m.guild.id)
        if m.channel.id == s.get("log_kanal"):
            return
        e = ui.embed("hata", f"{E.KUL} Mesaj silindi")
        e.add_field(name="Yazar", value=f"{m.author.mention} (`{m.author.id}`)", inline=True)
        e.add_field(name="Kanal", value=m.channel.mention, inline=True)
        e.add_field(name="İçerik", value=kes(discord.utils.escape_markdown(m.content) or "_(metin yok)_", 1000), inline=False)
        if m.attachments:
            e.add_field(name="Ekler", value="\n".join(a.filename for a in m.attachments[:5]), inline=False)
        await self._gonder(m.guild, "mesaj", e)

    @commands.Cog.listener()
    async def on_message_edit(self, once: discord.Message, sonra: discord.Message):
        if once.guild is None or once.author.bot or once.content == sonra.content:
            return
        e = ui.embed("bilgi", f"{E.DEFTER} Mesaj düzenlendi", f"[Mesaja git]({sonra.jump_url})")
        e.add_field(name="Yazar", value=f"{once.author.mention}", inline=True)
        e.add_field(name="Kanal", value=once.channel.mention, inline=True)
        e.add_field(name="Önce", value=kes(discord.utils.escape_markdown(once.content) or "_(boş)_", 900), inline=False)
        e.add_field(name="Sonra", value=kes(discord.utils.escape_markdown(sonra.content) or "_(boş)_", 900), inline=False)
        await self._gonder(once.guild, "mesaj", e)

    # -- üyeler ------------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_member_join(self, u: discord.Member):
        e = ui.embed("basari", f"{E.KAYAN} Üye katıldı", f"{u.mention} (`{u.id}`)\nHesap: {discord.utils.format_dt(u.created_at, 'R')}")
        e.set_thumbnail(url=u.display_avatar.url)
        await self._gonder(u.guild, "uye", e)

    @commands.Cog.listener()
    async def on_member_remove(self, u: discord.Member):
        roller = ", ".join(r.mention for r in u.roles[1:6]) or "—"
        e = ui.embed("uyari", f"{E.KOMET} Üye ayrıldı", f"{u.mention} (`{u.id}`)\nRoller: {roller}")
        e.set_thumbnail(url=u.display_avatar.url)
        await self._gonder(u.guild, "uye", e)

    @commands.Cog.listener()
    async def on_member_update(self, once: discord.Member, sonra: discord.Member):
        if once.nick != sonra.nick:
            e = ui.embed("bilgi", f"{E.DEFTER} Takma ad değişti", f"{sonra.mention}\n`{once.nick or once.name}` → `{sonra.nick or sonra.name}`")
            await self._gonder(sonra.guild, "uye", e)
        eklenen = [r for r in sonra.roles if r not in once.roles]
        silinen = [r for r in once.roles if r not in sonra.roles]
        if eklenen or silinen:
            e = ui.embed("bilgi", f"{E.HEDIYE} Roller değişti", sonra.mention)
            if eklenen:
                e.add_field(name="Eklendi", value=", ".join(r.mention for r in eklenen), inline=True)
            if silinen:
                e.add_field(name="Alındı", value=", ".join(r.mention for r in silinen), inline=True)
            await self._gonder(sonra.guild, "uye", e)

    # -- sunucu ------------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_guild_role_create(self, r: discord.Role):
        await self._gonder(r.guild, "sunucu", ui.embed("basari", f"{E.HEDIYE} Rol oluşturuldu", f"{r.mention} (`{r.name}`)"))

    @commands.Cog.listener()
    async def on_guild_role_delete(self, r: discord.Role):
        await self._gonder(r.guild, "sunucu", ui.embed("hata", f"{E.KUL} Rol silindi", f"`{r.name}`"))

    @commands.Cog.listener()
    async def on_guild_channel_create(self, k):
        await self._gonder(k.guild, "sunucu", ui.embed("basari", f"{E.GEZEGEN} Kanal oluşturuldu", f"{k.mention} (`{k.name}`)"))

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, k):
        await self._gonder(k.guild, "sunucu", ui.embed("hata", f"{E.KUL} Kanal silindi", f"`#{k.name}`"))

    # -- ses ---------------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_voice_state_update(self, u: discord.Member, once: discord.VoiceState, sonra: discord.VoiceState):
        if once.channel == sonra.channel:
            return
        if once.channel is None:
            govde, tur = f"{u.mention} → {sonra.channel.mention} kanalına girdi", "basari"
        elif sonra.channel is None:
            govde, tur = f"{u.mention} {once.channel.mention} kanalından çıktı", "uyari"
        else:
            govde, tur = f"{u.mention}: {once.channel.mention} → {sonra.channel.mention}", "bilgi"
        await self._gonder(u.guild, "ses", ui.embed(tur, f"{E.UYDU} Ses", govde))

    # -- cezalar -----------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, u: discord.User):
        await self._gonder(guild, "ceza", ui.embed("hata", f"{E.CEKIC} Yasaklandı", f"{u.mention} (`{u.id}`)"))

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, u: discord.User):
        await self._gonder(guild, "ceza", ui.embed("basari", f"{E.ACIK_KILIT} Yasak kalktı", f"{u.mention} (`{u.id}`)"))


async def setup(bot):
    await bot.add_cog(Log(bot))

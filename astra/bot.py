"""Astra — başlangıç dosyası. Çalıştır:  python bot.py"""
from __future__ import annotations

import asyncio
import logging
import sys

import discord
from discord import app_commands
from discord.ext import commands

import config
from core import ui
from core.db import Veritabani
from core.gorunum import GorunumDeposu
from core.pix import PixIstemci

UZANTILAR = [
    "cogs.genel", "cogs.yapayzeka", "cogs.moderasyon", "cogs.seviye",
    "cogs.ekonomi", "cogs.arac", "cogs.eglence", "cogs.sunucu",
    "cogs.satranc", "cogs.modeller", "cogs.gorsel", "cogs.arena", "cogs.guard", "cogs.kayit",
    "cogs.gorunum", "cogs.log", "cogs.cekilis", "cogs.sosyal", "cogs.oy", "cogs.yonetici",
]
KORUNAN_KOMUTLAR = config.KORUNAN_KOMUTLAR

log = logging.getLogger("astra")


class AstraTree(app_commands.CommandTree):
    """Her slash komutundan önce: bot yasağı ve sunucuya özel komut kapatma kontrolü."""

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        bot = interaction.client
        if bot.sahip_mi(interaction.user.id):
            return True
        sebep = None
        if interaction.user.id in bot.yasakli["kullanici"]:
            sebep = "Astra'yı kullanman engellenmiş."
        elif interaction.guild_id and interaction.guild_id in bot.yasakli["sunucu"]:
            sebep = "Bu sunucunun Astra'yı kullanması engellenmiş."
        elif interaction.guild_id and interaction.command is not None:
            kok = interaction.command.qualified_name.split(" ")[0]
            if kok in bot.kapali.get(interaction.guild_id, ()) and kok not in KORUNAN_KOMUTLAR:
                sebep = f"`/{kok}` komutu bu sunucuda yöneticiler tarafından kapatılmış."
        if sebep:
            await ui.yanitla(interaction, embed=ui.hata(sebep, "Komut kullanılamıyor"), gizli=True)
            return False
        return True


class Astra(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = config.INTENT_MESSAGE_CONTENT
        intents.members = config.INTENT_MEMBERS
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions.none(),   # AI yanıtı asla kimseyi/rolü etiketleyemez
            status=discord.Status.online,
            tree_cls=AstraTree,
        )
        self.yasakli: dict[str, dict[int, str]] = {"kullanici": {}, "sunucu": {}}
        self.kapali: dict[int, set[str]] = {}
        self.db = Veritabani(config.DB_PATH)
        self.gorunum = GorunumDeposu(self, config.BASE_DIR / "data" / "arkaplan")
        self.pix = PixIstemci(config.PIXAPI, config.PIXROUTER_BASE_URL, config.AI_MODEL, config.AI_ZAMAN_ASIMI)

    def sahip_mi(self, user_id: int) -> bool:
        return user_id in config.OWNER_IDS

    async def premium_mi(self, user_id: int) -> bool:
        return self.sahip_mi(user_id) or bool(await self.db.premium_bitis(user_id))

    async def model_secenekleri(self) -> list[dict]:
        """Katalog doluysa yalnızca katalog modelleri; boşsa PixRouter'ın canlı listesi (hepsi ücretsiz)."""
        katalog = await self.db.model_listele()
        if katalog:
            return katalog
        return [{"model_id": m, "ad": m, "pro": 0, "fiyat": 0} for m in await self.pix.modeller()]

    async def onbellek_yenile(self) -> None:
        self.yasakli = await self.db.yasaklilar()
        self.kapali = await self.db.komut_kapalilar()

    async def on_guild_join(self, guild: discord.Guild):
        if guild.id in self.yasakli["sunucu"]:
            await guild.leave()

    async def setup_hook(self):
        await self.onbellek_yenile()
        for uzanti in UZANTILAR:
            await self.load_extension(uzanti)
        self.tree.on_error = self.komut_hatasi
        if config.SYNC_COMMANDS:
            if config.DEV_GUILD_ID:
                hedef = discord.Object(id=config.DEV_GUILD_ID)
                self.tree.copy_global_to(guild=hedef)
                komutlar = await self.tree.sync(guild=hedef)
            else:
                komutlar = await self.tree.sync()
            log.info("%d slash komutu senkronlandı.", len(komutlar))

    async def on_ready(self):
        if not config.OWNER_IDS:       # ASTRA_OWNER_IDS boşsa uygulama sahibi (ya da ekip üyeleri) sahip sayılır
            try:
                bilgi = await self.application_info()
                config.OWNER_IDS |= {m.id for m in bilgi.team.members} if bilgi.team else {bilgi.owner.id}
            except discord.HTTPException:
                pass
        log.info("🌌 Astra hazır: %s (%d sunucu) · PixRouter: %s", self.user, len(self.guilds), "bağlı" if self.pix.hazir else "ANAHTAR YOK")

    async def close(self):
        await self.pix.kapat()
        await super().close()
        self.db.kapat()

    async def sunucu_logu(self, guild: discord.Guild, embed: discord.Embed) -> None:
        """Sunucunun log kanalı ayarlıysa oraya embed gönderir."""
        ayar = await self.db.ayarlar(guild.id)
        kanal = guild.get_channel(ayar.get("log_kanal") or 0)
        if isinstance(kanal, discord.TextChannel):
            try:
                await kanal.send(embed=embed)
            except discord.HTTPException:
                pass

    async def komut_hatasi(self, interaction: discord.Interaction, hata: app_commands.AppCommandError):
        hata = getattr(hata, "original", hata)
        if isinstance(hata, app_commands.MissingPermissions):
            gerekli = ", ".join(f"`{p}`" for p in hata.missing_permissions)
            e = ui.hata(f"Bu komut için şu yetkiye ihtiyacın var: {gerekli}", "Yetkin yok")
        elif isinstance(hata, app_commands.BotMissingPermissions):
            gerekli = ", ".join(f"`{p}`" for p in hata.missing_permissions)
            e = ui.hata(f"Bu işlem için bana şu yetki lazım: {gerekli}", "Yetkim yok")
        elif isinstance(hata, app_commands.CommandOnCooldown):
            e = ui.uyari(f"Biraz yavaş! **{hata.retry_after:.0f} sn** sonra tekrar dene.")
        elif isinstance(hata, app_commands.NoPrivateMessage):
            e = ui.hata("Bu komut sadece sunucuda kullanılabilir.")
        elif isinstance(hata, discord.Forbidden):
            e = ui.hata("Discord bu işleme izin vermedi. Rolümün yeterince yüksek olduğundan emin ol.", "Erişim reddedildi")
        elif isinstance(hata, app_commands.CheckFailure):
            e = ui.hata("Bu komutu şu an kullanamazsın.")
        else:
            log.exception("Komut hatası (%s)", getattr(interaction.command, "qualified_name", "?"), exc_info=hata)
            e = ui.hata("Beklenmedik bir hata oldu. Biraz sonra tekrar dene.")
        try:
            await ui.yanitla(interaction, embed=e, gizli=True)
        except discord.HTTPException:
            pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not config.TOKEN:
        sys.exit("HATA: ASTRA_TOKEN tanımlı değil. .env.example dosyasını .env olarak kopyalayıp doldur.")
    if not config.PIXAPI:
        log.warning("PIXAPI tanımlı değil — AI komutları çalışmayacak (diğer komutlar çalışır).")
    bot = Astra()
    try:
        bot.run(config.TOKEN, log_handler=None)
    except discord.PrivilegedIntentsRequired:
        sys.exit("HATA: Developer Portal > Bot > Privileged Gateway Intents bölümünden 'Server Members' ve 'Message Content' "
                 "seçeneklerini aç, ya da .env'de ASTRA_MEMBERS=0 / ASTRA_MESSAGE_CONTENT=0 yap.")


if __name__ == "__main__":
    main()

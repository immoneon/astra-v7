"""🌌 Genel: yardım, bilgi komutları, durum döngüsü."""
from __future__ import annotations

import itertools
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
from core import ui

E = ui.E

YARDIM = {
    "ai": (f"{E.BEYIN} Yapay Zeka", [
        ("/sor · /cevir · /ozetle · /ilham", "Soru, çeviri, özet, yaratıcı yazı"),
        ("/ara", "İnternette ara, kaynaklı özet"), ("/ciz", "Metinden görsel üret"),
        ("/arena", "İki modeli yan yana karşılaştır"), ("/model liste · sec · sifirla", "Kişisel model seç"),
        ("/premium", "Premium durumun"), ("@Astra", "Bahsedince sohbet eder"),
        ("/ai-ayar", "Kanal, kişilik, model (yönetici)"), ("/ai-sifirla", "Kanal hafızasını sil")]),
    "mod": (f"{E.KALKAN} Moderasyon", [
        ("/at · /yasakla · /yasak-kaldir", "Üye cezaları"), ("/sustur · /susturma-kaldir", "Timeout"),
        ("/uyar · /uyarilar · /uyari-sil", "Uyarı sistemi"), ("/temizle · /snipe", "Mesaj temizliği / son silinen"),
        ("/yavas-mod · /kilitle · /kilit-ac", "Kanal kontrolü")]),
    "guard": (f"{E.KILIT} Guard", [
        ("/guard panel", "Flood, link, davet, kelime, caps, etiket koruması"),
        ("/guard flood-ayar · kelime-ekle · link-izin", "İnce ayarlar"), ("/guard muaf-rol · muaf-kanal", "Muafiyetler"),
        ("/guard toplu-yasak · toplu-at", "Kimlik listesiyle toplu ceza"), ("/guard yedek-al · yedek-yukle", "Rol/kanal yedeği"),
        ("/log-panel", "Log kategorileri"), ("/komut kapat · ac", "Komutu sunucuda kapat")]),
    "seviye": (f"{E.KAYAN} Seviye & Profil", [
        ("/profil · /seviye", "Canvas profil / seviye kartı"), ("/siralama", "Görsel sıralama kartı"),
        ("/arkaplan yukle · tema · animasyon · sifirla", "Kartına özel .png/.jpg/.gif arka plan"),
        ("/sunucu-gorunum", "Sunucu kartları için arka plan/tema (yönetici)"),
        ("/seviye-odul", "Seviyeye rol ödülü"), ("/seviye-duyuru", "Duyuruyu aç/kapat")]),
    "eko": (f"{E.PARA} Yıldız Tozu", [
        ("/gunluk · /bakiye · /gonder", "Günlük ödül, cüzdan, transfer"), ("/yazitura", "Bahis oyna"),
        ("/piyango al · durum", "Günlük piyango"), ("/zenginler", "Liderlik"), ("/oy", "Oy ver, toz kazan")]),
    "sosyal": (f"{E.GEZEGEN} Topluluk", [
        ("/cekilis baslat · bitir · yeniden-cek", "Düğmeli çekiliş"), ("/dogumgunu ayarla · liste · kanal", "Doğum günleri"),
        ("/sayisay", "Sayı sayma oyunu"), ("/afk", "AFK ol"), ("/satranc meydan-oku · hamle", "Satranç (oyuncu ya da Astra'ya karşı)")]),
    "kayit": (f"{E.DEFTER} Kayıt", [
        ("/kayit", "Üyeyi kaydet (isim, yaş, rol)"), ("/kayit-top", "Yetkili sıralaması"),
        ("/kayit-ayar roller · kanal · etiket", "Kurulum (yönetici)")]),
    "arac": (f"{E.TELESKOP} Araçlar", [
        ("/anket", "Tepkili anket"), ("/hatirlat · /hatirlatmalar", "Hatırlatıcı"),
        ("/avatar · /kullanici · /sunucu", "Bilgi komutları"), ("/zar · /8top · /sec", "Eğlence")]),
    "kurulum": (f"{E.UYDU} Kurulum", [
        ("/kurulum karsilama", "Karşılama kanalı + mesaj"), ("/kurulum otorol", "Girene otomatik rol"),
        ("/kurulum log", "Log / moderasyon kayıt kanalı"), ("/kurulum durum", "Mevcut ayarlar")]),
}


class YardimSecim(discord.ui.Select):
    def __init__(self):
        secenekler = [discord.SelectOption(label=ad.split(" ", 1)[1], value=k, emoji=ad.split(" ", 1)[0])
                      for k, (ad, _) in YARDIM.items()]
        super().__init__(placeholder="Bir kategori seç…", options=secenekler)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.edit_message(embed=yardim_embed(self.values[0]), view=self.view)


class YardimGorunum(discord.ui.View):
    def __init__(self, sahip_id: int):
        super().__init__(timeout=180)
        self.sahip_id = sahip_id
        self.mesaj: discord.Message | None = None
        self.add_item(YardimSecim())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.sahip_id:
            await interaction.response.send_message(embed=ui.uyari("Bu menü sana ait değil. `/yardim` yazıp kendi menünü aç."), ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        for c in self.children:
            c.disabled = True
        if self.mesaj:
            try:
                await self.mesaj.edit(view=self)
            except discord.HTTPException:
                pass


def yardim_embed(anahtar: str | None = None) -> discord.Embed:
    if anahtar is None:
        e = ui.embed("ana", f"{E.ASTRA} Astra Yardım", (
            f"{E.YILDIZ} Merhaba! Ben **Astra**, sunucunun yapay zeka destekli yoldaşıyım.\n\n"
            "Aşağıdaki menüden bir kategori seç ve komutlara göz at.\n"
            f"{E.BILGI} Ayrıca **@Astra** yazarak benimle doğrudan sohbet edebilirsin."))
        return e
    ad, komutlar = YARDIM[anahtar]
    return ui.embed("ana", ad, "\n".join(f"{E.OK} `{k}` — {a}" for k, a in komutlar), ikon=False)


class Genel(commands.Cog, name="Genel"):
    def __init__(self, bot):
        self.bot = bot
        self.baslangic = time.time()
        self.durumlar = itertools.cycle(["/yardim ✨", "yıldızları izliyor 🔭", "@Astra ile sohbet 🌌", "/sor 🧠"])
        self.durum_dongusu.start()

    def cog_unload(self):
        self.durum_dongusu.cancel()

    @tasks.loop(minutes=3)
    async def durum_dongusu(self):
        metin = next(self.durumlar)
        if "🌌" in metin or "✨" in metin:
            metin = f"{len(self.bot.guilds)} sunucu · {metin}"
        await self.bot.change_presence(activity=discord.CustomActivity(name=metin))

    @durum_dongusu.before_loop
    async def _bekle(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="yardim", description="Astra'nın komut rehberi.")
    async def yardim(self, interaction: discord.Interaction):
        g = YardimGorunum(interaction.user.id)
        await interaction.response.send_message(embed=yardim_embed(), view=g)
        g.mesaj = await interaction.original_response()

    @app_commands.command(name="ping", description="Gecikmeyi ölç.")
    async def ping(self, interaction: discord.Interaction):
        ms = round(self.bot.latency * 1000)
        await ui.yanitla(interaction, embed=ui.embed("bilgi", "Pong!", f"{E.UYDU} Ağ geçidi gecikmesi: **{ms} ms**"))

    @app_commands.command(name="astra", description="Astra hakkında bilgi.")
    async def astra(self, interaction: discord.Interaction):
        sn = int(time.time() - self.baslangic)
        g, s, d = sn // 86400, sn % 86400 // 3600, sn % 3600 // 60
        e = ui.embed("ana", "Astra", f"{E.YILDIZ} Yapay zeka destekli, hafif ve zarif Discord yoldaşı.")
        e.add_field(name=f"{E.GEZEGEN} Sunucu", value=str(len(self.bot.guilds)), inline=True)
        e.add_field(name=f"{E.UYDU} Gecikme", value=f"{round(self.bot.latency * 1000)} ms", inline=True)
        e.add_field(name=f"{E.SAAT} Çalışma", value=f"{g}g {s}sa {d}dk", inline=True)
        e.add_field(name=f"{E.BEYIN} Model", value=f"`{config.AI_MODEL}`", inline=True)
        e.add_field(name=f"{E.BOT} AI", value="PixRouter ✅" if self.bot.pix.hazir else "PixRouter ❌ (anahtar yok)", inline=True)
        if self.bot.user:
            e.set_thumbnail(url=self.bot.user.display_avatar.url)
        await ui.yanitla(interaction, embed=e)

    @app_commands.command(name="avatar", description="Bir kullanıcının profil resmini göster.")
    async def avatar(self, interaction: discord.Interaction, uye: discord.User | None = None):
        uye = uye or interaction.user
        e = ui.embed("ana", f"{uye.display_name} • avatar", ikon=False)
        e.set_image(url=uye.display_avatar.with_size(1024).url)
        await ui.yanitla(interaction, embed=e)

    @app_commands.command(name="kullanici", description="Üye bilgisi.")
    @app_commands.guild_only()
    async def kullanici(self, interaction: discord.Interaction, uye: discord.Member | None = None):
        uye = uye or interaction.user
        e = ui.embed("ana", uye.display_name)
        e.set_thumbnail(url=uye.display_avatar.url)
        e.add_field(name="Kimlik", value=f"`{uye.id}`", inline=True)
        e.add_field(name="Hesap", value=discord.utils.format_dt(uye.created_at, "D"), inline=True)
        if uye.joined_at:
            e.add_field(name="Katılım", value=discord.utils.format_dt(uye.joined_at, "D"), inline=True)
        roller = [r.mention for r in reversed(uye.roles) if not r.is_default()][:10]
        e.add_field(name=f"Roller ({len(uye.roles) - 1})", value=" ".join(roller) or "—", inline=False)
        await ui.yanitla(interaction, embed=e)

    @app_commands.command(name="sunucu", description="Sunucu bilgisi.")
    @app_commands.guild_only()
    async def sunucu(self, interaction: discord.Interaction):
        g = interaction.guild
        e = ui.embed("ana", g.name)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        e.add_field(name=f"{E.TAC} Sahip", value=f"<@{g.owner_id}>", inline=True)
        e.add_field(name="Üye", value=str(g.member_count), inline=True)
        e.add_field(name="Kanal", value=str(len(g.channels)), inline=True)
        e.add_field(name="Rol", value=str(len(g.roles) - 1), inline=True)
        e.add_field(name="Boost", value=f"{g.premium_subscription_count} (seviye {g.premium_tier})", inline=True)
        e.add_field(name="Kuruluş", value=discord.utils.format_dt(g.created_at, "D"), inline=True)
        await ui.yanitla(interaction, embed=e)


async def setup(bot):
    await bot.add_cog(Genel(bot))

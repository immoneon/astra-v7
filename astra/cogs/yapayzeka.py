"""🧠 Yapay zeka: /sor, /cevir, /ozetle, /ilham, sohbet kanalı ve bahsedilme ile sohbet."""
from __future__ import annotations

import re
import time
from collections import OrderedDict, deque

import discord
from discord import app_commands
from discord.ext import commands

import config
from core import ui
from core.pix import PixHatasi
from core.utils import bugun_utc, kes, parcala

TEMEL_KISILIK = (
    "Sen Astra'sın: Discord sunucularında yaşayan sakin, meraklı ve hafif esprili bir yapay zeka yoldaşısın. "
    "Kullanıcıyla aynı dilde konuş (varsayılan Türkçe). Kısa, net ve samimi ol; gerekirse kısa maddeler kullan. "
    "Discord markdown'ını (kalın, kod bloğu) kullanabilirsin. Bilmediğin şeyi uydurma, emin değilsen söyle. "
    "Tehlikeli, yasa dışı ya da başkasına zarar verecek taleplere yardım etme. "
    "@everyone, @here veya rol etiketi yazma."
)

DILLER = [
    "Türkçe", "İngilizce", "Almanca", "İspanyolca", "Fransızca",
    "İtalyanca", "Rusça", "Japonca", "Korece", "Arapça",
]
ILHAM_TURLERI = ["şiir", "kısa hikaye", "fıkra", "slogan", "rap sözü", "haiku", "bilmece"]

HAFIZA_MESAJ = 12            # kanal başına tutulan mesaj
HAFIZA_KANAL = 300           # en fazla kaç kanalın hafızası tutulur
KULLANICI_BEKLEME = 4.0      # saniye
_BAHSETME = re.compile(r"<@!?\d+>")


class YapayZeka(commands.Cog, name="Yapay Zeka"):
    def __init__(self, bot):
        self.bot = bot
        self.hafiza: OrderedDict[int, deque] = OrderedDict()
        self.son_istek: dict[int, float] = {}

    # ------------------------------------------------------------------ çekirdek
    async def _model(self, guild_id: int | None, user_id: int | None = None) -> str:
        """Öncelik: kullanıcının kişisel modeli > sunucu modeli > varsayılan."""
        if user_id:
            kisisel = await self.bot.db.kullanici_model_getir(user_id)
            if kisisel:
                return kisisel
        if guild_id:
            ayar = await self.bot.db.ayarlar(guild_id)
            if ayar.get("ai_model"):
                return ayar["ai_model"]
        return config.AI_MODEL

    async def _sistem(self, guild: discord.Guild | None, ekstra: str = "") -> str:
        metin = TEMEL_KISILIK
        if guild:
            ayar = await self.bot.db.ayarlar(guild.id)
            if ayar.get("ai_kisilik"):
                metin += f"\n\nBu sunucu için ek yönergeler:\n{ayar['ai_kisilik']}"
            metin += f"\n\nŞu an '{guild.name}' sunucusundasın."
        if ekstra:
            metin += f"\n\n{ekstra}"
        return metin

    def _bekleme_kontrol(self, user_id: int) -> float:
        """Kalan bekleme süresi (saniye). 0 ise geçebilir."""
        simdi = time.monotonic()
        kalan = KULLANICI_BEKLEME - (simdi - self.son_istek.get(user_id, 0.0))
        if kalan > 0:
            return kalan
        self.son_istek[user_id] = simdi
        if len(self.son_istek) > 5000:
            esik = simdi - 60
            self.son_istek = {k: v for k, v in self.son_istek.items() if v > esik}
        return 0.0

    async def calistir(self, user_id: int, guild_id: int | None, mesajlar: list[dict], *,
                       sicaklik: float = 0.7, max_token: int = 1024, model: str | None = None) -> str:
        """Günlük hakkı ve (Pro+ ise) Yıldız Tozu ücretini düşer, PixRouter'ı çağırır; hata olursa ikisini de iade eder."""
        model = model or await self._model(guild_id, user_id)
        sahip = user_id in config.OWNER_IDS
        premium = sahip or await self.bot.premium_mi(user_id)
        gun = bugun_utc()
        limit = config.AI_GUNLUK_LIMIT * (config.PREMIUM_LIMIT_CARPAN if premium else 1)
        izin, adet = await self.bot.db.ai_hakki_kullan(user_id, gun, 0 if sahip else limit)
        if not izin:
            raise PixHatasi("limit_gunluk", f"{adet}")
        ucret = 0
        kayit = await self.bot.db.model_getir(model)
        if kayit and kayit["pro"] and kayit["fiyat"] > 0 and not premium:
            ucret = kayit["fiyat"]
            if await self.bot.db.toz_degistir(user_id, -ucret) is None:
                await self.bot.db.ai_hakki_iade(user_id, gun)
                raise PixHatasi("toz", str(ucret))
        try:
            return await self.bot.pix.sohbet(mesajlar, model=model, sicaklik=sicaklik, max_token=max_token)
        except PixHatasi:
            await self.bot.db.ai_hakki_iade(user_id, gun)
            if ucret:
                await self.bot.db.toz_degistir(user_id, ucret)
            raise

    def _hata_embed(self, e: PixHatasi) -> discord.Embed:
        if e.tur == "limit_gunluk":
            return ui.uyari(
                f"Bugünlük AI hakkın doldu (**{config.AI_GUNLUK_LIMIT}** istek). Yarın yıldızlar yeniden doğar. {ui.E.AY}",
                "Günlük sınır")
        if e.tur == "toz":
            return ui.uyari(
                f"Bu **Pro+** modelin her isteği {ui.E.YILDIZ} **{e.detay}** Yıldız Tozu. Bakiyen yetmiyor; `/gunluk` ile topla, "
                f"ucuz bir model seç (`/model sec`) ya da Premium'a geç {ui.E.TAC}.", "Yıldız Tozu yetersiz")
        return ui.hata(e.kullanici_mesaji, "AI yanıt veremedi")

    async def _embed_yanit(self, interaction: discord.Interaction, baslik: str, metin: str, model: str) -> None:
        parcalar = parcala(metin, 3900) or ["(boş)"]
        e = ui.embed("ana", baslik, parcalar[0])
        e.set_footer(text=f"{model}")
        await interaction.followup.send(embed=e)
        for p in parcalar[1:]:
            await interaction.followup.send(embed=ui.embed("ana", aciklama=p, ikon=False))

    async def _slash_ai(self, interaction: discord.Interaction, baslik: str, sistem_ek: str, kullanici_metni: str, *,
                        gizli: bool = False, sicaklik: float = 0.7, max_token: int = 1200) -> None:
        kalan = self._bekleme_kontrol(interaction.user.id)
        if kalan > 0:
            await ui.yanitla(interaction, embed=ui.uyari(f"Biraz yavaş! **{kalan:.0f} sn** sonra tekrar dene {ui.E.SAAT}"), gizli=True)
            return
        await interaction.response.defer(thinking=True, ephemeral=gizli)
        gid = interaction.guild_id
        mesajlar = [
            {"role": "system", "content": await self._sistem(interaction.guild, sistem_ek)},
            {"role": "user", "content": kullanici_metni},
        ]
        try:
            yanit = await self.calistir(interaction.user.id, gid, mesajlar, sicaklik=sicaklik, max_token=max_token)
        except PixHatasi as e:
            await interaction.followup.send(embed=self._hata_embed(e), ephemeral=True)
            return
        await self._embed_yanit(interaction, baslik, yanit, await self._model(gid, interaction.user.id))

    # ------------------------------------------------------------------ komutlar
    @app_commands.command(name="sor", description="Astra'ya bir şey sor.")
    @app_commands.describe(soru="Merak ettiğin şey", gizli="Yanıtı sadece sen gör")
    async def sor(self, interaction: discord.Interaction, soru: app_commands.Range[str, 2, 1500], gizli: bool = False):
        await self._slash_ai(interaction, f"{ui.E.TELESKOP}  Astra'nın cevabı", "", soru, gizli=gizli)

    @app_commands.command(name="cevir", description="Metni başka bir dile çevir.")
    @app_commands.describe(metin="Çevrilecek metin", dil="Hedef dil")
    @app_commands.choices(dil=[app_commands.Choice(name=d, value=d) for d in DILLER])
    async def cevir(self, interaction: discord.Interaction, metin: app_commands.Range[str, 1, 2500], dil: app_commands.Choice[str]):
        sistem = (f"Görevin çeviri. Verilen metni {dil.value} diline çevir. "
                  "Sadece çeviriyi yaz; açıklama, tırnak veya not ekleme.")
        await self._slash_ai(interaction, f"{ui.E.UYDU}  {dil.value} çevirisi", sistem, metin, sicaklik=0.2, max_token=1500)

    @app_commands.command(name="ozetle", description="Uzun bir metni özetle.")
    @app_commands.describe(metin="Özetlenecek metin", stil="Özet biçimi")
    @app_commands.choices(stil=[
        app_commands.Choice(name="Kısa paragraf", value="2-3 cümlelik kısa bir paragraf"),
        app_commands.Choice(name="Maddeler", value="en fazla 6 maddelik bir liste"),
        app_commands.Choice(name="Tek cümle", value="tek bir cümle"),
    ])
    async def ozetle(self, interaction: discord.Interaction, metin: app_commands.Range[str, 40, 5500],
                     stil: app_commands.Choice[str] | None = None):
        bicim = stil.value if stil else "2-3 cümlelik kısa bir paragraf"
        sistem = f"Görevin özetleme. Verilen metni {bicim} olarak özetle. Metinde olmayan bilgi ekleme; metnin diliyle yaz."
        await self._slash_ai(interaction, f"{ui.E.DEFTER}  Özet", sistem, metin, sicaklik=0.3, max_token=800)

    @app_commands.command(name="ilham", description="Astra senin için yaratıcı bir şey yazsın.")
    @app_commands.describe(tur="Ne yazılsın?", konu="Konu ya da ruh hali")
    @app_commands.choices(tur=[app_commands.Choice(name=t, value=t) for t in ILHAM_TURLERI])
    async def ilham(self, interaction: discord.Interaction, tur: app_commands.Choice[str], konu: app_commands.Range[str, 2, 300]):
        sistem = f"Yaratıcı yazarsın. İstenen tür: {tur.value}. Orijinal, akıcı ve kısa tut. Türkçe yaz (aksi istenmedikçe)."
        await self._slash_ai(interaction, f"{ui.E.KAYAN}  {tur.value.capitalize()}", sistem, f"Konu: {konu}",
                             sicaklik=1.0, max_token=900)

    @app_commands.command(name="ai-sifirla", description="Bu kanaldaki Astra sohbet hafızasını temizle.")
    async def ai_sifirla(self, interaction: discord.Interaction):
        kanal = interaction.channel_id
        self.hafiza.pop(kanal, None)
        await ui.yanitla(interaction, embed=ui.basari("Bu kanaldaki sohbet hafızamı sildim. Temiz bir sayfa! " + ui.E.YILDIZ), gizli=True)

    # ------------------------------------------------------------------ yönetici ayarları
    ayar = app_commands.Group(
        name="ai-ayar", description="Astra AI ayarları (yönetici).",
        guild_only=True, default_permissions=discord.Permissions(manage_guild=True),
    )

    @ayar.command(name="kanal", description="Astra'nın her mesaja cevap vereceği sohbet kanalını seç.")
    @app_commands.describe(kanal="Sohbet kanalı")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ayar_kanal(self, interaction: discord.Interaction, kanal: discord.TextChannel):
        izin = kanal.permissions_for(interaction.guild.me)
        if not (izin.view_channel and izin.send_messages):
            await ui.yanitla(interaction, embed=ui.hata(f"{kanal.mention} kanalında mesaj gönderme iznim yok."), gizli=True)
            return
        await self.bot.db.ayar_yaz(interaction.guild_id, "ai_kanal", kanal.id)
        ek = ""
        if not config.INTENT_MESSAGE_CONTENT:
            ek = "\n\n" + ui.E.UYARI + " `ASTRA_MESSAGE_CONTENT` kapalı; kanal mesajlarını okuyamam, sadece bahsedilince cevap verebilirim."
        await ui.yanitla(interaction, embed=ui.basari(
            f"Artık {kanal.mention} kanalındaki her mesaja cevap vereceğim.\n"
            f"Bir mesajın başına `//` ya da `.` koyarsan görmezden gelirim.{ek}", "Sohbet kanalı ayarlandı"))

    @ayar.command(name="kapat", description="Sohbet kanalı özelliğini kapat.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ayar_kapat(self, interaction: discord.Interaction):
        await self.bot.db.ayar_yaz(interaction.guild_id, "ai_kanal", None)
        await ui.yanitla(interaction, embed=ui.basari("Sohbet kanalı kapatıldı. Bahsedilince yine cevap veririm."))

    @ayar.command(name="kisilik", description="Astra'nın bu sunucudaki tarzını özelleştir (boş bırakırsan sıfırlanır).")
    @app_commands.describe(metin="Örn: Hep korsan gibi konuş. Boş = varsayılan")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ayar_kisilik(self, interaction: discord.Interaction, metin: app_commands.Range[str, 0, 600] = ""):
        metin = metin.strip()
        await self.bot.db.ayar_yaz(interaction.guild_id, "ai_kisilik", metin or None)
        if metin:
            await ui.yanitla(interaction, embed=ui.basari(f"Yeni tarzım kaydedildi:\n>>> {kes(metin, 600)}", "Kişilik güncellendi"))
        else:
            await ui.yanitla(interaction, embed=ui.basari("Varsayılan Astra kişiliğine döndüm."))

    async def _model_tamamla(self, interaction: discord.Interaction, aranan: str) -> list[app_commands.Choice[str]]:
        secenekler = await self.bot.model_secenekleri()
        if not secenekler:
            secenekler = [{"model_id": config.AI_MODEL, "ad": config.AI_MODEL, "pro": 0, "fiyat": 0}]
        aranan = aranan.lower()
        cikti = []
        for m in secenekler:
            if aranan in m["model_id"].lower() or aranan in m["ad"].lower():
                etiket = f"{'👑 ' if m['pro'] else ''}{m['ad']}"[:100]
                cikti.append(app_commands.Choice(name=etiket, value=m["model_id"][:100]))
        return cikti[:25]

    @ayar.command(name="model", description="Bu sunucuda kullanılacak PixRouter modelini seç.")
    @app_commands.describe(model="Model (yazarken öneriler çıkar). Boş = varsayılan")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ayar_model(self, interaction: discord.Interaction, model: str = ""):
        model = model.strip()
        if model:
            bilinen = {m["model_id"] for m in await self.bot.model_secenekleri()}
            if bilinen and model not in bilinen:
                await ui.yanitla(interaction, embed=ui.hata(
                    f"`{kes(model, 80)}` model listesinde yok. Yazarken çıkan önerilerden seç."), gizli=True)
                return
        await self.bot.db.ayar_yaz(interaction.guild_id, "ai_model", model or None)
        await ui.yanitla(interaction, embed=ui.basari(f"Model: `{model or config.AI_MODEL}`", "Model güncellendi"))

    @ayar_model.autocomplete("model")
    async def ayar_model_oneri(self, interaction: discord.Interaction, current: str):
        return await self._model_tamamla(interaction, current)

    @ayar.command(name="durum", description="AI ayarlarını ve bağlantı durumunu göster.")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ayar_durum(self, interaction: discord.Interaction):
        a = await self.bot.db.ayarlar(interaction.guild_id)
        kanal = f"<#{a['ai_kanal']}>" if a.get("ai_kanal") else "kapalı"
        e = ui.embed("bilgi", "AI durumu")
        e.add_field(name=f"{ui.E.BOT} PixRouter", value="bağlı ✅" if self.bot.pix.hazir else "anahtar yok ❌", inline=True)
        e.add_field(name=f"{ui.E.BEYIN} Model", value=f"`{await self._model(interaction.guild_id, interaction.user.id)}`", inline=True)
        e.add_field(name=f"{ui.E.AY} Sohbet kanalı", value=kanal, inline=True)
        e.add_field(name=f"{ui.E.YILDIZ} Kişilik", value=kes(a.get("ai_kisilik") or "varsayılan", 300), inline=False)
        e.add_field(name=f"{ui.E.SAAT} Günlük sınır", value=(f"{config.AI_GUNLUK_LIMIT} istek / kullanıcı" if config.AI_GUNLUK_LIMIT > 0 else "sınırsız"), inline=True)
        await interaction.response.send_message(embed=e, ephemeral=True)

    # ------------------------------------------------------------------ sohbet dinleyicisi
    def _hafiza(self, kanal_id: int) -> deque:
        if kanal_id in self.hafiza:
            self.hafiza.move_to_end(kanal_id)
        else:
            self.hafiza[kanal_id] = deque(maxlen=HAFIZA_MESAJ)
            while len(self.hafiza) > HAFIZA_KANAL:
                self.hafiza.popitem(last=False)
        return self.hafiza[kanal_id]

    @commands.Cog.listener()
    async def on_message(self, mesaj: discord.Message):
        if mesaj.author.bot or mesaj.webhook_id or self.bot.user is None:
            return
        bahsedildi = self.bot.user in mesaj.mentions and not mesaj.mention_everyone
        sohbet_kanali = False
        if mesaj.guild:
            ayar = await self.bot.db.ayarlar(mesaj.guild.id)
            sohbet_kanali = bool(ayar.get("ai_kanal")) and mesaj.channel.id == ayar["ai_kanal"]
        elif not isinstance(mesaj.channel, discord.DMChannel):
            return
        dm = mesaj.guild is None
        if not (bahsedildi or sohbet_kanali or dm):
            return

        icerik = _BAHSETME.sub("", mesaj.content or "").strip() if bahsedildi else (mesaj.content or "").strip()
        if sohbet_kanali and icerik.startswith(("//", ".")):
            return
        if not icerik:
            if bahsedildi or dm:
                await mesaj.reply(f"Buradayım {ui.E.YILDIZ} Bir şey sor ya da `/yardim` yaz.", mention_author=False)
            return
        icerik = kes(icerik, 1500)

        if self._bekleme_kontrol(mesaj.author.id) > 0:
            try:
                await mesaj.add_reaction(ui.E.SAAT)
            except discord.HTTPException:
                pass
            return

        hafiza = self._hafiza(mesaj.channel.id)
        etiket = mesaj.author.display_name
        sistem = await self._sistem(mesaj.guild, f"Konuşan kişi: {etiket}. Birden çok kişi konuşabilir; mesajlar 'isim: metin' biçimindedir.")
        mesajlar = [{"role": "system", "content": sistem}, *hafiza, {"role": "user", "content": f"{etiket}: {icerik}"}]

        async with mesaj.channel.typing():
            try:
                yanit = await self.calistir(mesaj.author.id, mesaj.guild.id if mesaj.guild else None, mesajlar)
            except PixHatasi as e:
                if e.tur == "limit_gunluk":
                    await mesaj.reply(embed=self._hata_embed(e), mention_author=False)
                else:
                    await mesaj.reply(f"{ui.E.UYARI} {e.kullanici_mesaji}", mention_author=False)
                return

        hafiza.append({"role": "user", "content": f"{etiket}: {icerik}"})
        hafiza.append({"role": "assistant", "content": kes(yanit, 1500)})
        for i, parca in enumerate(parcala(yanit, 1900)):
            if i == 0:
                await mesaj.reply(parca, mention_author=False)
            else:
                await mesaj.channel.send(parca)


async def setup(bot):
    await bot.add_cog(YapayZeka(bot))

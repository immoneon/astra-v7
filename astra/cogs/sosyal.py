"""🎂 Sosyal: AFK, doğum günü, snipe, sayı sayma oyunu, piyango ve profil kartı."""
from __future__ import annotations

import asyncio
import calendar
import io
import random
import time
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import ui
from core.db import seviye_hesapla, seviye_xp
from core.utils import kes, sayi_yaz, sure_yaz

E = ui.E
TR = timezone(timedelta(hours=3))
BILET_FIYAT = 50
BILET_AZAMI = 100
PIYANGO_SURE = 24 * 3600
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


class Sosyal(commands.Cog, name="Sosyal"):
    def __init__(self, bot):
        self.bot = bot
        self.afk: set[tuple[int, int]] = set()
        self.silinen: dict[int, tuple] = {}
        self.sayi: dict[int, dict] = {}
        self.dogum_dongusu.start()
        self.piyango_dongusu.start()

    async def cog_load(self):
        self.afk = await self.bot.db.afk_hepsi()

    def cog_unload(self):
        self.dogum_dongusu.cancel()
        self.piyango_dongusu.cancel()

    # ------------------------------------------------------------------ AFK
    @app_commands.command(name="afk", description="AFK ol; etiketlenirsen Astra haber versin.")
    @app_commands.describe(sebep="Neden AFK'sın?")
    @app_commands.guild_only()
    async def afk_komut(self, interaction: discord.Interaction, sebep: app_commands.Range[str, 0, 100] = "Birazdan döneceğim"):
        await self.bot.db.afk_yaz(interaction.guild_id, interaction.user.id, sebep.strip() or "AFK")
        self.afk.add((interaction.guild_id, interaction.user.id))
        await ui.yanitla(interaction, embed=ui.basari(f"{E.AY} Artık AFK'sın: *{kes(sebep, 100)}*\nMesaj yazınca otomatik döneceksin.", "AFK"))

    @commands.Cog.listener()
    async def on_message(self, m: discord.Message):
        if m.author.bot or m.guild is None:
            return
        await self._afk_kontrol(m)
        await self._sayi_oyunu(m)

    async def _afk_kontrol(self, m: discord.Message) -> None:
        g = m.guild.id
        if (g, m.author.id) in self.afk:
            veri = (await self.bot.db.afk_getir(g, [m.author.id])).get(m.author.id)
            await self.bot.db.afk_yaz(g, m.author.id, None)
            self.afk.discard((g, m.author.id))
            if veri:
                try:
                    await m.reply(embed=ui.bilgi(f"Hoş geldin {m.author.mention}! **{sure_yaz(time.time() - veri['zaman'])}** AFK kaldın {E.YILDIZ}"),
                                  mention_author=False, delete_after=10)
                except discord.HTTPException:
                    pass
        hedefler = [u.id for u in m.mentions if (g, u.id) in self.afk and u.id != m.author.id]
        if hedefler:
            for uid, v in (await self.bot.db.afk_getir(g, hedefler)).items():
                try:
                    await m.reply(embed=ui.bilgi(f"<@{uid}> şu an AFK: *{kes(v['sebep'], 100)}* (<t:{v['zaman']}:R>)", E.AY),
                                  mention_author=False, delete_after=15)
                except discord.HTTPException:
                    pass

    # ------------------------------------------------------------------ snipe
    @commands.Cog.listener()
    async def on_message_delete(self, m: discord.Message):
        if m.guild is None or m.author.bot or not (m.content or m.attachments):
            return
        self.silinen[m.channel.id] = (m.author.id, m.content or "", [a.filename for a in m.attachments], int(time.time()))
        if len(self.silinen) > 2000:
            self.silinen.pop(next(iter(self.silinen)))

    @app_commands.command(name="snipe", description="Bu kanalda son silinen mesajı göster (yetkili).")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def snipe(self, interaction: discord.Interaction):
        v = self.silinen.get(interaction.channel_id)
        if not v:
            await ui.yanitla(interaction, embed=ui.bilgi("Burada silinmiş bir mesaj görmedim."), gizli=True)
            return
        uid, metin, ekler, zaman = v
        e = ui.embed("bilgi", "Son silinen mesaj", kes(discord.utils.escape_markdown(metin) or "_(metin yok)_", 3500))
        e.add_field(name="Yazar", value=f"<@{uid}>", inline=True)
        e.add_field(name="Zaman", value=f"<t:{zaman}:R>", inline=True)
        if ekler:
            e.add_field(name="Ekler", value="\n".join(ekler[:5]), inline=False)
        await ui.yanitla(interaction, embed=e, gizli=True)

    # ------------------------------------------------------------------ sayı sayma
    async def _sayi_ayar(self, guild_id: int) -> dict:
        if guild_id not in self.sayi:
            self.sayi[guild_id] = await self.bot.db.json_getir(guild_id, "sayi", {"kanal": None, "son": 0, "kullanici": 0, "rekor": 0})
        return self.sayi[guild_id]

    async def _sayi_oyunu(self, m: discord.Message) -> None:
        a = await self._sayi_ayar(m.guild.id)
        if not a["kanal"] or m.channel.id != a["kanal"]:
            return
        metin = (m.content or "").strip()
        if not metin.isdigit() or len(metin) > 9:
            return
        n = int(metin)
        if n == a["son"] + 1 and m.author.id != a["kullanici"]:
            a["son"], a["kullanici"] = n, m.author.id
            a["rekor"] = max(a["rekor"], n)
            await self.bot.db.json_yaz(m.guild.id, "sayi", a)
            try:
                await m.add_reaction("✅" if n % 100 else "🌠")
            except discord.HTTPException:
                pass
            if n % 50 == 0:
                await self.bot.db.toz_degistir(m.author.id, 25)
                try:
                    await m.channel.send(embed=ui.odul(f"{m.author.mention} **{n}**'e ulaştırdı! ✨ +25 Yıldız Tozu", "Kilometre taşı"))
                except discord.HTTPException:
                    pass
            return
        neden = "üst üste iki kez saydın" if n == a["son"] + 1 else f"sıradaki sayı **{a['son'] + 1}** olmalıydı"
        eski = a["son"]
        a["son"], a["kullanici"] = 0, 0
        await self.bot.db.json_yaz(m.guild.id, "sayi", a)
        try:
            await m.add_reaction("❌")
            await m.channel.send(embed=ui.hata(f"{m.author.mention} bozdu: {neden}. **{eski}**'da kaldık, baştan **1**!\nRekor: **{a['rekor']}**", "Sayma bitti"))
        except discord.HTTPException:
            pass

    @app_commands.command(name="sayisay", description="Sayı sayma oyunu kanalını ayarla (yönetici; boş = kapat).")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def sayisay(self, interaction: discord.Interaction, kanal: discord.TextChannel | None = None):
        a = await self._sayi_ayar(interaction.guild_id)
        a.update(kanal=kanal.id if kanal else None, son=0, kullanici=0)
        await self.bot.db.json_yaz(interaction.guild_id, "sayi", a)
        govde = (f"{kanal.mention} kanalında **1**'den başlayarak sırayla sayın. Üst üste iki kez sayamazsın, yanlış sayı oyunu sıfırlar.\n"
                 "Her 50. sayıda sayan kişiye ✨ 25 Yıldız Tozu!") if kanal else "Sayı sayma oyunu kapatıldı."
        await ui.yanitla(interaction, embed=ui.basari(govde, "Sayı sayma"))

    # ------------------------------------------------------------------ doğum günü
    dogum = app_commands.Group(name="dogumgunu", description="Doğum günü sistemi.", guild_only=True)

    @dogum.command(name="ayarla", description="Doğum gününü kaydet.")
    @app_commands.describe(gun="Gün", ay="Ay")
    @app_commands.choices(ay=[app_commands.Choice(name=n, value=i + 1) for i, n in enumerate(MONTHS)])
    async def dogum_ayarla(self, interaction: discord.Interaction, gun: app_commands.Range[int, 1, 31], ay: app_commands.Choice[int]):
        if gun > calendar.monthrange(2024, ay.value)[1]:
            await ui.yanitla(interaction, embed=ui.hata(f"{ay.name} ayında {gun}. gün yok."), gizli=True)
            return
        await self.bot.db.dogum_yaz(interaction.guild_id, interaction.user.id, gun, ay.value)
        await ui.yanitla(interaction, embed=ui.basari(f"🎂 Doğum günün **{gun} {ay.name}** olarak kaydedildi."), gizli=True)

    @dogum.command(name="sil", description="Doğum günü kaydını sil.")
    async def dogum_sil(self, interaction: discord.Interaction):
        await self.bot.db.dogum_yaz(interaction.guild_id, interaction.user.id, None, None)
        await ui.yanitla(interaction, embed=ui.basari("Kayıt silindi."), gizli=True)

    @dogum.command(name="liste", description="Sunucudaki doğum günleri.")
    async def dogum_liste(self, interaction: discord.Interaction):
        liste = await self.bot.db.dogum_liste(interaction.guild_id)
        if not liste:
            await ui.yanitla(interaction, embed=ui.bilgi("Kayıtlı doğum günü yok."), gizli=True)
            return
        await ui.yanitla(interaction, embed=ui.embed("ana", "🎂 Doğum günleri", kes("\n".join(f"**{g} {MONTHS[a - 1]}** — <@{u}>" for u, g, a in liste), 3800), ikon=False))

    @dogum.command(name="kanal", description="Kutlama kanalı ve isteğe bağlı rol (yönetici).")
    @app_commands.describe(kanal="Kutlamanın yapılacağı kanal", rol="Gün boyu verilecek rol (isteğe bağlı)")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def dogum_kanal(self, interaction: discord.Interaction, kanal: discord.TextChannel, rol: discord.Role | None = None):
        await self.bot.db.json_yaz(interaction.guild_id, "dogum", {"kanal": kanal.id, "rol": rol.id if rol else None})
        await ui.yanitla(interaction, embed=ui.basari(f"Kutlamalar {kanal.mention} kanalına gelecek" + (f", {rol.mention} rolü verilecek." if rol else ".")), gizli=True)

    @tasks.loop(minutes=10)
    async def dogum_dongusu(self):
        try:
            simdi = datetime.now(TR)
            anahtar = simdi.strftime("%Y-%m-%d")
            if await self.bot.db.kv_getir("dogum_son_gun") == anahtar:
                return
            await self.bot.db.kv_yaz("dogum_son_gun", anahtar)
            for gid, uid in await self.bot.db.dogum_bugun(simdi.day, simdi.month):
                g = self.bot.get_guild(gid)
                uye = g.get_member(uid) if g else None
                if not uye:
                    continue
                a = await self.bot.db.json_getir(gid, "dogum", {"kanal": None, "rol": None})
                kanal = g.get_channel(a["kanal"] or 0)
                if isinstance(kanal, discord.TextChannel):
                    try:
                        await kanal.send(embed=ui.odul(f"{uye.mention}, yeni yaşın sana ışık, bana yıldız toplasın {E.KAYAN}", "🎂 Doğum günün kutlu olsun!"),
                                         allowed_mentions=discord.AllowedMentions(users=[uye]))
                    except discord.HTTPException:
                        pass
                await self.bot.db.toz_degistir(uid, 100)
        except Exception as e:  # noqa: BLE001
            print(f"[dogum] döngü hatası: {e}")

    @dogum_dongusu.before_loop
    async def _d_bekle(self):
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------------ piyango
    piyango = app_commands.Group(name="piyango", description="Günlük Yıldız Tozu piyangosu.")

    async def _piyango_bitis(self) -> int:
        b = await self.bot.db.kv_getir("piyango_bitis")
        if b is None:
            b = str(int(time.time()) + PIYANGO_SURE)
            await self.bot.db.kv_yaz("piyango_bitis", b)
        return int(b)

    @piyango.command(name="al", description=f"Bilet al ({BILET_FIYAT} ✨ / bilet).")
    @app_commands.describe(adet="Kaç bilet")
    async def piyango_al(self, interaction: discord.Interaction, adet: app_commands.Range[int, 1, BILET_AZAMI] = 1):
        durum, toplam = await self.bot.db.piyango_bilet_al(interaction.user.id, adet, BILET_FIYAT, BILET_AZAMI)
        if durum == "yetersiz":
            await ui.yanitla(interaction, embed=ui.hata(f"{adet} bilet {sayi_yaz(adet * BILET_FIYAT)} ✨ tutar; bakiyen yetmiyor."), gizli=True)
        elif durum == "limit":
            await ui.yanitla(interaction, embed=ui.uyari(f"Kişi başı en fazla **{BILET_AZAMI}** bilet alınabilir (şu an {toplam})."), gizli=True)
        else:
            await ui.yanitla(interaction, embed=ui.basari(f"🎟️ **{adet}** bilet aldın. Toplam biletin: **{toplam}**\nÇekiliş <t:{await self._piyango_bitis()}:R>."))

    @piyango.command(name="durum", description="Havuzu ve çekiliş zamanını göster.")
    async def piyango_durum(self, interaction: discord.Interaction):
        oyuncular = await self.bot.db.piyango_durum()
        toplam = sum(b for _, b in oyuncular)
        benim = next((b for u, b in oyuncular if u == interaction.user.id), 0)
        e = ui.embed("odul", "🎟️ Yıldız Piyangosu", ikon=False)
        e.add_field(name="Havuz", value=f"✨ {sayi_yaz(int(toplam * BILET_FIYAT * 0.9))}", inline=True)
        e.add_field(name="Toplam bilet", value=str(toplam), inline=True)
        e.add_field(name="Biletlerin", value=f"{benim}" + (f" (şans %{benim / toplam * 100:.1f})" if toplam and benim else ""), inline=True)
        e.add_field(name="Çekiliş", value=f"<t:{await self._piyango_bitis()}:R>", inline=False)
        son = await self.bot.db.kv_getir("piyango_son")
        if son:
            e.set_footer(text=f"{son}")
        await ui.yanitla(interaction, embed=e)

    @tasks.loop(minutes=1)
    async def piyango_dongusu(self):
        try:
            bitis = await self._piyango_bitis()
            if time.time() < bitis:
                return
            oyuncular = await self.bot.db.piyango_durum()
            await self.bot.db.kv_yaz("piyango_bitis", str(int(time.time()) + PIYANGO_SURE))
            if not oyuncular:
                return
            toplam = sum(b for _, b in oyuncular)
            kazanan = random.choices([u for u, _ in oyuncular], weights=[b for _, b in oyuncular])[0]
            odul = int(toplam * BILET_FIYAT * 0.9)
            await self.bot.db.toz_degistir(kazanan, odul)
            await self.bot.db.piyango_sifirla()
            await self.bot.db.kv_yaz("piyango_son", f"son kazanan {kazanan} · ✨ {odul}")
            try:
                u = self.bot.get_user(kazanan) or await self.bot.fetch_user(kazanan)
                await u.send(embed=ui.embed("basari", "Piyango sende!", f"🎟️ Yıldız Piyangosu'nu kazandın: ✨ **{sayi_yaz(odul)}** Yıldız Tozu hesabında."))
            except discord.HTTPException:
                pass
        except Exception as e:  # noqa: BLE001
            print(f"[piyango] döngü hatası: {e}")

    @piyango_dongusu.before_loop
    async def _p_bekle(self):
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------------ profil kartı
    @app_commands.command(name="profil", description="Görsel profil kartını göster.")
    @app_commands.describe(uye="Bakılacak üye (boş = sen)")
    @app_commands.guild_only()
    async def profil(self, interaction: discord.Interaction, uye: discord.Member | None = None):
        uye = uye or interaction.user
        if uye.bot:
            await ui.yanitla(interaction, embed=ui.hata("Botların profili yok."), gizli=True)
            return
        await interaction.response.defer()
        dosya, _ = ui.kart_dosya(await self.bot.gorunum.profil(uye), "profil")
        await interaction.followup.send(file=dosya)


async def setup(bot):
    await bot.add_cog(Sosyal(bot))

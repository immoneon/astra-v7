"""🎨 Görsel üretimi (/ciz) ve kaynaklı web araması (/ara)."""
from __future__ import annotations

import io
import time

import discord
from discord import app_commands
from discord.ext import commands

import config
from core import ui
from core.pix import PixHatasi
from core.utils import kes, parcala

E = ui.E
CIZ_BEKLEME = 30.0


def gorsel_uzantisi(veri: bytes) -> str:
    if veri.startswith(b"\x89PNG"):
        return "png"
    if veri.startswith(b"\xff\xd8"):
        return "jpg"
    if veri[:4] == b"RIFF" and veri[8:12] == b"WEBP":
        return "webp"
    if veri[:3] == b"GIF":
        return "gif"
    return "png"


class Gorsel(commands.Cog, name="Görsel"):
    def __init__(self, bot):
        self.bot = bot
        self.son_ciz: dict[int, float] = {}

    @app_commands.command(name="ciz", description="Yazdığın tarife göre yapay zeka ile görsel üret.")
    @app_commands.describe(tarif="Ne çizilsin? Ne kadar ayrıntılı, o kadar iyi")
    async def ciz(self, interaction: discord.Interaction, tarif: app_commands.Range[str, 5, 800]):
        if not self.bot.pix.hazir:
            await ui.yanitla(interaction, embed=ui.hata(PixHatasi("ayar").kullanici_mesaji), gizli=True)
            return
        kalan = CIZ_BEKLEME - (time.monotonic() - self.son_ciz.get(interaction.user.id, 0.0))
        if kalan > 0:
            await ui.yanitla(interaction, embed=ui.uyari(f"Fırçalar kurusun! **{kalan:.0f} sn** sonra tekrar dene {E.SAAT}"), gizli=True)
            return
        premium = await self.bot.premium_mi(interaction.user.id)
        ucret = 0 if premium else config.CIZIM_UCRET
        if ucret and await self.bot.db.toz_degistir(interaction.user.id, -ucret) is None:
            await ui.yanitla(interaction, embed=ui.uyari(
                f"Görsel üretimi {E.YILDIZ} **{ucret}** Yıldız Tozu. Bakiyen yetmiyor; `/gunluk` ile topla ya da Premium'a geç.",
                "Yıldız Tozu yetersiz"), gizli=True)
            return
        self.son_ciz[interaction.user.id] = time.monotonic()
        await interaction.response.defer(thinking=True)
        try:
            veri = await self.bot.pix.gorsel_uret(tarif, config.CIZIM_MODEL)
        except PixHatasi as e:
            if ucret:
                await self.bot.db.toz_degistir(interaction.user.id, ucret)
            self.son_ciz.pop(interaction.user.id, None)
            await interaction.followup.send(embed=ui.hata(e.kullanici_mesaji, "Çizim başarısız"), ephemeral=True)
            return
        uzanti = gorsel_uzantisi(veri)
        ad = f"astra.{uzanti}"
        e = ui.embed("ana", "Çizimin hazır", f"> {kes(tarif, 300)}", ikon=False).set_author(name=f"{E.KAYAN} {interaction.user.display_name} için")
        e.set_image(url=f"attachment://{ad}")
        e.set_footer(text=f"{config.CIZIM_MODEL}" + (f" · -{ucret} ✨" if ucret else ""))
        await interaction.followup.send(embed=e, file=discord.File(io.BytesIO(veri), filename=ad))

    @app_commands.command(name="ara", description="İnternette ara; Astra sonuçları kaynaklarıyla özetlesin.")
    @app_commands.describe(sorgu="Ne aransın?")
    async def ara(self, interaction: discord.Interaction, sorgu: app_commands.Range[str, 2, 300]):
        ai = self.bot.get_cog("Yapay Zeka")
        if ai is None:
            await ui.yanitla(interaction, embed=ui.hata("AI modülü yüklü değil."), gizli=True)
            return
        kalan = ai._bekleme_kontrol(interaction.user.id)
        if kalan > 0:
            await ui.yanitla(interaction, embed=ui.uyari(f"Biraz yavaş! **{kalan:.0f} sn** sonra tekrar dene {E.SAAT}"), gizli=True)
            return
        await interaction.response.defer(thinking=True)
        sonuc = await self.bot.pix.web_ara(sorgu, config.ARAMA_URL)
        if sonuc["sonuclar"]:
            baglam = "\n\n".join(f"[{i}] {r['baslik']}\n{r['ozet']}\n{r['url']}" for i, r in enumerate(sonuc["sonuclar"], 1))
            if sonuc["cevaplar"]:
                baglam = "Doğrudan cevap: " + " | ".join(sonuc["cevaplar"]) + "\n\n" + baglam
            sistem = ("Sen Astra'sın. Aşağıdaki GÜNCEL web arama sonuçlarını kullanarak kullanıcının sorusunu Türkçe, kısa ve net yanıtla. "
                      "Bilgiyi dayandırdığın kaynakları [1], [2] biçiminde işaretle. Sonuçlarda olmayan şeyi uydurma; yetersizse söyle.")
            kullanici = f"Soru: {sorgu}\n\nArama sonuçları:\n{baglam}"
        else:
            sistem = ("Sen Astra'sın. Web araması sonuç vermedi; soruyu kendi bilginle yanıtla ve bilgilerin güncel olmayabileceğini "
                      "açıkça belirt. Kısa ve Türkçe yaz.")
            kullanici = sorgu
        try:
            yanit = await ai.calistir(interaction.user.id, interaction.guild_id,
                                      [{"role": "system", "content": sistem}, {"role": "user", "content": kullanici}],
                                      sicaklik=0.3, max_token=1200)
        except PixHatasi as e:
            await interaction.followup.send(embed=ai._hata_embed(e), ephemeral=True)
            return
        parcalar = parcala(yanit, 3800) or ["(boş)"]
        emb = ui.embed("ana", f"{E.TELESKOP}  {kes(sorgu, 200)}", parcalar[0], ikon=False)
        if sonuc["sonuclar"]:
            kaynak = "\n".join(f"`{i}` [{kes(r['baslik'], 60)}]({r['url']})" for i, r in enumerate(sonuc["sonuclar"], 1))
            emb.add_field(name="Kaynaklar", value=kes(kaynak, 1000), inline=False)
        else:
            emb.set_footer(text=f"web sonucu bulunamadı, model bilgisiyle yanıtlandı")
        await interaction.followup.send(embed=emb)
        for p in parcalar[1:]:
            await interaction.followup.send(embed=ui.embed("ana", aciklama=p, ikon=False))


async def setup(bot):
    await bot.add_cog(Gorsel(bot))

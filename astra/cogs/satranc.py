"""♞ Satranç: /satranc meydan-oku · hamle · tahta · teslim (oyuncuya karşı ya da Astra'ya karşı)."""
from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field

import discord
from discord import app_commands
from discord.ext import commands

from core import satranc as motor
from core import ui

E = ui.E
HAREKETSIZLIK = 30 * 60      # sn — bu kadar hareketsiz kalan oyun biter
DAVET_SURESI = 120
ODUL_INSAN = 100
ODUL_BOT = 40                # sadece seviye 3'ü yenene
ODUL_MIN_HAMLE = 8           # bu kadar yarım hamleden kısa oyunlarda ödül yok (hesap çiftleme engeli)
TOZ = "✨"

SONUC_METIN = {
    "mat": "Şah mat!",
    "pat": "Pat — oyun berabere bitti.",
    "yetersiz": "Yetersiz materyal — oyun berabere bitti.",
    "elli": "50 hamle kuralı — oyun berabere bitti.",
    "tekrar": "Üçlü tekrar — oyun berabere bitti.",
    "teslim": "Teslim oldu.",
}


@dataclass
class Mac:
    oyun: motor.Oyun
    beyaz_id: int            # 0 = Astra
    siyah_id: int            # 0 = Astra
    beyaz_ad: str
    siyah_ad: str
    seviye: int = 2
    bekliyor: bool = False   # davet cevap bekliyor
    son_islem: float = field(default_factory=time.monotonic)
    kilit: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def sira_id(self) -> int:
        return self.beyaz_id if self.oyun.poz.beyaz else self.siyah_id

    @property
    def sira_ad(self) -> str:
        return self.beyaz_ad if self.oyun.poz.beyaz else self.siyah_ad

    @property
    def botlu(self) -> bool:
        return 0 in (self.beyaz_id, self.siyah_id)

    def oyuncu_mu(self, uid: int) -> bool:
        return uid in (self.beyaz_id, self.siyah_id) and uid != 0

    def cevir(self) -> bool:
        return self.botlu and self.siyah_id != 0   # tek insan siyahsa tahta ona göre döner

    def ad_etiket(self, uid: int, ad: str) -> str:
        return ad if uid == 0 else f"<@{uid}>"


class DavetGorunum(discord.ui.View):
    def __init__(self, cog: "Satranc", anahtar: tuple, mac: Mac, davetli_id: int):
        super().__init__(timeout=DAVET_SURESI)
        self.cog, self.anahtar, self.mac, self.davetli_id = cog, anahtar, mac, davetli_id
        self.mesaj: discord.Message | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.davetli_id:
            await interaction.response.send_message(
                embed=ui.uyari("Bu davet sana ait değil."), ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Kabul et", style=discord.ButtonStyle.success, emoji="✅")
    async def kabul(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.cog.maclar.get(self.anahtar) is not self.mac:
            await interaction.response.edit_message(embed=ui.uyari("Bu davetin süresi dolmuş."), view=None)
            return
        self.mac.bekliyor = False
        self.mac.son_islem = time.monotonic()
        self.stop()
        await interaction.response.defer()
        await interaction.edit_original_response(embed=self.cog.oyun_embed(self.mac, "Oyun başladı!"),
                                                 attachments=[await self.cog.oyun_dosya(self.mac)], view=None, content=None)

    @discord.ui.button(label="Reddet", style=discord.ButtonStyle.danger, emoji="✖️")
    async def reddet(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.cog.maclar.get(self.anahtar) is self.mac:
            del self.cog.maclar[self.anahtar]
        self.stop()
        await interaction.response.edit_message(
            embed=ui.uyari(f"<@{self.davetli_id}> satranç davetini reddetti.", "Davet reddedildi"), view=None)

    async def on_timeout(self):
        if self.cog.maclar.get(self.anahtar) is self.mac and self.mac.bekliyor:
            del self.cog.maclar[self.anahtar]
            if self.mesaj:
                try:
                    await self.mesaj.edit(embed=ui.uyari("Davet zamanında cevaplanmadı.", "Süre doldu"), view=None)
                except discord.HTTPException:
                    pass


class Satranc(commands.Cog, name="Satranç"):
    def __init__(self, bot):
        self.bot = bot
        self.maclar: dict[tuple[int, int], Mac] = {}

    # ------------------------------------------------------------------ yardımcılar
    def _mac_al(self, anahtar: tuple) -> tuple[Mac | None, bool]:
        """(mac, zaman_asimina_ugradi_mi). Hareketsiz oyunu tembelce bitirir."""
        mac = self.maclar.get(anahtar)
        if mac and time.monotonic() - mac.son_islem > (HAREKETSIZLIK if not mac.bekliyor else DAVET_SURESI + 60):
            del self.maclar[anahtar]
            return None, True
        return mac, False

    def oyun_embed(self, mac: Mac, baslik: str, ekstra: str = "") -> discord.Embed:
        poz = mac.oyun.poz
        satirlar = [f"⚪ {mac.ad_etiket(mac.beyaz_id, mac.beyaz_ad)}  {E.YILDIZ2}  ⚫ {mac.ad_etiket(mac.siyah_id, mac.siyah_ad)}"]
        if mac.oyun.son_yazi:
            satirlar.append(f"**Son hamle:** {mac.oyun.son_yazi}")
        if ekstra:
            satirlar.append(ekstra)
        if poz.sahta():
            satirlar.append(f"{E.UYARI} **Şah!**")
        renk = "⚪" if poz.beyaz else "⚫"
        satirlar.append(f"**Sıra:** {renk} {mac.ad_etiket(mac.sira_id, mac.sira_ad)} — `/satranc hamle e2e4`")
        e = ui.embed("ana", baslik, "\n".join(satirlar), ikon=False).set_author(name="♞ Satranç")
        e.set_footer(text=f"hamle {len(mac.oyun.hamleler) // 2 + 1}")
        e.set_image(url="attachment://tahta.png")
        return e

    async def oyun_dosya(self, mac: Mac, bitti: bool = False) -> discord.File:
        """Güncel tahtayı canvas ile çizip tahta.png olarak döndürür."""
        poz = mac.oyun.poz
        sah = poz.tahta.index("K" if poz.beyaz else "k") if poz.sahta() else None
        sonuc = await self.bot.gorunum.satranc(list(poz.tahta), mac.oyun.son, mac.cevir(), sah,
                                               mac.beyaz_ad, mac.siyah_ad, poz.beyaz, bitti)
        return ui.kart_dosya(sonuc, "tahta")[0]

    async def _odul(self, mac: Mac, kazanan_id: int | None) -> str:
        if kazanan_id is None or kazanan_id == 0 or len(mac.oyun.hamleler) < ODUL_MIN_HAMLE:
            return ""
        if mac.botlu:
            miktar = ODUL_BOT if mac.seviye == 3 else 0
        else:
            miktar = ODUL_INSAN
        if not miktar:
            return ""
        await self.bot.db.toz_degistir(kazanan_id, miktar)
        return f"\n{TOZ} <@{kazanan_id}> **+{miktar}** Yıldız Tozu kazandı!"

    async def _bitir(self, anahtar: tuple, mac: Mac, kod: str, kazanan: str | None) -> discord.Embed:
        """Oyunu kaldırır, sonuç embed'ini döndürür. kazanan: 'w' | 'b' | None"""
        self.maclar.pop(anahtar, None)
        kazanan_id = None
        if kazanan == "w":
            kazanan_id, kazanan_ad = mac.beyaz_id, mac.beyaz_ad
        elif kazanan == "b":
            kazanan_id, kazanan_ad = mac.siyah_id, mac.siyah_ad
        if kazanan:
            ozet = f"{SONUC_METIN[kod]} 🏆 **{kazanan_ad}** kazandı!" if kod == "mat" else \
                f"**{(mac.siyah_ad if kazanan == 'w' else mac.beyaz_ad)}** teslim oldu. 🏆 **{kazanan_ad}** kazandı!"
        else:
            ozet = f"{SONUC_METIN[kod]} 🤝"
        odul = await self._odul(mac, kazanan_id)
        e = self.oyun_embed(mac, "Oyun bitti")
        e.color = ui.Renk.BASARI if kazanan else ui.Renk.BILGI
        e.description = (e.description or "").rsplit("\n", 1)[0] + f"\n\n{ozet}{odul}"
        e.set_footer(text=f"{len(mac.oyun.hamleler)} yarım hamle")
        return e

    async def _bot_hamlesi(self, mac: Mac) -> str:
        poz = mac.oyun.poz
        try:
            m = await asyncio.to_thread(motor.en_iyi, poz, mac.seviye)
        except Exception as e:  # noqa: BLE001 — AI hata verirse oyun kilitlenmesin
            print(f"[satranc] AI hatası, rastgele hamle: {e}")
            m = random.choice(poz.yasal())
        return mac.oyun.oyna(m)

    # ------------------------------------------------------------------ komutlar
    grup = app_commands.Group(name="satranc", description="Satranç oyna.", guild_only=True)

    @grup.command(name="meydan-oku", description="Birine ya da Astra'ya satranç meydan okuması gönder.")
    @app_commands.describe(rakip="Rakip (boş bırakırsan Astra ile oynarsın)",
                           seviye="Astra'nın seviyesi (sadece Astra'ya karşı)",
                           renk="Hangi renkle oynamak istersin?")
    @app_commands.choices(
        seviye=[app_commands.Choice(name="1 · Acemi", value=1), app_commands.Choice(name="2 · Orta", value=2),
                app_commands.Choice(name="3 · Usta", value=3)],
        renk=[app_commands.Choice(name="Beyaz", value="beyaz"), app_commands.Choice(name="Siyah", value="siyah"),
              app_commands.Choice(name="Rastgele", value="rastgele")])
    async def meydan_oku(self, interaction: discord.Interaction, rakip: discord.Member | None = None,
                         seviye: app_commands.Choice[int] | None = None, renk: app_commands.Choice[str] | None = None):
        anahtar = (interaction.guild_id, interaction.channel_id)
        mevcut, zaman_asimi = self._mac_al(anahtar)
        if mevcut:
            await ui.yanitla(interaction, embed=ui.uyari("Bu kanalda zaten devam eden bir satranç oyunu (ya da davet) var. "
                                                         "Bitirmek için `/satranc teslim`."), gizli=True)
            return
        benim = self.bot.user.id if self.bot.user else 0
        botla = rakip is None or rakip.id == benim
        if not botla and (rakip.bot or rakip.id == interaction.user.id):
            await ui.yanitla(interaction, embed=ui.hata("Bu kişiyle oynayamazsın. Bir arkadaşını ya da Astra'yı seç."), gizli=True)
            return
        secim = renk.value if renk else "beyaz"
        if secim == "rastgele":
            secim = random.choice(["beyaz", "siyah"])
        ben_beyaz = secim == "beyaz"
        ben_id, ben_ad = interaction.user.id, interaction.user.display_name
        rakip_id, rakip_ad = (0, "Astra") if botla else (rakip.id, rakip.display_name)
        sv = seviye.value if seviye else 2
        if botla:
            rakip_ad = f"Astra (seviye {sv})"
        beyaz = (ben_id, ben_ad) if ben_beyaz else (rakip_id, rakip_ad)
        siyah = (rakip_id, rakip_ad) if ben_beyaz else (ben_id, ben_ad)
        mac = Mac(motor.Oyun(), beyaz[0], siyah[0], beyaz[1], siyah[1], seviye=sv, bekliyor=not botla)
        self.maclar[anahtar] = mac

        if botla:
            await interaction.response.defer()
            if mac.beyaz_id == 0:        # Astra beyazsa ilk hamle onda
                async with mac.kilit:
                    try:
                        await self._bot_hamlesi(mac)
                    except Exception:
                        self.maclar.pop(anahtar, None)
                        raise
            mac.son_islem = time.monotonic()
            await interaction.followup.send(embed=self.oyun_embed(mac, "Oyun başladı!"), file=await self.oyun_dosya(mac))
            return

        e = ui.embed("ana", "Satranç daveti", (
            f"{rakip.mention}, {interaction.user.mention} seni satranca davet ediyor! ♞\n"
            f"⚪ Beyaz: **{mac.beyaz_ad}**\n⚫ Siyah: **{mac.siyah_ad}**\n\n"
            f"{E.SAAT} {DAVET_SURESI} saniye içinde cevap ver."), ikon=False)
        g = DavetGorunum(self, anahtar, mac, rakip.id)
        await interaction.response.send_message(content=rakip.mention, embed=e, view=g,
                                                allowed_mentions=discord.AllowedMentions(users=[rakip]))
        g.mesaj = await interaction.original_response()

    @grup.command(name="hamle", description="Hamlenni oyna. Örn: e2e4, e7e8q, O-O")
    @app_commands.describe(hamle="Nereden-nereye: e2e4 ya da 'e2 e4'. Terfi için sonuna harf: e7e8q")
    async def hamle(self, interaction: discord.Interaction, hamle: app_commands.Range[str, 2, 12]):
        anahtar = (interaction.guild_id, interaction.channel_id)
        mac, zaman_asimi = self._mac_al(anahtar)
        if mac is None or mac.bekliyor:
            mesaj = "Oyun hareketsiz kaldığı için sona erdi. Yeni oyun için `/satranc meydan-oku`." if zaman_asimi \
                else "Bu kanalda başlamış bir satranç oyunu yok. `/satranc meydan-oku` ile başlat."
            await ui.yanitla(interaction, embed=ui.uyari(mesaj), gizli=True)
            return
        if not mac.oyuncu_mu(interaction.user.id):
            await ui.yanitla(interaction, embed=ui.uyari("Bu oyunun oyuncusu değilsin."), gizli=True)
            return
        if mac.sira_id != interaction.user.id:
            await ui.yanitla(interaction, embed=ui.uyari(f"Sıra sende değil, **{mac.sira_ad}** oynayacak. {E.SAAT}"), gizli=True)
            return
        if mac.kilit.locked():
            await ui.yanitla(interaction, embed=ui.uyari("Bir hamle işleniyor, biraz bekle."), gizli=True)
            return

        async with mac.kilit:
            if self.maclar.get(anahtar) is not mac:      # beklerken oyun bitmiş olabilir
                await ui.yanitla(interaction, embed=ui.uyari("Bu oyun az önce sona erdi."), gizli=True)
                return
            yasal = mac.oyun.yasal()
            m = motor.uci_coz(mac.oyun.poz, hamle, yasal)
            if m is None:
                await ui.yanitla(interaction, embed=ui.hata(self._ipucu(mac, hamle, yasal), "Geçersiz hamle"), gizli=True)
                return
            await interaction.response.defer()
            benim = mac.oyun.oyna(m)
            mac.son_islem = time.monotonic()
            sonuc = mac.oyun.durum()
            if sonuc:
                e = await self._bitir(anahtar, mac, sonuc[0], sonuc[1])
                await interaction.followup.send(embed=e, file=await self.oyun_dosya(mac, True))
                return
            ekstra = ""
            if mac.botlu:
                bot_yazi = await self._bot_hamlesi(mac)
                mac.son_islem = time.monotonic()
                ekstra = f"**Hamlen:** {benim}\n**Astra:** {bot_yazi}"
                sonuc = mac.oyun.durum()
                if sonuc:
                    e = await self._bitir(anahtar, mac, sonuc[0], sonuc[1])
                    await interaction.followup.send(embed=e, file=await self.oyun_dosya(mac, True))
                    return
            await interaction.followup.send(embed=self.oyun_embed(mac, "Hamle oynandı", ekstra), file=await self.oyun_dosya(mac))

    def _ipucu(self, mac: Mac, girdi: str, yasal: list) -> str:
        ham = girdi.strip().lower().replace(" ", "").replace("-", "")
        taban = "Anlayamadığım ya da yasal olmayan bir hamle: `" + girdi[:20] + "`\nBiçim: `e2e4` (terfide `e7e8q`), rok için `O-O` / `O-O-O`."
        if len(ham) >= 2 and ham[0] in "abcdefgh" and ham[1] in "12345678":
            sq = motor.ad_kare(ham[:2])
            hedefler = sorted({motor.kare_ad(m[1]) for m in yasal if m[0] == sq})
            if hedefler:
                return f"{taban}\n\n**{ham[:2]}** karesindeki taşın yasal hamleleri: " + ", ".join(f"`{h}`" for h in hedefler)
            return f"{taban}\n\n**{ham[:2]}** karesinde oynayabileceğin bir taş yok."
        ornek = sorted({motor.uci(m) for m in yasal})
        random.shuffle(ornek)
        return f"{taban}\n\nBazı yasal hamleler: " + ", ".join(f"`{h}`" for h in sorted(ornek[:10]))

    @grup.command(name="tahta", description="Bu kanaldaki oyunun güncel tahtasını göster.")
    async def tahta(self, interaction: discord.Interaction):
        mac, zaman_asimi = self._mac_al((interaction.guild_id, interaction.channel_id))
        if mac is None or mac.bekliyor:
            await ui.yanitla(interaction, embed=ui.uyari(
                "Oyun hareketsiz kaldığı için sona erdi." if zaman_asimi else "Bu kanalda devam eden bir satranç oyunu yok."), gizli=True)
            return
        await interaction.response.defer()
        await interaction.followup.send(embed=self.oyun_embed(mac, "Güncel tahta"), file=await self.oyun_dosya(mac))

    @grup.command(name="teslim", description="Oyunu teslim ol (davet bekleniyorsa iptal eder).")
    async def teslim(self, interaction: discord.Interaction):
        anahtar = (interaction.guild_id, interaction.channel_id)
        mac, zaman_asimi = self._mac_al(anahtar)
        if mac is None:
            await ui.yanitla(interaction, embed=ui.uyari(
                "Oyun hareketsiz kaldığı için zaten sona erdi." if zaman_asimi else "Bu kanalda devam eden bir satranç oyunu yok."), gizli=True)
            return
        if mac.bekliyor:
            if interaction.user.id in (mac.beyaz_id, mac.siyah_id):
                del self.maclar[anahtar]
                await ui.yanitla(interaction, embed=ui.basari("Satranç daveti iptal edildi."))
            else:
                await ui.yanitla(interaction, embed=ui.uyari("Bu davet sana ait değil."), gizli=True)
            return
        if not mac.oyuncu_mu(interaction.user.id):
            await ui.yanitla(interaction, embed=ui.uyari("Bu oyunun oyuncusu değilsin."), gizli=True)
            return
        if mac.kilit.locked():
            await ui.yanitla(interaction, embed=ui.uyari("Bir hamle işleniyor, biraz bekle."), gizli=True)
            return
        async with mac.kilit:
            if self.maclar.get(anahtar) is not mac:
                await ui.yanitla(interaction, embed=ui.uyari("Bu oyun az önce sona erdi."), gizli=True)
                return
            kazanan = "b" if interaction.user.id == mac.beyaz_id else "w"
            await interaction.response.defer()
            e = await self._bitir(anahtar, mac, "teslim", kazanan)
            await interaction.followup.send(embed=e, file=await self.oyun_dosya(mac, True))


async def setup(bot):
    await bot.add_cog(Satranc(bot))

"""🛡️ Guard: anti-flood/spam, link/davet/kelime/caps/etiket koruması, sunucu yedeği, toplu işlemler."""
from __future__ import annotations

import asyncio
import re
import time
import unicodedata
from collections import defaultdict, deque
from datetime import timedelta
from urllib.parse import urlparse

import discord
from discord import app_commands
from discord.ext import commands

from core import ui
from core.utils import hiyerarsi_hatasi, kes

E = ui.E

VARSAYILAN = {
    "flood": False, "link": False, "davet": False, "kelime": False, "caps": False, "etiket": False,
    "flood_adet": 6, "flood_sn": 5, "etiket_adet": 5,
    "ceza": "sustur",            # sil | sustur
    "sustur_dk": 10,
    "kelimeler": [], "link_izin": [], "muaf_roller": [], "muaf_kanallar": [],
}
ANAHTARLAR = [
    ("flood", "Anti-Flood", "🌊", "Kısa sürede çok mesaj"),
    ("link", "Link engeli", "🔗", "İzinli alan adları hariç bağlantılar"),
    ("davet", "Davet engeli", "📨", "Discord sunucu davetleri"),
    ("kelime", "Kelime filtresi", "🚫", "Yasaklı kelime listesi"),
    ("caps", "Büyük harf", "🔠", "Bağıran (CAPS) mesajlar"),
    ("etiket", "Toplu etiket", "📣", "Çok sayıda üye/rol etiketi"),
]
LINK_RE = re.compile(r"(?:https?://|www\.)[^\s<>]+", re.IGNORECASE)
DAVET_RE = re.compile(r"(?:discord(?:app)?\.com/invite|discord\.gg|dsc\.gg)/[\w-]+", re.IGNORECASE)


def normalize(metin: str) -> str:
    """Küçük harf, aksan/İ-ı farkını ve harf arası süsleri (k.ü.f.ü.r) tolere eden sadeleştirme."""
    t = metin.replace("İ", "i").replace("I", "ı").lower()
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("ı", "i")
    return re.sub(r"[^a-z0-9ğüşöç\s]", "", t)


def alan_adi(url: str) -> str:
    if not url.lower().startswith(("http://", "https://")):
        url = "http://" + url
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def link_izinli(url: str, izinler: list[str]) -> bool:
    a = alan_adi(url)
    return any(a == i or a.endswith("." + i) for i in izinler)


def kelime_bul(metin: str, kelimeler: list[str]) -> str | None:
    n = " " + normalize(metin) + " "
    for k in kelimeler:
        kk = normalize(k).strip()
        if kk and (f" {kk} " in n or (len(kk) >= 5 and kk in n)):
            return k
    return None


def caps_mi(metin: str) -> bool:
    harfler = [c for c in metin if c.isalpha()]
    return len(harfler) >= 12 and sum(c.isupper() for c in harfler) / len(harfler) > 0.7


class GuardPaneli(discord.ui.View):
    def __init__(self, cog: "Guard", sahip_id: int, guild_id: int, ayar: dict):
        super().__init__(timeout=300)
        self.cog, self.sahip_id, self.guild_id, self.ayar = cog, sahip_id, guild_id, ayar
        for i, (anahtar, ad, ikon, _) in enumerate(ANAHTARLAR):
            self.add_item(ToggleDugme(anahtar, ad, ikon, ayar.get(anahtar, False), row=i // 3))
        self.add_item(CezaSecimi(ayar.get("ceza", "sustur")))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.sahip_id:
            await interaction.response.send_message(embed=ui.uyari("Bu panel sana ait. `/guard panel` ile kendi panelini aç."), ephemeral=True)
            return False
        return True

    def embed(self) -> discord.Embed:
        satirlar = [f"{'🟢' if self.ayar.get(k) else '⚫'} {ik} **{ad}** — {acik}" for k, ad, ik, acik in ANAHTARLAR]
        ceza = "Mesajı sil + üyeyi sustur" if self.ayar.get("ceza") == "sustur" else "Sadece mesajı sil"
        e = ui.embed("ana", "Guard paneli", "\n".join(satirlar))
        e.add_field(name=f"{E.KALKAN} Ceza", value=f"{ceza} ({self.ayar.get('sustur_dk', 10)} dk)", inline=True)
        e.add_field(name=f"{E.ISIN} Flood", value=f"{self.ayar['flood_adet']} mesaj / {self.ayar['flood_sn']} sn", inline=True)
        e.add_field(name="Listeler", value=f"Kelime: **{len(self.ayar['kelimeler'])}** · Link izni: **{len(self.ayar['link_izin'])}** · "
                                          f"Muaf rol/kanal: **{len(self.ayar['muaf_roller'])}/{len(self.ayar['muaf_kanallar'])}**", inline=False)
        return e


class ToggleDugme(discord.ui.Button):
    def __init__(self, anahtar: str, ad: str, ikon: str, acik: bool, row: int):
        super().__init__(label=ad, emoji=ikon, style=discord.ButtonStyle.success if acik else discord.ButtonStyle.secondary, row=row)
        self.anahtar = anahtar

    async def callback(self, interaction: discord.Interaction):
        v: GuardPaneli = self.view
        v.ayar[self.anahtar] = not v.ayar.get(self.anahtar, False)
        await v.cog.kaydet(v.guild_id, v.ayar)
        self.style = discord.ButtonStyle.success if v.ayar[self.anahtar] else discord.ButtonStyle.secondary
        await interaction.response.edit_message(embed=v.embed(), view=v)


class CezaSecimi(discord.ui.Select):
    def __init__(self, mevcut: str):
        super().__init__(placeholder="İhlalde ne yapılsın?", row=2, options=[
            discord.SelectOption(label="Sadece mesajı sil", value="sil", emoji="🧹", default=mevcut == "sil"),
            discord.SelectOption(label="Mesajı sil + üyeyi sustur", value="sustur", emoji="🔇", default=mevcut == "sustur"),
        ])

    async def callback(self, interaction: discord.Interaction):
        v: GuardPaneli = self.view
        v.ayar["ceza"] = self.values[0]
        await v.cog.kaydet(v.guild_id, v.ayar)
        for o in self.options:
            o.default = o.value == self.values[0]
        await interaction.response.edit_message(embed=v.embed(), view=v)


class OnayGorunumu(discord.ui.View):
    def __init__(self, sahip_id: int):
        super().__init__(timeout=60)
        self.sahip_id, self.onay = sahip_id, False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.sahip_id

    @discord.ui.button(label="Onayla", emoji="✅", style=discord.ButtonStyle.danger)
    async def evet(self, interaction: discord.Interaction, _):
        self.onay = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="Vazgeç", emoji="✖️", style=discord.ButtonStyle.secondary)
    async def hayir(self, interaction: discord.Interaction, _):
        await interaction.response.defer()
        self.stop()


class Guard(commands.Cog, name="Guard"):
    def __init__(self, bot):
        self.bot = bot
        self.onbellek: dict[int, dict] = {}
        self.gecmis: dict[tuple[int, int], deque] = defaultdict(lambda: deque(maxlen=20))

    # -- ayar ----------------------------------------------------------------------
    async def ayarlar(self, guild_id: int) -> dict:
        if guild_id not in self.onbellek:
            self.onbellek[guild_id] = await self.bot.db.json_getir(guild_id, "guard", VARSAYILAN)
        return self.onbellek[guild_id]

    async def kaydet(self, guild_id: int, ayar: dict) -> None:
        self.onbellek[guild_id] = ayar
        await self.bot.db.json_yaz(guild_id, "guard", ayar)

    # -- koruma ----------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_message(self, m: discord.Message):
        if m.author.bot or m.guild is None or not isinstance(m.author, discord.Member) or m.webhook_id:
            return
        a = await self.ayarlar(m.guild.id)
        if not any(a.get(k) for k, *_ in ANAHTARLAR):
            return
        p = m.author.guild_permissions
        if p.administrator or p.manage_messages or m.author.id == m.guild.owner_id:
            return
        if m.channel.id in a["muaf_kanallar"] or any(r.id in a["muaf_roller"] for r in m.author.roles):
            return
        sebep = self._ihlal(m, a)
        if sebep:
            await self._ceza(m, a, sebep)

    def _ihlal(self, m: discord.Message, a: dict) -> str | None:
        icerik = m.content or ""
        if a["flood"]:
            kayit = self.gecmis[(m.guild.id, m.author.id)]
            simdi = time.monotonic()
            kayit.append((simdi, m))
            son = [x for x in kayit if simdi - x[0] <= a["flood_sn"]]
            if len(son) >= a["flood_adet"]:
                self._flood_mesajlari = [x[1] for x in son]
                return "flood"
        if a["etiket"] and len(m.mentions) + len(m.role_mentions) >= a["etiket_adet"]:
            return "toplu etiket"
        if a["davet"] and DAVET_RE.search(icerik):
            return "davet bağlantısı"
        if a["link"]:
            for url in LINK_RE.findall(icerik):
                if DAVET_RE.search(url) and a["davet"]:
                    continue
                if not link_izinli(url, a["link_izin"]):
                    return "izinsiz bağlantı"
        if a["kelime"] and kelime_bul(icerik, a["kelimeler"]):
            return "yasaklı kelime"
        if a["caps"] and caps_mi(icerik):
            return "aşırı büyük harf"
        return None

    async def _ceza(self, m: discord.Message, a: dict, sebep: str) -> None:
        silinecek = [m]
        if sebep == "flood":
            silinecek = list({x.id: x for x in getattr(self, "_flood_mesajlari", [m])}.values())
            self.gecmis[(m.guild.id, m.author.id)].clear()
        for x in silinecek:
            try:
                await x.delete()
            except discord.HTTPException:
                pass
        sustu = False
        if a["ceza"] == "sustur" and hiyerarsi_hatasi(m.guild, m.guild.me, m.author) is None and m.guild.me.guild_permissions.moderate_members:
            try:
                await m.author.timeout(timedelta(minutes=a["sustur_dk"]), reason=f"Guard: {sebep}")
                sustu = True
            except discord.HTTPException:
                pass
        try:
            uyari = await m.channel.send(embed=ui.uyari(
                f"{m.author.mention}, mesajın **{sebep}** nedeniyle kaldırıldı." + (f"\n{E.SAAT} {a['sustur_dk']} dk susturuldun." if sustu else ""),
                "Guard"), delete_after=8)
        except discord.HTTPException:
            pass
        e = ui.embed("uyari", f"{E.KALKAN} Guard müdahalesi")
        e.add_field(name="Üye", value=f"{m.author.mention} (`{m.author.id}`)", inline=True)
        e.add_field(name="Sebep", value=sebep, inline=True)
        e.add_field(name="Kanal", value=m.channel.mention, inline=True)
        if m.content:
            e.add_field(name="Mesaj", value=kes(discord.utils.escape_markdown(m.content), 500), inline=False)
        await self.bot.sunucu_logu(m.guild, e)

    # -- komutlar ----------------------------------------------------------------------
    grup = app_commands.Group(name="guard", description="Sunucu koruması (yönetici).", guild_only=True,
                              default_permissions=discord.Permissions(administrator=True))

    @grup.command(name="panel", description="Guard ayar panelini aç.")
    @app_commands.checks.has_permissions(administrator=True)
    async def panel(self, interaction: discord.Interaction):
        ayar = await self.ayarlar(interaction.guild_id)
        v = GuardPaneli(self, interaction.user.id, interaction.guild_id, ayar)
        await interaction.response.send_message(embed=v.embed(), view=v, ephemeral=True)

    @grup.command(name="flood-ayar", description="Flood eşiğini ayarla.")
    @app_commands.describe(mesaj="Kaç mesaj (3-20)", saniye="Kaç saniyede (2-30)", susturma_dk="Susturma süresi dk (1-1440)")
    @app_commands.checks.has_permissions(administrator=True)
    async def flood_ayar(self, interaction: discord.Interaction, mesaj: app_commands.Range[int, 3, 20], saniye: app_commands.Range[int, 2, 30],
                         susturma_dk: app_commands.Range[int, 1, 1440] = 10):
        a = await self.ayarlar(interaction.guild_id)
        a.update(flood_adet=mesaj, flood_sn=saniye, sustur_dk=susturma_dk)
        await self.kaydet(interaction.guild_id, a)
        await ui.yanitla(interaction, embed=ui.basari(f"Flood: **{mesaj}** mesaj / **{saniye}** sn · susturma **{susturma_dk}** dk"), gizli=True)

    @grup.command(name="kelime-ekle", description="Yasaklı kelime ekle.")
    @app_commands.checks.has_permissions(administrator=True)
    async def kelime_ekle(self, interaction: discord.Interaction, kelime: app_commands.Range[str, 2, 40]):
        a = await self.ayarlar(interaction.guild_id)
        if kelime.lower() in a["kelimeler"] or len(a["kelimeler"]) >= 200:
            await ui.yanitla(interaction, embed=ui.hata("Kelime zaten listede ya da liste dolu (200)."), gizli=True)
            return
        a["kelimeler"].append(kelime.lower())
        await self.kaydet(interaction.guild_id, a)
        await ui.yanitla(interaction, embed=ui.basari("Kelime eklendi. (Filtre kapalıysa `/guard panel`den aç.)"), gizli=True)

    @grup.command(name="kelime-sil", description="Yasaklı kelimeyi kaldır.")
    @app_commands.checks.has_permissions(administrator=True)
    async def kelime_sil(self, interaction: discord.Interaction, kelime: str):
        a = await self.ayarlar(interaction.guild_id)
        if kelime.lower() not in a["kelimeler"]:
            await ui.yanitla(interaction, embed=ui.hata("Bu kelime listede yok."), gizli=True)
            return
        a["kelimeler"].remove(kelime.lower())
        await self.kaydet(interaction.guild_id, a)
        await ui.yanitla(interaction, embed=ui.basari("Kelime kaldırıldı."), gizli=True)

    @kelime_sil.autocomplete("kelime")
    async def _kelime_oneri(self, interaction: discord.Interaction, current: str):
        a = await self.ayarlar(interaction.guild_id)
        return [app_commands.Choice(name=k, value=k) for k in a["kelimeler"] if current.lower() in k][:25]

    @grup.command(name="kelimeler", description="Yasaklı kelime listesini göster.")
    @app_commands.checks.has_permissions(administrator=True)
    async def kelimeler(self, interaction: discord.Interaction):
        a = await self.ayarlar(interaction.guild_id)
        await ui.yanitla(interaction, embed=ui.bilgi(kes(", ".join(f"||{k}||" for k in a["kelimeler"]) or "Liste boş.", 3500), "Yasaklı kelimeler"), gizli=True)

    @grup.command(name="link-izin", description="Link engelinden muaf alan adı ekle/kaldır (örn. youtube.com).")
    @app_commands.describe(alan_adi="Alan adı", kaldir="Listeden kaldır")
    @app_commands.checks.has_permissions(administrator=True)
    async def link_izin(self, interaction: discord.Interaction, alan_adi: app_commands.Range[str, 3, 100], kaldir: bool = False):
        d = alan_adi.strip().lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
        a = await self.ayarlar(interaction.guild_id)
        if kaldir:
            a["link_izin"] = [x for x in a["link_izin"] if x != d]
        elif d not in a["link_izin"] and len(a["link_izin"]) < 100:
            a["link_izin"].append(d)
        await self.kaydet(interaction.guild_id, a)
        await ui.yanitla(interaction, embed=ui.basari(f"`{d}` " + ("izinlerden çıkarıldı." if kaldir else "izinli alan adlarına eklendi.")), gizli=True)

    @grup.command(name="muaf-rol", description="Guard'dan muaf rol ekle/kaldır.")
    @app_commands.checks.has_permissions(administrator=True)
    async def muaf_rol(self, interaction: discord.Interaction, rol: discord.Role, kaldir: bool = False):
        a = await self.ayarlar(interaction.guild_id)
        a["muaf_roller"] = [x for x in a["muaf_roller"] if x != rol.id] + ([] if kaldir else [rol.id])
        await self.kaydet(interaction.guild_id, a)
        await ui.yanitla(interaction, embed=ui.basari(f"{rol.mention} " + ("artık muaf değil." if kaldir else "guard'dan muaf.")), gizli=True)

    @grup.command(name="muaf-kanal", description="Guard'dan muaf kanal ekle/kaldır.")
    @app_commands.checks.has_permissions(administrator=True)
    async def muaf_kanal(self, interaction: discord.Interaction, kanal: discord.TextChannel, kaldir: bool = False):
        a = await self.ayarlar(interaction.guild_id)
        a["muaf_kanallar"] = [x for x in a["muaf_kanallar"] if x != kanal.id] + ([] if kaldir else [kanal.id])
        await self.kaydet(interaction.guild_id, a)
        await ui.yanitla(interaction, embed=ui.basari(f"{kanal.mention} " + ("artık muaf değil." if kaldir else "guard'dan muaf.")), gizli=True)

    # -- toplu işlemler ----------------------------------------------------------------
    @staticmethod
    def _idler(metin: str) -> list[int]:
        return list(dict.fromkeys(int(x) for x in re.findall(r"\d{15,20}", metin)))[:20]

    @grup.command(name="toplu-yasak", description="Kimlik listesindeki kullanıcıları yasakla (en fazla 20).")
    @app_commands.describe(kimlikler="Kullanıcı kimlikleri (boşluk/virgülle)", sebep="Sebep")
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.checks.bot_has_permissions(ban_members=True)
    async def toplu_yasak(self, interaction: discord.Interaction, kimlikler: str, sebep: str = "Toplu yasak"):
        await self._toplu(interaction, kimlikler, sebep, yasak=True)

    @grup.command(name="toplu-at", description="Kimlik listesindeki üyeleri at (en fazla 20).")
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.checks.bot_has_permissions(kick_members=True)
    async def toplu_at(self, interaction: discord.Interaction, kimlikler: str, sebep: str = "Toplu atma"):
        await self._toplu(interaction, kimlikler, sebep, yasak=False)

    async def _toplu(self, interaction: discord.Interaction, kimlikler: str, sebep: str, yasak: bool):
        idler = self._idler(kimlikler)
        if not idler:
            await ui.yanitla(interaction, embed=ui.hata("Geçerli kullanıcı kimliği bulamadım."), gizli=True)
            return
        await interaction.response.defer(ephemeral=True)
        ok, atlanan = 0, []
        for uid in idler:
            uye = interaction.guild.get_member(uid)
            if uye and hiyerarsi_hatasi(interaction.guild, interaction.user, uye):
                atlanan.append(f"<@{uid}>")
                continue
            if not yasak and uye is None:
                atlanan.append(f"<@{uid}> (sunucuda değil)")
                continue
            try:
                neden = f"{interaction.user} • {sebep}"[:512]
                if yasak:
                    await interaction.guild.ban(discord.Object(id=uid), reason=neden)
                else:
                    await uye.kick(reason=neden)
                ok += 1
            except discord.HTTPException:
                atlanan.append(f"<@{uid}>")
            await asyncio.sleep(0.3)
        govde = f"**{ok}** / {len(idler)} işlem tamam."
        if atlanan:
            govde += "\nAtlanan: " + ", ".join(atlanan[:15])
        await interaction.followup.send(embed=ui.basari(govde, "Toplu yasak" if yasak else "Toplu atma"), ephemeral=True)
        e = ui.embed("uyari", f"{E.CEKIC} Toplu {'yasak' if yasak else 'atma'}", f"Yetkili: {interaction.user.mention}\nİşlem: **{ok}** kişi\nSebep: {kes(sebep, 300)}")
        await self.bot.sunucu_logu(interaction.guild, e)

    # -- yedek -------------------------------------------------------------------------
    @grup.command(name="yedek-al", description="Rollerin ve kanalların yapısını yedekle.")
    @app_commands.checks.has_permissions(administrator=True)
    async def yedek_al(self, interaction: discord.Interaction):
        g = interaction.guild
        roller = [{"ad": r.name, "renk": r.colour.value, "hoist": r.hoist, "mention": r.mentionable, "izin": r.permissions.value, "poz": r.position}
                  for r in g.roles if not r.is_default() and not r.managed]
        def ow(k):
            sonuc = {}
            for hedef, o in k.overwrites.items():
                if isinstance(hedef, discord.Role):
                    sonuc["@everyone" if hedef.is_default() else hedef.name] = [o.pair()[0].value, o.pair()[1].value]
            return sonuc
        kanallar = []
        for k in sorted(g.channels, key=lambda c: (c.category.position if getattr(c, "category", None) else -1, c.position)):
            if isinstance(k, discord.CategoryChannel):
                tur = "kategori"
            elif isinstance(k, discord.TextChannel):
                tur = "yazi"
            elif isinstance(k, discord.VoiceChannel):
                tur = "ses"
            else:
                continue
            kanallar.append({"ad": k.name, "tur": tur, "kat": k.category.name if k.category else None, "poz": k.position, "ow": ow(k),
                             "konu": getattr(k, "topic", None), "nsfw": getattr(k, "nsfw", False),
                             "yavas": getattr(k, "slowmode_delay", 0), "limit": getattr(k, "user_limit", 0)})
        await self.bot.db.json_yaz(g.id, "yedek", {"zaman": int(time.time()), "roller": roller, "kanallar": kanallar})
        await ui.yanitla(interaction, embed=ui.basari(f"**{len(roller)}** rol ve **{len(kanallar)}** kanal yedeklendi.\n"
                                                        "Yedek yalnızca yapıyı içerir (mesajlar/üyeler yok). Geri yüklemek için `/guard yedek-yukle`."), gizli=True)

    @grup.command(name="yedek-yukle", description="Yedekteki eksik rol ve kanalları yeniden oluştur (sunucu sahibi).")
    @app_commands.checks.bot_has_permissions(manage_roles=True, manage_channels=True)
    async def yedek_yukle(self, interaction: discord.Interaction):
        g = interaction.guild
        if interaction.user.id != g.owner_id:
            await ui.yanitla(interaction, embed=ui.hata("Bu işlemi sadece sunucu sahibi yapabilir."), gizli=True)
            return
        y = await self.bot.db.json_getir(g.id, "yedek", {})
        if not y.get("roller") and not y.get("kanallar"):
            await ui.yanitla(interaction, embed=ui.hata("Bu sunucu için yedek yok. Önce `/guard yedek-al`."), gizli=True)
            return
        v = OnayGorunumu(interaction.user.id)
        await interaction.response.send_message(embed=ui.uyari(
            f"<t:{y['zaman']}:f> tarihli yedekten **eksik** olan roller ve kanallar oluşturulacak.\n"
            "Mevcut hiçbir şey silinmez veya değiştirilmez. Devam edilsin mi?", "Yedek geri yükleme"), view=v, ephemeral=True)
        await v.wait()
        if not v.onay:
            await interaction.edit_original_response(embed=ui.bilgi("Vazgeçildi."), view=None)
            return
        await interaction.edit_original_response(embed=ui.bilgi(f"{E.SAAT} Geri yükleniyor…"), view=None)
        yeni_rol = yeni_kanal = 0
        mevcut_roller = {r.name: r for r in g.roles}
        for r in sorted(y["roller"], key=lambda x: x["poz"]):
            if r["ad"] in mevcut_roller:
                continue
            try:
                mevcut_roller[r["ad"]] = await g.create_role(name=r["ad"], colour=discord.Colour(r["renk"]), hoist=r["hoist"],
                                                             mentionable=r["mention"], permissions=discord.Permissions(r["izin"]), reason="Astra yedek")
                yeni_rol += 1
                await asyncio.sleep(0.4)
            except discord.HTTPException:
                pass

        def overwrites(ow: dict):
            sonuc = {}
            for ad, (izin, red) in ow.items():
                rol = g.default_role if ad == "@everyone" else mevcut_roller.get(ad)
                if rol:
                    sonuc[rol] = discord.PermissionOverwrite.from_pair(discord.Permissions(izin), discord.Permissions(red))
            return sonuc

        kategoriler = {c.name: c for c in g.categories}
        for k in y["kanallar"]:
            if k["tur"] != "kategori" or k["ad"] in kategoriler:
                continue
            try:
                kategoriler[k["ad"]] = await g.create_category(k["ad"], overwrites=overwrites(k["ow"]), reason="Astra yedek")
                yeni_kanal += 1
                await asyncio.sleep(0.4)
            except discord.HTTPException:
                pass
        for k in y["kanallar"]:
            if k["tur"] == "kategori":
                continue
            kat = kategoriler.get(k["kat"]) if k["kat"] else None
            havuz = g.text_channels if k["tur"] == "yazi" else g.voice_channels
            if any(c.name == k["ad"] and c.category == kat for c in havuz):
                continue
            try:
                if k["tur"] == "yazi":
                    await g.create_text_channel(k["ad"], category=kat, topic=k["konu"], nsfw=k["nsfw"], slowmode_delay=k["yavas"],
                                                overwrites=overwrites(k["ow"]), reason="Astra yedek")
                else:
                    await g.create_voice_channel(k["ad"], category=kat, user_limit=k["limit"], overwrites=overwrites(k["ow"]), reason="Astra yedek")
                yeni_kanal += 1
                await asyncio.sleep(0.4)
            except discord.HTTPException:
                pass
        await interaction.edit_original_response(embed=ui.basari(f"**{yeni_rol}** rol ve **{yeni_kanal}** kanal yeniden oluşturuldu.", "Geri yükleme bitti"))


async def setup(bot):
    await bot.add_cog(Guard(bot))

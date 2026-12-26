"""Astra canvas (Pillow) kartları: profil, seviye atlama, sıralama, cüzdan, karşılama, satranç tahtası.

Her kart şu akışla üretilir: arka plan kareleri (tek kare = PNG, çok kare = GIF) + tek bir saydam ön katman.
Böylece özel .png/.jpg/.gif arka planlar ve animasyonlu yıldızlar her karta aynı kodla uygulanır.
"""
from __future__ import annotations

import io
import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageSequence

Image.MAX_IMAGE_PIXELS = 40_000_000

FONT_DIZIN = Path(__file__).resolve().parent.parent / "assets" / "fonts"
DEPO_BOYUT = (1000, 400)          # özel arka planlar bu boyuta kırpılıp saklanır
MAX_KARE = 40
MAX_GIF_BAYT = 6_500_000          # Discord sınırının altında kal

TEMALAR: dict[str, dict] = {
    "gece":     {"ad": "Gece Mavisi", "ust": (18, 16, 46), "alt": (58, 26, 106), "vurgu": (124, 92, 255), "acik": (190, 172, 255)},
    "nebula":   {"ad": "Nebula", "ust": (38, 10, 52), "alt": (128, 30, 112), "vurgu": (255, 92, 200), "acik": (255, 178, 232)},
    "aurora":   {"ad": "Aurora", "ust": (6, 28, 36), "alt": (8, 96, 84), "vurgu": (61, 220, 151), "acik": (160, 255, 214)},
    "gunbatimi": {"ad": "Gün Batımı", "ust": (48, 14, 26), "alt": (160, 64, 30), "vurgu": (255, 160, 60), "acik": (255, 214, 156)},
    "okyanus":  {"ad": "Okyanus", "ust": (6, 20, 50), "alt": (10, 74, 138), "vurgu": (92, 200, 255), "acik": (176, 232, 255)},
}
VARSAYILAN_TEMA = "gece"
ALTIN, GUMUS, BRONZ = (255, 200, 87), (205, 212, 224), (214, 140, 82)


def tema_al(ad: str | None) -> dict:
    return TEMALAR.get(ad or "", TEMALAR[VARSAYILAN_TEMA])


# --------------------------------------------------------------------------- temel yardımcılar
@lru_cache(maxsize=64)
def font(boyut: int, kalin: bool = False) -> ImageFont.FreeTypeFont:
    ad = "DejaVuSans-Bold.ttf" if kalin else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(str(FONT_DIZIN / ad), boyut)
    except OSError:
        return ImageFont.load_default(size=boyut)


def sayi(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def sigdir(d: ImageDraw.ImageDraw, metin: str, f: ImageFont.FreeTypeFont, genislik: int) -> str:
    if d.textlength(metin, font=f) <= genislik:
        return metin
    while metin and d.textlength(metin + "…", font=f) > genislik:
        metin = metin[:-1]
    return metin.rstrip() + "…"


@lru_cache(maxsize=32)
def _gradyan(W: int, H: int, ust: tuple, alt: tuple) -> Image.Image:
    im = Image.new("RGB", (W, H))
    px = ImageDraw.Draw(im)
    for y in range(H):
        t = y / max(1, H - 1)
        px.line([(0, y), (W, y)], fill=tuple(int(u + (a - u) * t) for u, a in zip(ust, alt)))
    return im


def _yildiz_listesi(W: int, H: int, tohum: int, adet: int) -> list[tuple[int, int, int, float]]:
    rnd = random.Random(tohum)
    return [(rnd.randrange(W), rnd.randrange(H), rnd.choice((1, 1, 2, 2, 3)), rnd.random() * math.tau) for _ in range(adet)]


def varsayilan_arka(W: int, H: int, tema: dict, tohum: int = 7, animasyon: bool = False) -> list[tuple[Image.Image, int]]:
    """Yıldızlı gradyan. animasyon=True → 12 karelik parıldama (GIF)."""
    temel = _gradyan(W, H, tema["ust"], tema["alt"])
    yildizlar = _yildiz_listesi(W, H, tohum, max(60, W * H // 2800))
    kare_sayisi = 12 if animasyon else 1
    kareler = []
    for k in range(kare_sayisi):
        im = temel.copy()
        d = ImageDraw.Draw(im)
        for x, y, r, faz in yildizlar:
            parlak = 0.55 + 0.45 * math.sin(faz + k / kare_sayisi * math.tau) if animasyon else 0.45 + 0.55 * ((faz / math.tau) ** 0.5)
            a = int(110 + 145 * parlak)
            d.ellipse([x, y, x + r, y + r], fill=(a, a, 255))
            if r == 3 and parlak > 0.8:                                   # büyük yıldızlara ışık haçı
                d.line([x - 4, y + 1, x + 6, y + 1], fill=(a, a, 255))
                d.line([x + 1, y - 4, x + 1, y + 6], fill=(a, a, 255))
        kareler.append((im, 110))
    return kareler


def _kapla(im: Image.Image, W: int, H: int) -> Image.Image:
    """Oranı bozmadan doldur (cover) ve ortadan kırp."""
    oran = max(W / im.width, H / im.height)
    yeni = im.resize((max(W, round(im.width * oran)), max(H, round(im.height * oran))), Image.LANCZOS)
    x, y = (yeni.width - W) // 2, (yeni.height - H) // 2
    return yeni.crop((x, y, x + W, y + H))


def kareleri_boyutla(kareler: list[tuple[Image.Image, int]], W: int, H: int) -> list[tuple[Image.Image, int]]:
    return [(_kapla(im, W, H) if im.size != (W, H) else im, ms) for im, ms in kareler]


def dosyadan_kareler(veri: bytes, animasyon_izni: bool) -> list[tuple[Image.Image, int]]:
    """Saklanmış arka planı (png/gif) kare listesine çevirir. İzin yoksa yalnızca ilk kare."""
    im = Image.open(io.BytesIO(veri))
    kareler = []
    if getattr(im, "is_animated", False) and animasyon_izni:
        for fr in ImageSequence.Iterator(im):
            kareler.append((fr.convert("RGB"), max(40, int(fr.info.get("duration", 80)))))
    else:
        im.seek(0)
        kareler.append((im.convert("RGB"), 100))
    return kareler


def kodla(kareler: list[tuple[Image.Image, int]]) -> tuple[bytes, str]:
    """RGB karelerden PNG (tek kare) ya da GIF (çok kare) baytı üretir. Döner: (bayt, 'png'|'gif')."""
    if len(kareler) == 1:
        b = io.BytesIO()
        kareler[0][0].convert("RGB").save(b, "PNG", optimize=True)
        return b.getvalue(), "png"
    while True:
        pal = [im.convert("RGB").quantize(colors=160, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for im, _ in kareler]
        b = io.BytesIO()
        pal[0].save(b, "GIF", save_all=True, append_images=pal[1:], duration=[ms for _, ms in kareler], loop=0, disposal=2)
        if len(b.getvalue()) <= MAX_GIF_BAYT:
            return b.getvalue(), "gif"
        if len(kareler) <= 4:                                 # çok ağırsa tek kareye düş
            return kodla(kareler[:1])
        kareler = [(im, ms * 2) for im, ms in kareler[::2]]    # kare sayısını yarıya indir


def arka_isle(veri: bytes, gif_izin: bool) -> tuple[bytes, str]:
    """Yüklenen resmi doğrular, DEPO_BOYUT'a kırpar. Döner: (saklanacak bayt, uzantı). Geçersizse ValueError."""
    try:
        im = Image.open(io.BytesIO(veri))
        im.verify()
        im = Image.open(io.BytesIO(veri))
    except Exception as e:  # noqa: BLE001
        raise ValueError("Bu dosya geçerli bir resim değil (png, jpg, webp ya da gif olmalı).") from e
    if im.format not in ("PNG", "JPEG", "GIF", "WEBP"):
        raise ValueError("Sadece png, jpg, webp ve gif desteklenir.")
    if im.width * im.height > 25_000_000:
        raise ValueError("Resim çok büyük (en fazla ~25 megapiksel).")
    W, H = DEPO_BOYUT
    animasyonlu = getattr(im, "is_animated", False) and im.n_frames > 1
    if animasyonlu and gif_izin:
        n = im.n_frames
        adim = max(1, math.ceil(n / MAX_KARE))
        kareler = []
        for i in range(0, n, adim):
            im.seek(i)
            kareler.append((_kapla(im.convert("RGB"), W, H), max(40, int(im.info.get("duration", 80)) * adim)))
        return kodla(kareler)
    im.seek(0)
    return kodla([(_kapla(im.convert("RGB"), W, H), 100)])


def birlestir(arka: list[tuple[Image.Image, int]], on: Image.Image) -> tuple[bytes, str]:
    """Arka plan kareleri + ön katman → (bayt, 'png'|'gif')."""
    W, H = on.size
    kareler = []
    for im, ms in kareoyla(arka, W, H):
        kareler.append((Image.alpha_composite(im.convert("RGBA"), on).convert("RGB"), ms))
    return kodla(kareler)


def kareoyla(arka, W, H):
    return kareleri_boyutla(arka, W, H)


# --------------------------------------------------------------------------- çizim parçaları
def _katman(W: int, H: int) -> Image.Image:
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _cam(on: Image.Image, kutu, yaricap: int, dolgu, cizgi=None, kalinlik: int = 0) -> None:
    """Yarı saydam yuvarlak dikdörtgeni, altındakini ezmeden (alpha blend) uygular."""
    tmp = _katman(*on.size)
    ImageDraw.Draw(tmp).rounded_rectangle(kutu, radius=yaricap, fill=dolgu, outline=cizgi, width=kalinlik)
    on.alpha_composite(tmp)


def _cerceve(on: Image.Image, tema: dict, ozel: bool, yaricap: int = 28) -> None:
    W, H = on.size
    if ozel:                                              # özel arka plan: yazılar okunsun diye hafif karart
        on.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 10, 80)))
    _cam(on, [16, 16, W - 17, H - 17], yaricap, (8, 8, 28, 135), (*tema["vurgu"], 220), 3)


def avatar_dairesi(on: Image.Image, avatar: bytes | None, x: int, y: int, boy: int, tema: dict, halka: int = 5) -> None:
    kat = 4
    try:
        av = Image.open(io.BytesIO(avatar)).convert("RGBA") if avatar else None
    except Exception:  # noqa: BLE001
        av = None
    if av is None:
        av = Image.new("RGBA", (boy, boy), (*tema["vurgu"], 255))
        ImageDraw.Draw(av).text((boy // 2, boy // 2), "✦", font=font(boy // 2, True), fill=(255, 255, 255, 255), anchor="mm")
    av = av.resize((boy, boy), Image.LANCZOS)
    maske = Image.new("L", (boy * kat, boy * kat), 0)
    ImageDraw.Draw(maske).ellipse([0, 0, boy * kat - 1, boy * kat - 1], fill=255)
    maske = maske.resize((boy, boy), Image.LANCZOS)
    parla = _katman(*on.size)
    ImageDraw.Draw(parla).ellipse([x - halka - 5, y - halka - 5, x + boy + halka + 5, y + boy + halka + 5], fill=(*tema["vurgu"], 90))
    on.alpha_composite(parla)
    halka_k = _katman(*on.size)
    ImageDraw.Draw(halka_k).ellipse([x - halka, y - halka, x + boy + halka, y + boy + halka], fill=(*tema["vurgu"], 255))
    on.alpha_composite(halka_k)
    on.paste(av, (x, y), maske)


def _bar(on: Image.Image, kutu, oran: float, tema: dict) -> None:
    x0, y0, x1, y1 = kutu
    h = y1 - y0
    _cam(on, [x0, y0, x1, y1], h // 2, (255, 255, 255, 38))
    oran = max(0.0, min(1.0, oran))
    if oran > 0:
        dolu = max(h, int((x1 - x0) * oran))
        tmp = _katman(*on.size)
        d = ImageDraw.Draw(tmp)
        d.rounded_rectangle([x0, y0, x0 + dolu, y1], radius=h // 2, fill=(*tema["vurgu"], 255))
        d.rounded_rectangle([x0 + 4, y0 + 3, x0 + dolu - 4, y0 + h // 2 - 1], radius=max(2, h // 4), fill=(255, 255, 255, 55))
        on.alpha_composite(tmp)


def _yazi(on: Image.Image, xy, metin: str, f, dolgu, anchor: str = "la") -> None:
    ImageDraw.Draw(on).text(xy, metin, font=f, fill=dolgu, anchor=anchor)


# --------------------------------------------------------------------------- kartlar
def profil_karti(isim: str, avatar: bytes | None, seviye: int, xp_i: int, xp_n: int, sira: int, toz: int, seri: int,
                 premium: bool, tema: dict, arka: list | None) -> tuple[bytes, str]:
    W, H = 900, 320
    on = _katman(W, H)
    _cerceve(on, tema, arka is not None and getattr(arka, "ozel", False))
    d = ImageDraw.Draw(on)
    avatar_dairesi(on, avatar, 52, 72, 170, tema)
    _yazi(on, (262, 50), sigdir(d, isim, font(40, True), 580), font(40, True), (255, 255, 255, 255))
    if premium:
        _yazi(on, (262, 100), "★ PREMIUM", font(20, True), (*ALTIN, 255))
    _yazi(on, (262, 128), f"SEVİYE {seviye}", font(30, True), (*tema["acik"], 255))
    _yazi(on, (848, 140), f"SIRA #{sira}" if sira else "SIRA —", font(24, True), (*tema["vurgu"], 255), "ra")
    oran = xp_i / xp_n if xp_n else 0
    _bar(on, [262, 190, 848, 222], oran, tema)
    _yazi(on, (262, 232), f"{sayi(xp_i)} / {sayi(xp_n)} XP", font(20), (225, 225, 255, 255))
    _yazi(on, (848, 232), f"%{int(oran * 100)}", font(20, True), (255, 255, 255, 255), "ra")
    _yazi(on, (262, 268), f"✦ {sayi(toz)} Yıldız Tozu", font(22, True), (*ALTIN, 255))
    _yazi(on, (848, 268), f"⚡ {seri} günlük seri", font(22, True), (61, 220, 151, 255), "ra")
    return _bitir(on, tema, arka, 11 + seviye)


def levelup_karti(isim: str, avatar: bytes | None, eski: int, yeni: int, sunucu: str, tema: dict, arka: list | None) -> tuple[bytes, str]:
    W, H = 900, 280
    on = _katman(W, H)
    _cerceve(on, tema, arka is not None and getattr(arka, "ozel", False))
    d = ImageDraw.Draw(on)
    avatar_dairesi(on, avatar, 50, 55, 160, tema)
    _yazi(on, (250, 46), "✦ SEVİYE ATLADIN!", font(26, True), (*tema["acik"], 255))
    _yazi(on, (250, 80), sigdir(d, isim, font(36, True), 600), font(36, True), (255, 255, 255, 255))
    _yazi(on, (250, 138), str(eski), font(70, True), (255, 255, 255, 120))
    g = d.textlength(str(eski), font=font(70, True))
    _yazi(on, (250 + g + 24, 160), "→", font(44, True), (*tema["vurgu"], 255))
    _yazi(on, (250 + g + 92, 138), str(yeni), font(70, True), (*ALTIN, 255))
    _yazi(on, (250, 232), sigdir(d, sunucu, font(20), 600), font(20), (215, 215, 245, 255))
    return _bitir(on, tema, arka, 31 + yeni)


def siralama_karti(baslik: str, satirlar: list[dict], tema: dict, arka: list | None) -> tuple[bytes, str]:
    """satirlar: [{isim, avatar(bytes|None), seviye, xp}] — sıra listedeki konumdan gelir."""
    SATIR = 66
    W, H = 900, 120 + SATIR * len(satirlar) + 24
    on = _katman(W, H)
    _cerceve(on, tema, arka is not None and getattr(arka, "ozel", False))
    d = ImageDraw.Draw(on)
    _yazi(on, (W // 2, 54), sigdir(d, baslik, font(30, True), 800), font(30, True), (255, 255, 255, 255), "mm")
    _yazi(on, (W // 2, 88), "✦ YILDIZ SIRALAMASI ✦", font(16, True), (*tema["acik"], 255), "mm")
    renkler = (ALTIN, GUMUS, BRONZ)
    en_cok = max((s["xp"] for s in satirlar), default=1) or 1
    for i, s in enumerate(satirlar):
        y = 116 + i * SATIR
        _cam(on, [40, y, W - 41, y + SATIR - 8], 18, (255, 255, 255, 30 if i % 2 else 18))
        renk = renkler[i] if i < 3 else (*tema["acik"],)
        _yazi(on, (78, y + (SATIR - 8) // 2), str(i + 1), font(28, True), (*renk, 255), "mm")
        avatar_dairesi(on, s.get("avatar"), 110, y + 7, SATIR - 22, tema, halka=3 if i < 3 else 2)
        _yazi(on, (190, y + 12), sigdir(d, s["isim"], font(24, True), 320), font(24, True), (255, 255, 255, 255))
        _yazi(on, (190, y + 40), f"Seviye {s['seviye']}", font(16), (*tema["acik"], 255))
        _bar(on, [540, y + 20, 720, y + 32], s["xp"] / en_cok, tema)
        _yazi(on, (W - 60, y + (SATIR - 8) // 2), f"{sayi(s['xp'])} XP", font(20, True), (*renk, 255) if i < 3 else (235, 235, 255, 255), "rm")
    return _bitir(on, tema, arka, 53)


def cuzdan_karti(isim: str, avatar: bytes | None, toz: int, seri: int, sira: int, premium: bool, tema: dict, arka: list | None) -> tuple[bytes, str]:
    W, H = 900, 280
    on = _katman(W, H)
    _cerceve(on, tema, arka is not None and getattr(arka, "ozel", False))
    d = ImageDraw.Draw(on)
    avatar_dairesi(on, avatar, 50, 55, 160, tema)
    _yazi(on, (250, 46), "✦ YILDIZ CÜZDANI" + ("  ★ PREMIUM" if premium else ""), font(22, True), (*tema["acik"], 255))
    _yazi(on, (250, 80), sigdir(d, isim, font(34, True), 600), font(34, True), (255, 255, 255, 255))
    _yazi(on, (250, 132), sayi(toz), font(64, True), (*ALTIN, 255))
    g = d.textlength(sayi(toz), font=font(64, True))
    _yazi(on, (250 + g + 16, 170), "Yıldız Tozu", font(24, True), (255, 230, 160, 255))
    _yazi(on, (250, 226), f"⚡ {seri} günlük seri", font(22, True), (61, 220, 151, 255))
    _yazi(on, (848, 236), f"ZENGİNLİK #{sira}" if sira else "ZENGİNLİK —", font(22, True), (*tema["vurgu"], 255), "ra")
    return _bitir(on, tema, arka, 71 + toz % 97)


def karsilama_karti(isim: str, avatar: bytes | None, sunucu: str, uye_no: int, mesaj: str | None, tema: dict, arka: list | None) -> tuple[bytes, str]:
    W, H = 1000, 380
    on = _katman(W, H)
    _cerceve(on, tema, arka is not None and getattr(arka, "ozel", False), 34)
    d = ImageDraw.Draw(on)
    avatar_dairesi(on, avatar, W // 2 - 80, 38, 160, tema, halka=6)
    _yazi(on, (W // 2, 244), "HOŞ GELDİN", font(22, True), (*tema["acik"], 255), "mm")
    _yazi(on, (W // 2, 286), sigdir(d, isim, font(44, True), 880), font(44, True), (255, 255, 255, 255), "mm")
    alt = f"{sunucu}  ·  {uye_no}. üye"
    _yazi(on, (W // 2, 328), sigdir(d, alt, font(22), 880), font(22), (*ALTIN, 255), "mm")
    if mesaj:
        _yazi(on, (W // 2, 356), sigdir(d, mesaj, font(16), 880), font(16), (215, 215, 245, 255), "mm")
    return _bitir(on, tema, arka, 97 + uye_no)


def satranc_karti(tahta: list, son: tuple | None, cevir: bool, sah_kare: int | None, beyaz_ad: str, siyah_ad: str,
                  sira_beyaz: bool, bitti: bool, tema: dict) -> tuple[bytes, str]:
    """tahta: 64 elemanlı liste, 'K','q','.' gibi (index = satir*8 + dosya, satır 0 = 1. yatay)."""
    KARE, SOL, UST = 80, 44, 84
    W, H = SOL + KARE * 8 + 28, UST + KARE * 8 + 84
    arka = [(_gradyan(W, H, tema["ust"], tema["alt"]), 100)]
    on = _katman(W, H)
    d = ImageDraw.Draw(on)
    _cam(on, [10, 10, W - 11, H - 11], 22, (8, 8, 28, 110), (*tema["vurgu"], 200), 3)
    # oyuncu şeritleri
    ust_ad, alt_ad = (beyaz_ad, siyah_ad) if cevir else (siyah_ad, beyaz_ad)
    ust_beyaz = cevir
    for ad, beyaz, y in ((ust_ad, ust_beyaz, 24), (alt_ad, not ust_beyaz, H - 52)):
        aktif = (beyaz == sira_beyaz) and not bitti
        d.ellipse([SOL, y + 6, SOL + 20, y + 26], fill=(245, 245, 250, 255) if beyaz else (20, 20, 36, 255), outline=(*tema["acik"], 255), width=2)
        _yazi(on, (SOL + 32, y + 3), sigdir(d, ad, font(22, True), 360), font(22, True), (255, 255, 255, 255) if aktif else (190, 190, 215, 255))
        if aktif:
            _yazi(on, (SOL + KARE * 8, y + 4), "SIRA ►", font(18, True), (*ALTIN, 255), "ra")
    acik_renk, koyu_renk = (232, 226, 255), tuple(int(c * 0.55 + 40) for c in tema["vurgu"])
    isaret = {son[0], son[1]} if son else set()
    dosyalar = list(range(7, -1, -1)) if cevir else list(range(8))
    satirlar = list(range(8)) if cevir else list(range(7, -1, -1))
    for yi, r in enumerate(satirlar):
        for xi, f in enumerate(dosyalar):
            sq = r * 8 + f
            x0, y0 = SOL + xi * KARE, UST + yi * KARE
            renk = acik_renk if (r + f) % 2 == 1 else koyu_renk
            d.rectangle([x0, y0, x0 + KARE - 1, y0 + KARE - 1], fill=(*renk, 255))
            if sq in isaret or sq == sah_kare:
                vur = _katman(W, H)
                vd = ImageDraw.Draw(vur)
                if sq in isaret:
                    vd.rectangle([x0, y0, x0 + KARE - 1, y0 + KARE - 1], fill=(255, 214, 80, 125))
                if sq == sah_kare:
                    vd.ellipse([x0 + 6, y0 + 6, x0 + KARE - 7, y0 + KARE - 7], fill=(255, 60, 90, 150))
                on.alpha_composite(vur)
                d = ImageDraw.Draw(on)
            c = tahta[sq]
            if c != ".":
                beyaz_tas = c.isupper()
                glif = {"K": "♚", "Q": "♛", "R": "♜", "B": "♝", "N": "♞", "P": "♟"}[c.upper()]
                d.text((x0 + KARE // 2, y0 + KARE // 2 + 2), glif, font=font(62), anchor="mm",
                       fill=(250, 250, 252, 255) if beyaz_tas else (24, 22, 40, 255), stroke_width=3,
                       stroke_fill=(24, 22, 40, 255) if beyaz_tas else (240, 238, 255, 255))
    for xi, f in enumerate(dosyalar):
        _yazi(on, (SOL + xi * KARE + KARE // 2, UST + 8 * KARE + 14), "abcdefgh"[f], font(16, True), (*tema["acik"], 255), "mm")
    for yi, r in enumerate(satirlar):
        _yazi(on, (SOL - 16, UST + yi * KARE + KARE // 2), str(r + 1), font(16, True), (*tema["acik"], 255), "mm")
    return birlestir(arka, on)


# --------------------------------------------------------------------------- ortak bitiş
def _bitir(on: Image.Image, tema: dict, arka: list | None, tohum: int) -> tuple[bytes, str]:
    W, H = on.size
    if arka is None:
        arka = varsayilan_arka(W, H, tema, tohum)
    return birlestir(arka, on)


class OzelArka(list):
    """Kullanıcının yüklediği arka plan karelerini işaretler (kartta karartma uygulanır)."""
    ozel = True

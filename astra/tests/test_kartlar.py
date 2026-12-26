"""Canvas kartları ve arka plan işleme testleri (Pillow gerekir, Discord gerekmez)."""
import asyncio
import io
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import aiohttp  # noqa: F401
except ImportError:
    sys.modules["aiohttp"] = types.SimpleNamespace(ClientSession=object, ClientTimeout=object, ClientError=Exception)

try:
    import discord  # noqa: F401
except ImportError:                       # test ortamında discord.py yoksa yalnızca gerekli adlar taklit edilir
    sys.modules["discord"] = types.SimpleNamespace(Member=object, Guild=object, HTTPException=Exception)

from PIL import Image, ImageDraw  # noqa: E402

from core import kartlar as k  # noqa: E402


def avatar_png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 100, 50)).save(b, "PNG")
    return b.getvalue()


def gif_bayt(kare=8) -> bytes:
    kareler = []
    for i in range(kare):
        im = Image.new("RGB", (200, 120), (10, 10, 50))
        ImageDraw.Draw(im).ellipse([i * 15, 30, i * 15 + 50, 80], fill=(255, 100, 200))
        kareler.append(im)
    b = io.BytesIO()
    kareler[0].save(b, "GIF", save_all=True, append_images=kareler[1:], duration=60, loop=0)
    return b.getvalue()


def boyut(bayt) -> tuple:
    return Image.open(io.BytesIO(bayt)).size


class KartTest(unittest.TestCase):
    def test_tum_kartlar_ve_temalar(self):
        av = avatar_png()
        for ad in k.TEMALAR:
            t = k.tema_al(ad)
            for bayt, uz in (
                k.profil_karti("Çağrı Şeker İğdır Uzun İsim Testi Burada", av, 7, 10, 100, 1, 9999, 3, True, t, None),
                k.levelup_karti("Ayşe", None, 1, 2, "Sunucu", t, None),
                k.cuzdan_karti("Ayşe", av, 0, 0, 0, False, t, None),
                k.karsilama_karti("Ayşe", av, "Sunucu", 5, "Merhaba", t, None),
                k.siralama_karti("Sunucu", [{"isim": "A", "avatar": None, "seviye": 3, "xp": 600}], t, None),
            ):
                self.assertEqual(uz, "png")
                self.assertTrue(bayt.startswith(b"\x89PNG"))

    def test_siralama_bos_olmayan_boyut(self):
        satirlar = [{"isim": str(i), "avatar": None, "seviye": i, "xp": 60 * i * i} for i in range(1, 11)]
        bayt, _ = k.siralama_karti("S", satirlar, k.tema_al(None), None)
        self.assertEqual(boyut(bayt), (900, 120 + 66 * 10 + 24))

    def test_xp_sifir_ve_bolme(self):
        bayt, _ = k.profil_karti("A", None, 0, 0, 0, 0, 0, 0, False, k.tema_al(None), None)   # xp_n = 0
        self.assertEqual(boyut(bayt), (900, 320))

    def test_ozel_png_arka(self):
        b = io.BytesIO()
        Image.new("RGB", (1600, 900), (30, 120, 90)).save(b, "PNG")
        veri, uz = k.arka_isle(b.getvalue(), False)
        self.assertEqual(uz, "png")
        self.assertEqual(boyut(veri), k.DEPO_BOYUT)
        kareler = k.OzelArka(k.kareleri_boyutla(k.dosyadan_kareler(veri, False), 900, 320))
        bayt, uz = k.profil_karti("A", None, 1, 5, 50, 1, 1, 1, False, k.tema_al(None), kareler)
        self.assertEqual((uz, boyut(bayt)), ("png", (900, 320)))

    def test_jpg_ve_webp(self):
        for bicim in ("JPEG", "WEBP"):
            b = io.BytesIO()
            Image.new("RGB", (300, 300), (1, 2, 3)).save(b, bicim)
            veri, uz = k.arka_isle(b.getvalue(), False)
            self.assertEqual(uz, "png")

    def test_gif_izinli_ve_izinsiz(self):
        veri, uz = k.arka_isle(gif_bayt(), True)
        self.assertEqual(uz, "gif")
        kareler = k.OzelArka(k.kareleri_boyutla(k.dosyadan_kareler(veri, True), 900, 280))
        self.assertGreater(len(kareler), 1)
        bayt, uz = k.levelup_karti("A", None, 1, 2, "S", k.tema_al(None), kareler)
        self.assertEqual(uz, "gif")
        self.assertTrue(bayt.startswith(b"GIF"))
        self.assertGreater(Image.open(io.BytesIO(bayt)).n_frames, 1)
        veri2, uz2 = k.arka_isle(gif_bayt(), False)               # Premium değil → ilk kare PNG
        self.assertEqual(uz2, "png")
        # Premium bitmiş: saklı GIF, izin yoksa tek kareye iner
        self.assertEqual(len(k.dosyadan_kareler(veri, False)), 1)

    def test_animasyonlu_varsayilan(self):
        t = k.tema_al("aurora")
        bayt, uz = k.profil_karti("A", None, 1, 5, 50, 1, 1, 1, True, t, k.varsayilan_arka(900, 320, t, 1, True))
        self.assertEqual(uz, "gif")
        self.assertEqual(Image.open(io.BytesIO(bayt)).n_frames, 12)

    def test_gif_cok_kare_sinirlanir(self):
        veri, uz = k.arka_isle(gif_bayt(90), True)
        self.assertLessEqual(Image.open(io.BytesIO(veri)).n_frames, k.MAX_KARE)
        self.assertLessEqual(len(veri), k.MAX_GIF_BAYT)

    def test_gecersiz_dosya(self):
        for kotu in (b"", b"not an image", b"GIF89a-bozuk"):
            with self.assertRaises(ValueError):
                k.arka_isle(kotu, True)

    def test_satranc_tahtasi(self):
        tahta = list("RNBQKBNR" + "PPPPPPPP" + "." * 32 + "pppppppp" + "rnbqkbnr")
        for cevir in (False, True):
            bayt, uz = k.satranc_karti(tahta, (12, 28), cevir, 4, "Beyaz", "Siyah", True, False, k.tema_al(None))
            self.assertEqual(uz, "png")
        bayt, _ = k.satranc_karti(tahta, None, False, None, "A", "B", False, True, k.tema_al(None))
        self.assertEqual(boyut(bayt)[0], 44 + 640 + 28)


class DepoTest(unittest.TestCase):
    """GorunumDeposu: tema/arka plan çözümleme ve saklama (sahte bot + gerçek bellek içi DB)."""

    def setUp(self):
        from core.db import Veritabani
        from core.gorunum import GorunumDeposu
        self.tmp = tempfile.TemporaryDirectory()
        self.bot = types.SimpleNamespace(db=Veritabani(":memory:"))
        self.depo = GorunumDeposu(self.bot, Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_oncelik_ve_sifirlama(self):
        async def t():
            tema, arka = await self.depo.coz(1, 2, False, 900, 320)
            self.assertEqual((tema["ad"], arka), ("Gece Mavisi", None))
            await self.depo.tema_yaz("g", 2, "aurora")                      # sunucu teması
            tema, arka = await self.depo.coz(1, 2, False, 900, 320)
            self.assertEqual(tema["ad"], "Aurora")
            await self.depo.tema_yaz("u", 1, "nebula")                      # kullanıcı > sunucu
            tema, _ = await self.depo.coz(1, 2, False, 900, 320)
            self.assertEqual(tema["ad"], "Nebula")
            b = io.BytesIO()
            Image.new("RGB", (400, 300), (9, 9, 9)).save(b, "PNG")
            self.assertEqual(await self.depo.yukle("u", 1, b.getvalue(), False), "png")
            tema, arka = await self.depo.coz(1, 2, False, 900, 320)
            self.assertTrue(arka.ozel)
            self.assertTrue(await self.depo.sifirla("u", 1))
            self.assertFalse(await self.depo.sifirla("u", 1))
            await self.depo.tema_yaz("u", 1, "")
            tema, arka = await self.depo.coz(1, 2, False, 900, 320)
            self.assertEqual(tema["ad"], "Aurora")                          # tekrar sunucu temasına düşer
        asyncio.run(t())

    def test_gif_premium_bitince_tek_kare(self):
        async def t():
            self.assertEqual(await self.depo.yukle("u", 5, gif_bayt(), True), "gif")
            _, arka = await self.depo.coz(5, None, True, 900, 320)
            self.assertGreater(len(arka), 1)
            _, arka = await self.depo.coz(5, None, False, 900, 320)         # Premium bitti
            self.assertEqual(len(arka), 1)
            # yeniden yüklemede eski dosya silinir (hem .gif hem .png aynı anda kalmaz)
            await self.depo.yukle("u", 5, gif_bayt(), False)
            self.assertEqual(sum(p.exists() for p in self.depo._yol("u", 5)), 1)
        asyncio.run(t())

    def test_bozuk_dosya_varsayilana_duser(self):
        async def t():
            (Path(self.tmp.name) / "u_9.png").write_bytes(b"bozuk")
            tema, arka = await self.depo.coz(9, None, False, 900, 320)
            self.assertIsNone(arka)
        asyncio.run(t())


if __name__ == "__main__":
    unittest.main()

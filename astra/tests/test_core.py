"""Çekirdek testleri (Discord/ağ gerektirmez):  python -m unittest discover -s tests"""
import asyncio
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import aiohttp  # noqa: F401
except ImportError:                       # test ortamında yoksa sadece ayrıştırma testleri için taklit
    sys.modules["aiohttp"] = types.SimpleNamespace(ClientSession=object, ClientTimeout=object, ClientError=Exception)

from core.db import Veritabani, seviye_hesapla, seviye_xp, GUNLUK_BEKLEME  # noqa: E402
from core.pix import yanit_ayikla, temizle, metin_cikar  # noqa: E402
from core.utils import sure_ayristir, sure_yaz, parcala, sayi_yaz  # noqa: E402


def calis(coro):
    return asyncio.run(coro)


class UtilsTest(unittest.TestCase):
    def test_sure(self):
        self.assertEqual(sure_ayristir("10dk"), 600)
        self.assertEqual(sure_ayristir("1sa30dk"), 5400)
        self.assertEqual(sure_ayristir("2g"), 172800)
        self.assertEqual(sure_ayristir("1h 30m"), 5400)
        self.assertEqual(sure_ayristir("45 sn"), 45)
        for kotu in ("", "abc", "10", "0dk", "10dk x"):
            self.assertIsNone(sure_ayristir(kotu), kotu)

    def test_sure_yaz(self):
        self.assertEqual(sure_yaz(90), "1 dk 30 sn")
        self.assertEqual(sure_yaz(86400), "1 g")

    def test_parcala(self):
        metin = ("kelime " * 1000).strip()
        parcalar = parcala(metin, 500)
        self.assertTrue(all(len(p) <= 500 for p in parcalar))
        self.assertEqual(" ".join(parcalar).split(), metin.split())
        self.assertEqual(parcala("", 10), [])

    def test_sayi(self):
        self.assertEqual(sayi_yaz(1234567), "1.234.567")


class PixTest(unittest.TestCase):
    def test_json(self):
        self.assertEqual(yanit_ayikla('{"choices":[{"message":{"content":"Merhaba"}}]}'), "Merhaba")

    def test_parca_listesi(self):
        self.assertEqual(metin_cikar([{"type": "text", "text": "a"}, {"text": "b"}]), "ab")

    def test_sse(self):
        sse = ('data: {"choices":[{"delta":{"content":"Mer"}}]}\n\n'
               'data: {"choices":[{"delta":{"content":"haba"}}]}\n\ndata: [DONE]\n')
        self.assertEqual(yanit_ayikla(sse), "Merhaba")

    def test_bos_ve_bozuk(self):
        self.assertEqual(yanit_ayikla(""), "")
        self.assertEqual(yanit_ayikla("<html>502</html>"), "")
        self.assertEqual(yanit_ayikla('{"choices":[]}'), "")

    def test_think(self):
        self.assertEqual(temizle("<think>gizli\ndüşünce</think>\nSelam"), "Selam")


class DbTest(unittest.TestCase):
    def setUp(self):
        self.db = Veritabani(":memory:")

    def test_seviye_formulu(self):
        self.assertEqual(seviye_hesapla(0), 0)
        self.assertEqual(seviye_hesapla(seviye_xp(5)), 5)
        self.assertEqual(seviye_hesapla(seviye_xp(5) - 1), 4)

    def test_ayarlar(self):
        async def t():
            self.assertEqual((await self.db.ayarlar(1))["seviye_duyuru"], 1)
            await self.db.ayar_yaz(1, "ai_kanal", 555)
            self.assertEqual((await self.db.ayarlar(1))["ai_kanal"], 555)
            await self.db.ayar_yaz(1, "ai_kanal", None)
            self.assertIsNone((await self.db.ayarlar(1))["ai_kanal"])
            with self.assertRaises(ValueError):
                await self.db.ayar_yaz(1, "guild_id; DROP TABLE xp", 1)
        calis(t())

    def test_xp(self):
        async def t():
            eski, yeni, xp = await self.db.xp_ekle(1, 10, 100)
            self.assertEqual((eski, yeni, xp), (0, 1, 100))
            await self.db.xp_ekle(1, 11, 500)
            self.assertEqual(await self.db.xp_getir(1, 10), (100, 2))
            self.assertEqual(await self.db.xp_getir(1, 99), (0, 0))
            self.assertEqual([u for u, _ in await self.db.siralama(1)], [11, 10])
            await self.db.odul_ekle(1, 5, 777)
            await self.db.odul_ekle(1, 5, 778)
            self.assertEqual(await self.db.oduller(1), [(5, 778)])
            self.assertTrue(await self.db.odul_sil(1, 5))
            self.assertFalse(await self.db.odul_sil(1, 5))
        calis(t())

    def test_uyari(self):
        async def t():
            i1, n1 = await self.db.uyari_ekle(1, 2, 3, "a")
            i2, n2 = await self.db.uyari_ekle(1, 2, 3, "b")
            self.assertEqual((n1, n2), (1, 2))
            self.assertEqual(len(await self.db.uyarilar(1, 2)), 2)
            self.assertFalse(await self.db.uyari_sil(999, i1))   # başka sunucudan silinemez
            self.assertTrue(await self.db.uyari_sil(1, i1))
        calis(t())

    def test_gunluk_ve_toz(self):
        async def t():
            r = await self.db.gunluk_al(1, simdi=1_000_000)
            self.assertEqual((r["durum"], r["miktar"], r["seri"]), ("ok", 100, 1))
            r = await self.db.gunluk_al(1, simdi=1_000_100)
            self.assertEqual(r["durum"], "bekle")
            r = await self.db.gunluk_al(1, simdi=1_000_000 + GUNLUK_BEKLEME + 5)
            self.assertEqual((r["miktar"], r["seri"]), (125, 2))
            r = await self.db.gunluk_al(1, simdi=1_000_000 + 10 * 86400)   # seri koptu
            self.assertEqual(r["seri"], 1)
            self.assertIsNone(await self.db.toz_degistir(1, -10_000))
            onceki = (await self.db.cuzdan(1))["toz"]
            self.assertEqual(await self.db.toz_degistir(1, -50), onceki - 50)
        calis(t())

    def test_gonder(self):
        async def t():
            await self.db.toz_degistir(1, 100)
            self.assertFalse(await self.db.toz_gonder(1, 2, 500))
            self.assertFalse(await self.db.toz_gonder(1, 1, 10))
            self.assertFalse(await self.db.toz_gonder(1, 2, -5))
            self.assertTrue(await self.db.toz_gonder(1, 2, 60))
            self.assertEqual(((await self.db.cuzdan(1))["toz"], (await self.db.cuzdan(2))["toz"]), (40, 60))
        calis(t())

    def test_hatirlatici(self):
        async def t():
            await self.db.hatirlatici_ekle(1, 5, "x", 100)
            await self.db.hatirlatici_ekle(1, None, "y", 10_000)
            gelen = await self.db.vakti_gelenler(simdi=200)
            self.assertEqual([g["metin"] for g in gelen], ["x"])
            self.assertEqual(await self.db.vakti_gelenler(simdi=200), [])   # ikinci kez gelmez
            self.assertEqual(await self.db.hatirlatici_sayisi(1), 1)
        calis(t())

    def test_ai_limit(self):
        async def t():
            for i in range(3):
                self.assertEqual(await self.db.ai_hakki_kullan(1, "g", 3), (True, i + 1))
            self.assertEqual(await self.db.ai_hakki_kullan(1, "g", 3), (False, 3))
            await self.db.ai_hakki_iade(1, "g")
            self.assertEqual(await self.db.ai_hakki_kullan(1, "g", 3), (True, 3))
            self.assertEqual(await self.db.ai_hakki_kullan(1, "g2", 3), (True, 1))   # yeni gün sıfırlar
        calis(t())


if __name__ == "__main__":
    unittest.main()

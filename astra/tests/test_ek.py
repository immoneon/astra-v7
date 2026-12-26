"""Yeni modüllerin veritabanı mantığı testleri."""
import asyncio
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import aiohttp  # noqa: F401
except ImportError:
    sys.modules["aiohttp"] = types.SimpleNamespace(ClientSession=object, ClientTimeout=object, ClientError=Exception)

from core.db import Veritabani  # noqa: E402


def calis(c):
    return asyncio.run(c)


class EkDbTest(unittest.TestCase):
    def setUp(self):
        self.db = Veritabani(":memory:")

    def test_json(self):
        async def t():
            v = await self.db.json_getir(1, "guard", {"a": 1, "b": 2})
            self.assertEqual(v, {"a": 1, "b": 2})
            await self.db.json_yaz(1, "guard", {"a": 5, "liste": ["x"]})
            v = await self.db.json_getir(1, "guard", {"a": 1, "b": 2})
            self.assertEqual(v, {"a": 5, "b": 2, "liste": ["x"]})
            self.assertEqual(await self.db.json_getir(2, "guard", {"a": 1}), {"a": 1})   # sunucular ayrı
        calis(t())

    def test_premium(self):
        async def t():
            self.assertEqual(await self.db.premium_bitis(1), 0)
            import time
            simdi = int(time.time())
            b1 = await self.db.premium_ver(1, 30, simdi)
            self.assertEqual(b1, simdi + 30 * 86400)
            b2 = await self.db.premium_ver(1, 10, simdi)           # üstüne eklenir
            self.assertEqual(b2, simdi + 40 * 86400)
            self.assertGreater(await self.db.premium_bitis(1), 0)
            await self.db.premium_ver(1, 0)
            self.assertEqual(await self.db.premium_bitis(1), 0)
            await self.db.premium_ver(2, 1, simdi - 10 * 86400)    # geçmişte bitmiş
            self.assertEqual(await self.db.premium_bitis(2), 0)
        calis(t())

    def test_modeller(self):
        async def t():
            await self.db.model_ekle("a/b", "Model B", True, 30)
            await self.db.model_ekle("c/d", "Model D", False, 99)
            await self.db.kullanici_model_yaz(5, "a/b")
            self.assertEqual(await self.db.kullanici_model_getir(5), "a/b")
            liste = await self.db.model_listele()
            self.assertEqual([m["model_id"] for m in liste], ["c/d", "a/b"])   # ücretsizler önce
            self.assertEqual((await self.db.model_getir("a/b"))["fiyat"], 30)
            self.assertTrue(await self.db.model_sil("a/b"))
            self.assertIsNone(await self.db.kullanici_model_getir(5))          # kişisel seçim de temizlenir
            self.assertIsNone(await self.db.model_getir("a/b"))
        calis(t())

    def test_yasak_ve_komut(self):
        async def t():
            await self.db.yasakli_yaz(10, "kullanici", "spam", True)
            await self.db.yasakli_yaz(20, "sunucu", None, True)
            y = await self.db.yasaklilar()
            self.assertEqual(y["kullanici"], {10: "spam"})
            self.assertIn(20, y["sunucu"])
            await self.db.yasakli_yaz(10, "kullanici", None, False)
            self.assertEqual((await self.db.yasaklilar())["kullanici"], {})
            await self.db.komut_kapali_yaz(1, "yazitura", True)
            await self.db.komut_kapali_yaz(1, "yazitura", True)
            self.assertEqual(await self.db.komut_kapalilar(), {1: {"yazitura"}})
            await self.db.komut_kapali_yaz(1, "yazitura", False)
            self.assertEqual(await self.db.komut_kapalilar(), {})
        calis(t())

    def test_afk_dogum(self):
        async def t():
            await self.db.afk_yaz(1, 2, "yemek")
            self.assertEqual((await self.db.afk_getir(1, [2, 3]))[2]["sebep"], "yemek")
            self.assertEqual(await self.db.afk_hepsi(), {(1, 2)})
            await self.db.afk_yaz(1, 2, None)
            self.assertEqual(await self.db.afk_getir(1, [2]), {})
            await self.db.dogum_yaz(1, 2, 14, 3)
            await self.db.dogum_yaz(1, 3, 15, 3)
            self.assertEqual(await self.db.dogum_bugun(14, 3), [(1, 2)])
            self.assertEqual(len(await self.db.dogum_liste(1)), 2)
        calis(t())

    def test_cekilis(self):
        async def t():
            cid = await self.db.cekilis_olustur(1, 2, "Nitro", 1, 100, 9)
            await self.db.cekilis_mesaj(cid, 555)
            self.assertEqual((await self.db.cekilis_getir(mesaj_id=555))["odul"], "Nitro")
            self.assertEqual(await self.db.cekilis_katil(cid, 7), (True, 1))
            self.assertEqual(await self.db.cekilis_katil(cid, 8), (True, 2))
            self.assertEqual(await self.db.cekilis_katil(cid, 7), (False, 1))   # tekrar basınca geri çeker
            self.assertEqual(await self.db.cekilis_katilimcilar(cid), [8])
            self.assertEqual(await self.db.cekilis_bitenler(simdi=50), [])
            self.assertEqual(len(await self.db.cekilis_bitenler(simdi=150)), 1)
            self.assertTrue(await self.db.cekilis_bitir(cid))
            self.assertFalse(await self.db.cekilis_bitir(cid))                  # iki kez çekilmez
            self.assertEqual(await self.db.cekilis_bitenler(simdi=150), [])
        calis(t())

    def test_piyango_ve_oy(self):
        async def t():
            await self.db.toz_degistir(1, 200)
            self.assertEqual(await self.db.piyango_bilet_al(1, 3, 50, 10), ("ok", 3))
            self.assertEqual((await self.db.cuzdan(1))["toz"], 50)
            self.assertEqual(await self.db.piyango_bilet_al(1, 2, 50, 10), ("yetersiz", 3))
            self.assertEqual(await self.db.piyango_bilet_al(1, 9, 50, 10), ("limit", 3))
            self.assertEqual(await self.db.piyango_durum(), [(1, 3)])
            await self.db.piyango_sifirla()
            self.assertEqual(await self.db.piyango_durum(), [])
            self.assertEqual(await self.db.oy_odul_dene(1, 1000, simdi=5000), 0)
            self.assertEqual(await self.db.oy_odul_dene(1, 1000, simdi=5400), 600)
            self.assertEqual(await self.db.oy_odul_dene(1, 1000, simdi=6001), 0)
        calis(t())

    def test_kayit_sayac(self):
        async def t():
            self.assertEqual(await self.db.kayit_say(1, 5), 1)
            self.assertEqual(await self.db.kayit_say(1, 5), 2)
            await self.db.kayit_say(1, 6)
            self.assertEqual(await self.db.kayit_siralama(1), [(5, 2), (6, 1)])
        calis(t())


if __name__ == "__main__":
    unittest.main()

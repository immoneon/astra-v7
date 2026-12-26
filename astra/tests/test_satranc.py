"""Satranç motoru testleri:  python -m unittest discover -s tests"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.satranc import (BASLANGIC, Oyun, Pozisyon, ad_kare, degerlendir, en_iyi, hamle_yaz,  # noqa: E402
                          perft, tahta_yaz, uci, uci_coz)

KIWI = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq -"
POZ3 = "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - -"


class PerftTest(unittest.TestCase):
    def test_baslangic(self):
        p = Pozisyon.fen_den(BASLANGIC)
        self.assertEqual([perft(p, d) for d in (1, 2, 3)], [20, 400, 8902])

    def test_kiwipete(self):
        p = Pozisyon.fen_den(KIWI)
        self.assertEqual([perft(p, d) for d in (1, 2)], [48, 2039])

    def test_pozisyon3(self):
        p = Pozisyon.fen_den(POZ3)
        self.assertEqual([perft(p, d) for d in (1, 2, 3)], [14, 191, 2812])

    def test_fen_gidis_donus(self):
        self.assertEqual(Pozisyon.fen_den(BASLANGIC).fen(), BASLANGIC)


class KuralTest(unittest.TestCase):
    def oyna(self, o, *hamleler):
        for h in hamleler:
            m = uci_coz(o.poz, h, o.yasal())
            self.assertIsNotNone(m, h)
            o.oyna(m)

    def test_aptal_mati(self):
        o = Oyun()
        self.oyna(o, "f2f3", "e7e5", "g2g4", "d8h4")
        self.assertEqual(o.durum(), ("mat", "b"))
        self.assertEqual(o.yasal(), [])

    def test_pat(self):
        o = Oyun("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertEqual(o.durum(), ("pat", None))

    def test_en_passant(self):
        o = Oyun()
        self.oyna(o, "e2e4", "a7a6", "e4e5", "d7d5")
        m = uci_coz(o.poz, "e5d6")
        self.assertIsNotNone(m)
        o.oyna(m)
        self.assertEqual(o.poz.tahta[ad_kare("d5")], ".")
        self.assertEqual(o.poz.tahta[ad_kare("d6")], "P")

    def test_ep_hakki_bir_hamle_gecerli(self):
        o = Oyun()
        self.oyna(o, "e2e4", "a7a6", "e4e5", "d7d5", "h2h3", "a6a5")
        self.assertIsNone(uci_coz(o.poz, "e5d6"))

    def test_terfi(self):
        o = Oyun("8/P6k/8/8/8/8/8/K7 w - - 0 1")
        self.assertEqual(sorted(uci(m) for m in o.yasal() if m[0] == ad_kare("a7")),
                         ["a7a8b", "a7a8n", "a7a8q", "a7a8r"])
        m = uci_coz(o.poz, "a7a8")        # harf yok → vezir
        self.assertEqual(m[2], "q")
        o.oyna(uci_coz(o.poz, "a7a8n"))
        self.assertEqual(o.poz.tahta[ad_kare("a8")], "N")

    def test_rok(self):
        o = Oyun("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        o.oyna(uci_coz(o.poz, "O-O"))
        self.assertEqual(o.poz.tahta[ad_kare("g1")], "K")
        self.assertEqual(o.poz.tahta[ad_kare("f1")], "R")
        self.assertEqual(o.poz.hak, "kq")
        o.oyna(uci_coz(o.poz, "e8c8"))
        self.assertEqual(o.poz.tahta[ad_kare("d8")], "r")

    def test_rok_sahtayken_yok(self):
        o = Oyun("4k3/8/8/8/8/8/4r3/R3K2R w KQ - 0 1")
        self.assertIsNone(uci_coz(o.poz, "e1g1"))

    def test_rok_hakki_kale_oynayinca_gider(self):
        o = Oyun("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        self.oyna(o, "h1h2")
        self.assertNotIn("K", o.poz.hak)
        self.assertIn("Q", o.poz.hak)

    def test_yetersiz_materyal(self):
        self.assertEqual(Oyun("8/8/8/4k3/8/8/8/K7 w - - 0 1").durum(), ("yetersiz", None))
        self.assertEqual(Oyun("8/8/8/4k3/8/8/8/KN6 w - - 0 1").durum(), ("yetersiz", None))
        self.assertIsNone(Oyun("8/8/8/4k3/8/8/8/KR6 w - - 0 1").durum())

    def test_elli_hamle(self):
        self.assertEqual(Oyun("8/8/8/4k3/8/8/8/KR6 w - - 100 80").durum(), ("elli", None))

    def test_uclu_tekrar(self):
        o = Oyun()
        self.oyna(o, *["g1f3", "g8f6", "f3g1", "f6g8"] * 2)
        self.assertEqual(o.durum(), ("tekrar", None))

    def test_uci_ayristirma(self):
        o = Oyun()
        self.assertIsNotNone(uci_coz(o.poz, "e2 e4"))
        self.assertIsNotNone(uci_coz(o.poz, "E2-E4"))
        self.assertIsNone(uci_coz(o.poz, "e2e5"))
        self.assertIsNone(uci_coz(o.poz, "zzzz"))

    def test_gosterim(self):
        o = Oyun()
        self.assertEqual(hamle_yaz(o.poz, uci_coz(o.poz, "g1f3")), "♘ g1→f3")
        o = Oyun("7k/6pp/8/8/8/8/8/R3K2R w - - 0 1")
        self.assertTrue(hamle_yaz(o.poz, uci_coz(o.poz, "a1a8")).endswith("#"))


class CizimTest(unittest.TestCase):
    def test_tahta(self):
        o = Oyun()
        o.oyna(uci_coz(o.poz, "e2e4"))
        s = tahta_yaz(o.poz, o.son)
        self.assertTrue(s.startswith("```") and s.rstrip().endswith("```"))
        self.assertIn("[♙]", s)
        self.assertIn("[·]", s)
        self.assertIn(" a ", s)
        self.assertNotEqual(s, tahta_yaz(o.poz, o.son, cevir=True))


class YapayZekaTest(unittest.TestCase):
    def test_degerlendirme_simetrik(self):
        self.assertEqual(degerlendir(Pozisyon.fen_den(BASLANGIC)), 0)

    def test_seviyeler_yasal_hamle_verir(self):
        for seviye in (1, 2, 3):
            p = Pozisyon.fen_den(BASLANGIC)
            t0 = time.monotonic()
            m = en_iyi(p, seviye)
            self.assertIn(m, p.yasal())
            self.assertLess(time.monotonic() - t0, 3.0, f"seviye {seviye}")

    def test_mat_bulur(self):
        # beyaz Ra8# yapabilir
        p = Pozisyon.fen_den("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")
        for seviye in (2, 3):
            self.assertEqual(uci(en_iyi(p, seviye)), "a1a8", seviye)

    def test_bedava_vezir_alir(self):
        p = Pozisyon.fen_den("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1")
        self.assertEqual(uci(en_iyi(p, 3)), "d1d5")

    def test_tam_oyun_sacmalamaz(self):
        o = Oyun()
        for i in range(40):
            if o.durum():
                break
            m = en_iyi(o.poz, 1 if i % 2 else 2)
            self.assertIn(m, o.yasal())
            o.oyna(m)


if __name__ == "__main__":
    unittest.main()

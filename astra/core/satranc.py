"""Bağımsız satranç motoru (python-chess gerektirmez): yasal hamleler, durum tespiti, basit yapay zeka, unicode tahta."""
from __future__ import annotations

import random
import re
import time

BASLANGIC = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
BOS = "."

PARCA_SIMGE = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}


def kare_ad(sq: int) -> str:
    return "abcdefgh"[sq & 7] + str((sq >> 3) + 1)


def ad_kare(ad: str) -> int:
    return (int(ad[1]) - 1) * 8 + "abcdefgh".index(ad[0])


# --- hazır tablolar --------------------------------------------------------------
def _tablolar():
    at, kral, capraz, duz = [], [], [], []
    for sq in range(64):
        r, f = sq >> 3, sq & 7
        at.append([(r + dr) * 8 + f + df for dr, df in
                   ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1))
                   if 0 <= r + dr < 8 and 0 <= f + df < 8])
        kral.append([(r + dr) * 8 + f + df for dr in (-1, 0, 1) for df in (-1, 0, 1)
                     if (dr or df) and 0 <= r + dr < 8 and 0 <= f + df < 8])

        def isinlar(yonler):
            sonuc = []
            for dr, df in yonler:
                yol, rr, ff = [], r + dr, f + df
                while 0 <= rr < 8 and 0 <= ff < 8:
                    yol.append(rr * 8 + ff)
                    rr += dr
                    ff += df
                if yol:
                    sonuc.append(yol)
            return sonuc

        capraz.append(isinlar(((1, 1), (1, -1), (-1, 1), (-1, -1))))
        duz.append(isinlar(((1, 0), (-1, 0), (0, 1), (0, -1))))
    return at, kral, capraz, duz


ATLAR, KRALLAR, CAPRAZ, DUZ = _tablolar()
HAK_KARELERI = {0: "Q", 7: "K", 4: "KQ", 56: "q", 63: "k", 60: "kq"}


def saldirida(tahta: list, sq: int, beyaz: bool) -> bool:
    """sq karesine beyaz (True) ya da siyah (False) taş saldırıyor mu?"""
    r, f = sq >> 3, sq & 7
    pr = r - 1 if beyaz else r + 1
    if 0 <= pr < 8:
        piyon = "P" if beyaz else "p"
        if f > 0 and tahta[pr * 8 + f - 1] == piyon:
            return True
        if f < 7 and tahta[pr * 8 + f + 1] == piyon:
            return True
    at, kral = ("N", "K") if beyaz else ("n", "k")
    for t in ATLAR[sq]:
        if tahta[t] == at:
            return True
    for t in KRALLAR[sq]:
        if tahta[t] == kral:
            return True
    fil, vezir, kale = ("B", "Q", "R") if beyaz else ("b", "q", "r")
    for yol in CAPRAZ[sq]:
        for t in yol:
            c = tahta[t]
            if c != BOS:
                if c == fil or c == vezir:
                    return True
                break
    for yol in DUZ[sq]:
        for t in yol:
            c = tahta[t]
            if c != BOS:
                if c == kale or c == vezir:
                    return True
                break
    return False


class Pozisyon:
    __slots__ = ("tahta", "beyaz", "hak", "ep", "yari", "tam")

    def __init__(self, tahta, beyaz, hak, ep, yari, tam):
        self.tahta = tahta
        self.beyaz = beyaz
        self.hak = hak
        self.ep = ep
        self.yari = yari
        self.tam = tam

    # -- FEN -----------------------------------------------------------------------
    @classmethod
    def fen_den(cls, fen: str) -> "Pozisyon":
        p = fen.split()
        p += ["w", "-", "-", "0", "1"][len(p) - 1:] if len(p) < 6 else []
        tahta = [BOS] * 64
        for i, satir in enumerate(p[0].split("/")):
            r, f = 7 - i, 0
            for ch in satir:
                if ch.isdigit():
                    f += int(ch)
                else:
                    tahta[r * 8 + f] = ch
                    f += 1
        hak = "" if p[2] == "-" else p[2]
        ep = -1 if p[3] == "-" else ad_kare(p[3])
        return cls(tahta, p[1] == "w", hak, ep, int(p[4]), int(p[5]))

    def fen(self) -> str:
        satirlar = []
        for r in range(7, -1, -1):
            s, bos = "", 0
            for f in range(8):
                c = self.tahta[r * 8 + f]
                if c == BOS:
                    bos += 1
                else:
                    s += (str(bos) if bos else "") + c
                    bos = 0
            satirlar.append(s + (str(bos) if bos else ""))
        return " ".join(["/".join(satirlar), "w" if self.beyaz else "b", self.hak or "-",
                         kare_ad(self.ep) if self.ep >= 0 else "-", str(self.yari), str(self.tam)])

    # -- hamle üretimi ---------------------------------------------------------------
    def sahta(self) -> bool:
        """Hamle sırası olan tarafın şahı tehdit altında mı?"""
        kral = "K" if self.beyaz else "k"
        return saldirida(self.tahta, self.tahta.index(kral), not self.beyaz)

    def sahsiz_hamleler(self) -> list:
        b, w, cikti = self.tahta, self.beyaz, []
        for sq in range(64):
            c = b[sq]
            if c == BOS or c.isupper() != w:
                continue
            t = c.upper()
            if t == "P":
                r, f = sq >> 3, sq & 7
                adim, baslangic, son = (8, 1, 7) if w else (-8, 6, 0)
                to = sq + adim
                if b[to] == BOS:
                    if to >> 3 == son:
                        cikti.extend((sq, to, p) for p in "qrbn")
                    else:
                        cikti.append((sq, to, ""))
                        if r == baslangic and b[to + adim] == BOS:
                            cikti.append((sq, to + adim, ""))
                for df in (-1, 1):
                    if 0 <= f + df < 8:
                        to = sq + adim + df
                        d = b[to]
                        if d != BOS and d.isupper() != w:
                            if to >> 3 == son:
                                cikti.extend((sq, to, p) for p in "qrbn")
                            else:
                                cikti.append((sq, to, ""))
                        elif d == BOS and to == self.ep:
                            cikti.append((sq, to, ""))
            elif t == "N" or t == "K":
                for to in (ATLAR[sq] if t == "N" else KRALLAR[sq]):
                    d = b[to]
                    if d == BOS or d.isupper() != w:
                        cikti.append((sq, to, ""))
                if t == "K":
                    self._rok(sq, cikti)
            else:
                yollar = []
                if t in "BQ":
                    yollar += CAPRAZ[sq]
                if t in "RQ":
                    yollar += DUZ[sq]
                for yol in yollar:
                    for to in yol:
                        d = b[to]
                        if d == BOS:
                            cikti.append((sq, to, ""))
                            continue
                        if d.isupper() != w:
                            cikti.append((sq, to, ""))
                        break
        return cikti

    def _rok(self, sq: int, cikti: list) -> None:
        b, w = self.tahta, self.beyaz
        if w and sq == 4:
            if "K" in self.hak and b[5] == BOS and b[6] == BOS and b[7] == "R" \
                    and not saldirida(b, 4, False) and not saldirida(b, 5, False):
                cikti.append((4, 6, ""))
            if "Q" in self.hak and b[1] == BOS and b[2] == BOS and b[3] == BOS and b[0] == "R" \
                    and not saldirida(b, 4, False) and not saldirida(b, 3, False):
                cikti.append((4, 2, ""))
        elif not w and sq == 60:
            if "k" in self.hak and b[61] == BOS and b[62] == BOS and b[63] == "r" \
                    and not saldirida(b, 60, True) and not saldirida(b, 61, True):
                cikti.append((60, 62, ""))
            if "q" in self.hak and b[57] == BOS and b[58] == BOS and b[59] == BOS and b[56] == "r" \
                    and not saldirida(b, 60, True) and not saldirida(b, 59, True):
                cikti.append((60, 58, ""))

    def yap(self, m: tuple) -> "Pozisyon":
        f, t, p = m
        b = self.tahta[:]
        c, hedef = b[f], b[t]
        beyaz = c.isupper()
        yari = 0 if (c in "Pp" or hedef != BOS) else self.yari + 1
        ep = -1
        b[t], b[f] = c, BOS
        if c in "Pp":
            if t == self.ep and hedef == BOS and (f & 7) != (t & 7):
                b[t - 8 if beyaz else t + 8] = BOS
            if abs(t - f) == 16:
                ep = (f + t) // 2
            if p:
                b[t] = p.upper() if beyaz else p
        elif c in "Kk" and abs(t - f) == 2:
            if t > f:
                b[t - 1], b[t + 1] = b[t + 1], BOS
            else:
                b[t + 1], b[t - 2] = b[t - 2], BOS
        hak = self.hak
        for sq in (f, t):
            for ch in HAK_KARELERI.get(sq, ""):
                hak = hak.replace(ch, "")
        return Pozisyon(b, not self.beyaz, hak, ep, yari, self.tam + (0 if self.beyaz else 1))

    def yasal(self) -> list:
        w = self.beyaz
        kral = "K" if w else "k"
        cikti = []
        for m in self.sahsiz_hamleler():
            n = self.yap(m)
            if not saldirida(n.tahta, n.tahta.index(kral), not w):
                cikti.append(m)
        return cikti

    # -- durum -----------------------------------------------------------------------
    def yetersiz_materyal(self) -> bool:
        kalan = [(i, c) for i, c in enumerate(self.tahta) if c not in (BOS, "K", "k")]
        if not kalan:
            return True
        if len(kalan) == 1 and kalan[0][1] in "NnBb":
            return True
        if all(c in "Bb" for _, c in kalan):
            return len({((i >> 3) + (i & 7)) % 2 for i, _ in kalan}) == 1
        return False

    def anahtar(self) -> str:
        """Tekrar tespiti için pozisyon anahtarı (en passant sadece gerçekten yapılabiliyorsa dahil)."""
        ep = -1
        if self.ep >= 0:
            piyon, adim = ("P", -8) if self.beyaz else ("p", 8)
            for df in (-1, 1):
                if 0 <= (self.ep & 7) + df < 8 and self.tahta[self.ep + adim + df] == piyon:
                    ep = self.ep
        return "".join(self.tahta) + ("w" if self.beyaz else "b") + self.hak + str(ep)


def perft(poz: Pozisyon, derinlik: int) -> int:
    hamleler = poz.yasal()
    if derinlik == 1:
        return len(hamleler)
    return sum(perft(poz.yap(m), derinlik - 1) for m in hamleler)


# --- hamle metni -----------------------------------------------------------------
def uci(m: tuple) -> str:
    return kare_ad(m[0]) + kare_ad(m[1]) + m[2]


_UCI = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")


def uci_coz(poz: Pozisyon, metin: str, yasal: list | None = None):
    """'e2e4', 'e2 e4', 'e7e8q', 'e2-e4', 'O-O' → hamle tuple'ı ya da None. Terfi harfi yoksa vezir seçilir."""
    ham = (metin or "").strip().lower()
    yasal = poz.yasal() if yasal is None else yasal
    if ham in ("o-o", "0-0", "o-o-o", "0-0-0"):
        kral = 4 if poz.beyaz else 60
        hedef = kral + (2 if ham.count("o") == 2 or ham.count("0") == 2 else -2)
        return next((m for m in yasal if m[0] == kral and m[1] == hedef and poz.tahta[kral] in "Kk"), None)
    for ch in " -x=:":
        ham = ham.replace(ch, "")
    if not _UCI.match(ham):
        return None
    f, t, p = ad_kare(ham[:2]), ad_kare(ham[2:4]), ham[4:]
    adaylar = [m for m in yasal if m[0] == f and m[1] == t]
    if not adaylar:
        return None
    if p:
        return next((m for m in adaylar if m[2] == p), None)
    return next((m for m in adaylar if m[2] in ("", "q")), None)


def hamle_yaz(poz: Pozisyon, m: tuple) -> str:
    """Okunaklı hamle: '♘ g1→f3', '♟ e4×d5', 'O-O', '♙ e7→e8=♕ +'"""
    f, t, p = m
    c = poz.tahta[f]
    if c in "Kk" and abs(t - f) == 2:
        s = "O-O" if t > f else "O-O-O"
    else:
        alma = poz.tahta[t] != BOS or (c in "Pp" and (f & 7) != (t & 7))
        s = f"{PARCA_SIMGE[c]} {kare_ad(f)}{'×' if alma else '→'}{kare_ad(t)}"
        if p:
            s += "=" + PARCA_SIMGE[p.upper() if c.isupper() else p]
    n = poz.yap(m)
    if n.sahta():
        s += " #" if not n.yasal() else " +"
    return s


# --- oyun (geçmişli) -------------------------------------------------------------
class Oyun:
    def __init__(self, fen: str = BASLANGIC):
        self.poz = Pozisyon.fen_den(fen)
        self.anahtarlar = [self.poz.anahtar()]
        self.hamleler: list[str] = []
        self.son: tuple | None = None
        self.son_yazi: str = ""

    def yasal(self) -> list:
        return self.poz.yasal()

    def oyna(self, m: tuple) -> str:
        """Hamleyi uygular, okunaklı gösterimini döndürür."""
        self.son_yazi = hamle_yaz(self.poz, m)
        self.poz = self.poz.yap(m)
        self.anahtarlar.append(self.poz.anahtar())
        self.hamleler.append(uci(m))
        self.son = m
        return self.son_yazi

    def durum(self):
        """None (devam) ya da (kod, kazanan): kod = mat|pat|yetersiz|elli|tekrar ; kazanan = 'w'|'b'|None."""
        if not self.poz.yasal():
            if self.poz.sahta():
                return ("mat", "b" if self.poz.beyaz else "w")
            return ("pat", None)
        if self.poz.yetersiz_materyal():
            return ("yetersiz", None)
        if self.poz.yari >= 100:
            return ("elli", None)
        if self.anahtarlar.count(self.anahtarlar[-1]) >= 3:
            return ("tekrar", None)
        return None


# --- tahta çizimi ------------------------------------------------------------------
def tahta_yaz(poz: Pozisyon, son: tuple | None = None, cevir: bool = False) -> str:
    """Kod bloğu içinde gösterilecek unicode tahta. Son hamlenin kareleri [ ] içinde gösterilir."""
    isaret = {son[0], son[1]} if son else set()
    dosyalar = range(7, -1, -1) if cevir else range(8)
    satirlar = range(8) if cevir else range(7, -1, -1)
    baslik = "   " + " ".join(f" {'abcdefgh'[f]} " for f in dosyalar)
    cikti = [baslik]
    for r in satirlar:
        hucreler = []
        for f in dosyalar:
            sq = r * 8 + f
            c = poz.tahta[sq]
            g = PARCA_SIMGE[c] if c != BOS else "·"
            hucreler.append(f"[{g}]" if sq in isaret else f" {g} ")
        cikti.append(f"{r + 1}  " + "".join(hucreler) + f" {r + 1}")
    cikti.append(baslik)
    return "```\n" + "\n".join(cikti) + "\n```"


# --- yapay zeka --------------------------------------------------------------------
DEGER = {"P": 100, "N": 320, "B": 330, "R": 500, "Q": 900, "K": 0}
MAT = 100000

_PST = {
    "P": [0, 0, 0, 0, 0, 0, 0, 0, 50, 50, 50, 50, 50, 50, 50, 50, 10, 10, 20, 30, 30, 20, 10, 10,
          5, 5, 10, 25, 25, 10, 5, 5, 0, 0, 0, 20, 20, 0, 0, 0, 5, -5, -10, 0, 0, -10, -5, 5,
          5, 10, 10, -20, -20, 10, 10, 5, 0, 0, 0, 0, 0, 0, 0, 0],
    "N": [-50, -40, -30, -30, -30, -30, -40, -50, -40, -20, 0, 0, 0, 0, -20, -40, -30, 0, 10, 15, 15, 10, 0, -30,
          -30, 5, 15, 20, 20, 15, 5, -30, -30, 0, 15, 20, 20, 15, 0, -30, -30, 5, 10, 15, 15, 10, 5, -30,
          -40, -20, 0, 5, 5, 0, -20, -40, -50, -40, -30, -30, -30, -30, -40, -50],
    "B": [-20, -10, -10, -10, -10, -10, -10, -20, -10, 0, 0, 0, 0, 0, 0, -10, -10, 0, 5, 10, 10, 5, 0, -10,
          -10, 5, 5, 10, 10, 5, 5, -10, -10, 0, 10, 10, 10, 10, 0, -10, -10, 10, 10, 10, 10, 10, 10, -10,
          -10, 5, 0, 0, 0, 0, 5, -10, -20, -10, -10, -10, -10, -10, -10, -20],
    "R": [0, 0, 0, 0, 0, 0, 0, 0, 5, 10, 10, 10, 10, 10, 10, 5, -5, 0, 0, 0, 0, 0, 0, -5,
          -5, 0, 0, 0, 0, 0, 0, -5, -5, 0, 0, 0, 0, 0, 0, -5, -5, 0, 0, 0, 0, 0, 0, -5,
          -5, 0, 0, 0, 0, 0, 0, -5, 0, 0, 0, 5, 5, 0, 0, 0],
    "Q": [-20, -10, -10, -5, -5, -10, -10, -20, -10, 0, 0, 0, 0, 0, 0, -10, -10, 0, 5, 5, 5, 5, 0, -10,
          -5, 0, 5, 5, 5, 5, 0, -5, 0, 0, 5, 5, 5, 5, 0, -5, -10, 5, 5, 5, 5, 5, 0, -10,
          -10, 0, 5, 0, 0, 0, 0, -10, -20, -10, -10, -5, -5, -10, -10, -20],
    "K": [-30, -40, -40, -50, -50, -40, -40, -30, -30, -40, -40, -50, -50, -40, -40, -30,
          -30, -40, -40, -50, -50, -40, -40, -30, -30, -40, -40, -50, -50, -40, -40, -30,
          -20, -30, -30, -40, -40, -30, -30, -20, -10, -20, -20, -20, -20, -20, -20, -10,
          20, 20, 0, 0, 0, 0, 20, 20, 20, 30, 10, 0, 0, 10, 30, 20],
}


def degerlendir(poz: Pozisyon) -> int:
    """Hamle sırası olan tarafın gözünden puan (santipiyon)."""
    puan = 0
    for sq, c in enumerate(poz.tahta):
        if c == BOS:
            continue
        if c.isupper():
            puan += DEGER[c] + _PST[c][sq ^ 56]
        else:
            u = c.upper()
            puan -= DEGER[u] + _PST[u][sq]
    return puan if poz.beyaz else -puan


class _Zaman(Exception):
    pass


def _sirala(poz: Pozisyon, hamleler: list) -> list:
    b = poz.tahta

    def anahtar(m):
        hedef = b[m[1]]
        puan = 0
        if hedef != BOS:
            puan = 10 * DEGER[hedef.upper()] - DEGER[b[m[0]].upper()] + 1000
        elif b[m[0]] in "Pp" and (m[0] & 7) != (m[1] & 7):
            puan = 1000 + 100
        if m[2]:
            puan += 800
        return -puan

    return sorted(hamleler, key=anahtar)


def _sakin(poz: Pozisyon, alfa: int, beta: int, kalan: int, bitis: float) -> int:
    ayakta = degerlendir(poz)
    if kalan == 0 or ayakta >= beta:
        return ayakta
    alfa = max(alfa, ayakta)
    b = poz.tahta
    almalar = [m for m in poz.yasal() if b[m[1]] != BOS or m[2]]
    for m in _sirala(poz, almalar):
        puan = -_sakin(poz.yap(m), -beta, -alfa, kalan - 1, bitis)
        if puan >= beta:
            return puan
        if puan > alfa:
            alfa = puan
    return alfa


def _arama(poz: Pozisyon, derinlik: int, alfa: int, beta: int, ply: int, bitis: float) -> int:
    if time.monotonic() > bitis:
        raise _Zaman
    if derinlik == 0:
        return _sakin(poz, alfa, beta, 2, bitis)
    hamleler = poz.yasal()
    if not hamleler:
        return -MAT + ply if poz.sahta() else 0
    for m in _sirala(poz, hamleler):
        puan = -_arama(poz.yap(m), derinlik - 1, -beta, -alfa, ply + 1, bitis)
        if puan >= beta:
            return puan
        if puan > alfa:
            alfa = puan
    return alfa


def en_iyi(poz: Pozisyon, seviye: int = 2, sure: float = 1.5):
    """Yapay zekanın hamlesi. seviye 1: ağırlıklı rastgele · 2: 1 derinlik açgözlü · 3: alfa-beta (en çok 4 derinlik, süre sınırlı)."""
    hamleler = poz.yasal()
    if not hamleler:
        return None
    random.shuffle(hamleler)
    b = poz.tahta
    if seviye <= 1:
        agirlik = [1 + (4 if b[m[1]] != BOS else 0) + (6 if m[2] == "q" else 0) for m in hamleler]
        return random.choices(hamleler, weights=agirlik)[0]
    if seviye == 2:
        en, en_puan = hamleler[0], -10 ** 9
        for m in hamleler:
            n = poz.yap(m)
            if not n.yasal():
                puan = MAT if n.sahta() else 0
            else:
                puan = -degerlendir(n) + random.randint(-6, 6)
            if puan > en_puan:
                en, en_puan = m, puan
        return en
    bitis = time.monotonic() + sure
    sirali = _sirala(poz, hamleler)
    en = sirali[0]
    for derinlik in range(1, 5):
        try:
            en_puan, aday = -10 ** 9, sirali[0]
            for m in sirali:
                puan = -_arama(poz.yap(m), derinlik - 1, -10 ** 9, -en_puan if en_puan > -10 ** 9 else 10 ** 9, 1, bitis)
                if puan > en_puan:
                    en_puan, aday = puan, m
            en = aday
            sirali = [en] + [m for m in sirali if m != en]
            if en_puan >= MAT - 10:
                break
        except _Zaman:
            break
    return en

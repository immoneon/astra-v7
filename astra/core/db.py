"""SQLite katmanı. Tüm çağrılar iş parçacığında çalışır, event loop'u bloklamaz."""
from __future__ import annotations

import asyncio
import json
import math
import sqlite3
import threading
import time
from pathlib import Path

SEMA = """
CREATE TABLE IF NOT EXISTS ayarlar (
    guild_id INTEGER PRIMARY KEY,
    karsilama_kanal INTEGER,
    karsilama_mesaj TEXT,
    otorol INTEGER,
    log_kanal INTEGER,
    ai_kanal INTEGER,
    ai_kisilik TEXT,
    ai_model TEXT,
    seviye_duyuru INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS xp (
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    xp INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, user_id)
);
CREATE INDEX IF NOT EXISTS xp_sira ON xp (guild_id, xp DESC);
CREATE TABLE IF NOT EXISTS seviye_oduller (
    guild_id INTEGER NOT NULL,
    seviye INTEGER NOT NULL,
    rol_id INTEGER NOT NULL,
    PRIMARY KEY (guild_id, seviye)
);
CREATE TABLE IF NOT EXISTS uyarilar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    mod_id INTEGER NOT NULL,
    sebep TEXT NOT NULL,
    zaman INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS uyari_kisi ON uyarilar (guild_id, user_id);
CREATE TABLE IF NOT EXISTS cezalar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    mod_id INTEGER NOT NULL,
    tur TEXT NOT NULL,
    sebep TEXT,
    saniye INTEGER,
    zaman INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ceza_kisi ON cezalar (guild_id, user_id);
CREATE TABLE IF NOT EXISTS cuzdan (
    user_id INTEGER PRIMARY KEY,
    toz INTEGER NOT NULL DEFAULT 0,
    son_gunluk INTEGER NOT NULL DEFAULT 0,
    seri INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS hatirlaticilar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kanal_id INTEGER,
    metin TEXT NOT NULL,
    vakit INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS hatirlatici_vakit ON hatirlaticilar (vakit);
CREATE TABLE IF NOT EXISTS ai_kullanim (
    user_id INTEGER NOT NULL,
    gun TEXT NOT NULL,
    adet INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, gun)
);

CREATE TABLE IF NOT EXISTS json_ayar (
    guild_id INTEGER NOT NULL,
    anahtar TEXT NOT NULL,
    deger TEXT NOT NULL,
    PRIMARY KEY (guild_id, anahtar)
);
CREATE TABLE IF NOT EXISTS premium (
    user_id INTEGER PRIMARY KEY,
    bitis INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS modeller (
    model_id TEXT PRIMARY KEY,
    ad TEXT NOT NULL,
    pro INTEGER NOT NULL DEFAULT 0,
    fiyat INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS kullanici_model (
    user_id INTEGER PRIMARY KEY,
    model_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS yasakli (
    hedef_id INTEGER NOT NULL,
    tur TEXT NOT NULL,
    sebep TEXT,
    PRIMARY KEY (hedef_id, tur)
);
CREATE TABLE IF NOT EXISTS komut_kapali (
    guild_id INTEGER NOT NULL,
    komut TEXT NOT NULL,
    PRIMARY KEY (guild_id, komut)
);
CREATE TABLE IF NOT EXISTS afk (
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    sebep TEXT NOT NULL,
    zaman INTEGER NOT NULL,
    PRIMARY KEY (guild_id, user_id)
);
CREATE TABLE IF NOT EXISTS dogum (
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    gun INTEGER NOT NULL,
    ay INTEGER NOT NULL,
    PRIMARY KEY (guild_id, user_id)
);
CREATE TABLE IF NOT EXISTS cekilis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    kanal_id INTEGER NOT NULL,
    mesaj_id INTEGER,
    odul TEXT NOT NULL,
    kazanan INTEGER NOT NULL DEFAULT 1,
    bitis INTEGER NOT NULL,
    host_id INTEGER NOT NULL,
    bitti INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cekilis_katilim (
    cekilis_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (cekilis_id, user_id)
);
CREATE TABLE IF NOT EXISTS kayit_sayac (
    guild_id INTEGER NOT NULL,
    yetkili_id INTEGER NOT NULL,
    adet INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, yetkili_id)
);
CREATE TABLE IF NOT EXISTS piyango (
    user_id INTEGER PRIMARY KEY,
    bilet INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS global_kv (
    anahtar TEXT PRIMARY KEY,
    deger TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS oy_odul (
    user_id INTEGER PRIMARY KEY,
    son INTEGER NOT NULL
);
"""

AYAR_SUTUNLARI = {
    "karsilama_kanal", "karsilama_mesaj", "otorol", "log_kanal",
    "ai_kanal", "ai_kisilik", "ai_model", "seviye_duyuru",
}

GUNLUK_BEKLEME = 20 * 3600      # /gunluk arası en az 20 saat
SERI_PENCERESI = 48 * 3600      # 48 saati geçerse seri sıfırlanır


def seviye_hesapla(xp: int) -> int:
    return int(math.sqrt(max(xp, 0) / 60))


def seviye_xp(seviye: int) -> int:
    return 60 * seviye * seviye


class Veritabani:
    def __init__(self, yol: str):
        if yol != ":memory:":
            Path(yol).parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(yol, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._kilit = threading.Lock()
        if yol != ":memory:":
            self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA synchronous=NORMAL")
        self._con.executescript(SEMA)
        self._con.commit()
        self._ayar_onbellek: dict[int, dict] = {}

    # -- altyapı ---------------------------------------------------------------
    async def _calistir(self, fn):
        def sarmal():
            with self._kilit:
                try:
                    sonuc = fn(self._con)
                    self._con.commit()
                    return sonuc
                except Exception:
                    self._con.rollback()
                    raise
        return await asyncio.to_thread(sarmal)

    def kapat(self) -> None:
        with self._kilit:
            self._con.close()

    # -- sunucu ayarları -------------------------------------------------------
    async def ayarlar(self, guild_id: int) -> dict:
        if guild_id in self._ayar_onbellek:
            return dict(self._ayar_onbellek[guild_id])

        def fn(con):
            satir = con.execute("SELECT * FROM ayarlar WHERE guild_id=?", (guild_id,)).fetchone()
            return dict(satir) if satir else {"guild_id": guild_id, "seviye_duyuru": 1}

        veri = await self._calistir(fn)
        self._ayar_onbellek[guild_id] = veri
        return dict(veri)

    async def ayar_yaz(self, guild_id: int, sutun: str, deger) -> None:
        if sutun not in AYAR_SUTUNLARI:
            raise ValueError(f"Bilinmeyen ayar: {sutun}")

        def fn(con):
            con.execute("INSERT OR IGNORE INTO ayarlar (guild_id) VALUES (?)", (guild_id,))
            con.execute(f"UPDATE ayarlar SET {sutun}=? WHERE guild_id=?", (deger, guild_id))

        await self._calistir(fn)
        self._ayar_onbellek.pop(guild_id, None)

    # -- XP / seviye -------------------------------------------------------------
    async def xp_ekle(self, guild_id: int, user_id: int, miktar: int) -> tuple[int, int, int]:
        """(eski_seviye, yeni_seviye, toplam_xp)"""
        def fn(con):
            satir = con.execute("SELECT xp FROM xp WHERE guild_id=? AND user_id=?", (guild_id, user_id)).fetchone()
            eski = satir["xp"] if satir else 0
            yeni = eski + miktar
            con.execute(
                "INSERT INTO xp (guild_id, user_id, xp) VALUES (?,?,?) "
                "ON CONFLICT(guild_id, user_id) DO UPDATE SET xp=excluded.xp",
                (guild_id, user_id, yeni),
            )
            return seviye_hesapla(eski), seviye_hesapla(yeni), yeni

        return await self._calistir(fn)

    async def xp_getir(self, guild_id: int, user_id: int) -> tuple[int, int]:
        """(xp, sıra) — sıra 1'den başlar; kaydı yoksa (0, 0)."""
        def fn(con):
            satir = con.execute("SELECT xp FROM xp WHERE guild_id=? AND user_id=?", (guild_id, user_id)).fetchone()
            if not satir:
                return 0, 0
            sira = con.execute(
                "SELECT COUNT(*) AS n FROM xp WHERE guild_id=? AND xp>?", (guild_id, satir["xp"])
            ).fetchone()["n"] + 1
            return satir["xp"], sira

        return await self._calistir(fn)

    async def siralama(self, guild_id: int, limit: int = 10, atla: int = 0) -> list[tuple[int, int]]:
        def fn(con):
            return [(r["user_id"], r["xp"]) for r in con.execute(
                "SELECT user_id, xp FROM xp WHERE guild_id=? AND xp>0 ORDER BY xp DESC, user_id LIMIT ? OFFSET ?",
                (guild_id, limit, atla))]

        return await self._calistir(fn)

    async def odul_ekle(self, guild_id: int, seviye: int, rol_id: int) -> None:
        await self._calistir(lambda con: con.execute(
            "INSERT INTO seviye_oduller (guild_id, seviye, rol_id) VALUES (?,?,?) "
            "ON CONFLICT(guild_id, seviye) DO UPDATE SET rol_id=excluded.rol_id",
            (guild_id, seviye, rol_id)))

    async def odul_sil(self, guild_id: int, seviye: int) -> bool:
        return await self._calistir(lambda con: con.execute(
            "DELETE FROM seviye_oduller WHERE guild_id=? AND seviye=?", (guild_id, seviye)).rowcount > 0)

    async def oduller(self, guild_id: int) -> list[tuple[int, int]]:
        return await self._calistir(lambda con: [(r["seviye"], r["rol_id"]) for r in con.execute(
            "SELECT seviye, rol_id FROM seviye_oduller WHERE guild_id=? ORDER BY seviye", (guild_id,))])

    # -- uyarılar ----------------------------------------------------------------
    async def uyari_ekle(self, guild_id: int, user_id: int, mod_id: int, sebep: str) -> tuple[int, int]:
        """(uyarı_id, kişinin toplam uyarısı)"""
        def fn(con):
            cur = con.execute(
                "INSERT INTO uyarilar (guild_id, user_id, mod_id, sebep, zaman) VALUES (?,?,?,?,?)",
                (guild_id, user_id, mod_id, sebep, int(time.time())))
            toplam = con.execute(
                "SELECT COUNT(*) AS n FROM uyarilar WHERE guild_id=? AND user_id=?", (guild_id, user_id)).fetchone()["n"]
            return cur.lastrowid, toplam

        return await self._calistir(fn)

    async def uyarilar(self, guild_id: int, user_id: int) -> list[dict]:
        return await self._calistir(lambda con: [dict(r) for r in con.execute(
            "SELECT * FROM uyarilar WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT 25", (guild_id, user_id))])

    async def uyari_sil(self, guild_id: int, uyari_id: int) -> bool:
        return await self._calistir(lambda con: con.execute(
            "DELETE FROM uyarilar WHERE guild_id=? AND id=?", (guild_id, uyari_id)).rowcount > 0)

    # -- ceza sicili (Lawliet'teki 'Ceza #N') ---------------------------------------
    async def ceza_kaydet(self, guild_id: int, user_id: int, mod_id: int, tur: str, sebep: str | None, saniye: int | None = None) -> int:
        return await self._calistir(lambda con: con.execute(
            "INSERT INTO cezalar (guild_id, user_id, mod_id, tur, sebep, saniye, zaman) VALUES (?,?,?,?,?,?,?)",
            (guild_id, user_id, mod_id, tur, sebep, saniye, int(time.time()))).lastrowid)

    async def sicil_listele(self, guild_id: int, user_id: int, limit: int = 15) -> list[dict]:
        return await self._calistir(lambda con: [dict(r) for r in con.execute(
            "SELECT * FROM cezalar WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT ?", (guild_id, user_id, limit))])

    # -- cüzdan (Yıldız Tozu) ---------------------------------------------------
    async def cuzdan(self, user_id: int) -> dict:
        def fn(con):
            r = con.execute("SELECT * FROM cuzdan WHERE user_id=?", (user_id,)).fetchone()
            return dict(r) if r else {"user_id": user_id, "toz": 0, "son_gunluk": 0, "seri": 0}

        return await self._calistir(fn)

    async def gunluk_al(self, user_id: int, simdi: int | None = None) -> dict:
        """{'durum': 'ok'|'bekle', 'miktar', 'seri', 'kalan', 'toz'}"""
        simdi = int(simdi if simdi is not None else time.time())

        def fn(con):
            con.execute("INSERT OR IGNORE INTO cuzdan (user_id) VALUES (?)", (user_id,))
            r = con.execute("SELECT * FROM cuzdan WHERE user_id=?", (user_id,)).fetchone()
            gecen = simdi - r["son_gunluk"]
            if r["son_gunluk"] and gecen < GUNLUK_BEKLEME:
                return {"durum": "bekle", "kalan": GUNLUK_BEKLEME - gecen, "toz": r["toz"], "seri": r["seri"], "miktar": 0}
            seri = r["seri"] + 1 if r["son_gunluk"] and gecen <= SERI_PENCERESI else 1
            miktar = 100 + 25 * min(seri - 1, 6)
            con.execute("UPDATE cuzdan SET toz=toz+?, son_gunluk=?, seri=? WHERE user_id=?",
                        (miktar, simdi, seri, user_id))
            return {"durum": "ok", "miktar": miktar, "seri": seri, "kalan": 0, "toz": r["toz"] + miktar}

        return await self._calistir(fn)

    async def toz_degistir(self, user_id: int, fark: int) -> int | None:
        """Bakiyeyi fark kadar değiştirir. Bakiye eksiye düşecekse hiçbir şey yapmaz ve None döner."""
        def fn(con):
            con.execute("INSERT OR IGNORE INTO cuzdan (user_id) VALUES (?)", (user_id,))
            bakiye = con.execute("SELECT toz FROM cuzdan WHERE user_id=?", (user_id,)).fetchone()["toz"]
            if bakiye + fark < 0:
                return None
            con.execute("UPDATE cuzdan SET toz=toz+? WHERE user_id=?", (fark, user_id))
            return bakiye + fark

        return await self._calistir(fn)

    async def toz_gonder(self, kimden: int, kime: int, miktar: int) -> bool:
        if miktar <= 0 or kimden == kime:
            return False

        def fn(con):
            con.execute("INSERT OR IGNORE INTO cuzdan (user_id) VALUES (?)", (kimden,))
            con.execute("INSERT OR IGNORE INTO cuzdan (user_id) VALUES (?)", (kime,))
            bakiye = con.execute("SELECT toz FROM cuzdan WHERE user_id=?", (kimden,)).fetchone()["toz"]
            if bakiye < miktar:
                return False
            con.execute("UPDATE cuzdan SET toz=toz-? WHERE user_id=?", (miktar, kimden))
            con.execute("UPDATE cuzdan SET toz=toz+? WHERE user_id=?", (miktar, kime))
            return True

        return await self._calistir(fn)

    async def zenginler(self, limit: int = 10) -> list[tuple[int, int]]:
        return await self._calistir(lambda con: [(r["user_id"], r["toz"]) for r in con.execute(
            "SELECT user_id, toz FROM cuzdan WHERE toz>0 ORDER BY toz DESC, user_id LIMIT ?", (limit,))])

    # -- hatırlatıcılar ----------------------------------------------------------
    async def hatirlatici_ekle(self, user_id: int, kanal_id: int | None, metin: str, vakit: int) -> int:
        return await self._calistir(lambda con: con.execute(
            "INSERT INTO hatirlaticilar (user_id, kanal_id, metin, vakit) VALUES (?,?,?,?)",
            (user_id, kanal_id, metin, vakit)).lastrowid)

    async def hatirlatici_sayisi(self, user_id: int) -> int:
        return await self._calistir(lambda con: con.execute(
            "SELECT COUNT(*) AS n FROM hatirlaticilar WHERE user_id=?", (user_id,)).fetchone()["n"])

    async def hatirlatici_listele(self, user_id: int) -> list[dict]:
        return await self._calistir(lambda con: [dict(r) for r in con.execute(
            "SELECT * FROM hatirlaticilar WHERE user_id=? ORDER BY vakit LIMIT 25", (user_id,))])

    async def hatirlatici_sil(self, user_id: int, hid: int) -> bool:
        return await self._calistir(lambda con: con.execute(
            "DELETE FROM hatirlaticilar WHERE user_id=? AND id=?", (user_id, hid)).rowcount > 0)

    async def vakti_gelenler(self, simdi: int | None = None) -> list[dict]:
        """Vakti gelen hatırlatıcıları döndürür ve aynı işlemde siler (iki kez gönderilmesin)."""
        simdi = int(simdi if simdi is not None else time.time())

        def fn(con):
            satirlar = [dict(r) for r in con.execute(
                "SELECT * FROM hatirlaticilar WHERE vakit<=? ORDER BY vakit LIMIT 50", (simdi,))]
            for s in satirlar:
                con.execute("DELETE FROM hatirlaticilar WHERE id=?", (s["id"],))
            return satirlar

        return await self._calistir(fn)

    # -- AI kullanım sınırı ------------------------------------------------------
    async def ai_hakki_kullan(self, user_id: int, gun: str, limit: int) -> tuple[bool, int]:
        """(izin_var_mı, bugünkü_kullanım). limit<=0 → sınırsız (yine de sayılır)."""
        def fn(con):
            con.execute("INSERT OR IGNORE INTO ai_kullanim (user_id, gun, adet) VALUES (?,?,0)", (user_id, gun))
            adet = con.execute("SELECT adet FROM ai_kullanim WHERE user_id=? AND gun=?", (user_id, gun)).fetchone()["adet"]
            if limit > 0 and adet >= limit:
                return False, adet
            con.execute("UPDATE ai_kullanim SET adet=adet+1 WHERE user_id=? AND gun=?", (user_id, gun))
            con.execute("DELETE FROM ai_kullanim WHERE gun<>?", (gun,))   # eski günleri temizle
            return True, adet + 1

        return await self._calistir(fn)

    async def ai_hakki_iade(self, user_id: int, gun: str) -> None:
        """API hatası olduysa kullanıcının hakkı yanmasın."""
        await self._calistir(lambda con: con.execute(
            "UPDATE ai_kullanim SET adet=MAX(adet-1,0) WHERE user_id=? AND gun=?", (user_id, gun)))

    # -- modül ayarları (JSON) -------------------------------------------------------
    async def json_getir(self, guild_id: int, anahtar: str, varsayilan: dict | None = None) -> dict:
        def fn(con):
            r = con.execute("SELECT deger FROM json_ayar WHERE guild_id=? AND anahtar=?", (guild_id, anahtar)).fetchone()
            return json.loads(r["deger"]) if r else None

        veri = await self._calistir(fn)
        sonuc = dict(varsayilan or {})
        if isinstance(veri, dict):
            sonuc.update(veri)
        return sonuc

    async def json_yaz(self, guild_id: int, anahtar: str, veri: dict) -> None:
        await self._calistir(lambda con: con.execute(
            "INSERT INTO json_ayar (guild_id, anahtar, deger) VALUES (?,?,?) "
            "ON CONFLICT(guild_id, anahtar) DO UPDATE SET deger=excluded.deger",
            (guild_id, anahtar, json.dumps(veri, ensure_ascii=False))))

    async def kv_getir(self, anahtar: str, varsayilan: str | None = None) -> str | None:
        def fn(con):
            r = con.execute("SELECT deger FROM global_kv WHERE anahtar=?", (anahtar,)).fetchone()
            return r["deger"] if r else varsayilan
        return await self._calistir(fn)

    async def kv_yaz(self, anahtar: str, deger: str) -> None:
        await self._calistir(lambda con: con.execute(
            "INSERT INTO global_kv (anahtar, deger) VALUES (?,?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger",
            (anahtar, deger)))

    # -- premium ---------------------------------------------------------------------
    async def premium_bitis(self, user_id: int) -> int:
        """Premium bitiş zamanı (epoch). Premium yoksa/süresi bittiyse 0."""
        def fn(con):
            r = con.execute("SELECT bitis FROM premium WHERE user_id=?", (user_id,)).fetchone()
            return r["bitis"] if r and r["bitis"] > time.time() else 0
        return await self._calistir(fn)

    async def premium_ver(self, user_id: int, gun: int, simdi: int | None = None) -> int:
        """Süreyi uzatır (varsa üstüne ekler). Yeni bitiş zamanını döner. gun<=0 → kaldırır (0 döner)."""
        simdi = int(simdi if simdi is not None else time.time())

        def fn(con):
            if gun <= 0:
                con.execute("DELETE FROM premium WHERE user_id=?", (user_id,))
                return 0
            r = con.execute("SELECT bitis FROM premium WHERE user_id=?", (user_id,)).fetchone()
            baslangic = max(simdi, r["bitis"]) if r else simdi
            bitis = baslangic + gun * 86400
            con.execute("INSERT INTO premium (user_id, bitis) VALUES (?,?) "
                        "ON CONFLICT(user_id) DO UPDATE SET bitis=excluded.bitis", (user_id, bitis))
            return bitis
        return await self._calistir(fn)

    # -- model kataloğu ----------------------------------------------------------------
    async def model_ekle(self, model_id: str, ad: str, pro: bool, fiyat: int) -> None:
        await self._calistir(lambda con: con.execute(
            "INSERT INTO modeller (model_id, ad, pro, fiyat) VALUES (?,?,?,?) "
            "ON CONFLICT(model_id) DO UPDATE SET ad=excluded.ad, pro=excluded.pro, fiyat=excluded.fiyat",
            (model_id, ad, 1 if pro else 0, max(0, fiyat))))

    async def model_sil(self, model_id: str) -> bool:
        def fn(con):
            con.execute("DELETE FROM kullanici_model WHERE model_id=?", (model_id,))
            return con.execute("DELETE FROM modeller WHERE model_id=?", (model_id,)).rowcount > 0
        return await self._calistir(fn)

    async def model_listele(self) -> list[dict]:
        return await self._calistir(lambda con: [dict(r) for r in con.execute(
            "SELECT * FROM modeller ORDER BY pro, ad")])

    async def model_getir(self, model_id: str) -> dict | None:
        def fn(con):
            r = con.execute("SELECT * FROM modeller WHERE model_id=?", (model_id,)).fetchone()
            return dict(r) if r else None
        return await self._calistir(fn)

    async def kullanici_model_yaz(self, user_id: int, model_id: str | None) -> None:
        def fn(con):
            if model_id is None:
                con.execute("DELETE FROM kullanici_model WHERE user_id=?", (user_id,))
            else:
                con.execute("INSERT INTO kullanici_model (user_id, model_id) VALUES (?,?) "
                            "ON CONFLICT(user_id) DO UPDATE SET model_id=excluded.model_id", (user_id, model_id))
        await self._calistir(fn)

    async def kullanici_model_getir(self, user_id: int) -> str | None:
        def fn(con):
            r = con.execute("SELECT model_id FROM kullanici_model WHERE user_id=?", (user_id,)).fetchone()
            return r["model_id"] if r else None
        return await self._calistir(fn)

    # -- bot yasağı / komut kapatma ----------------------------------------------------
    async def yasakli_yaz(self, hedef_id: int, tur: str, sebep: str | None, yasakla: bool) -> None:
        def fn(con):
            if yasakla:
                con.execute("INSERT INTO yasakli (hedef_id, tur, sebep) VALUES (?,?,?) "
                            "ON CONFLICT(hedef_id, tur) DO UPDATE SET sebep=excluded.sebep", (hedef_id, tur, sebep))
            else:
                con.execute("DELETE FROM yasakli WHERE hedef_id=? AND tur=?", (hedef_id, tur))
        await self._calistir(fn)

    async def yasaklilar(self) -> dict[str, dict[int, str]]:
        def fn(con):
            sonuc: dict[str, dict[int, str]] = {"kullanici": {}, "sunucu": {}}
            for r in con.execute("SELECT * FROM yasakli"):
                sonuc.setdefault(r["tur"], {})[r["hedef_id"]] = r["sebep"] or ""
            return sonuc
        return await self._calistir(fn)

    async def komut_kapali_yaz(self, guild_id: int, komut: str, kapali: bool) -> None:
        def fn(con):
            if kapali:
                con.execute("INSERT OR IGNORE INTO komut_kapali (guild_id, komut) VALUES (?,?)", (guild_id, komut))
            else:
                con.execute("DELETE FROM komut_kapali WHERE guild_id=? AND komut=?", (guild_id, komut))
        await self._calistir(fn)

    async def komut_kapalilar(self) -> dict[int, set[str]]:
        def fn(con):
            sonuc: dict[int, set[str]] = {}
            for r in con.execute("SELECT * FROM komut_kapali"):
                sonuc.setdefault(r["guild_id"], set()).add(r["komut"])
            return sonuc
        return await self._calistir(fn)

    # -- AFK -------------------------------------------------------------------------
    async def afk_yaz(self, guild_id: int, user_id: int, sebep: str | None) -> None:
        def fn(con):
            if sebep is None:
                con.execute("DELETE FROM afk WHERE guild_id=? AND user_id=?", (guild_id, user_id))
            else:
                con.execute("INSERT INTO afk (guild_id, user_id, sebep, zaman) VALUES (?,?,?,?) "
                            "ON CONFLICT(guild_id, user_id) DO UPDATE SET sebep=excluded.sebep, zaman=excluded.zaman",
                            (guild_id, user_id, sebep, int(time.time())))
        await self._calistir(fn)

    async def afk_getir(self, guild_id: int, user_ids: list[int]) -> dict[int, dict]:
        if not user_ids:
            return {}
        def fn(con):
            yer = ",".join("?" * len(user_ids))
            return {r["user_id"]: dict(r) for r in con.execute(
                f"SELECT * FROM afk WHERE guild_id=? AND user_id IN ({yer})", (guild_id, *user_ids))}
        return await self._calistir(fn)

    # -- doğum günü --------------------------------------------------------------------
    async def dogum_yaz(self, guild_id: int, user_id: int, gun: int | None, ay: int | None) -> None:
        def fn(con):
            if gun is None:
                con.execute("DELETE FROM dogum WHERE guild_id=? AND user_id=?", (guild_id, user_id))
            else:
                con.execute("INSERT INTO dogum (guild_id, user_id, gun, ay) VALUES (?,?,?,?) "
                            "ON CONFLICT(guild_id, user_id) DO UPDATE SET gun=excluded.gun, ay=excluded.ay",
                            (guild_id, user_id, gun, ay))
        await self._calistir(fn)

    async def dogum_bugun(self, gun: int, ay: int) -> list[tuple[int, int]]:
        return await self._calistir(lambda con: [(r["guild_id"], r["user_id"]) for r in con.execute(
            "SELECT guild_id, user_id FROM dogum WHERE gun=? AND ay=?", (gun, ay))])

    async def dogum_liste(self, guild_id: int) -> list[tuple[int, int, int]]:
        return await self._calistir(lambda con: [(r["user_id"], r["gun"], r["ay"]) for r in con.execute(
            "SELECT user_id, gun, ay FROM dogum WHERE guild_id=? ORDER BY ay, gun LIMIT 100", (guild_id,))])

    # -- çekiliş -----------------------------------------------------------------------
    async def cekilis_olustur(self, guild_id: int, kanal_id: int, odul: str, kazanan: int, bitis: int, host_id: int) -> int:
        return await self._calistir(lambda con: con.execute(
            "INSERT INTO cekilis (guild_id, kanal_id, odul, kazanan, bitis, host_id) VALUES (?,?,?,?,?,?)",
            (guild_id, kanal_id, odul, kazanan, bitis, host_id)).lastrowid)

    async def cekilis_mesaj(self, cid: int, mesaj_id: int) -> None:
        await self._calistir(lambda con: con.execute("UPDATE cekilis SET mesaj_id=? WHERE id=?", (mesaj_id, cid)))

    async def cekilis_getir(self, cid: int | None = None, mesaj_id: int | None = None) -> dict | None:
        def fn(con):
            if cid is not None:
                r = con.execute("SELECT * FROM cekilis WHERE id=?", (cid,)).fetchone()
            else:
                r = con.execute("SELECT * FROM cekilis WHERE mesaj_id=?", (mesaj_id,)).fetchone()
            return dict(r) if r else None
        return await self._calistir(fn)

    async def cekilis_katil(self, cid: int, user_id: int) -> tuple[bool, int]:
        """(yeni_katilim_mi, toplam). Zaten katılmışsa katılım geri alınır (False)."""
        def fn(con):
            var = con.execute("SELECT 1 FROM cekilis_katilim WHERE cekilis_id=? AND user_id=?", (cid, user_id)).fetchone()
            if var:
                con.execute("DELETE FROM cekilis_katilim WHERE cekilis_id=? AND user_id=?", (cid, user_id))
            else:
                con.execute("INSERT INTO cekilis_katilim (cekilis_id, user_id) VALUES (?,?)", (cid, user_id))
            n = con.execute("SELECT COUNT(*) AS n FROM cekilis_katilim WHERE cekilis_id=?", (cid,)).fetchone()["n"]
            return (not var), n
        return await self._calistir(fn)

    async def cekilis_katilimcilar(self, cid: int) -> list[int]:
        return await self._calistir(lambda con: [r["user_id"] for r in con.execute(
            "SELECT user_id FROM cekilis_katilim WHERE cekilis_id=?", (cid,))])

    async def cekilis_bitir(self, cid: int) -> bool:
        """Çekilişi bitmiş işaretler. Zaten bitmişse False (iki kez çekilmesin)."""
        return await self._calistir(lambda con: con.execute(
            "UPDATE cekilis SET bitti=1 WHERE id=? AND bitti=0", (cid,)).rowcount > 0)

    async def cekilis_bitenler(self, simdi: int | None = None) -> list[dict]:
        simdi = int(simdi if simdi is not None else time.time())
        return await self._calistir(lambda con: [dict(r) for r in con.execute(
            "SELECT * FROM cekilis WHERE bitti=0 AND bitis<=? AND mesaj_id IS NOT NULL LIMIT 20", (simdi,))])

    # -- kayıt sayacı ------------------------------------------------------------------
    async def kayit_say(self, guild_id: int, yetkili_id: int) -> int:
        def fn(con):
            con.execute("INSERT OR IGNORE INTO kayit_sayac (guild_id, yetkili_id, adet) VALUES (?,?,0)", (guild_id, yetkili_id))
            con.execute("UPDATE kayit_sayac SET adet=adet+1 WHERE guild_id=? AND yetkili_id=?", (guild_id, yetkili_id))
            return con.execute("SELECT adet FROM kayit_sayac WHERE guild_id=? AND yetkili_id=?", (guild_id, yetkili_id)).fetchone()["adet"]
        return await self._calistir(fn)

    async def kayit_siralama(self, guild_id: int) -> list[tuple[int, int]]:
        return await self._calistir(lambda con: [(r["yetkili_id"], r["adet"]) for r in con.execute(
            "SELECT yetkili_id, adet FROM kayit_sayac WHERE guild_id=? ORDER BY adet DESC LIMIT 10", (guild_id,))])

    # -- piyango -----------------------------------------------------------------------
    async def piyango_bilet_al(self, user_id: int, adet: int, fiyat: int, azami: int) -> tuple[str, int]:
        """('ok'|'yetersiz'|'limit', kullanıcının toplam bileti). Toz düşme ve bilet yazma tek işlemde."""
        def fn(con):
            con.execute("INSERT OR IGNORE INTO piyango (user_id, bilet) VALUES (?,0)", (user_id,))
            mevcut = con.execute("SELECT bilet FROM piyango WHERE user_id=?", (user_id,)).fetchone()["bilet"]
            if mevcut + adet > azami:
                return "limit", mevcut
            con.execute("INSERT OR IGNORE INTO cuzdan (user_id) VALUES (?)", (user_id,))
            toz = con.execute("SELECT toz FROM cuzdan WHERE user_id=?", (user_id,)).fetchone()["toz"]
            if toz < adet * fiyat:
                return "yetersiz", mevcut
            con.execute("UPDATE cuzdan SET toz=toz-? WHERE user_id=?", (adet * fiyat, user_id))
            con.execute("UPDATE piyango SET bilet=bilet+? WHERE user_id=?", (adet, user_id))
            return "ok", mevcut + adet
        return await self._calistir(fn)

    async def piyango_durum(self) -> list[tuple[int, int]]:
        return await self._calistir(lambda con: [(r["user_id"], r["bilet"]) for r in con.execute(
            "SELECT user_id, bilet FROM piyango WHERE bilet>0")])

    async def piyango_sifirla(self) -> None:
        await self._calistir(lambda con: con.execute("DELETE FROM piyango"))

    # -- oy ödülü ----------------------------------------------------------------------
    async def oy_odul_dene(self, user_id: int, bekleme: int, simdi: int | None = None) -> int:
        """0 → verilebilir (kayıt güncellendi); >0 → kalan saniye."""
        simdi = int(simdi if simdi is not None else time.time())
        def fn(con):
            r = con.execute("SELECT son FROM oy_odul WHERE user_id=?", (user_id,)).fetchone()
            if r and simdi - r["son"] < bekleme:
                return bekleme - (simdi - r["son"])
            con.execute("INSERT INTO oy_odul (user_id, son) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET son=excluded.son",
                        (user_id, simdi))
            return 0
        return await self._calistir(fn)

    async def afk_hepsi(self) -> set[tuple[int, int]]:
        return await self._calistir(lambda con: {(r["guild_id"], r["user_id"]) for r in con.execute("SELECT guild_id, user_id FROM afk")})

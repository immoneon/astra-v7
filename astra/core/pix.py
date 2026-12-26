"""PixRouter istemcisi (OpenAI uyumlu /chat/completions)."""
from __future__ import annotations

import asyncio
import base64
import json
import re
import time

import aiohttp

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_GECICI_DURUMLAR = {429, 500, 502, 503, 504}


class PixHatasi(Exception):
    """tur: ayar | yetki | model | limit | sunucu | istek | zaman | bos | ag"""

    MESAJLAR = {
        "ayar": "AI anahtarı (`PIXAPI`) tanımlı değil. Bot sahibi `.env` dosyasını doldurmalı.",
        "yetki": "PixRouter anahtarı reddedildi. Anahtar yanlış ya da süresi dolmuş olabilir.",
        "model": "Seçili model PixRouter'da bulunamadı. `/ai-ayar model` ile başka bir model seç.",
        "limit": "PixRouter şu an yoğun (istek sınırı). Birkaç saniye sonra tekrar dene.",
        "sunucu": "PixRouter sunucusu şu an yanıt veremiyor. Biraz sonra tekrar dene.",
        "zaman": "Yanıt çok uzun sürdü ve zaman aşımına uğradı. Daha kısa bir istekle dene.",
        "istek": "PixRouter isteği kabul etmedi. Daha kısa ya da farklı bir istekle dene.",
        "bos": "Model boş bir yanıt döndürdü. İsteği biraz değiştirip tekrar dene.",
        "ag": "PixRouter'a bağlanılamadı. Ağ bağlantısını kontrol et.",
    }

    def __init__(self, tur: str, detay: str = "", durum: int | None = None):
        self.tur = tur
        self.detay = detay
        self.durum = durum
        super().__init__(f"{tur}: {detay}" if detay else tur)

    @property
    def kullanici_mesaji(self) -> str:
        return self.MESAJLAR.get(self.tur, "Bilinmeyen bir AI hatası oluştu.")


def metin_cikar(icerik) -> str:
    """message.content str ya da parça listesi olabilir."""
    if icerik is None:
        return ""
    if isinstance(icerik, str):
        return icerik
    if isinstance(icerik, list):
        parcalar = []
        for p in icerik:
            if isinstance(p, str):
                parcalar.append(p)
            elif isinstance(p, dict) and isinstance(p.get("text"), str):
                parcalar.append(p["text"])
        return "".join(parcalar)
    return ""


def yanit_ayikla(govde: str) -> str:
    """Ham HTTP gövdesinden yanıt metnini çıkarır. Düz JSON ve SSE ('data: ...') ikisini de destekler."""
    govde = (govde or "").strip()
    if not govde:
        return ""
    if govde.startswith("data:") or "\ndata:" in govde:
        parcalar = []
        for satir in govde.splitlines():
            satir = satir.strip()
            if not satir.startswith("data:"):
                continue
            yuk = satir[5:].strip()
            if not yuk or yuk == "[DONE]":
                continue
            try:
                veri = json.loads(yuk)
            except json.JSONDecodeError:
                continue
            for secim in veri.get("choices") or []:
                delta = secim.get("delta") or secim.get("message") or {}
                parcalar.append(metin_cikar(delta.get("content")))
        return "".join(parcalar)
    try:
        veri = json.loads(govde)
    except json.JSONDecodeError:
        return ""
    secimler = veri.get("choices") or []
    if not secimler:
        return ""
    mesaj = secimler[0].get("message") or {}
    return metin_cikar(mesaj.get("content"))


def temizle(metin: str) -> str:
    return _THINK.sub("", metin or "").strip()


class PixIstemci:
    def __init__(self, anahtar: str | None, taban_url: str, varsayilan_model: str, zaman_asimi: int = 90):
        self.anahtar = anahtar
        self.taban_url = taban_url.rstrip("/")
        self.varsayilan_model = varsayilan_model
        self.zaman_asimi = zaman_asimi
        self._oturum: aiohttp.ClientSession | None = None
        self._modeller: list[str] = []
        self._modeller_zaman = 0.0

    @property
    def hazir(self) -> bool:
        return bool(self.anahtar)

    def _baslik(self) -> dict:
        return {"Authorization": f"Bearer {self.anahtar}", "Content-Type": "application/json"}

    async def _oturum_al(self) -> aiohttp.ClientSession:
        if self._oturum is None or self._oturum.closed:
            self._oturum = aiohttp.ClientSession()
        return self._oturum

    async def kapat(self) -> None:
        if self._oturum and not self._oturum.closed:
            await self._oturum.close()

    async def sohbet(self, mesajlar: list[dict], *, model: str | None = None,
                     sicaklik: float = 0.7, max_token: int = 1024) -> str:
        if not self.hazir:
            raise PixHatasi("ayar")
        govde = {
            "model": model or self.varsayilan_model,
            "messages": mesajlar,
            "temperature": sicaklik,
            "max_tokens": max_token,
            "stream": False,
        }
        son_hata: PixHatasi | None = None
        for deneme in range(3):
            try:
                oturum = await self._oturum_al()
                zaman = aiohttp.ClientTimeout(total=self.zaman_asimi, connect=15)
                async with oturum.post(f"{self.taban_url}/chat/completions", json=govde,
                                       headers=self._baslik(), timeout=zaman) as r:
                    ham = await r.text()
                    if r.status == 200:
                        metin = temizle(yanit_ayikla(ham))
                        if not metin:
                            raise PixHatasi("bos", ham[:200])
                        return metin
                    if r.status in (401, 403):
                        raise PixHatasi("yetki", ham[:200], r.status)
                    if r.status in (400, 404) and "model" in ham.lower():
                        raise PixHatasi("model", ham[:200], r.status)
                    if r.status == 429:
                        son_hata = PixHatasi("limit", ham[:200], r.status)
                    elif r.status in _GECICI_DURUMLAR:
                        son_hata = PixHatasi("sunucu", ham[:200], r.status)
                    else:
                        raise PixHatasi("istek", f"HTTP {r.status}: {ham[:200]}", r.status)
                    bekle = 1.5 * (deneme + 1)
                    try:
                        bekle = min(float(r.headers.get("Retry-After", bekle)), 10.0)
                    except ValueError:
                        pass
            except PixHatasi as e:
                if e.tur not in ("limit", "sunucu"):
                    raise
                son_hata = e
                bekle = 1.5 * (deneme + 1)
            except asyncio.TimeoutError:
                son_hata = PixHatasi("zaman")
                bekle = 1.0
            except aiohttp.ClientError as e:
                son_hata = PixHatasi("ag", str(e))
                bekle = 1.5 * (deneme + 1)
            if deneme < 2:
                await asyncio.sleep(bekle)
        raise son_hata or PixHatasi("sunucu")

    async def modeller(self, zorla: bool = False) -> list[str]:
        """Canlı model listesi (30 dk önbellek). Başarısızsa eldeki listeyi ya da [] döner."""
        if not self.hazir:
            return []
        if self._modeller and not zorla and time.monotonic() - self._modeller_zaman < 1800:
            return self._modeller
        try:
            oturum = await self._oturum_al()
            async with oturum.get(f"{self.taban_url}/models", headers=self._baslik(),
                                  timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status != 200:
                    return self._modeller
                veri = await r.json(content_type=None)
            idler = sorted({m["id"] for m in veri.get("data", []) if isinstance(m, dict) and m.get("id")})
            if idler:
                self._modeller = idler
                self._modeller_zaman = time.monotonic()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            pass
        return self._modeller

    async def gorsel_uret(self, istem: str, model: str) -> bytes:
        """POST {taban}/images/generations → ham görsel baytları (b64, data-URI ve URL yanıtlarını destekler)."""
        if not self.hazir:
            raise PixHatasi("ayar")
        son: PixHatasi | None = None
        for deneme in range(2):
            try:
                oturum = await self._oturum_al()
                async with oturum.post(f"{self.taban_url}/images/generations", json={"model": model, "prompt": istem},
                                       headers={**self._baslik(), "Accept": "application/json"},
                                       timeout=aiohttp.ClientTimeout(total=300, connect=20)) as r:
                    ham = await r.text()
                    if r.status in (401, 403):
                        raise PixHatasi("yetki", ham[:200], r.status)
                    if r.status != 200:
                        son = PixHatasi("limit" if r.status == 429 else "sunucu", ham[:200], r.status)
                    else:
                        veri = json.loads(ham)
                        oge = (veri.get("data") or [veri])[0]
                        b64 = oge.get("b64_json") or oge.get("image_base64")
                        if b64:
                            return base64.b64decode(b64)
                        url = oge.get("url") or veri.get("url") or veri.get("image_url") or ""
                        if url.startswith("data:") and "," in url:
                            return base64.b64decode(url.split(",", 1)[1])
                        if url.startswith(("http://", "https://")):
                            async with oturum.get(url, timeout=aiohttp.ClientTimeout(total=120)) as g:
                                if g.status == 200:
                                    return await g.read()
                        raise PixHatasi("bos", "görsel verisi yok")
            except PixHatasi as e:
                if e.tur not in ("limit", "sunucu"):
                    raise
                son = e
            except (asyncio.TimeoutError, aiohttp.ClientError, ValueError) as e:
                son = PixHatasi("zaman" if isinstance(e, asyncio.TimeoutError) else "ag", str(e))
            if deneme == 0:
                await asyncio.sleep(2.0)
        raise son or PixHatasi("sunucu")

    async def web_ara(self, sorgu: str, arama_url: str, azami: int = 6) -> dict:
        """SearXNG JSON. Dönüş: {'sonuclar': [{baslik, ozet, url}], 'cevaplar': [str]}. Hata → boş."""
        bos = {"sonuclar": [], "cevaplar": []}
        if not arama_url or not sorgu.strip():
            return bos
        try:
            oturum = await self._oturum_al()
            async with oturum.get(arama_url, params={"q": sorgu.strip()[:400], "format": "json", "safesearch": "1"},
                                  headers={"User-Agent": "Mozilla/5.0 (compatible; AstraBot/1.0)", "Accept": "application/json"},
                                  timeout=aiohttp.ClientTimeout(total=20)) as r:
                if r.status != 200:
                    return bos
                veri = await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            return bos
        if not isinstance(veri, dict):
            return bos
        sonuclar, gorulen = [], set()
        for r in veri.get("results") or []:
            if not isinstance(r, dict):
                continue
            url = (r.get("url") or "").strip()
            baslik = re.sub(r"\s+", " ", r.get("title") or "").strip()
            if not baslik or not url.lower().startswith(("http://", "https://")) or url in gorulen:
                continue
            gorulen.add(url)
            sonuclar.append({"baslik": baslik[:150], "ozet": re.sub(r"\s+", " ", r.get("content") or "").strip()[:400], "url": url})
            if len(sonuclar) >= azami:
                break
        cevaplar = []
        for a in veri.get("answers") or []:
            t = a.get("answer") if isinstance(a, dict) else a
            if isinstance(t, str) and t.strip():
                cevaplar.append(t.strip()[:300])
        return {"sonuclar": sonuclar, "cevaplar": cevaplar[:3]}

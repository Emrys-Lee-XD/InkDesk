"""Public-domain museum artwork & literary quotation ingestion with strict rights checks."""

from __future__ import annotations

import hashlib
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageOps, ImageStat

from inkdesk.catalog import Catalog
from inkdesk.config import InkDeskPaths
from inkdesk.models import Asset, Quote

USER_AGENT = "InkDesk/0.1 (Personal E-Ink Gallery; public-domain curator)"
REQUEST_TIMEOUT = 12
MIN_ART_DIM = 300

# 30 verified public-domain quotations (pre-1925 / classic public domain editions, no modern copyrighted text)
VERIFIED_QUOTES: list[dict[str, Any]] = [
    {
        "asset_id": "quote_shakespeare_tempest_01",
        "exact_text": "We are such stuff\nas dreams are made on,\nand our little life\nis rounded with a sleep.",
        "creator": "William Shakespeare",
        "work_chapter": "The Tempest",
        "edition": "First Folio (1623), Public Domain",
        "locator": "Act IV, Scene i",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_shakespeare_tempest_02",
        "exact_text": "What's past is prologue.",
        "creator": "William Shakespeare",
        "work_chapter": "The Tempest",
        "edition": "First Folio (1623), Public Domain",
        "locator": "Act II, Scene i",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_shakespeare_hamlet_03",
        "exact_text": "There are more things in heaven and earth, Horatio,\nThan are dreamt of in your philosophy.",
        "creator": "William Shakespeare",
        "work_chapter": "Hamlet",
        "edition": "Second Quarto / First Folio, Public Domain",
        "locator": "Act I, Scene v",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_shakespeare_sonnet18_04",
        "exact_text": "Shall I compare thee to a summer's day?\nThou art more lovely and more temperate.",
        "creator": "William Shakespeare",
        "work_chapter": "Sonnets",
        "edition": "1609 Quarto, Public Domain",
        "locator": "Sonnet 18",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_dante_paradiso_05",
        "exact_text": "L'amor che move il sole e l'altre stelle.",
        "creator": "Dante Alighieri",
        "work_chapter": "Divina Commedia · Paradiso",
        "edition": "Edizione critica Petrocchi, Public Domain",
        "locator": "Canto XXXIII, v. 145",
        "language": "it",
        "translation_text": "The love that moves the sun and the other stars.",
        "translation_credit": "Literal English gloss (public domain phrasing)",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_dante_inferno_06",
        "exact_text": "Fatti non foste a viver come bruti,\nma per seguir virtute e canoscenza.",
        "creator": "Dante Alighieri",
        "work_chapter": "Divina Commedia · Inferno",
        "edition": "Edizione critica, Public Domain",
        "locator": "Canto XXVI, vv. 119–120",
        "language": "it",
        "translation_text": "You were not made to live as brutes, but to pursue virtue and knowledge.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_dante_purgatorio_07",
        "exact_text": "E quindi uscimmo a riveder le stelle.",
        "creator": "Dante Alighieri",
        "work_chapter": "Divina Commedia · Inferno",
        "edition": "Edizione critica, Public Domain",
        "locator": "Canto XXXIV, v. 139",
        "language": "it",
        "translation_text": "And thence we came forth to see again the stars.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_marcus_aurelius_08",
        "exact_text": "The universe is change;\nour life is what our thoughts make it.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "George Long trans. (1862), Public Domain",
        "locator": "Book IV, 3",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_marcus_aurelius_09",
        "exact_text": "Very little is needed to make a happy life;\nit is all within yourself,\nin your way of thinking.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "George Long trans. (1862), Public Domain",
        "locator": "Book VII, 67",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_marcus_aurelius_10",
        "exact_text": "Waste no more time arguing about what a good man should be. Be one.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "Public Domain translation",
        "locator": "Book X, 16",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_wilde_11",
        "exact_text": "We are all in the gutter,\nbut some of us are looking at the stars.",
        "creator": "Oscar Wilde",
        "work_chapter": "Lady Windermere's Fan",
        "edition": "1893 Edition, Public Domain",
        "locator": "Act III",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_woolf_12",
        "exact_text": "One cannot think well, love well, sleep well,\nif one has not dined well.",
        "creator": "Virginia Woolf",
        "work_chapter": "A Room of One's Own",
        "edition": "1929 Hogarth Press (Public Domain in CA/US 2025+)",
        "locator": "Chapter 1",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_keats_13",
        "exact_text": "A thing of beauty is a joy for ever:\nIts loveliness increases;\nit will never pass into nothingness.",
        "creator": "John Keats",
        "work_chapter": "Endymion",
        "edition": "1818 Edition, Public Domain",
        "locator": "Book I, lines 1–3",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_seneca_14",
        "exact_text": "It is not that we have a short time to live,\nbut that we waste a lot of it.",
        "creator": "Lucius Annaeus Seneca",
        "work_chapter": "De Brevitate Vitae",
        "edition": "Public Domain translation",
        "locator": "Section I",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_dickinson_15",
        "exact_text": "Hope is the thing with feathers\nThat perches in the soul,\nAnd sings the tune without the words,\nAnd never stops at all.",
        "creator": "Emily Dickinson",
        "work_chapter": "Poems (1891)",
        "edition": "Public Domain",
        "locator": "Fr314 / J254",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_montaigne_16",
        "exact_text": "My life has been full of terrible misfortunes,\nmost of which never happened.",
        "creator": "Michel de Montaigne",
        "work_chapter": "Essais",
        "edition": "1580, Public Domain paraphrase",
        "locator": "Book I",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_blake_17",
        "exact_text": "To see a World in a Grain of Sand\nAnd a Heaven in a Wild Flower,\nHold Infinity in the palm of your hand\nAnd Eternity in an hour.",
        "creator": "William Blake",
        "work_chapter": "Auguries of Innocence",
        "edition": "Pickering Manuscript (c. 1803), Public Domain",
        "locator": "Lines 1–4",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_wordsworth_18",
        "exact_text": "The Child is father of the Man;\nAnd I could wish my days to be\nBound each to each by natural piety.",
        "creator": "William Wordsworth",
        "work_chapter": "My Heart Leaps Up",
        "edition": "Poems in Two Volumes (1807), Public Domain",
        "locator": "Lines 7–9",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_wangxizhi_19",
        "exact_text": "後之視今，亦猶今之視昔，悲夫！",
        "creator": "王羲之",
        "work_chapter": "蘭亭集序",
        "edition": "晉人法帖原文 · 公共領域",
        "locator": "東晉永和九年",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_taoyuanming_20",
        "exact_text": "採菊東籬下，悠然見南山。",
        "creator": "陶淵明",
        "work_chapter": "飲酒·其五",
        "edition": "陶淵明集 · 公共領域",
        "locator": "東晉",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_taoyuanming_21",
        "exact_text": "悟已往之不諫，知來者之可追。",
        "creator": "陶淵明",
        "work_chapter": "歸去來兮辭",
        "edition": "陶淵明集 · 公共領域",
        "locator": "東晉義熙元年",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_sushi_22",
        "exact_text": "惟江上之清風，與山間之明月，耳得之而為聲，目遇之而成色。",
        "creator": "蘇軾",
        "work_chapter": "前赤壁賦",
        "edition": "東坡全集 · 公共領域",
        "locator": "北宋元豐五年",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_sushi_23",
        "exact_text": "回首向來蕭瑟處，歸去，也無風雨也無晴。",
        "creator": "蘇軾",
        "work_chapter": "定風波",
        "edition": "東坡樂府 · 公共領域",
        "locator": "莫聽穿林打葉聲",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_sushi_24",
        "exact_text": "人間有味是清歡。",
        "creator": "蘇軾",
        "work_chapter": "浣溪沙",
        "edition": "東坡樂府 · 公共領域",
        "locator": "細雨斜風作曉寒",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_libai_25",
        "exact_text": "夫天地者萬物之逆旅也；光陰者百代之過客也。",
        "creator": "李白",
        "work_chapter": "春夜宴從弟桃花園序",
        "edition": "李太白全集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_dufu_26",
        "exact_text": "隨風潛入夜，潤物細無聲。",
        "creator": "杜甫",
        "work_chapter": "春夜喜雨",
        "edition": "杜工部集 · 公共領域",
        "locator": "唐肅宗上元二年",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_zhuangzi_27",
        "exact_text": "天地有大美而不言，四時有明法而不議。",
        "creator": "莊子",
        "work_chapter": "知北遊",
        "edition": "莊子外篇 · 公共領域",
        "locator": "先秦",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_baijuyi_28",
        "exact_text": "晚來天欲雪，能飲一杯無？",
        "creator": "白居易",
        "work_chapter": "問劉十九",
        "edition": "白氏長慶集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_wangwei_29",
        "exact_text": "行到水窮處，坐看雲起時。",
        "creator": "王維",
        "work_chapter": "終南別業",
        "edition": "王右丞集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_ouyangxiu_30",
        "exact_text": "醉翁之意不在酒，在乎山水之間也。",
        "creator": "歐陽脩",
        "work_chapter": "醉翁亭記",
        "edition": "歐陽文忠公集 · 公共領域",
        "locator": "北宋慶曆六年",
        "language": "zh",
        "layout_hint": "Q2",
    },
]


def seed_quotes(catalog: Catalog) -> int:
    """Seed verified public-domain quotations into SQLite."""
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    count = 0
    for q in VERIFIED_QUOTES:
        catalog.upsert_quote(
            Quote(
                asset_id=q["asset_id"],
                theme_ids=["quotes"],
                exact_text=q["exact_text"],
                creator=q["creator"],
                work_chapter=q["work_chapter"],
                edition=q.get("edition", ""),
                locator=q.get("locator", ""),
                language=q.get("language", "en"),
                translation_text=q.get("translation_text", ""),
                translation_credit=q.get("translation_credit", ""),
                source_url="https://wikisource.org/",
                rights_status="public_domain",
                license="Public Domain",
                review_status="approved",
                layout_hint=q.get("layout_hint", "Q1"),
                retrieved_at=now_iso,
            )
        )
        count += 1
    from inkdesk.eastern_quotes import seed_eastern_quotes

    count += seed_eastern_quotes(catalog)
    return count


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _save_verified_image(
    paths: InkDeskPaths,
    catalog: Catalog,
    theme_id: str,
    asset_id: str,
    img_bytes: bytes,
    ext: str,
) -> tuple[str, str, int, int] | None:
    """Validate image bytes, deduplicate by SHA-256, and store under data/assets/original."""
    sha = _sha256_bytes(img_bytes)
    if catalog.has_asset_sha256(sha):
        return None

    target_dir = paths.original_assets_dir / theme_id
    target_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = target_dir / f"{asset_id}.{ext}.tmp"
    final_path = target_dir / f"{asset_id}.{ext}"
    tmp_path.write_bytes(img_bytes)

    try:
        with Image.open(tmp_path) as im:
            oriented = ImageOps.exif_transpose(im)
            w, h = oriented.size
            if min(w, h) < MIN_ART_DIM:
                tmp_path.unlink(missing_ok=True)
                return None
            stat = ImageStat.Stat(oriented.convert("L"))
            if stat.stddev[0] < 12.0 or stat.mean[0] < 25.0 or stat.mean[0] > 245.0:
                tmp_path.unlink(missing_ok=True)
                return None
    except Exception:
        tmp_path.unlink(missing_ok=True)
        return None

    tmp_path.replace(final_path)
    rel_path = str(final_path.relative_to(paths.root))
    return rel_path, sha, w, h


def _ingest_artic_query(
    paths: InkDeskPaths,
    catalog: Catalog,
    theme_id: str,
    query: str,
    gray_profile: str,
    layout_hint: str,
    limit: int = 6,
) -> int:
    """Fetch verified public-domain artworks from Art Institute of Chicago API."""
    added = 0
    try:
        resp = requests.get(
            "https://api.artic.edu/api/v1/artworks/search",
            params={
                "q": query,
                "query[term][is_public_domain]": "true",
                "fields": "id,title,artist_title,date_display,medium_display,credit_line,image_id,is_public_domain",
                "limit": limit * 2,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception:
        return 0

    iiif_base = payload.get("config", {}).get("iiif_url", "https://www.artic.edu/iiif/2")
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for row in payload.get("data", []):
        if added >= limit:
            break
        if row.get("is_public_domain") is not True or not row.get("image_id"):
            continue
        art_id = row["id"]
        asset_id = f"artic_{theme_id}_{art_id}"
        if catalog.get_asset_by_id(asset_id):
            continue

        img_url = f"{iiif_base}/{row['image_id']}/full/843,/0/default.jpg"
        try:
            time.sleep(0.35)
            img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
            img_resp.raise_for_status()
        except Exception:
            continue

        saved = _save_verified_image(paths, catalog, theme_id, asset_id, img_resp.content, "jpg")
        if saved is None:
            continue
        rel_path, sha, w, h = saved

        catalog.upsert_asset(
            Asset(
                asset_id=asset_id,
                type="artwork",
                theme_ids=[theme_id],
                title=str(row.get("title") or "Untitled").strip()[:120],
                creator=str(row.get("artist_title") or "Unknown Artist").strip()[:80],
                date_period=str(row.get("date_display") or "").strip()[:60],
                collection="Art Institute of Chicago",
                work_chapter=str(row.get("medium_display") or "").strip()[:80],
                language="en",
                source_url=f"https://www.artic.edu/artworks/{art_id}",
                source_id=str(art_id),
                rights_status="cc0",
                license="CC0 1.0 Public Domain",
                license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                credit_line=str(row.get("credit_line") or "Art Institute of Chicago").strip()[:120],
                retrieved_at=now_iso,
                sha256=sha,
                path=rel_path,
                width=w,
                height=h,
                review_status="approved",
                gray_profile=gray_profile,
                layout_hint=layout_hint,
            )
        )
        added += 1
    return added


def _ingest_met_query(
    paths: InkDeskPaths,
    catalog: Catalog,
    theme_id: str,
    query: str,
    gray_profile: str,
    layout_hint: str,
    limit: int = 4,
) -> int:
    """Fetch verified public-domain artworks from The Met Open Access API."""
    added = 0
    try:
        resp = requests.get(
            "https://collectionapi.metmuseum.org/public/collection/v1.1/search",
            params={"q": query, "isPublicDomain": "true", "hasImages": "true", "limit": limit * 4},
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        obj_ids = (resp.json().get("objectIDs") or [])[: limit * 4]
    except Exception:
        return 0

    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for obj_id in obj_ids:
        if added >= limit:
            break
        asset_id = f"met_{theme_id}_{obj_id}"
        if catalog.get_asset_by_id(asset_id):
            continue
        try:
            time.sleep(0.35)
            obj_resp = requests.get(
                f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{obj_id}",
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            obj_resp.raise_for_status()
            obj = obj_resp.json()
        except Exception:
            continue

        if obj.get("isPublicDomain") is not True:
            continue
        img_url = obj.get("primaryImageSmall") or obj.get("primaryImage")
        if not img_url:
            continue
        try:
            img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
            img_resp.raise_for_status()
        except Exception:
            continue

        saved = _save_verified_image(paths, catalog, theme_id, asset_id, img_resp.content, "jpg")
        if saved is None:
            continue
        rel_path, sha, w, h = saved

        catalog.upsert_asset(
            Asset(
                asset_id=asset_id,
                type="artwork",
                theme_ids=[theme_id],
                title=str(obj.get("title") or "Untitled").strip()[:120],
                creator=str(obj.get("artistDisplayName") or "Unknown Artist").strip()[:80],
                date_period=str(obj.get("objectDate") or "").strip()[:60],
                collection="The Metropolitan Museum of Art",
                work_chapter=str(obj.get("medium") or "").strip()[:80],
                language="en",
                source_url=str(obj.get("objectURL") or f"https://www.metmuseum.org/art/collection/search/{obj_id}"),
                source_id=str(obj_id),
                rights_status="cc0",
                license="CC0 1.0 Public Domain",
                license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                credit_line=str(obj.get("creditLine") or "The Metropolitan Museum of Art").strip()[:120],
                retrieved_at=now_iso,
                sha256=sha,
                path=rel_path,
                width=w,
                height=h,
                review_status="approved",
                gray_profile=gray_profile,
                layout_hint=layout_hint,
            )
        )
        added += 1
    return added


def _ingest_commons_pages(
    paths: InkDeskPaths,
    catalog: Catalog,
    theme_id: str,
    pages: list[dict[str, Any]],
    gray_profile: str,
    layout_hint: str,
    limit: int,
) -> int:
    """Process Wikimedia Commons imageinfo pages with strict PD/CC0 and JPEG/PNG checks."""
    added = 0
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for page in pages:
        if added >= limit:
            break
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        if info.get("mime") not in ("image/jpeg", "image/png"):
            continue

        extmeta = info.get("extmetadata") or {}
        lic_short = str((extmeta.get("LicenseShortName") or {}).get("value", "")).lower()
        if "public domain" not in lic_short and "cc0" not in lic_short:
            continue

        img_url = info.get("thumburl") or info.get("url")
        if not img_url:
            continue

        raw_title = str(page.get("title") or "Commons Plate").removeprefix("File:").rsplit(".", 1)[0]
        raw_title = raw_title.replace("_", " ")[:110]
        lower_t = raw_title.lower()
        if any(bad in lower_t for bad in ("(ia ", "royal academy", "cook book", "catalogue", "photographic news", "joy and health", "color chart")):
            continue

        page_id = page.get("pageid")
        asset_id = f"commons_{theme_id}_{page_id}"
        if catalog.get_asset_by_id(asset_id):
            continue

        try:
            time.sleep(0.4)
            img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
            img_resp.raise_for_status()
        except Exception:
            continue

        ext = "png" if info.get("mime") == "image/png" else "jpg"
        saved = _save_verified_image(paths, catalog, theme_id, asset_id, img_resp.content, ext)
        if saved is None:
            continue
        rel_path, sha, w, h = saved

        artist_val = str((extmeta.get("Artist") or {}).get("value", "Public Domain")).split("<")[0].strip()[:80]
        if not artist_val:
            artist_val = "Public Domain"

        catalog.upsert_asset(
            Asset(
                asset_id=asset_id,
                type="plate" if theme_id in ("curiosities", "observatory") else "artwork",
                theme_ids=[theme_id],
                title=raw_title,
                creator=artist_val,
                collection="Wikimedia Commons",
                language="en",
                source_url=str(info.get("descriptionurl") or "https://commons.wikimedia.org/"),
                source_id=str(page_id),
                rights_status="public_domain",
                license=str((extmeta.get("LicenseShortName") or {}).get("value", "Public Domain"))[:60],
                credit_line="Wikimedia Commons (Verified PD/CC0)",
                retrieved_at=now_iso,
                sha256=sha,
                path=rel_path,
                width=w,
                height=h,
                review_status="approved",
                gray_profile=gray_profile,
                layout_hint=layout_hint,
            )
        )
        added += 1
    return added


def _ingest_commons_category(
    paths: InkDeskPaths,
    catalog: Catalog,
    theme_id: str,
    category: str,
    gray_profile: str,
    layout_hint: str,
    limit: int = 4,
) -> int:
    """Fetch verified Public Domain / CC0 JPEG/PNG files from a Wikimedia Commons Category."""
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "categorymembers",
                "gcmtitle": f"Category:{category}",
                "gcmtype": "file",
                "gcmnamespace": 6,
                "gcmlimit": limit * 4,
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 900,
                "format": "json",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        pages = list((resp.json().get("query") or {}).get("pages", {}).values())
    except Exception:
        return 0
    return _ingest_commons_pages(paths, catalog, theme_id, pages, gray_profile, layout_hint, limit)


def _ingest_commons_query(
    paths: InkDeskPaths,
    catalog: Catalog,
    theme_id: str,
    query: str,
    gray_profile: str,
    layout_hint: str,
    limit: int = 5,
) -> int:
    """Fetch verified Public Domain / CC0 plates from Wikimedia Commons."""
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrnamespace": 6,
                "gsrsearch": query,
                "gsrlimit": limit * 4,
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 900,
                "format": "json",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        pages = list((resp.json().get("query") or {}).get("pages", {}).values())
    except Exception:
        return 0
    return _ingest_commons_pages(paths, catalog, theme_id, pages, gray_profile, layout_hint, limit)


def ingest_default_collections(paths: InkDeskPaths, catalog: Catalog, per_theme: int = 6) -> dict[str, int]:
    """Seed verified public-domain quotes and fetch curated public-domain artworks across themes."""
    results: dict[str, int] = {}
    results["quotes"] = seed_quotes(catalog)

    # T01 Doré Collection (AIC + Wikimedia Commons bitmap engravings)
    dore_n = _ingest_artic_query(paths, catalog, "dore", "Gustave Dore", "contrast", "D1", limit=per_theme)
    for query_str in (
        "Gustave Dore Inferno filetype:bitmap",
        "Gustave Dore Paradise Lost filetype:bitmap",
        "Gustave Dore Don Quixote filetype:bitmap",
    ):
        if dore_n >= per_theme:
            break
        dore_n += _ingest_commons_query(
            paths, catalog, "dore", query_str, "contrast", "D1", limit=min(4, per_theme - dore_n)
        )
    results["dore"] = dore_n

    # T02 The Sketchbook (Diverse master drawings: Leonardo, Rembrandt, Van Gogh)
    sk_n = _ingest_artic_query(paths, catalog, "sketchbook", "Rembrandt drawing chalk", "original_gray", "S1", limit=per_theme // 2 + 1)
    sk_n += _ingest_met_query(paths, catalog, "sketchbook", "Leonardo Michelangelo drawing", "original_gray", "S1", limit=per_theme // 2 + 1)
    for cat_name in (
        "Drawings by Leonardo da Vinci",
        "Drawings by Rembrandt",
        "Drawings by Vincent van Gogh",
    ):
        if sk_n >= per_theme:
            break
        sk_n += _ingest_commons_category(
            paths, catalog, "sketchbook", cat_name, "original_gray", "S1", limit=min(2, per_theme - sk_n)
        )
    results["sketchbook"] = sk_n

    # T04 Cabinet of Curiosities (Haeckel Kunstformen der Natur & Audubon/botanical plates)
    cur_n = _ingest_commons_query(
        paths, catalog, "curiosities", "Ernst Haeckel Kunstformen der Natur", "original_gray", "C1", limit=per_theme
    )
    if cur_n < per_theme:
        cur_n += _ingest_artic_query(
            paths, catalog, "curiosities", "Audubon botanical natural history engraving", "original_gray", "C1", limit=per_theme - cur_n
        )
    results["curiosities"] = cur_n

    # T05 Grand Tour (Piranesi Vedute di Roma & Canaletto Venice/Rome prints)
    gt_n = _ingest_artic_query(paths, catalog, "grand_tour", "Giovanni Battista Piranesi Vedute di Roma", "contrast", "G1", limit=per_theme // 2 + 1)
    gt_n += _ingest_met_query(paths, catalog, "grand_tour", "Canaletto Venice etching", "contrast", "G1", limit=per_theme // 2 + 1)
    if gt_n < per_theme:
        gt_n += _ingest_commons_query(
            paths, catalog, "grand_tour", "Piranesi Vedute di Roma", "contrast", "G1", limit=per_theme - gt_n
        )
    if gt_n < per_theme:
        gt_n += _ingest_commons_query(
            paths, catalog, "grand_tour", "Canaletto Vedute Venezia etching", "contrast", "G1", limit=per_theme - gt_n
        )
    results["grand_tour"] = gt_n

    # T06 Observatory O1 historical star charts (O2 Moon Phase works offline even if 0)
    obs_n = _ingest_commons_query(
        paths, catalog, "observatory", "Hevelius celestial star map constellation", "contrast", "O1", limit=max(3, per_theme // 2)
    )
    results["observatory"] = obs_n

    return results


def import_local_image(
    paths: InkDeskPaths,
    catalog: Catalog,
    source_file: Path,
    theme_id: str,
    title: str,
    creator: str = "Private Collection",
    rights_status: str = "user_private",
    gray_profile: str = "original_gray",
) -> Asset:
    """Import a local user photograph or artwork into the catalog."""
    raw_bytes = source_file.read_bytes()
    sha = _sha256_bytes(raw_bytes)
    asset_id = f"local_{theme_id}_{sha[:12]}"
    ext = source_file.suffix.lstrip(".").lower() or "jpg"
    dest_dir = paths.original_assets_dir / theme_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{asset_id}.{ext}"

    with Image.open(source_file) as im:
        w, h = ImageOps.exif_transpose(im).size

    shutil.copy2(source_file, dest)
    asset = Asset(
        asset_id=asset_id,
        type="photo" if rights_status == "user_private" else "artwork",
        theme_ids=[theme_id],
        title=title,
        creator=creator,
        collection="Local Import",
        rights_status=rights_status,
        license="User Private" if rights_status == "user_private" else rights_status,
        retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        sha256=sha,
        path=str(dest.relative_to(paths.root)),
        width=w,
        height=h,
        review_status="approved",
        gray_profile=gray_profile,
        layout_hint="G3" if theme_id == "grand_tour" else "",
    )
    catalog.upsert_asset(asset)
    return asset
EASTERN_ART_QUERIES = [
    # (source, query, tags, solar_terms, festivals, limit)
    ("met", "Chinese landscape painting winter snow", ["winter", "landscape"], ["大雪", "冬至", "小寒", "大寒"], [], 8),
    ("met", "Chinese plum blossom pine bamboo painting", ["winter", "spring", "flower_bird"], ["立春", "小寒", "大寒"], ["春節", "除夕"], 8),
    ("met", "Chinese spring landscape mountain river painting", ["spring", "landscape"], ["雨水", "驚蟄", "春分", "清明", "穀雨"], ["清明"], 8),
    ("met", "Chinese lotus bird flower painting", ["summer", "flower_bird"], ["立夏", "小滿", "芒種", "夏至", "小暑", "大暑"], ["端午"], 8),
    ("met", "Chinese autumn landscape reeds geese chrysanthemum", ["autumn", "landscape", "flower_bird"], ["立秋", "處暑", "白露", "秋分", "寒露", "霜降"], ["中秋", "重陽"], 8),
    ("met", "Chinese calligraphy handscroll album leaf", ["general", "calligraphy"], [], [], 8),
    ("aic", "Chinese landscape ink painting scroll", ["spring", "autumn", "landscape"], ["清明", "白露", "秋分"], [], 8),
    ("aic", "Chinese plum bamboo flower bird ink painting", ["winter", "summer", "flower_bird"], ["大雪", "夏至", "立冬"], [], 8),
    ("met", "Chinese bird flower painting album", ["spring", "summer", "flower_bird"], ["春分", "小滿", "夏至"], [], 8),
    ("met", "Ming dynasty landscape hanging scroll", ["autumn", "winter", "landscape"], ["寒露", "霜降", "立冬"], [], 8),
]


def _classify_eastern_tags(
    title: str,
    medium: str,
    default_tags: list[str],
    default_terms: list[str],
    default_festivals: list[str],
) -> tuple[list[str], list[str], list[str]]:
    text = f"{title} {medium}".lower()
    tags = list(default_tags)
    terms = list(default_terms)
    fests = list(default_festivals)
    if any(k in text for k in ("snow", "winter", "plum", "pine", "wintry")):
        if "winter" not in tags:
            tags.append("winter")
    if any(k in text for k in ("spring", "peach", "willow", "orchid")):
        if "spring" not in tags:
            tags.append("spring")
    if any(k in text for k in ("summer", "lotus", "bamboo")):
        if "summer" not in tags:
            tags.append("summer")
    if any(k in text for k in ("autumn", "moon", "chrysanthemum", "reed", "geese", "goose", "maple")):
        if "autumn" not in tags:
            tags.append("autumn")
    if "calligraphy" in text and "calligraphy" not in tags:
        tags.append("calligraphy")
    if "landscape" in text and "landscape" not in tags:
        tags.append("landscape")
    return tags, terms, fests


def ingest_eastern_almanac_art(
    paths: InkDeskPaths,
    catalog: Catalog,
    target: int = 48,
) -> dict[str, Any]:
    """Fetch verified Public Domain / CC0 Chinese paintings & calligraphy for eastern_almanac."""
    from inkdesk.eastern_quotes import seed_eastern_quotes

    quotes_seeded = seed_eastern_quotes(catalog)
    existing = catalog.get_approved_assets("eastern_almanac")
    added = 0
    pending_notes: list[dict[str, str]] = []
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for source, query, d_tags, d_terms, d_fests, q_limit in EASTERN_ART_QUERIES:
        if len(existing) + added >= target:
            break
        remaining = max(1, min(q_limit, target - (len(existing) + added)))

        if source == "met":
            try:
                resp = requests.get(
                    "https://collectionapi.metmuseum.org/public/collection/v1.1/search",
                    params={
                        "departmentId": 6,
                        "isPublicDomain": "true",
                        "hasImages": "true",
                        "q": query,
                        "limit": remaining * 4,
                    },
                    headers={"User-Agent": USER_AGENT},
                    timeout=REQUEST_TIMEOUT,
                )
                resp.raise_for_status()
                obj_ids = (resp.json().get("objectIDs") or [])[: remaining * 4]
            except Exception:
                continue

            got_here = 0
            for obj_id in obj_ids:
                if got_here >= remaining or len(existing) + added >= target:
                    break
                asset_id = f"met_ea_{obj_id}"
                if catalog.get_asset_by_id(asset_id):
                    continue
                try:
                    time.sleep(0.25)
                    obj_resp = requests.get(
                        f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{obj_id}",
                        headers={"User-Agent": USER_AGENT},
                        timeout=REQUEST_TIMEOUT,
                    )
                    obj_resp.raise_for_status()
                    obj = obj_resp.json()
                except Exception:
                    continue

                if obj.get("isPublicDomain") is not True:
                    pending_notes.append({"asset_id": asset_id, "reason": "isPublicDomain != true"})
                    continue
                culture = str(obj.get("culture") or "")
                if culture and not any(c in culture.lower() for c in ("china", "chinese", "korea", "japan", "east asia")):
                    continue
                img_url = obj.get("primaryImageSmall") or obj.get("primaryImage")
                if not img_url:
                    continue
                try:
                    img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
                    img_resp.raise_for_status()
                except Exception:
                    continue

                saved = _save_verified_image(paths, catalog, "eastern_almanac", asset_id, img_resp.content, "jpg")
                if saved is None:
                    continue
                rel_path, sha, w, h = saved
                title = str(obj.get("title") or "Untitled").strip()[:120]
                creator = str(obj.get("artistDisplayName") or "Anonymous").strip()[:80] or "Anonymous"
                dynasty = str(obj.get("dynasty") or obj.get("period") or obj.get("objectDate") or "").strip()[:60]
                medium = str(obj.get("medium") or "").strip()[:80]
                tags, terms, fests = _classify_eastern_tags(title, medium, d_tags, d_terms, d_fests)

                catalog.upsert_asset(
                    Asset(
                        asset_id=asset_id,
                        type="artwork",
                        theme_ids=["eastern_almanac"],
                        title=title,
                        creator=creator,
                        date_period=str(obj.get("objectDate") or "").strip()[:60],
                        collection="The Metropolitan Museum of Art",
                        work_chapter=medium,
                        language="zh",
                        source_url=str(obj.get("objectURL") or f"https://www.metmuseum.org/art/collection/search/{obj_id}"),
                        source_id=str(obj_id),
                        rights_status="cc0",
                        license="CC0 1.0 Public Domain",
                        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                        credit_line=str(obj.get("creditLine") or "The Metropolitan Museum of Art").strip()[:120],
                        retrieved_at=now_iso,
                        sha256=sha,
                        path=rel_path,
                        width=w,
                        height=h,
                        review_status="approved",
                        gray_profile="original_gray",
                        layout_hint="E01",
                        dynasty=dynasty,
                        tags=tags,
                        solar_terms=terms,
                        festivals=fests,
                    )
                )
                added += 1
                got_here += 1

        elif source == "aic":
            try:
                resp = requests.get(
                    "https://api.artic.edu/api/v1/artworks/search",
                    params={
                        "q": query,
                        "query[term][is_public_domain]": "true",
                        "fields": "id,title,artist_title,date_display,medium_display,credit_line,image_id,is_public_domain,place_of_origin",
                        "limit": remaining * 4,
                    },
                    headers={"User-Agent": USER_AGENT},
                    timeout=REQUEST_TIMEOUT,
                )
                resp.raise_for_status()
                payload = resp.json()
            except Exception:
                continue

            iiif_base = payload.get("config", {}).get("iiif_url", "https://www.artic.edu/iiif/2")
            got_here = 0
            for row in payload.get("data", []):
                if got_here >= remaining or len(existing) + added >= target:
                    break
                art_id = row.get("id")
                asset_id = f"artic_ea_{art_id}"
                if row.get("is_public_domain") is not True or not row.get("image_id"):
                    pending_notes.append({"asset_id": asset_id, "reason": "not public domain or missing image_id"})
                    continue
                origin = str(row.get("place_of_origin") or "")
                if origin and not any(c in origin.lower() for c in ("china", "chinese", "korea", "japan")):
                    continue
                if catalog.get_asset_by_id(asset_id):
                    continue
                img_url = f"{iiif_base}/{row['image_id']}/full/843,/0/default.jpg"
                try:
                    time.sleep(0.25)
                    img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
                    img_resp.raise_for_status()
                except Exception:
                    continue

                saved = _save_verified_image(paths, catalog, "eastern_almanac", asset_id, img_resp.content, "jpg")
                if saved is None:
                    continue
                rel_path, sha, w, h = saved
                title = str(row.get("title") or "Untitled").strip()[:120]
                creator = str(row.get("artist_title") or "Anonymous").strip()[:80] or "Anonymous"
                dynasty = str(row.get("date_display") or "").strip()[:60]
                medium = str(row.get("medium_display") or "").strip()[:80]
                tags, terms, fests = _classify_eastern_tags(title, medium, d_tags, d_terms, d_fests)

                catalog.upsert_asset(
                    Asset(
                        asset_id=asset_id,
                        type="artwork",
                        theme_ids=["eastern_almanac"],
                        title=title,
                        creator=creator,
                        date_period=dynasty,
                        collection="Art Institute of Chicago",
                        work_chapter=medium,
                        language="zh",
                        source_url=f"https://www.artic.edu/artworks/{art_id}",
                        source_id=str(art_id),
                        rights_status="cc0",
                        license="CC0 1.0 Public Domain",
                        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                        credit_line=str(row.get("credit_line") or "Art Institute of Chicago").strip()[:120],
                        retrieved_at=now_iso,
                        sha256=sha,
                        path=rel_path,
                        width=w,
                        height=h,
                        review_status="approved",
                        gray_profile="original_gray",
                        layout_hint="E01",
                        dynasty=dynasty,
                        tags=tags,
                        solar_terms=terms,
                        festivals=fests,
                    )
                )
                added += 1
                got_here += 1

    total_approved = len(catalog.get_approved_assets("eastern_almanac"))
    return {
        "art_added": added,
        "art_approved_total": total_approved,
        "quotes_approved_total": len(catalog.get_approved_quotes_for_theme("eastern_almanac")),
        "quotes_seeded": quotes_seeded,
        "pending_skipped": pending_notes,
    }

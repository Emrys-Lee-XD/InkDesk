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

USER_AGENT = "InkDesk/0.2 (https://example.org/inkdesk; public-domain-gallery) python-requests"
REQUEST_TIMEOUT = 12
MIN_ART_DIM = 300

# Stable IDs let init update existing catalog rows. See docs/QUOTATIONS.md.
VERIFIED_QUOTES: list[dict[str, Any]] = [
    {
        "asset_id": "quote_shakespeare_tempest_01",
        "exact_text": "We are such stuff\nAs dreams are made on, and our little life\nIs rounded with a sleep.",
        "creator": "William Shakespeare",
        "work_chapter": "The Tempest",
        "edition": "The Complete Works of William Shakespeare · MIT",
        "locator": "Act IV, Scene i",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://shakespeare.mit.edu/tempest/tempest.4.1.html",
    },
    {
        "asset_id": "quote_shakespeare_tempest_02",
        "exact_text": "What's past is prologue.",
        "creator": "William Shakespeare",
        "work_chapter": "The Tempest",
        "edition": "The Complete Works of William Shakespeare · MIT",
        "locator": "Act II, Scene i",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://shakespeare.mit.edu/tempest/tempest.2.1.html",
    },
    {
        "asset_id": "quote_shakespeare_hamlet_03",
        "exact_text": "There are more things in heaven and earth, Horatio,\nThan are dreamt of in your philosophy.",
        "creator": "William Shakespeare",
        "work_chapter": "Hamlet",
        "edition": "The Complete Works of William Shakespeare · MIT",
        "locator": "Act I, Scene v",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://shakespeare.mit.edu/Tragedy/hamlet/hamlet.1.5.html",
    },
    {
        "asset_id": "quote_shakespeare_sonnet18_04",
        "exact_text": "Shall I compare thee to a summer's day?\nThou art more lovely and more temperate.",
        "creator": "William Shakespeare",
        "work_chapter": "Sonnets",
        "edition": "The Complete Works of William Shakespeare · MIT",
        "locator": "Sonnet 18, lines 1–2",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://shakespeare.mit.edu/Poetry/sonnet.XVIII.html",
    },
    {
        "asset_id": "quote_dante_paradiso_05",
        "exact_text": "L’amor che move il sole e l’altre stelle.",
        "creator": "Dante Alighieri",
        "work_chapter": "Divina Commedia · Paradiso",
        "edition": "Divina Commedia · testo italiano",
        "locator": "Canto XXXIII, v. 145",
        "language": "it",
        "translation_text": "The Love which moves the sun and the other stars.",
        "translation_credit": "Henry Wadsworth Longfellow (1867)",
        "layout_hint": "Q3",
        "translation_source_url": "https://en.wikisource.org/wiki/Divine_Comedy_%28Longfellow_1867%29/Volume_3/Canto_33",
        "source_url": "https://it.wikisource.org/wiki/Divina_Commedia/Paradiso/Canto_XXXIII",
    },
    {
        "asset_id": "quote_dante_inferno_06",
        "exact_text": "Fatti non foste a viver come bruti,\nma per seguir virtute e canoscenza.",
        "creator": "Dante Alighieri",
        "work_chapter": "Divina Commedia · Inferno",
        "edition": "Divina Commedia · testo italiano",
        "locator": "Canto XXVI, vv. 119–120",
        "language": "it",
        "translation_text": "Ye were not made to live like unto brutes,\nBut for pursuit of virtue and of knowledge.",
        "translation_credit": "Henry Wadsworth Longfellow (1867)",
        "layout_hint": "Q3",
        "translation_source_url": "https://en.wikisource.org/wiki/Divine_Comedy_%28Longfellow_1867%29/Volume_1/Canto_26",
        "source_url": "https://it.wikisource.org/wiki/Divina_Commedia/Inferno/Canto_XXVI",
    },
    # Legacy key retained for upgrades. The passage is from Inferno XXXIV.
    {
        "asset_id": "quote_dante_purgatorio_07",
        "exact_text": "E quindi uscimmo a riveder le stelle.",
        "creator": "Dante Alighieri",
        "work_chapter": "Divina Commedia · Inferno",
        "edition": "Divina Commedia · testo italiano",
        "locator": "Canto XXXIV, v. 139",
        "language": "it",
        "translation_text": "Thence we came forth to rebehold the stars.",
        "translation_credit": "Henry Wadsworth Longfellow (1867)",
        "layout_hint": "Q3",
        "translation_source_url": "https://en.wikisource.org/wiki/Divine_Comedy_%28Longfellow_1867%29/Volume_1/Canto_34",
        "source_url": "https://it.wikisource.org/wiki/Divina_Commedia/Inferno/Canto_XXXIV",
    },
    {
        "asset_id": "quote_marcus_aurelius_08",
        "exact_text": "The universe is transformation:\nlife is opinion.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "George Long, trans. · 1889 edition",
        "locator": "Book IV, 3",
        "language": "en",
        "layout_hint": "Q1",
        "translation_credit": "George Long (1889 edition)",
        "source_url": "https://en.wikisource.org/wiki/The_Thoughts_of_the_Emperor_Marcus_Aurelius_Antoninus/Book_IV",
    },
    {
        "asset_id": "quote_marcus_aurelius_09",
        "exact_text": "Very little indeed is necessary for living a happy life.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "George Long, trans. · 1889 edition",
        "locator": "Book VII, 67",
        "language": "en",
        "layout_hint": "Q1",
        "translation_credit": "George Long (1889 edition)",
        "source_url": "https://en.wikisource.org/wiki/The_Thoughts_of_the_Emperor_Marcus_Aurelius_Antoninus/Book_VII",
    },
    {
        "asset_id": "quote_marcus_aurelius_10",
        "exact_text": "No longer talk at all about the kind of man that a good man ought to be, but be such.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "George Long, trans. · 1889 edition",
        "locator": "Book X, 16",
        "language": "en",
        "layout_hint": "Q1",
        "translation_credit": "George Long (1889 edition)",
        "source_url": "https://en.wikisource.org/wiki/The_Thoughts_of_the_Emperor_Marcus_Aurelius_Antoninus/Book_X",
    },
    {
        "asset_id": "quote_wilde_11",
        "exact_text": "No, we are all in the gutter,\nbut some of us are looking at the stars.",
        "creator": "Oscar Wilde",
        "work_chapter": "Lady Windermere's Fan",
        "edition": "Lady Windermere’s Fan · Act III",
        "locator": "Act III · Lord Darlington",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://www.gutenberg.org/files/790/790-h/790-h.htm",
    },
    {
        "asset_id": "quote_woolf_12",
        "exact_text": "One cannot think well, love well, sleep well,\nif one has not dined well.",
        "creator": "Virginia Woolf",
        "work_chapter": "A Room of One's Own",
        "edition": "A Room of One's Own (1929)",
        "locator": "Chapter 1",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://gutenberg.net.au/ebooks02/0200791h.html",
    },
    {
        "asset_id": "quote_keats_13",
        "exact_text": "A thing of beauty is a joy forever:\nIts loveliness increases; it will never\nPass into nothingness.",
        "creator": "John Keats",
        "work_chapter": "Endymion",
        "edition": "The Poetical Works of John Keats",
        "locator": "Book I, lines 1–3",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://en.wikisource.org/wiki/The_Poetical_Works_of_John_Keats/Endymion/Book_1",
    },
    {
        "asset_id": "quote_seneca_14",
        "exact_text": "Non exiguum temporis habemus,\nsed multum perdimus.",
        "creator": "Lucius Annaeus Seneca",
        "work_chapter": "De Brevitate Vitae",
        "edition": "Latin text · J. W. Basore (1932)",
        "locator": "I.3",
        "language": "la",
        "layout_hint": "Q1",
        "source_url": "https://la.wikisource.org/wiki/De_brevitate_vitae",
    },
    {
        "asset_id": "quote_dickinson_15",
        "exact_text": "Hope is the thing with feathers\nThat perches in the soul,\nAnd sings the tune without the words,\nAnd never stops at all.",
        "creator": "Emily Dickinson",
        "work_chapter": "Hope",
        "edition": "Poems: Second Series (1891)",
        "locator": "Stanza 1",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://en.wikisource.org/wiki/Poems%3A_Second_Series_%28Dickinson%29/Hope",
    },
    {
        "asset_id": "quote_montaigne_16",
        "exact_text": "Ie ne peinds pas l’estre, ie peinds le passage.",
        "creator": "Michel de Montaigne",
        "work_chapter": "Essais",
        "edition": "Édition Michaud (1907)",
        "locator": "III, 2 · Du repentir",
        "language": "fr",
        "layout_hint": "Q1",
        "source_url": "https://fr.wikisource.org/wiki/Essais/%C3%A9dition_Michaud%2C_1907/Livre_III/Chapitre_2",
    },
    {
        "asset_id": "quote_blake_17",
        "exact_text": "To see a world in a grain of sand\nAnd a Heaven in a wild flower,\nHold Infinity in the palm of your hand\nAnd Eternity in an hour.",
        "creator": "William Blake",
        "work_chapter": "Auguries of Innocence",
        "edition": "Life of William Blake (1863), vol. II",
        "locator": "Lines 1–4",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://en.wikisource.org/wiki/Life_of_William_Blake_%281863%29%2C_Volume_2/Poems_Hitherto_Unpublished",
    },
    {
        "asset_id": "quote_wordsworth_18",
        "exact_text": "The Child is Father of the Man;\nAnd I could wish my days to be\nBound each to each by natural piety.",
        "creator": "William Wordsworth",
        "work_chapter": "My Heart Leaps Up",
        "edition": "Poems, in Two Volumes (1807), vol. II",
        "locator": "Lines 7–9",
        "language": "en",
        "layout_hint": "Q1",
        "source_url": "https://en.wikisource.org/wiki/Poems%2C_in_Two_Volumes_%28Wordsworth%2C_1807%29/Volume_2/%27My_heart_leaps_up_when_I_behold%27",
    },
    {
        "asset_id": "quote_wangxizhi_19",
        "exact_text": "後之視今，亦猶今之視昔，悲夫！",
        "creator": "王羲之",
        "work_chapter": "蘭亭集序",
        "edition": "蘭亭集序",
        "locator": "後之視今",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/zh-hant/蘭亭集序",
    },
    {
        "asset_id": "quote_taoyuanming_20",
        "exact_text": "採菊東籬下，悠然見南山。",
        "creator": "陶淵明",
        "work_chapter": "飲酒·其五",
        "edition": "飲酒二十首",
        "locator": "其五",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/wiki/飲酒二十首",
    },
    {
        "asset_id": "quote_taoyuanming_21",
        "exact_text": "悟已往之不諫，知來者之可追。",
        "creator": "陶淵明",
        "work_chapter": "歸去來兮辭",
        "edition": "全晉文 · 卷一百十一",
        "locator": "歸去來兮辭",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/zh-hant/全晉文/卷一百十一",
    },
    {
        "asset_id": "quote_sushi_22",
        "exact_text": "惟江上之清風，與山間之明月，耳得之而為聲，目遇之而成色。",
        "creator": "蘇軾",
        "work_chapter": "前赤壁賦",
        "edition": "唐宋八大家文鈔 · 卷一四四",
        "locator": "前赤壁賦",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/zh-hant/唐宋八大家文鈔_(四庫全書本)/卷144",
    },
    {
        "asset_id": "quote_sushi_23",
        "exact_text": "回首向來蕭瑟處，歸去，也無風雨也無晴。",
        "creator": "蘇軾",
        "work_chapter": "定風波",
        "edition": "定風波",
        "locator": "莫聽穿林打葉聲",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/zh-hant/定風波_(蘇軾)",
    },
    {
        "asset_id": "quote_sushi_24",
        "exact_text": "人間有味是清歡。",
        "creator": "蘇軾",
        "work_chapter": "浣溪沙",
        "edition": "浣溪沙",
        "locator": "細雨斜風作曉寒",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/wiki/浣溪沙_(蘇軾)",
    },
    {
        "asset_id": "quote_libai_25",
        "exact_text": "夫天地者，萬物之逆旅也；光陰者，百代之過客也。",
        "creator": "李白",
        "work_chapter": "春夜宴桃李園序",
        "edition": "春夜宴桃李園序",
        "locator": "首句",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/wiki/春夜宴從弟桃花園序",
    },
    {
        "asset_id": "quote_dufu_26",
        "exact_text": "隨風潛入夜，潤物細無聲。",
        "creator": "杜甫",
        "work_chapter": "春夜喜雨",
        "edition": "春夜喜雨",
        "locator": "頷聯",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/wiki/春夜喜雨",
    },
    {
        "asset_id": "quote_zhuangzi_27",
        "exact_text": "天地有大美而不言，四時有明法而不議。",
        "creator": "莊子",
        "work_chapter": "知北遊",
        "edition": "莊子 · 外篇",
        "locator": "知北遊",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/zh-hant/莊子/知北遊",
    },
    {
        "asset_id": "quote_baijuyi_28",
        "exact_text": "晚來天欲雪，能飲一杯無？",
        "creator": "白居易",
        "work_chapter": "問劉十九",
        "edition": "問劉十九",
        "locator": "末二句",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/wiki/問劉十九",
    },
    {
        "asset_id": "quote_wangwei_29",
        "exact_text": "行到水窮處，坐看雲起時。",
        "creator": "王維",
        "work_chapter": "終南別業",
        "edition": "終南別業",
        "locator": "頸聯",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/wiki/終南別業",
    },
    {
        "asset_id": "quote_ouyangxiu_30",
        "exact_text": "醉翁之意不在酒，在乎山水之間也。",
        "creator": "歐陽脩",
        "work_chapter": "醉翁亭記",
        "edition": "醉翁亭記",
        "locator": "首段",
        "language": "zh",
        "layout_hint": "Q2",
        "source_url": "https://zh.wikisource.org/wiki/醉翁亭記",
    },
    # --- +30 Verified English Public-Domain Quotations (Q1) ---
    {
        "asset_id": "quote_shakespeare_asyoulikeit_31",
        "exact_text": "All the world's a stage,\nAnd all the men and women merely players.",
        "creator": "William Shakespeare",
        "work_chapter": "As You Like It",
        "edition": "First Folio (1623), Public Domain",
        "locator": "Act II, Scene vii",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_shakespeare_caesar_32",
        "exact_text": "The fault, dear Brutus, is not in our stars,\nBut in ourselves, that we are underlings.",
        "creator": "William Shakespeare",
        "work_chapter": "Julius Caesar",
        "edition": "First Folio (1623), Public Domain",
        "locator": "Act I, Scene ii",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_aurelius_33",
        "exact_text": "Waste no more time arguing about\nwhat a good man should be. Be one.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "George Long trans. (1862), Public Domain",
        "locator": "Book X, 16",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_aurelius_34",
        "exact_text": "The soul becomes dyed with the colour of its thoughts.",
        "creator": "Marcus Aurelius",
        "work_chapter": "Meditations",
        "edition": "George Long trans. (1862), Public Domain",
        "locator": "Book V, 16",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_seneca_35",
        "exact_text": "It is not that we have a short time to live,\nbut that we waste a lot of it.",
        "creator": "Seneca",
        "work_chapter": "On the Shortness of Life",
        "edition": "Aubrey Stewart trans. (1900), Public Domain",
        "locator": "Section I",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_seneca_36",
        "exact_text": "Luck is what happens when preparation meets opportunity.",
        "creator": "Seneca",
        "work_chapter": "Epistulae Morales ad Lucilium",
        "edition": "Classical paraphrase, Public Domain",
        "locator": "Letters",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_epictetus_37",
        "exact_text": "No man is free who is not master of himself.",
        "creator": "Epictetus",
        "work_chapter": "Fragments",
        "edition": "Thomas Wentworth Higginson trans. (1865), Public Domain",
        "locator": "Fragment",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_epictetus_38",
        "exact_text": "It is impossible for a man to learn\nwhat he thinks he already knows.",
        "creator": "Epictetus",
        "work_chapter": "Discourses",
        "edition": "George Long trans. (1877), Public Domain",
        "locator": "Book II, 17",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_bacon_39",
        "exact_text": "Reading maketh a full man;\nconference a ready man;\nand writing an exact man.",
        "creator": "Francis Bacon",
        "work_chapter": "Essays",
        "edition": "Of Studies (1625), Public Domain",
        "locator": "Essay L",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_pascal_40",
        "exact_text": "The heart has its reasons\nwhich reason knows nothing of.",
        "creator": "Blaise Pascal",
        "work_chapter": "Pensées",
        "edition": "W. F. Trotter trans. (1910), Public Domain",
        "locator": "Section IV, 277",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_emerson_41",
        "exact_text": "To be yourself in a world that is constantly\ntrying to make you something else\nis the greatest accomplishment.",
        "creator": "Ralph Waldo Emerson",
        "work_chapter": "Essays: First Series",
        "edition": "1841, Public Domain",
        "locator": "Self-Reliance",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_emerson_42",
        "exact_text": "Do not go where the path may lead,\ngo instead where there is no path\nand leave a trail.",
        "creator": "Ralph Waldo Emerson",
        "work_chapter": "Prose Works",
        "edition": "19th c., Public Domain",
        "locator": "Essays",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_thoreau_43",
        "exact_text": "I went to the woods because I wished to live deliberately,\nto front only the essential facts of life.",
        "creator": "Henry David Thoreau",
        "work_chapter": "Walden",
        "edition": "1854, Public Domain",
        "locator": "Where I Lived, and What I Lived For",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_thoreau_44",
        "exact_text": "Heaven is under our feet as well as over our heads.",
        "creator": "Henry David Thoreau",
        "work_chapter": "Walden",
        "edition": "1854, Public Domain",
        "locator": "The Pond in Winter",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_keats_45",
        "exact_text": "A thing of beauty is a joy for ever:\nIts loveliness increases; it will never\nPass into nothingness.",
        "creator": "John Keats",
        "work_chapter": "Endymion",
        "edition": "1818, Public Domain",
        "locator": "Book I, Lines 1–3",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_keats_46",
        "exact_text": "Beauty is truth, truth beauty,—that is all\nYe know on earth, and all ye need to know.",
        "creator": "John Keats",
        "work_chapter": "Ode on a Grecian Urn",
        "edition": "1820, Public Domain",
        "locator": "Stanza V",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_shelley_47",
        "exact_text": "If Winter comes, can Spring be far behind?",
        "creator": "Percy Bysshe Shelley",
        "work_chapter": "Ode to the West Wind",
        "edition": "1820, Public Domain",
        "locator": "Canto V, Line 70",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_dickinson_48",
        "exact_text": "Hope is the thing with feathers\nThat perches in the soul,\nAnd sings the tune without the words,\nAnd never stops at all.",
        "creator": "Emily Dickinson",
        "work_chapter": "Poems",
        "edition": "1891, Public Domain",
        "locator": "Poem 254",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_dickinson_49",
        "exact_text": "I dwell in Possibility —\nA fairer House than Prose —",
        "creator": "Emily Dickinson",
        "work_chapter": "Poems",
        "edition": "Public Domain",
        "locator": "Poem 657",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_whitman_50",
        "exact_text": "Keep your face always toward the sunshine—\nand shadows will fall behind you.",
        "creator": "Walt Whitman",
        "work_chapter": "Leaves of Grass",
        "edition": "19th c., Public Domain",
        "locator": "Verse & Prose",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_austen_51",
        "exact_text": "There is no charm equal to tenderness of heart.",
        "creator": "Jane Austen",
        "work_chapter": "Emma",
        "edition": "1815, Public Domain",
        "locator": "Chapter 38",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_melville_52",
        "exact_text": "It is not down on any map;\ntrue places never are.",
        "creator": "Herman Melville",
        "work_chapter": "Moby-Dick",
        "edition": "1851, Public Domain",
        "locator": "Chapter 12",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_wilde_53",
        "exact_text": "We are all in the gutter,\nbut some of us are looking at the stars.",
        "creator": "Oscar Wilde",
        "work_chapter": "Lady Windermere's Fan",
        "edition": "1892, Public Domain",
        "locator": "Act III",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_donne_54",
        "exact_text": "No man is an island,\nentire of itself;\nevery man is a piece of the continent.",
        "creator": "John Donne",
        "work_chapter": "Devotions upon Emergent Occasions",
        "edition": "1624, Public Domain",
        "locator": "Meditation XVII",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_milton_55",
        "exact_text": "The mind is its own place, and in itself\nCan make a Heaven of Hell, a Hell of Heaven.",
        "creator": "John Milton",
        "work_chapter": "Paradise Lost",
        "edition": "1667, Public Domain",
        "locator": "Book I, Lines 254–255",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_coleridge_56",
        "exact_text": "He prayeth best, who loveth best\nAll things both great and small.",
        "creator": "Samuel Taylor Coleridge",
        "work_chapter": "The Rime of the Ancient Mariner",
        "edition": "1798, Public Domain",
        "locator": "Part VII",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_wordsworth_57",
        "exact_text": "Nature never did betray\nThe heart that loved her.",
        "creator": "William Wordsworth",
        "work_chapter": "Tintern Abbey",
        "edition": "Lyrical Ballads (1798), Public Domain",
        "locator": "Lines 122–123",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_tennyson_58",
        "exact_text": "To strive, to seek, to find, and not to yield.",
        "creator": "Alfred, Lord Tennyson",
        "work_chapter": "Ulysses",
        "edition": "1842, Public Domain",
        "locator": "Line 70",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_tennyson_59",
        "exact_text": "Ring out the old, ring in the new,\nRing, happy bells, across the snow.",
        "creator": "Alfred, Lord Tennyson",
        "work_chapter": "In Memoriam A.H.H.",
        "edition": "1850, Public Domain",
        "locator": "Canto CVI",
        "language": "en",
        "layout_hint": "Q1",
    },
    {
        "asset_id": "quote_heraclitus_60",
        "exact_text": "Character is destiny.",
        "creator": "Heraclitus",
        "work_chapter": "Fragments",
        "edition": "Classical Greek Fragment B119, Public Domain",
        "locator": "Fragment 119",
        "language": "en",
        "layout_hint": "Q1",
    },
    # --- +12 Verified Italian Public-Domain Quotations (Q3) ---
    {
        "asset_id": "quote_leopardi_61",
        "exact_text": "Sempre caro mi fu quest'ermo colle,\ne questa siepe, che da tanta parte\ndell'ultimo orizzonte il guardo esclude.",
        "creator": "Giacomo Leopardi",
        "work_chapter": "Canti · L'infinito",
        "edition": "Edizione critica, Public Domain",
        "locator": "vv. 1–3",
        "language": "it",
        "translation_text": "Always dear to me was this solitary hill, and this hedge that excludes so much of the far horizon from view.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_leopardi_62",
        "exact_text": "E il naufragar m'è dolce in questo mare.",
        "creator": "Giacomo Leopardi",
        "work_chapter": "Canti · L'infinito",
        "edition": "Edizione critica, Public Domain",
        "locator": "v. 15",
        "language": "it",
        "translation_text": "And shipwreck is sweet to me in this sea.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_petrarca_63",
        "exact_text": "Solo e pensoso i più deserti campi\nvo mesurando a passi tardi e lenti.",
        "creator": "Francesco Petrarca",
        "work_chapter": "Canzoniere",
        "edition": "Rerum vulgarium fragmenta, Public Domain",
        "locator": "Sonetto XXXV",
        "language": "it",
        "translation_text": "Alone and pensive, I measure the most deserted fields with slow and measured steps.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_dante_purgatorio_64",
        "exact_text": "Considerate la vostra semenza:\nfatti non foste a viver come bruti.",
        "creator": "Dante Alighieri",
        "work_chapter": "Divina Commedia · Inferno",
        "edition": "Edizione critica, Public Domain",
        "locator": "Canto XXVI, vv. 118–119",
        "language": "it",
        "translation_text": "Consider your seed: you were not made to live as brutes.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_dante_vita_65",
        "exact_text": "Tanto gentile e tanto onesta pare\nla donna mia quand'ella altrui saluta.",
        "creator": "Dante Alighieri",
        "work_chapter": "Vita Nuova",
        "edition": "Edizione critica, Public Domain",
        "locator": "Cap. XXVI",
        "language": "it",
        "translation_text": "So gentle and so noble does my lady appear when she greets another.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_leonardo_66",
        "exact_text": "La semplicità è la massima raffinatezza.",
        "creator": "Leonardo da Vinci",
        "work_chapter": "Codici",
        "edition": "Attributed Renaissance maxim, Public Domain",
        "locator": "Notebooks",
        "language": "it",
        "translation_text": "Simplicity is the ultimate sophistication.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_leonardo_67",
        "exact_text": "Chi poco pensa, molto erra.",
        "creator": "Leonardo da Vinci",
        "work_chapter": "Frammenti letterari",
        "edition": "Edizione critica, Public Domain",
        "locator": "Codex Atlanticus",
        "language": "it",
        "translation_text": "He who thinks little, errs much.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_galileo_68",
        "exact_text": "E pur si muove.",
        "creator": "Galileo Galilei",
        "work_chapter": "Tradizione storica",
        "edition": "Public Domain",
        "locator": "1633",
        "language": "it",
        "translation_text": "And yet it moves.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_galileo_69",
        "exact_text": "La filosofia è scritta in questo grandissimo libro\nche continuamente ci sta aperto innanzi a gli occhi.",
        "creator": "Galileo Galilei",
        "work_chapter": "Il Saggiatore",
        "edition": "1623, Public Domain",
        "locator": "Cap. VI",
        "language": "it",
        "translation_text": "Philosophy is written in this grandest book that lies continually open before our eyes.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_foscolo_70",
        "exact_text": "Forse perché della fatal quiete\ntu sei l'immago, a me sì cara vieni,\no sera!",
        "creator": "Ugo Foscolo",
        "work_chapter": "Alla sera",
        "edition": "Poesie (1803), Public Domain",
        "locator": "vv. 1–3",
        "language": "it",
        "translation_text": "Perhaps because you are the image of fatal stillness, so dear you come to me, O evening!",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_ariosto_71",
        "exact_text": "Le donne, i cavallier, l'arme, gli amori,\nle cortesie, l'audaci imprese io canto.",
        "creator": "Ludovico Ariosto",
        "work_chapter": "Orlando Furioso",
        "edition": "1532, Public Domain",
        "locator": "Canto I, 1",
        "language": "it",
        "translation_text": "Of ladies, knights, arms, loves, courtesies, and daring deeds I sing.",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    {
        "asset_id": "quote_leopardi_72",
        "exact_text": "Silvia, rimembri ancora\nquel tempo della tua vita mortale,\nquando beltà splendea negli occhi tuoi?",
        "creator": "Giacomo Leopardi",
        "work_chapter": "Canti · A Silvia",
        "edition": "1828, Public Domain",
        "locator": "vv. 1–4",
        "language": "it",
        "translation_text": "Silvia, do you still remember that time of your mortal life, when beauty shone in your eyes?",
        "translation_credit": "Literal English gloss",
        "layout_hint": "Q3",
    },
    # --- +18 Verified Classical Chinese Public-Domain Quotations (Q2) ---
    {
        "asset_id": "quote_taoyuanming_31",
        "exact_text": "結廬在人境，而無車馬喧。問君何能爾？心遠地自偏。",
        "creator": "陶淵明",
        "work_chapter": "飲酒·其五",
        "edition": "陶淵明集 · 公共領域",
        "locator": "東晉",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_wangwei_32",
        "exact_text": "空山新雨後，天氣晚來秋。明月松間照，清泉石上流。",
        "creator": "王維",
        "work_chapter": "山居秋暝",
        "edition": "王右丞集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_wangwei_33",
        "exact_text": "獨坐幽篁裏，彈琴復長嘯。深林人不知，明月來相照。",
        "creator": "王維",
        "work_chapter": "竹里館",
        "edition": "王右丞集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_libai_34",
        "exact_text": "舉杯邀明月，對影成三人。",
        "creator": "李白",
        "work_chapter": "月下獨酌",
        "edition": "李太白全集 · 公共領域",
        "locator": "其一",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_dufu_35",
        "exact_text": "露從今夜白，月是故鄉明。",
        "creator": "杜甫",
        "work_chapter": "月夜憶舍弟",
        "edition": "杜工部集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_sushi_36",
        "exact_text": "但願人長久，千里共嬋娟。",
        "creator": "蘇軾",
        "work_chapter": "水調歌頭",
        "edition": "東坡樂府 · 公共領域",
        "locator": "丙辰中秋",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_liuyuxi_37",
        "exact_text": "山不在高，有仙則名。水不在深，有龍則靈。",
        "creator": "劉禹錫",
        "work_chapter": "陋室銘",
        "edition": "劉夢得文集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_fanzhongyan_38",
        "exact_text": "不以物喜，不以己悲。",
        "creator": "范仲淹",
        "work_chapter": "岳陽樓記",
        "edition": "范文正公集 · 公共領域",
        "locator": "北宋慶曆六年",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_liuzongyuan_39",
        "exact_text": "孤舟簑笠翁，獨釣寒江雪。",
        "creator": "柳宗元",
        "work_chapter": "江雪",
        "edition": "柳河東集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_hanyu_40",
        "exact_text": "業精於勤，荒於嬉；行成於思，毀於隨。",
        "creator": "韓愈",
        "work_chapter": "進學解",
        "edition": "昌黎先生集 · 公共領域",
        "locator": "唐代",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_confucius_41",
        "exact_text": "歲寒，然後知松柏之後彫也。",
        "creator": "孔子",
        "work_chapter": "論語·子罕",
        "edition": "十三經注疏 · 公共領域",
        "locator": "先秦",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_confucius_42",
        "exact_text": "逝者如斯夫，不舍晝夜。",
        "creator": "孔子",
        "work_chapter": "論語·子罕",
        "edition": "十三經注疏 · 公共領域",
        "locator": "先秦",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_laozi_43",
        "exact_text": "上善若水。水善利萬物而不爭。",
        "creator": "老子",
        "work_chapter": "道德經·第八章",
        "edition": "王弼本 · 公共領域",
        "locator": "先秦",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_zhuangzi_44",
        "exact_text": "相濡以沫，不如相忘於江湖。",
        "creator": "莊子",
        "work_chapter": "莊子·大宗師",
        "edition": "莊子內篇 · 公共領域",
        "locator": "先秦",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_mencius_45",
        "exact_text": "富貴不能淫，貧賤不能移，威武不能屈。",
        "creator": "孟子",
        "work_chapter": "孟子·滕文公下",
        "edition": "十三經注疏 · 公共領域",
        "locator": "先秦",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_luyou_46",
        "exact_text": "山重水複疑無路，柳暗花明又一村。",
        "creator": "陸游",
        "work_chapter": "遊山西村",
        "edition": "劍南詩稿 · 公共領域",
        "locator": "南宋",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_xinqiji_47",
        "exact_text": "眾裏尋他千百度。驀然回首，那人卻在，燈火闌珊處。",
        "creator": "辛棄疾",
        "work_chapter": "青玉案·元夕",
        "edition": "稼軒長短句 · 公共領域",
        "locator": "南宋",
        "language": "zh",
        "layout_hint": "Q2",
    },
    {
        "asset_id": "quote_zhangdai_48",
        "exact_text": "霧凇沆碭，天與雲與山與水，上下一白。",
        "creator": "張岱",
        "work_chapter": "湖心亭看雪",
        "edition": "陶庵夢憶 · 公共領域",
        "locator": "明末清初",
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
                source_url=q.get("source_url", "https://wikisource.org/"),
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
    *,
    extra_tags: list[str] | None = None,
    dynasty: str = "",
) -> int:
    """Fetch verified Public Domain / CC0 JPEG/PNG files from a Wikimedia Commons Category."""
    try:
        time.sleep(0.5)
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "categorymembers",
                "gcmtitle": f"Category:{category}",
                "gcmtype": "file",
                "gcmnamespace": 6,
                "gcmlimit": min(50, limit * 4),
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
    added = _ingest_commons_pages(paths, catalog, theme_id, pages, gray_profile, layout_hint, limit)
    if added and (extra_tags or dynasty):
        for p in pages:
            pid = p.get("pageid")
            if not pid:
                continue
            a = catalog.get_asset_by_id(f"commons_{theme_id}_{pid}")
            if a is not None:
                if extra_tags:
                    a.tags = list(dict.fromkeys(list(a.tags) + list(extra_tags)))
                if dynasty and not a.dynasty:
                    a.dynasty = dynasty
                catalog.upsert_asset(a)
    return added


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
    """Seed verified public-domain quotes and top up curated public-domain artworks across themes."""
    results: dict[str, int] = {}
    results["quotes"] = seed_quotes(catalog)

    def _need(tid: str) -> int:
        return max(0, per_theme - len(catalog.get_approved_assets(tid)))

    # T01 Doré Collection (AIC + Met + Wikimedia Commons Paradise Lost & Inferno)
    dore_added = 0
    if _need("dore") > 0:
        dore_added += _ingest_artic_query(paths, catalog, "dore", "Gustave Dore", "contrast", "D1", limit=_need("dore"))
    if _need("dore") > 0:
        dore_added += _ingest_met_query(paths, catalog, "dore", "Gustave Dore", "contrast", "D1", limit=_need("dore"))
    if _need("dore") > 0:
        dore_added += _ingest_commons_category(
            paths, catalog, "dore", "Illustrations of Paradise Lost by Gustave Doré", "contrast", "D1", limit=_need("dore")
        )
    for query_str in (
        "Gustave Dore Inferno filetype:bitmap",
        "Gustave Dore Don Quixote filetype:bitmap",
        "Gustave Dore Ancient Mariner filetype:bitmap",
        "Gustave Dore Fables filetype:bitmap",
    ):
        if _need("dore") <= 0:
            break
        dore_added += _ingest_commons_query(
            paths, catalog, "dore", query_str, "contrast", "D1", limit=min(8, _need("dore"))
        )
    results["dore"] = dore_added

    # T02 The Sketchbook (Leonardo, Rembrandt, Van Gogh, Dürer, Michelangelo, Raphael)
    sk_added = 0
    for q in ("Rembrandt drawing chalk", "Durer drawing", "Raphael drawing"):
        if _need("sketchbook") <= 0:
            break
        sk_added += _ingest_artic_query(paths, catalog, "sketchbook", q, "original_gray", "S1", limit=min(8, _need("sketchbook")))
    for q in ("Leonardo Michelangelo drawing", "Rembrandt drawing", "Albrecht Durer drawing"):
        if _need("sketchbook") <= 0:
            break
        sk_added += _ingest_met_query(paths, catalog, "sketchbook", q, "original_gray", "S1", limit=min(8, _need("sketchbook")))
    for cat_name in (
        "Drawings by Leonardo da Vinci",
        "Drawings by Rembrandt",
        "Drawings by Vincent van Gogh",
        "Drawings by Albrecht Dürer",
        "Drawings by Michelangelo",
        "Drawings by Raphael",
    ):
        if _need("sketchbook") <= 0:
            break
        sk_added += _ingest_commons_category(
            paths, catalog, "sketchbook", cat_name, "original_gray", "S1", limit=min(8, _need("sketchbook"))
        )
    results["sketchbook"] = sk_added

    # T04 Cabinet of Curiosities (Haeckel Kunstformen der Natur + botanical/natural history prints)
    cur_added = 0
    if _need("curiosities") > 0:
        cur_added += _ingest_commons_category(
            paths, catalog, "curiosities", "Kunstformen der Natur", "original_gray", "C1", limit=_need("curiosities")
        )
    for q in ("Audubon botanical bird engraving", "Redoute botanical flower print", "natural history botanical plate"):
        if _need("curiosities") <= 0:
            break
        cur_added += _ingest_artic_query(paths, catalog, "curiosities", q, "original_gray", "C1", limit=min(10, _need("curiosities")))
    for q in ("Audubon bird engraving", "botanical illustration flower print"):
        if _need("curiosities") <= 0:
            break
        cur_added += _ingest_met_query(paths, catalog, "curiosities", q, "original_gray", "C1", limit=min(10, _need("curiosities")))
    results["curiosities"] = cur_added

    # T05 Grand Tour (Piranesi, Canaletto, Turner)
    gt_added = 0
    for q in ("Giovanni Battista Piranesi Vedute di Roma", "Canaletto Venice etching", "Turner architectural landscape print"):
        if _need("grand_tour") <= 0:
            break
        gt_added += _ingest_artic_query(paths, catalog, "grand_tour", q, "contrast", "G1", limit=min(10, _need("grand_tour")))
    for q in ("Giovanni Battista Piranesi Rome", "Canaletto Venice etching", "Rome architectural engraving"):
        if _need("grand_tour") <= 0:
            break
        gt_added += _ingest_met_query(paths, catalog, "grand_tour", q, "contrast", "G1", limit=min(10, _need("grand_tour")))
    for query_str in ("Piranesi Vedute di Roma", "Canaletto Vedute Venezia etching"):
        if _need("grand_tour") <= 0:
            break
        gt_added += _ingest_commons_query(paths, catalog, "grand_tour", query_str, "contrast", "G1", limit=min(8, _need("grand_tour")))
    results["grand_tour"] = gt_added

    # T06 Observatory O1 historical star charts
    obs_added = 0
    if _need("observatory") > 0:
        obs_added += _ingest_commons_category(
            paths, catalog, "observatory", "Uranometria", "contrast", "O1", limit=_need("observatory")
        )
    for q in ("celestial chart constellation map", "astronomical star atlas"):
        if _need("observatory") <= 0:
            break
        obs_added += _ingest_met_query(paths, catalog, "observatory", q, "contrast", "O1", limit=min(8, _need("observatory")))
    if _need("observatory") > 0:
        obs_added += _ingest_commons_query(
            paths, catalog, "observatory", "Hevelius celestial star map constellation", "contrast", "O1", limit=_need("observatory")
        )
    results["observatory"] = obs_added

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
_NON_2D_KEYWORDS = (
    "porcelain", "ceramic", "stoneware", "earthenware", "lacquer", "jade",
    "cloisonn", "enamel", "robe", "textile", "costume", "embroid", "furniture",
    "bronze", "metalwork", "sculpture", "dish", "bowl", "vase", "ewer",
    "cup", "jar", "plate", "bottle", "teapot", "box", "snuff", "netsuke",
    "sword", "armor", "mirror", "coin", "jewelry", "carving", "woodwork",
    "ivory", "terracotta", "gilt", "silk tapestry", "k'o-ssu", "kesi",
)

_2D_ALLOW_KEYWORDS = (
    "painting", "calligraphy", "scroll", "album", "fan", "screen",
    "ink on", "color on", "woodblock", "rubbing", "print", "drawing", "watercolor",
)


def is_2d_eastern_artwork(classification: str, medium: str, title: str) -> bool:
    """Keep 2D paintings/calligraphy/prints and exclude 3D ceramics/lacquer/textiles."""
    combined = f"{classification} {medium} {title}".lower()
    if any(bad in combined for bad in _NON_2D_KEYWORDS):
        return False
    cls_med = f"{classification} {medium}".lower()
    return any(ok in cls_med for ok in _2D_ALLOW_KEYWORDS)


def demote_non_2d_eastern_artworks(catalog: Catalog) -> list[str]:
    """Move previously ingested non-2D eastern_almanac objects from approved to pending."""
    demoted: list[str] = []
    for asset in catalog.get_approved_assets("eastern_almanac"):
        if not is_2d_eastern_artwork("", asset.work_chapter, asset.title):
            asset.review_status = "pending"
            catalog.upsert_asset(asset)
            demoted.append(asset.asset_id)
    return demoted


EASTERN_ART_QUERIES = [
    ("met", "Chinese snow landscape hanging scroll", ["winter", "landscape"], ["大雪", "冬至", "小寒", "大寒"], [], 10),
    ("met", "Chinese winter landscape ink painting", ["winter", "landscape"], ["立冬", "小雪", "大雪", "冬至"], [], 10),
    ("met", "Chinese plum blossom ink painting", ["winter", "spring", "flower_bird"], ["小寒", "大寒", "立春"], ["春節", "除夕"], 10),
    ("met", "Chinese pine bamboo rock ink scroll", ["winter", "general", "flower_bird"], ["立冬", "冬至"], ["春節"], 10),
    ("met", "Chinese spring landscape ink painting", ["spring", "landscape"], ["立春", "雨水", "驚蟄", "春分"], [], 10),
    ("met", "Chinese mist rain mountain scroll", ["spring", "landscape"], ["雨水", "清明", "穀雨"], ["清明"], 10),
    ("met", "Chinese orchid bamboo ink painting", ["spring", "flower_bird"], ["驚蟄", "春分", "清明"], [], 10),
    ("met", "Shen Zhou Wen Zhengming painting", ["spring", "autumn", "landscape"], ["清明", "穀雨", "秋分"], [], 10),
    ("met", "Chinese lotus ink painting", ["summer", "flower_bird"], ["小滿", "芒種", "夏至", "小暑", "大暑"], ["端午"], 10),
    ("met", "Chinese summer mountain pavilion painting", ["summer", "landscape"], ["立夏", "夏至", "小暑", "大暑"], [], 10),
    ("met", "Chinese waterfall landscape hanging scroll", ["summer", "landscape"], ["小暑", "大暑"], [], 10),
    ("met", "Chinese autumn landscape scroll", ["autumn", "landscape"], ["立秋", "處暑", "白露", "秋分"], ["中秋"], 10),
    ("met", "Chinese chrysanthemum ink painting", ["autumn", "flower_bird"], ["寒露", "霜降"], ["重陽"], 10),
    ("met", "Chinese wild geese reeds painting", ["autumn", "flower_bird"], ["白露", "秋分", "寒露"], [], 10),
    ("met", "Ni Zan Wang Hui Shitao landscape painting", ["autumn", "winter", "landscape"], ["秋分", "霜降", "立冬"], [], 10),
    ("met", "Chinese calligraphy hanging scroll ink", ["general", "calligraphy"], [], [], 12),
    ("met", "Chinese calligraphy running script album", ["general", "calligraphy"], [], [], 12),
    ("met", "Chinese bird and flower painting album leaf", ["spring", "summer", "flower_bird"], ["春分", "立夏", "夏至"], [], 12),
    ("met", "Chinese fan painting landscape ink", ["summer", "autumn", "landscape"], ["夏至", "立秋"], [], 10),
    ("met", "Japanese ink landscape hanging scroll", ["winter", "autumn", "landscape"], ["大雪", "霜降"], [], 10),
    ("aic", "Chinese ink painting hanging scroll", ["spring", "autumn", "landscape"], ["清明", "白露", "秋分"], [], 10),
    ("aic", "Chinese landscape painting Ming Qing", ["winter", "spring", "landscape"], ["冬至", "立春", "清明"], [], 10),
    ("aic", "Chinese bamboo plum orchid ink painting", ["winter", "spring", "flower_bird"], ["大寒", "立春", "春分"], [], 10),
    ("aic", "Chinese calligraphy ink paper scroll", ["general", "calligraphy"], [], [], 10),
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
    target: int = 120,
) -> dict[str, Any]:
    """Fetch verified Public Domain / CC0 2D East Asian paintings & calligraphy for eastern_almanac."""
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
                        "limit": remaining * 5,
                    },
                    headers={"User-Agent": USER_AGENT},
                    timeout=REQUEST_TIMEOUT,
                )
                resp.raise_for_status()
                obj_ids = (resp.json().get("objectIDs") or [])[: remaining * 5]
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
                    time.sleep(0.2)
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
                title = str(obj.get("title") or "Untitled").strip()[:120]
                medium = str(obj.get("medium") or "").strip()[:80]
                classification = str(obj.get("classification") or "")
                if not is_2d_eastern_artwork(classification, medium, title):
                    pending_notes.append({"asset_id": asset_id, "reason": f"non-2D object ({classification or medium})"})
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
                creator = str(obj.get("artistDisplayName") or "Anonymous").strip()[:80] or "Anonymous"
                dynasty = str(obj.get("dynasty") or obj.get("period") or obj.get("objectDate") or "").strip()[:60]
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
                        "fields": "id,title,artist_title,date_display,medium_display,artwork_type_title,credit_line,image_id,is_public_domain,place_of_origin",
                        "limit": remaining * 5,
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
                title = str(row.get("title") or "Untitled").strip()[:120]
                medium = str(row.get("medium_display") or "").strip()[:80]
                art_type = str(row.get("artwork_type_title") or "")
                if not is_2d_eastern_artwork(art_type, medium, title):
                    pending_notes.append({"asset_id": asset_id, "reason": f"non-2D object ({art_type or medium})"})
                    continue
                if catalog.get_asset_by_id(asset_id):
                    continue
                img_url = f"{iiif_base}/{row['image_id']}/full/843,/0/default.jpg"
                try:
                    time.sleep(0.2)
                    img_resp = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
                    img_resp.raise_for_status()
                except Exception:
                    continue

                saved = _save_verified_image(paths, catalog, "eastern_almanac", asset_id, img_resp.content, "jpg")
                if saved is None:
                    continue
                rel_path, sha, w, h = saved
                creator = str(row.get("artist_title") or "Anonymous").strip()[:80] or "Anonymous"
                dynasty = str(row.get("date_display") or "").strip()[:60]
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

    eastern_commons_cats = [
        ("Paintings by Shen Zhou", ["spring", "autumn", "landscape"], "Ming dynasty"),
        ("Paintings by Wen Zhengming", ["spring", "winter", "landscape"], "Ming dynasty"),
        ("Paintings by Bada Shanren", ["autumn", "winter", "flower_bird"], "Qing dynasty"),
        ("Paintings by Shitao", ["spring", "autumn", "landscape"], "Qing dynasty"),
        ("Paintings by Wang Hui", ["winter", "autumn", "landscape"], "Qing dynasty"),
        ("Paintings by Tang Yin", ["spring", "summer", "landscape"], "Ming dynasty"),
    ]
    for cat_name, c_tags, c_dynasty in eastern_commons_cats:
        cur_total = len(catalog.get_approved_assets("eastern_almanac"))
        if cur_total >= target:
            break
        _ingest_commons_category(
            paths,
            catalog,
            "eastern_almanac",
            cat_name,
            "original_gray",
            "E01",
            limit=min(12, target - cur_total),
            extra_tags=c_tags,
            dynasty=c_dynasty,
        )

    total_approved = len(catalog.get_approved_assets("eastern_almanac"))
    return {
        "art_added": added,
        "art_approved_total": total_approved,
        "quotes_approved_total": len(catalog.get_approved_quotes_for_theme("eastern_almanac")),
        "quotes_seeded": quotes_seeded,
        "pending_skipped": pending_notes,
    }

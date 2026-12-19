# 每日引言的文本来源

InkDesk 在源码中内置 `VERIFIED_QUOTES`（90 条，`src/inkdesk/ingest.py`）与歲時清賞古典引文（100 条，`src/inkdesk/eastern_quotes.py`）。运行 `inkdesk init` 即可离线写入 SQLite。升级后再次运行该命令会按原有 ID 更新内置条目，包括译文、署名与原文链接。若你自行编辑过相同 ID 的条目，请先备份数据库。已生成的图片不会随之改写。

下表逐条记录了前 **30 条核心引言（01–30）** 的核对版本与原文链接；扩充条目（第 31–90 条及 `eastern_quotes.py`）尚未在此逐条建表。

## 选文与版本

表中链接指向可核对正文的网页。摘录为适应电子墨水屏调整了换行、句首大小写和标点，中文统一使用繁体字形。作品条目保留卷、章、幕、场或首句等定位信息。原文与译文分别核对，来源网站的注释、扫描件和样式不随这些短引分发。

- 但丁采用意大利文原文，附 Henry Wadsworth Longfellow 1867 年英译。第 7 条出自《地狱篇》末行，旧版数据库 ID 中的 `purgatorio` 仅为兼容旧记录而保留。
- 《沉思录》采用 George Long 英译的 1889 年版。第 9 条节选自第七卷第 67 节。
- 塞涅卡采用拉丁原文。蒙田采用《随笔集》第三卷第二章的法文原文，保留该版本的历史拼写。
- 本表中的公共领域判断针对所选文字及所列旧译本。项目的 [MIT 许可](../LICENSE) 适用于 InkDesk 自有代码，不授予第三方作品、网站或数据库的额外权利。其他地区的保护期限与不同版本的权利状态可能有别。

## 逐条查阅

| 编号 | 作者 | 作品与位置 | 核对文本 |
| --- | --- | --- | --- |
| 01 | William Shakespeare | The Tempest · Act IV, Scene i | [英文](<https://shakespeare.mit.edu/tempest/tempest.4.1.html>) |
| 02 | William Shakespeare | The Tempest · Act II, Scene i | [英文](<https://shakespeare.mit.edu/tempest/tempest.2.1.html>) |
| 03 | William Shakespeare | Hamlet · Act I, Scene v | [英文](<https://shakespeare.mit.edu/Tragedy/hamlet/hamlet.1.5.html>) |
| 04 | William Shakespeare | Sonnets · Sonnet 18, lines 1–2 | [英文](<https://shakespeare.mit.edu/Poetry/sonnet.XVIII.html>) |
| 05 | Dante Alighieri | Divina Commedia · Paradiso · Canto XXXIII, v. 145 | [意大利文](<https://it.wikisource.org/wiki/Divina_Commedia/Paradiso/Canto_XXXIII>) · [Longfellow 英译](<https://en.wikisource.org/wiki/Divine_Comedy_%28Longfellow_1867%29/Volume_3/Canto_33>) |
| 06 | Dante Alighieri | Divina Commedia · Inferno · Canto XXVI, vv. 119–120 | [意大利文](<https://it.wikisource.org/wiki/Divina_Commedia/Inferno/Canto_XXVI>) · [Longfellow 英译](<https://en.wikisource.org/wiki/Divine_Comedy_%28Longfellow_1867%29/Volume_1/Canto_26>) |
| 07 | Dante Alighieri | Divina Commedia · Inferno · Canto XXXIV, v. 139 | [意大利文](<https://it.wikisource.org/wiki/Divina_Commedia/Inferno/Canto_XXXIV>) · [Longfellow 英译](<https://en.wikisource.org/wiki/Divine_Comedy_%28Longfellow_1867%29/Volume_1/Canto_34>) |
| 08 | Marcus Aurelius | Meditations · Book IV, 3 | [Long 英译](<https://en.wikisource.org/wiki/The_Thoughts_of_the_Emperor_Marcus_Aurelius_Antoninus/Book_IV>) |
| 09 | Marcus Aurelius | Meditations · Book VII, 67 | [Long 英译](<https://en.wikisource.org/wiki/The_Thoughts_of_the_Emperor_Marcus_Aurelius_Antoninus/Book_VII>) |
| 10 | Marcus Aurelius | Meditations · Book X, 16 | [Long 英译](<https://en.wikisource.org/wiki/The_Thoughts_of_the_Emperor_Marcus_Aurelius_Antoninus/Book_X>) |
| 11 | Oscar Wilde | Lady Windermere's Fan · Act III · Lord Darlington | [英文](<https://www.gutenberg.org/files/790/790-h/790-h.htm>) |
| 12 | Virginia Woolf | A Room of One's Own · Chapter 1 | [英文](<https://gutenberg.net.au/ebooks02/0200791h.html>) |
| 13 | John Keats | Endymion · Book I, lines 1–3 | [英文](<https://en.wikisource.org/wiki/The_Poetical_Works_of_John_Keats/Endymion/Book_1>) |
| 14 | Lucius Annaeus Seneca | De Brevitate Vitae · I.3 | [拉丁文](<https://la.wikisource.org/wiki/De_brevitate_vitae>) |
| 15 | Emily Dickinson | Hope · Stanza 1 | [英文](<https://en.wikisource.org/wiki/Poems%3A_Second_Series_%28Dickinson%29/Hope>) |
| 16 | Michel de Montaigne | Essais · III, 2 · Du repentir | [法文](<https://fr.wikisource.org/wiki/Essais/%C3%A9dition_Michaud%2C_1907/Livre_III/Chapitre_2>) |
| 17 | William Blake | Auguries of Innocence · Lines 1–4 | [英文](<https://en.wikisource.org/wiki/Life_of_William_Blake_%281863%29%2C_Volume_2/Poems_Hitherto_Unpublished>) |
| 18 | William Wordsworth | My Heart Leaps Up · Lines 7–9 | [英文](<https://en.wikisource.org/wiki/Poems%2C_in_Two_Volumes_%28Wordsworth%2C_1807%29/Volume_2/%27My_heart_leaps_up_when_I_behold%27>) |
| 19 | 王羲之 | 蘭亭集序 · 後之視今 | [中文](<https://zh.wikisource.org/zh-hant/蘭亭集序>) |
| 20 | 陶淵明 | 飲酒·其五 · 其五 | [中文](<https://zh.wikisource.org/wiki/飲酒二十首>) |
| 21 | 陶淵明 | 歸去來兮辭 · 歸去來兮辭 | [中文](<https://zh.wikisource.org/zh-hant/全晉文/卷一百十一>) |
| 22 | 蘇軾 | 前赤壁賦 · 前赤壁賦 | [中文](<https://zh.wikisource.org/zh-hant/唐宋八大家文鈔_(四庫全書本)/卷144>) |
| 23 | 蘇軾 | 定風波 · 莫聽穿林打葉聲 | [中文](<https://zh.wikisource.org/zh-hant/定風波_(蘇軾)>) |
| 24 | 蘇軾 | 浣溪沙 · 細雨斜風作曉寒 | [中文](<https://zh.wikisource.org/wiki/浣溪沙_(蘇軾)>) |
| 25 | 李白 | 春夜宴桃李園序 · 首句 | [中文](<https://zh.wikisource.org/wiki/春夜宴從弟桃花園序>) |
| 26 | 杜甫 | 春夜喜雨 · 頷聯 | [中文](<https://zh.wikisource.org/wiki/春夜喜雨>) |
| 27 | 莊子 | 知北遊 · 知北遊 | [中文](<https://zh.wikisource.org/zh-hant/莊子/知北遊>) |
| 28 | 白居易 | 問劉十九 · 末二句 | [中文](<https://zh.wikisource.org/wiki/問劉十九>) |
| 29 | 王維 | 終南別業 · 頸聯 | [中文](<https://zh.wikisource.org/wiki/終南別業>) |
| 30 | 歐陽脩 | 醉翁亭記 · 首段 | [中文](<https://zh.wikisource.org/wiki/醉翁亭記>) |

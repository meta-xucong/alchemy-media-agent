"""Shared Chinese and English terms for the EvolinkAI browsing index."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping

# These aliases express the same searchable concept. Generic usages and styles
# have their own axes so they cannot satisfy a requested product or layout.
_CONCEPTS = {
    "subject": (
        ("抹茶", "matcha", "抹茶"),
        ("麦片", "granola", "oat cereal", "rolled oats", "格兰诺拉", "格蘭諾拉", "燕麦麦片", "燕麦片", "麦片", "麥片"),
        ("谷物粉", "grain powder", "cereal powder", "multigrain powder", "谷物粉", "穀物粉", "杂粮粉", "五谷杂粮粉", "五谷粉"),
        ("香水", "perfume", "fragrance", "香水"),
        ("护肤品", "skincare", "skin care", "护肤品", "護膚品", "护肤", "護膚"),
        ("面霜", "face cream", "facial cream", "moisturizing cream", "moisturising cream", "护肤霜", "美容霜"),
        ("精华液", "serum", "serums", "精華液", "精华露", "精華露"),
        ("口红", "lipstick", "lipsticks", "口紅", "唇膏"),
        ("咖啡", "coffee", "咖啡"),
        ("拿铁", "latte", "拿铁", "拿鐵"),
        ("茶饮", "tea drink", "bubble tea", "milk tea", "奶茶", "茶饮", "茶飲"),
        ("茶", "tea", "茶叶", "茶葉"),
        ("西瓜", "watermelon", "西瓜"),
        ("水果", "fruit", "fruits", "水果"),
        ("饮料", "beverage", "beverages", "饮料", "飲料", "饮品", "飲品"),
        ("冰淇淋", "ice cream", "冰淇淋", "冰激凌", "雪糕"),
        ("酸奶", "yogurt", "yoghurt", "酸奶", "优格", "優格"),
        ("蛋糕", "cake", "cakes", "蛋糕"),
        ("巧克力", "chocolate", "巧克力"),
        ("汉堡", "burger", "hamburger", "汉堡", "漢堡"),
        ("面包", "bread", "面包", "麵包"),
        ("菜单", "menu", "menus", "菜单", "菜單", "餐牌"),
        ("珠宝", "jewelry", "jewellery", "珠宝", "珠寶", "首饰", "首飾"),
        ("腕表", "watch", "watches", "wristwatch", "腕表", "手表", "手錶"),
        ("鞋", "shoe", "shoes", "sneaker", "sneakers", "鞋子", "运动鞋", "運動鞋", "球鞋", "鞋"),
        ("包袋", "handbag", "handbags", "tote bag", "手提包", "包袋", "背包"),
        ("耳机", "headphone", "headphones", "earbuds", "耳机", "耳機"),
        ("手机", "smartphone", "mobile phone", "手机", "手機"),
        ("汽车", "car", "cars", "automobile", "汽车", "汽車"),
        ("家具", "furniture", "家具"),
        ("沙发", "sofa", "couch", "沙发", "沙發"),
        ("猫", "cat", "cats", "kitten", "猫咪", "貓咪", "猫", "貓"),
        ("狗", "dog", "dogs", "puppy", "狗狗", "小狗", "狗"),
        ("鲜花", "flowers", "flower", "鲜花", "鮮花"),
        ("星座", "zodiac", "astrology", "星座"),
        ("火象", "fire sign", "火象"),
        ("人物", "portrait", "portraits", "headshot", "人像", "肖像", "人物写真"),
        ("角色", "character", "角色", "人物设定", "人物設定"),
        ("城市", "city", "cities", "城市"),
        ("建筑", "architecture", "building", "建筑", "建築"),
        ("地图", "map", "maps", "地图", "地圖"),
        ("服装", "apparel", "clothing", "garment", "服装", "服裝", "衣服"),
        ("卫衣", "hoodie", "hoodies", "sweatshirt", "卫衣", "衛衣"),
        ("裙子", "dress", "dresses", "裙子", "连衣裙", "連衣裙"),
        ("灯具", "lamp", "lighting fixture", "灯具", "燈具"),
        ("宠物", "pet", "pets", "宠物", "寵物"),
        ("儿童", "child", "children", "kids", "儿童", "兒童"),
        ("银行", "bank", "banking", "银行", "銀行"),
        ("唱片", "album", "record cover", "唱片"),
        ("游戏", "game", "gaming", "游戏", "遊戲"),
        ("机甲", "mecha", "robot", "机甲", "機甲"),
        ("医疗", "medical", "healthcare", "医疗", "醫療"),
        ("房地产", "real estate", "realty", "房产", "房產", "地产", "地產"),
        ("樱花", "cherry blossom", "sakura", "樱花", "櫻花"),
        ("植物", "plant", "botanical", "植物"),
    ),
    "layout": (
        ("多区块", "multi panel", "multi panel layout", "multi section", "multiple sections", "multi zone", "modular layout",
         "多区块", "多區塊", "多分区", "多分區", "分区排版", "分區排版", "分区", "區塊", "区块"),
        ("双栏", "two columns", "2 columns", "two column", "2 column", "双栏", "雙欄", "两栏", "兩欄"),
        ("三栏", "three columns", "3 columns", "three column", "3 column", "三栏", "三欄"),
        ("四宫格", "four panel", "4 panel", "four panels", "4 panels", "2x2", "四宮格", "4宫格", "四格"),
        ("六宫格", "six panel", "6 panel", "six panels", "6 panels", "six frame", "six frames", "6 frame", "6 frames",
         "六宮格", "6宫格", "6宮格", "六格"),
        ("两列三行", "2x3", "三行两列", "二列三行", "三行二列", "2列3行", "3行2列", "兩列三行", "三行兩列"),
        ("三列两行", "3x2", "两行三列", "三列二行", "二行三列", "3列2行", "2行3列", "三列兩行", "兩行三列"),
        ("九宫格", "nine panel", "9 panel", "nine panels", "9 panels", "nine frame", "nine frames", "9 frame", "9 frames",
         "3x3", "九宮格", "9宫格", "9宮格", "九格", "三行三列", "三列三行"),
        ("十六宫格", "sixteen panel", "16 panel", "sixteen panels", "16 panels", "4x4", "十六宮格", "16宫格", "16宮格", "十六格"),
        ("网格", "grid", "collage", "网格", "網格", "宫格", "宮格", "拼图", "拼圖"),
        ("分镜", "storyboard", "分镜", "分鏡"),
        ("信息图", "infographic", "information graphic", "信息图", "資訊圖", "信息圖"),
        ("价目表", "price list", "price lists", "pricing table", "rate card", "价目", "價目", "价格表", "價目表",
         "报价表", "報價表"),
        ("特写", "close up", "closeup", "macro shot", "特写", "特寫"),
    ),
    "purpose": (
        ("电商", "ecommerce", "e commerce", "marketplace", "电商", "電商"),
        ("主图", "main image", "hero image", "listing image", "主图", "主圖", "首图", "首圖"),
        ("海报", "poster", "posters", "flyer", "海报", "海報", "招贴", "招貼"),
        ("广告", "ad", "ads", "advertising", "advertisement", "campaign", "广告", "廣告"),
        ("食品", "food", "cuisine", "食品", "美食", "食物"),
        ("产品", "product", "产品", "產品", "商品"),
        ("包装", "packaging", "package design", "包装", "包裝"),
        ("教育", "education", "training", "course", "培训", "培訓", "课程", "課程", "教育", "招生"),
        ("旅行", "travel", "tourism", "旅行", "旅游", "旅遊"),
        ("金融", "finance", "fintech", "金融", "理财", "理財"),
        ("音乐", "music", "音乐", "音樂"),
        ("邀请函", "invitation", "invite", "邀请函", "邀請函"),
        ("说明书", "manual", "instruction sheet", "说明书", "說明書"),
        ("时尚", "fashion", "时尚", "時尚"),
        ("室内", "interior", "indoors", "室内", "室內"),
        ("婚礼", "wedding", "婚礼", "婚禮"),
        ("界面", "interface", "dashboard", "ui", "界面", "介面", "仪表盘", "儀表盤",
         "navigation menu", "dropdown menu", "menu bar", "导航菜单", "導覽選單", "下拉菜单", "菜单栏"),
    ),
    "style": (
        ("极简", "minimal", "minimalist", "minimalism", "极简", "極簡", "简约", "簡約"),
        ("复古", "retro", "vintage", "复古", "復古"),
        ("黑金", "black and gold", "black gold", "黑金"),
        ("奢华", "luxury", "luxurious", "high end", "奢华", "奢華", "轻奢", "輕奢"),
        ("电影感", "cinematic", "电影感", "電影感"),
        ("水彩", "watercolor", "watercolour", "水彩"),
        ("插画", "illustration", "illustrated", "插画", "插畫"),
        ("动漫", "anime", "动漫", "動漫", "二次元"),
        ("国风", "chinese aesthetic", "oriental", "国风", "國風"),
        ("赛博朋克", "cyberpunk", "赛博朋克", "賽博龐克"),
        ("立体渲染", "3d render", "3d", "立体渲染", "立體渲染", "三维渲染"),
        ("写实", "photorealistic", "realistic", "写实", "寫實"),
        ("科技", "technology", "tech", "scientific", "saas", "科技", "科技感"),
        ("蓝色", "blue", "蓝色", "藍色", "teal"),
        ("玻璃", "glass", "玻璃"),
    ),
}

_WORDS = re.compile(r"[0-9]+:[0-9]+|[a-z0-9]+|[\u3400-\u9fff]+")
_HAN = re.compile(r"[\u3400-\u9fff]")
_STOP_WORDS = frozenset(("a an the to for of and or on at in by with from it as this that is are make want find me image visual "
                         "design style high new best suitable show please looking featuring template templates need something").split())


_GRID = re.compile(r"(?<![a-z0-9])([2-9])\s*[x×✕*]\s*([2-9])(?![a-z0-9])")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    # Keep the numeric colon intact: "16:9 panels" must not yield "9 panels".
    text = re.sub(r"(?<=\d)\s*:\s*(?=\d)", ":", text)
    text = _GRID.sub(r"\1x\2", text)
    return " ".join(re.sub(r"[^\w:]+|_|(?<!\d):|:(?!\d)", " ", text).split())


_LABELS = {f"{axis}.{aliases[1]}": aliases[0] for axis, rows in _CONCEPTS.items() for aliases in rows}
_ALIASES = {normalize(alias): f"{axis}.{aliases[1]}" for axis, rows in _CONCEPTS.items() for aliases in rows for alias in aliases}


def _alias_pattern() -> re.Pattern[str]:
    # Check each boundary once, rather than once per alias per character.
    alternatives: dict[str, list[str]] = {}
    for alias in sorted(_ALIASES, key=len, reverse=True):
        start = r"(?<![a-z0-9])" if alias[0].isascii() else ""
        if alias[0].isdigit():
            start = r"(?<![a-z0-9:第])"
        elif alias[0] in "一二三四五六七八九十两兩":
            start = r"(?<![第一二三四五六七八九十百千万\d])"
        end = r"(?![a-z0-9])" if alias[-1].isascii() else ""
        alternatives.setdefault(start, []).append(re.escape(alias) + end)
    return re.compile("|".join(start + "(?:" + "|".join(words) + ")" for start, words in alternatives.items()))


_ALIAS_PATTERN = _alias_pattern()


def _literal_terms(text: str):
    for word in _WORDS.findall(text):
        if _HAN.match(word):
            if len(word) >= 2:
                yield from (word[i:i + 2] for i in range(len(word) - 1))
        elif word not in _STOP_WORDS and len(word) > 1:
            yield word


def terms(text: str) -> set[str]:
    result: set[str] = set()
    normalized = normalize(text)
    start = 0
    for match in _ALIAS_PATTERN.finditer(normalized):
        result.update(_literal_terms(normalized[start:match.start()]))
        result.add(_ALIASES[match.group()])
        start = match.end()
    result.update(_literal_terms(normalized[start:]))
    return result


GRID_LAYOUTS = {"layout.four panel", "layout.six panel", "layout.nine panel", "layout.sixteen panel"}
GRID_DIRECTIONS = {"layout.2x3", "layout.3x2"}
SUBJECT_LABELS = {"subject." + aliases[1]: aliases[1] for aliases in _CONCEPTS["subject"]}
ITEMIZED_FORMS = {"subject.menu", "layout.price list"}
# A requested artifact controls which design can be reused when the exact
# combination is missing. Keep these distinct from its topic and decoration.
OUTPUT_FORMS = {
    *ITEMIZED_FORMS, "subject.map", "subject.album", "layout.infographic", "layout.storyboard",
    "purpose.invitation", "purpose.manual", "purpose.packaging", "purpose.interface",
}
SUBTYPES = {
    "subject.tea": {"subject.matcha", "subject.tea drink"},
    "subject.skincare": {"subject.face cream", "subject.serum"},
    "subject.beverage": {"subject.tea drink", "subject.latte"},
    "subject.apparel": {"subject.dress", "subject.hoodie"},
    "subject.furniture": {"subject.sofa"},
    "subject.fruit": {"subject.watermelon"},
}
# These are contextual associations, not synonyms or guaranteed subtypes.
# A qualifier can explicitly select another interpretation even when the
# image encoder supports both (e.g. tea made with foamed milk).
CONTEXTUAL_SUBJECTS = {
    "subject.coffee": ({"subject.latte"}, {"subject.tea"}),
    "subject.beverage": ({"subject.coffee", "subject.tea"}, set()),
    "subject.pet": ({"subject.cat", "subject.dog"}, set()),
}

_PER_ITEM = re.compile(
    r"\bprices?\s+for\s+each\s+\w+|\b(?:item|product|service|dish)\s+names?\s+and\s+prices\b"
    r"|(?:每[个道项种款份]|各个|逐个)[^。；，\n]{0,12}(?:价格|单价|售价)"
    r"|(?:菜品|品名|商品名称|菜名|服务项目|项目名称|产品名称)\s*(?:及其|和|与|及|、)\s*(?:对应的?)?(?:价格|单价|售价)",
    re.IGNORECASE,
)


def priced_entries(text: str) -> bool:
    """Individually priced entries, not one product's price."""
    return bool(_PER_ITEM.search(text))


def supported_context(subjects: set[str], weights: dict[str, int], visual: frozenset[str]) -> set[str] | None:
    """Return the actual evidence terms so a suggestion never claims a literal hit."""
    if len(subjects) != 1:
        return set()
    topic = next(iter(subjects))
    if topic not in visual or topic not in CONTEXTUAL_SUBJECTS:
        return set()
    alternatives, incompatible = CONTEXTUAL_SUBJECTS[topic]
    if alternatives.intersection(weights) and incompatible.intersection(weights):
        return None  # an explicit conflict also rules out visual-only suggestions
    return alternatives.intersection(weights, visual)


def evidence_terms(text: str) -> set[str]:
    """Expand facts only on the document side. A generic query need not be a subtype."""
    result = terms(text)
    for parent, children in SUBTYPES.items():
        if result & children:
            result.add(parent)
    if result & GRID_DIRECTIONS:
        result.add("layout.six panel")
    if result & GRID_LAYOUTS:
        result.update({"layout.grid", "layout.multi panel"})
    return result


def fields_text(value: object) -> str:
    """Only values carry search evidence, such as a layout described in source JSON."""
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return " ".join(fields_text(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(fields_text(item) for item in value)
    return ""


def english_title_words(text: str) -> dict[str, str]:
    return {
        word: _ALIASES.get(word, word)
        for word in re.findall(r"[a-z]+", normalize(text))
        if len(word) >= 4 and word not in _STOP_WORDS
    }


def term_label(term: str) -> str:
    return _LABELS.get(term, term)

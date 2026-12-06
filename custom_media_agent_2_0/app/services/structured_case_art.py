"""Build source-based composition studies and authored fallback diagrams."""
from __future__ import annotations

import math
from random import Random

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

SIZE = (1280, 1600)
PALETTES = {
    "blue": ("#eff4fc", "#253559", "#a8bee8", "#3f5eaf"),
    "violet": ("#f3eefb", "#322a56", "#cbc0f5", "#7852b7"),
    "jade": ("#eaf5ed", "#173c2c", "#a2c6a7", "#427553"),
    "sand": ("#fff4d9", "#563420", "#ebc184", "#a3542e"),
    "rose": ("#f9eced", "#492b40", "#eabac4", "#a65470"),
    "steel": ("#eaf0f2", "#23343c", "#a8c0c8", "#456e7e"),
    "ink": ("#e9e8ee", "#242430", "#c0bfc9", "#4c4a65"),
    "mint": ("#e7f6f3", "#183c41", "#a0d1c8", "#398a80"),
    "dusk": ("#f9eae3", "#30263e", "#e3b8af", "#a65b68"),
}

# Ordered from specific subjects in titles to the broader catalog categories.
SUBJECTS = (
    ("map", ("地图", "行程", "路线")),
    ("motion", ("动漫动作", "动作分镜", "跑步", "奔跑", "运动员", "舞蹈", "格斗")),
    ("calligraphy", ("书法", "水墨", "笔墨", "书写", "字帖", "字形", "狂草", "签名")),
    ("ornament", ("刺绣", "纹样", "花纹", "青花", "剪纸", "版画")),
    ("arcade", ("弹珠", "街机", "老虎机", "游乐场")),
    ("animal", ("比熊", "猫咪", "小猫", "宠物", "动物", "熊猫", "Bichon")),
    ("building", ("建筑", "街区", "地标", "街景", "城市", "室内", "展架", "庭院", "空间")),
    ("drink", ("咖啡", "茶饮", "饮料", "啤酒", "冰饮", "柠檬", "红酒", "抹茶")),
    ("bottle", ("香水", "瓶", "护肤", "精华", "化妆", "洗发")),
    ("person", ("人像", "肖像", "角色", "人物", "人脸", "时装", "穿搭", "模特", "少女", "男士", "新娘")),
    ("device", ("界面", "控制台", "应用", "屏幕", "面板", "网页", "手机", "App", "Dashboard")),
    ("chart", ("信息图", "图表", "数据", "拆解", "统计", "指南", "教学", "科普")),
    ("mark", ("品牌", "标志", "徽章", "图标", "标识", "字体")),
    ("pack", ("商品", "电商", "包装", "礼盒", "鞋", "产品", "饰品")),
)
CATEGORY_SUBJECT = {
    "建筑与空间": "building",
    "商品与电商": "pack",
    "图表与信息可视化": "chart",
    "人物与角色": "person",
    "摄影与写实": "person",
    "品牌与标志": "mark",
    "UI 与界面": "device",
    "文档与出版物": "chart",
    "历史与古风题材": "calligraphy",
}
SUBJECT_PALETTE = {
    "map": "mint", "drink": "sand", "bottle": "rose", "building": "steel", "motion": "dusk",
    "calligraphy": "ink", "person": "violet", "chart": "blue", "landscape": "jade",
    "ornament": "blue", "arcade": "dusk", "animal": "sand",
}


def _strongest_divider(luminance: Image.Image) -> float:
    """Measure an existing, nearly continuous transition across the image."""
    width, height = luminance.size
    if min(width, height) < 8:
        return 0.0
    left, right = round(width * .08), round(width * .92)
    top, bottom = round(height * .09), round(height * .91)
    pixels = luminance.load()
    return max(
        sum(abs(pixels[x, y - 1] - pixels[x, y + 1]) > 35 for x in range(left, right)) / (right - left)
        for y in range(max(1, top), min(height - 1, bottom))
    )


def _fit_layout_size(image: Image.Image, width: int, height: int) -> tuple[int, int]:
    scale = min(1.0, width / image.width, height / image.height)
    return max(1, round(image.width * scale)), max(1, round(image.height * scale))


def render_source_layout(original: Image.Image) -> Image.Image:
    """Simplify the real image in place so its visual hierarchy stays legible."""
    detail = original.resize(_fit_layout_size(original, 224, 224), Image.Resampling.LANCZOS).convert("RGBA")
    fields = Image.alpha_composite(Image.new("RGBA", detail.size, "#edf0f4"), detail).convert("RGB")
    luminance = ImageOps.grayscale(fields.resize(_fit_layout_size(fields, 112, 112), Image.Resampling.LANCZOS))
    division = max(_strongest_divider(luminance), _strongest_divider(luminance.transpose(Image.Transpose.ROTATE_90)))

    # Continuous scenes read as broad tonal shapes. Strong existing rules,
    # typography, and panel edges get finer sampling and a sharper finish.
    clarity = max(0.0, min(1.0, (division - .40) / .35))
    resolution = 150 + round(74 * clarity)
    shapes = fields.resize(_fit_layout_size(fields, resolution, resolution), Image.Resampling.LANCZOS)
    shapes = shapes.filter(ImageFilter.GaussianBlur(1.35 - .60 * clarity))
    tones = ImageEnhance.Color(shapes).enhance(.82 + .08 * clarity)
    palette = tones.quantize(colors=12 + round(8 * clarity), dither=Image.Dither.NONE)
    shapes = palette.filter(ImageFilter.ModeFilter(3)).convert("RGB")
    study = Image.blend(shapes, tones, .19)

    # Restrict the linework to contours present in the simplified source.
    edges = ImageOps.grayscale(tones).filter(ImageFilter.FIND_EDGES)
    ink = edges.point(lambda value: min(43, max(0, (value - 40) * .34)))
    ImageDraw.Draw(ink).rectangle((0, 0, ink.width - 1, ink.height - 1), outline=0)
    study = Image.composite(Image.new("RGB", study.size, "#293744"), study, ink)
    study = Image.blend(study, Image.new("RGB", study.size, "#edf0f4"), .08)

    return study.resize(_fit_layout_size(original, 960, 1200), Image.Resampling.BICUBIC)


def _subject(title: str, category: str) -> str:
    normalized = title.lower()
    for subject, words in SUBJECTS:
        if any(word.lower() in normalized for word in words):
            return subject
    return CATEGORY_SUBJECT.get(category, "landscape")


def _shape(draw, box, points, fill, *, polygon=False, width=3):
    x, y, w, h = box
    scaled = [(x + px * w, y + py * h) for px, py in points]
    if polygon:
        draw.polygon(scaled, fill=fill)
    else:
        draw.line(scaled, fill=fill, width=width, joint="curve")


def _subject_art(draw, box, subject, ink, light, accent, rng):
    x, y, w, h = box
    if w < 12 or h < 12:
        return

    def rect(l, t, r, b):
        return (x + l * w, y + t * h, x + r * w, y + b * h)

    def oval(l, t, r, b, fill):
        draw.ellipse(rect(l, t, r, b), fill=fill)

    def poly(points, fill):
        _shape(draw, box, points, fill, polygon=True)

    def line(points, fill, weight=.024):
        _shape(draw, box, points, fill, width=max(2, int(min(w, h) * weight)))

    if subject in {"drink", "bottle", "pack"}:
        oval(.16, .72, .87, .9, accent)
        if subject == "bottle":
            draw.rounded_rectangle(rect(.38, .27, .65, .75), radius=min(w, h) * .06, fill=ink)
            draw.rectangle(rect(.44, .15, .59, .33), fill=ink)
            draw.rectangle(rect(.414, .48, .614, .60), fill=light)
        elif subject == "drink":
            poly(((.28, .26), (.67, .26), (.60, .76), (.36, .76)), ink)
            poly(((.33, .43), (.63, .43), (.58, .71), (.38, .71)), light)
            line(((.46, .46), (.56, .16), (.74, .12)), accent)
            oval(.62, .31, .83, .52, accent)
        else:
            poly(((.26, .32), (.62, .24), (.76, .36), (.71, .72), (.33, .78)), ink)
            poly(((.27, .33), (.64, .29), (.61, .68), (.33, .74)), accent)
            draw.rectangle(rect(.36, .43, .56, .58), fill=light)
    elif subject == "motion":
        angle = rng.uniform(-.13, .1)
        step = rng.uniform(.13, .28)
        for start in (.14, .28, .42):
            line(((.09, start + .14), (.39, start)), accent, .023)
        oval(.51 + angle, .13, .68 + angle, .34, ink)
        line(((.58 + angle, .35), (.49, .55), (.32, .81), (.17, .81)), ink, .064)
        line(((.49, .55), (.56 + step, .64), (.63 + step, .87)), ink, .064)
        line(((.56 + angle, .37), (.72, .43), (.86, .29)), ink, .042)
        line(((.54, .39), (.33, .52), (.20, .48)), ink, .043)
    elif subject == "person":
        shift = rng.choice((-.05, 0, .06))
        oval(.21, .09, .83, .91, accent)
        oval(.39 + shift, .19, .61 + shift, .48, ink)
        poly(((.16, .92), (.27, .63), (.44 + shift, .50), (.41, .41), (.58, .41),
              (.62 + shift, .53), (.77, .62), (.88, .92)), ink)
        line(((.29, .87), (.36, .69), (.46, .63)), light, .014)
    elif subject == "building":
        oval(.54, .08, .87, .41, accent)
        for i in range(5):
            left = .12 + i * .151
            top = rng.uniform(.24, .57)
            draw.rectangle(rect(left, top, left + .12, .83), fill=ink)
            for floor in range(3):
                position = top + .08 + floor * .06
                if position < .79:
                    draw.rectangle(rect(left + .032, position, left + .086, position + .018), fill=light)
        line(((.08, .85), (.91, .85)), ink, .013)
    elif subject in {"chart", "device"}:
        draw.rounded_rectangle(rect(.13, .17, .87, .84), radius=min(w, h) * .045, fill=ink)
        line(((.20, .29), (.80, .29)), light, .012)
        for i in range(5):
            left = .22 + i * .116
            top = rng.uniform(.38, .65)
            draw.rounded_rectangle(rect(left, top, left + .073, .73), radius=min(w, h) * .015, fill=accent if i % 2 else light)
        if subject == "device":
            line(((.38, .91), (.62, .91)), ink)
    elif subject == "map":
        poly(((.10, .27), (.24, .18), (.38, .27), (.64, .14), (.87, .27), (.90, .61),
              (.66, .84), (.38, .77), (.17, .87)), accent)
        line(((.24, .72), (.41, .54), (.37, .38), (.64, .34), (.73, .57)), light, .045)
        for cx, cy in ((.24, .72), (.37, .38), (.73, .57)):
            oval(cx - .038, cy - .038, cx + .038, cy + .038, ink)
    elif subject == "mark":
        turn = rng.uniform(0, math.pi)
        points = tuple((.5 + .35 * math.cos(turn + i * math.tau / 8),
                        .5 + .35 * math.sin(turn + i * math.tau / 8)) for i in range(8))
        poly(points, ink)
        oval(.31, .31, .69, .69, accent)
        poly(((.5, .25), (.74, .5), (.5, .75), (.26, .5)), light)
        oval(.43, .43, .57, .57, ink)
    elif subject == "calligraphy":
        oval(.27, .13, .77, .72, accent)
        for left in (.25, .48, .73):
            shift = rng.uniform(-.05, .07)
            line(((left - .07, .27 + shift), (left + .075, .34), (left - .10, .56),
                  (left + .064, .57 + shift), (left + .02, .77)), ink, rng.uniform(.037, .069))
        draw.rectangle(rect(.71, .76, .82, .87), fill="#b15952")
    elif subject == "ornament":
        turn = rng.uniform(0, math.tau)
        for i in range(8):
            angle = turn + i * math.tau / 8
            cx, cy = .5 + .21 * math.cos(angle), .5 + .24 * math.sin(angle)
            oval(cx - .12, cy - .14, cx + .12, cy + .14, ink)
            oval(cx - .07, cy - .08, cx + .07, cy + .08, accent)
        oval(.43, .41, .57, .59, light)
    elif subject == "arcade":
        draw.rounded_rectangle(rect(.25, .12, .75, .91), radius=min(w, h) * .055, fill=ink)
        draw.rounded_rectangle(rect(.30, .20, .70, .65), radius=min(w, h) * .034, fill=accent)
        for i in range(8):
            cx, cy = rng.uniform(.335, .665), rng.uniform(.25, .60)
            oval(cx - .023, cy - .021, cx + .023, cy + .021, light)
        line(((.34, .75), (.66, .75)), light, .045)
    elif subject == "animal":
        oval(.16, .09, .84, .91, accent)
        oval(.24, .27, .48, .69, ink)
        oval(.53, .27, .77, .69, ink)
        oval(.30, .25, .70, .77, light)
        for cx in (.42, .58):
            oval(cx - .024, .44, cx + .024, .50, ink)
        oval(.447, .55, .553, .63, ink)
    else:
        oval(.62, .10, .86, .34, accent)
        poly(((.09, .79), (.36, .28), (.61, .64), (.76, .43), (.92, .79)), ink)
        poly(((.09, .81), (.34, .64), (.64, .55), (.91, .81)), accent)
        line(((.30, .44), (.36, .35), (.43, .46)), light, .019)


def _regions(title: str, category: str, source_id: int) -> list[dict]:
    def region(kind, *box):
        return {"kind": kind, "box": box}

    for words, columns, rows in [
        (("十二", "12格"), 3, 4), (("九宫格", "九格"), 3, 3),
        (("六格", "六宫格", "六拼", "分镜"), 2, 3), (("四格", "四拼", "四宫格"), 2, 2),
        (("三格", "三拼", "三联"), 3, 1),
    ]:
        if any(word in title for word in words):
            return [region("hero", 1 + i * (12 // columns), 2 + j * (9 // rows), 12 // columns, 9 // rows)
                    for j in range(rows) for i in range(columns)] + [region("text", 1, 11, 12, 2)]
    if "分栏" in title or "双" in title or "50/50" in title:
        return [region("hero", 1, 2, 6, 9), region("support", 7, 2, 6, 9), region("text", 1, 11, 12, 2)]
    if category in {"文档与出版物", "图表与信息可视化", "UI 与界面"}:
        return [region("text", 1, 1, 12, 2), region("hero", 1, 3, 8, 6),
                region("text", 9, 3, 4, 6), region("support", 1, 9, 12, 4)]
    if "海报" in title or category == "海报与排版":
        if source_id % 2:
            return [region("text", 1, 2, 4, 9), region("hero", 5, 2, 8, 9), region("accent", 1, 11, 12, 2)]
        return [region("text", 1, 1, 12, 3), region("hero", 1, 4, 12, 7), region("accent", 1, 11, 12, 2)]
    return [region("hero", 1, 2, 12, 9), region("text", 1, 11, 8, 2), region("accent", 10, 11, 3, 2)]


def render_case(reference: dict, template: dict | None) -> Image.Image:
    title, category, source_id = (reference[key] for key in ("title", "category", "source_id"))
    rng = Random(f"{source_id}:{title}")
    subject = _subject(title, category)
    palette = SUBJECT_PALETTE.get(subject, rng.choice(("blue", "rose", "mint", "violet")))
    for words, value in [(("黑白", "单色"), "ink"), (("落日", "黄昏", "红光"), "dusk"), (("青花", "蓝调"), "blue")]:
        if any(word in title for word in words):
            palette = value
            break
    if template:
        palette = template["palette"]
    paper, ink, light, accent = PALETTES.get(palette, PALETTES["steel"])
    image = Image.new("RGB", SIZE, paper)
    draw = ImageDraw.Draw(image)
    margin = 112
    draw.rounded_rectangle((69, 69, 1211, 1531), radius=45, outline=accent, width=3)
    draw.text((margin, 109), "ALCHEMY  /  LAYOUT STUDY", fill=ink, font=ImageFont.load_default(size=26))
    draw.text((1168, 109), f"{source_id:03}", anchor="ra", fill=ink, font=ImageFont.load_default(size=26))
    draw.line((margin, 156, 1168, 156), fill=accent, width=3)
    for region in template["regions"] if template else _regions(title, category, source_id):
        column, row, width, height = region["box"]
        x, y = margin + (column - 1) * 88, 187 + (row - 1) * 96
        w, h = width * 88 - 12, height * 96 - 12
        kind = region["kind"]
        box = (x, y, x + w, y + h)
        draw.rounded_rectangle(box, radius=16, fill=ink if kind == "accent" else light)
        if kind in {"hero", "support"}:
            _subject_art(draw, (x + 15, y + 15, w - 30, h - 30), subject, ink, paper, accent, rng)
        else:
            for index, length in enumerate((.72, .50, .61)):
                line_y = y + h * (.33 + index * .15)
                draw.rounded_rectangle((x + w * .13, line_y, x + w * length, line_y + min(h * .062, 14)),
                                       radius=3, fill=paper if kind == "accent" else accent)
    draw.line((margin, 1400, 1168, 1400), fill=accent, width=3)
    for index, color in enumerate((ink, accent, light)):
        x = margin + index * 57
        draw.rounded_rectangle((x, 1435, x + 42, 1477), radius=10, fill=color)
    return image

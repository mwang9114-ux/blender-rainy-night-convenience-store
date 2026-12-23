"""
Generates realistic high-resolution 2D textures using Pillow + Noto CJK fonts:
- Main horizontal backlit convenience store fascia sign (readable Chinese/English)
- Vertical side-projecting blade sign
- 6 period-accurate neighborhood & convenience store wall posters/flyers with
  fading, yellowed laminate aging, creases, rain-drip grime, and torn-edge alpha
- Behind-counter interior menu board
- Convenience store merchandise product label atlas
"""

import math
import os
import random
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


FONT_SANS_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_SERIF_REG = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"
FONT_WQY = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
FONT_DEJAVU_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _load_font(path: str, size: int, index: int = 2) -> ImageFont.FreeTypeFont:
    """Load CJK TTC font (index 2 is SC in Noto CJK TTCs; gracefully falls back)."""
    for candidate, idx in [
        (path, index),
        (path, 0),
        (FONT_SANS_BOLD, 2),
        (FONT_WQY, 0),
        (FONT_DEJAVU_BOLD, 0),
    ]:
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(candidate, size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def _add_paper_and_aging(
    img: Image.Image,
    seed: int,
    fade: float = 0.22,
    yellowing: float = 0.14,
    drip_strength: float = 0.28,
    tear_corners: Tuple[str, ...] = (),
) -> Image.Image:
    """
    Apply physically grounded paper fiber grain, UV sun-fading, yellowed laminate
    haze, rain-drip staining from top edge, crease lines, and realistic irregular
    torn corners/edges in the alpha channel.
    """
    rng = np.random.default_rng(seed)
    rgba = img.convert("RGBA")
    arr = np.array(rgba, dtype=np.float32) / 255.0
    h, w, _ = arr.shape

    # 1. Paper/laminate fine grain
    grain = rng.normal(0.0, 0.022, size=(h, w, 1)).astype(np.float32)
    arr[:, :, :3] = np.clip(arr[:, :, :3] + grain, 0.0, 1.0)

    # 2. Sun-fading (desaturate slightly & lift shadows toward dusty paper)
    luma = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2])[:, :, None]
    arr[:, :, :3] = arr[:, :, :3] * (1.0 - fade * 0.55) + luma * (fade * 0.35) + 0.07 * fade

    # 3. Yellowed laminate / UV oxidation (stronger near edges)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / max(1, w - 1)
    ny = yy / max(1, h - 1)
    edge_dist = np.minimum(np.minimum(nx, 1.0 - nx), np.minimum(ny, 1.0 - ny))
    edge_mask = np.clip(1.0 - edge_dist * 4.5, 0.0, 1.0)
    yellow_tint = np.array([0.86, 0.78, 0.54], dtype=np.float32)[None, None, :]
    y_amt = (yellowing * (0.45 + 0.85 * edge_mask))[:, :, None]
    arr[:, :, :3] = arr[:, :, :3] * (1.0 - y_amt) + yellow_tint * y_amt

    # 4. Vertical rain-drip grime streaks descending from top edge
    col_noise = rng.uniform(0.0, 1.0, size=(w,)).astype(np.float32)
    # Smooth along x slightly
    kernel = np.array([0.15, 0.2, 0.3, 0.2, 0.15], dtype=np.float32)
    col_noise = np.convolve(col_noise, kernel, mode="same")
    drip_len = 0.15 + 0.55 * (col_noise ** 2.2)
    drip_profile = np.clip(1.0 - ny / (drip_len[None, :] + 1e-4), 0.0, 1.0) ** 1.6
    # Bottom splash-back grime too
    bottom_grime = np.clip((ny - 0.78) / 0.22, 0.0, 1.0) ** 1.8 * 0.35
    grime = np.clip(drip_profile * drip_strength + bottom_grime, 0.0, 0.65)[:, :, None]
    grime_color = np.array([0.14, 0.13, 0.11], dtype=np.float32)[None, None, :]
    arr[:, :, :3] = arr[:, :, :3] * (1.0 - grime) + grime_color * grime

    # 5. Subtle diagonal/horizontal fold crease
    py_rand = random.Random(seed + 7)
    for _ in range(2):
        cy = py_rand.uniform(0.25, 0.75)
        slope = py_rand.uniform(-0.08, 0.08)
        dist = np.abs(ny - (cy + slope * (nx - 0.5)))
        crease = np.exp(-((dist / 0.0055) ** 2)) * 0.12
        arr[:, :, :3] = np.clip(arr[:, :, :3] + crease[:, :, None] * 0.55, 0.0, 1.0)

    # 6. Irregular torn corners/edges in alpha channel (hard paper tear)
    alpha = arr[:, :, 3].copy()
    # Micro jagged edge wear
    edge_jagged = rng.normal(0.0, 0.004, size=(h, w)).astype(np.float32)
    # Smooth raggedness
    coarse = Image.fromarray(
        np.clip(rng.uniform(0, 255, size=(max(8, h // 24), max(8, w // 24))), 0, 255).astype(np.uint8)
    ).resize((w, h), Image.Resampling.BILINEAR)
    coarse_f = (np.array(coarse, dtype=np.float32) / 255.0 - 0.5) * 0.12

    for corner in tear_corners:
        if corner == "br":
            d = (1.0 - nx) * 0.95 + (1.0 - ny) * 0.85 + coarse_f
            alpha[d < 0.26] = 0.0
            # Exposed white paper tear rim
            rim = (d >= 0.26) & (d < 0.285)
            arr[rim, :3] = np.clip(arr[rim, :3] * 0.35 + 0.58, 0.0, 1.0)
        elif corner == "tl":
            d = nx * 0.9 + ny * 0.9 + coarse_f
            alpha[d < 0.22] = 0.0
            rim = (d >= 0.22) & (d < 0.242)
            arr[rim, :3] = np.clip(arr[rim, :3] * 0.35 + 0.58, 0.0, 1.0)
        elif corner == "bl":
            d = nx * 0.95 + (1.0 - ny) * 0.85 + coarse_f
            alpha[d < 0.23] = 0.0
            rim = (d >= 0.23) & (d < 0.252)
            arr[rim, :3] = np.clip(arr[rim, :3] * 0.35 + 0.58, 0.0, 1.0)
        elif corner == "tr":
            d = (1.0 - nx) * 0.85 + ny * 0.95 + coarse_f
            alpha[d < 0.21] = 0.0
            rim = (d >= 0.21) & (d < 0.232)
            arr[rim, :3] = np.clip(arr[rim, :3] * 0.35 + 0.58, 0.0, 1.0)

    # Slight edge fray
    alpha[(edge_dist + edge_jagged) < 0.004] = 0.0
    arr[:, :, 3] = alpha

    out = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGBA")
    return out


def generate_main_fascia_sign(out_path: str) -> str:
    """Generate 2048x448 backlit convenience store fascia lightbox texture."""
    w, h = 2048, 448
    img = Image.new("RGB", (w, h), (236, 232, 220))
    draw = ImageDraw.Draw(img)

    # Classic 2000s urban konbini horizontal stripes (deep teal, warm orange, crimson accent)
    draw.rectangle([0, 0, w, 66], fill=(18, 92, 86))          # Deep teal top band
    draw.rectangle([0, 66, w, 92], fill=(214, 108, 28))       # Warm amber stripe
    draw.rectangle([0, h - 62, w, h], fill=(18, 92, 86))      # Bottom teal band
    draw.rectangle([0, h - 78, w, h - 62], fill=(178, 48, 38))# Red accent hairline

    # Left badge "24H"
    draw.rounded_rectangle([64, 118, 340, 336], radius=24, fill=(196, 52, 36))
    f_24h = _load_font(FONT_SANS_BOLD, 128)
    f_sub24 = _load_font(FONT_SANS_BOLD, 38)
    draw.text((88, 134), "24H", fill=(246, 242, 232), font=f_24h)
    draw.text((104, 274), "全天营业", fill=(250, 220, 145), font=f_sub24)

    # Main store name
    f_main = _load_font(FONT_SANS_BOLD, 138)
    f_en = _load_font(FONT_SANS_BOLD, 44)
    f_tags = _load_font(FONT_SANS_BOLD, 40)

    draw.text((405, 110), "晚风便利店", fill=(20, 48, 52), font=f_main)
    draw.text((412, 278), "NIGHT BREEZE 24H CONVENIENCE STORE", fill=(165, 76, 24), font=f_en)

    # Right service tags
    draw.rectangle([1460, 125, 1466, 330], fill=(175, 165, 148))
    draw.text((1505, 126), "热饮 · 关东煮 · 便当", fill=(26, 78, 74), font=f_tags)
    draw.text((1505, 198), "烟酒 · 乳品 · 日用百货", fill=(48, 56, 60), font=f_tags)
    draw.text((1505, 270), "现磨咖啡  |  免费热水", fill=(176, 56, 36), font=f_tags)

    # Acrylic panel vertical joints (every ~512px)
    for x in (512, 1024, 1536):
        draw.rectangle([x - 3, 0, x + 3, h], fill=(72, 74, 70))

    # Realistic lightbox unevenness (internal fluorescent tube falloff + 1 dim aging tube + rain streaks)
    arr = np.array(img, dtype=np.float32) / 255.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / w
    ny = yy / h

    # Internal tube brightness variation along X (slight dim dip around nx=0.68 aging tube)
    tube_lum = 0.92 + 0.08 * np.sin(nx * math.pi * 8.0) ** 2
    aging_dip = 1.0 - 0.38 * np.exp(-(((nx - 0.69) / 0.075) ** 2))
    # Subtle darker top & bottom bezel shadow
    bezel = 0.80 + 0.20 * np.sin(ny * math.pi)
    arr *= (tube_lum * aging_dip * bezel)[:, :, None]

    # Top rain-drip grime & UV yellowing
    rng = np.random.default_rng(42)
    col_n = rng.uniform(0, 1, size=(w,)).astype(np.float32)
    col_n = np.convolve(col_n, np.ones(9, dtype=np.float32) / 9.0, mode="same")
    drip = np.clip(1.0 - ny / (0.12 + 0.35 * col_n[None, :] ** 2), 0.0, 1.0) * 0.24
    arr = arr * (1.0 - drip[:, :, None]) + np.array([0.12, 0.11, 0.10], dtype=np.float32) * drip[:, :, None]

    # Subtle warm aging tint
    arr[:, :, 0] *= 1.01
    arr[:, :, 2] *= 0.94

    out = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB")
    out.save(out_path)
    return out_path


def generate_blade_sign(out_path: str) -> str:
    """Generate 512x1536 vertical side-projecting lightbox sign."""
    w, h = 512, 1536
    img = Image.new("RGB", (w, h), (235, 229, 214))
    draw = ImageDraw.Draw(img)

    # Outer teal frame + top red cap
    draw.rectangle([0, 0, w, 240], fill=(192, 50, 36))
    draw.rectangle([0, 240, w, 268], fill=(216, 118, 32))
    draw.rectangle([0, h - 180, w, h], fill=(18, 92, 86))
    draw.rectangle([0, 0, 22, h], fill=(26, 74, 70))
    draw.rectangle([w - 22, 0, w, h], fill=(26, 74, 70))

    f_top = _load_font(FONT_SANS_BOLD, 128)
    f_vert = _load_font(FONT_SANS_BOLD, 162)
    f_bot = _load_font(FONT_SANS_BOLD, 62)

    draw.text((88, 52), "24H", fill=(248, 244, 232), font=f_top)

    chars = ["晚", "风", "便", "利", "店"]
    y_cursor = 305
    for ch in chars:
        draw.text((175, y_cursor), ch, fill=(18, 46, 50), font=f_vert)
        y_cursor += 205

    draw.text((70, h - 140), "热饮 · 烟酒", fill=(246, 228, 178), font=f_bot)

    # Aging & rust stains near frame edges
    arr = np.array(img, dtype=np.float32) / 255.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / w
    ny = yy / h
    edge = np.minimum(nx, 1.0 - nx)
    rust = np.clip(1.0 - edge * 7.5, 0.0, 1.0) * 0.25
    rust_col = np.array([0.24, 0.14, 0.09], dtype=np.float32)[None, None, :]
    arr = arr * (1.0 - rust[:, :, None]) + rust_col * rust[:, :, None]
    # Vertical tube dim spot near bottom
    tube = 0.85 + 0.15 * np.sin(ny * math.pi)
    arr *= tube[:, :, None]

    Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB").save(out_path)
    return out_path


def generate_posters(out_dir: str) -> Dict[str, str]:
    """Generate 6 distinct aged, readable Chinese street/store posters with alpha tears."""
    paths: Dict[str, str] = {}

    # Poster 1: Winter Oden Promo (store promo, laminated gloss, yellowed)
    p1 = Image.new("RGBA", (768, 1024), (234, 218, 186, 255))
    d = ImageDraw.Draw(p1)
    d.rectangle([0, 0, 768, 210], fill=(166, 44, 32, 255))
    d.rectangle([28, 236, 740, 990], outline=(156, 46, 34, 255), width=8)
    d.text((84, 38), "冬夜暖心 · 热食上新", fill=(250, 238, 206, 255), font=_load_font(FONT_SANS_BOLD, 66))
    d.text((120, 128), "现煮关东煮  暖胃一整晚", fill=(246, 206, 118, 255), font=_load_font(FONT_SANS_BOLD, 46))
    # Stylized oden bowl graphic
    d.ellipse([160, 310, 608, 660], fill=(74, 42, 32, 255), outline=(42, 26, 20, 255), width=10)
    d.ellipse([194, 344, 574, 626], fill=(176, 120, 56, 255))
    d.ellipse([235, 395, 345, 495], fill=(232, 218, 184, 255))  # daikon
    d.ellipse([365, 380, 480, 488], fill=(208, 168, 112, 255))  # fishcake
    d.rounded_rectangle([290, 480, 510, 560], radius=20, fill=(142, 88, 52, 255))
    d.text((92, 695), "第二份半价", fill=(178, 38, 28, 255), font=_load_font(FONT_SANS_BOLD, 118))
    d.text((88, 845), "白萝卜 / 鱼豆腐 / 福袋 / 甜不辣", fill=(48, 38, 32, 255), font=_load_font(FONT_SERIF_REG, 42))
    d.text((130, 916), "晚风便利店 · 24小时热汤供应", fill=(94, 72, 54, 255), font=_load_font(FONT_SANS_BOLD, 36))
    p1 = _add_paper_and_aging(p1, seed=101, fade=0.20, yellowing=0.16, drip_strength=0.26, tear_corners=("br",))
    paths["poster_01_oden"] = os.path.join(out_dir, "poster_01_oden.png")
    p1.save(paths["poster_01_oden"])

    # Poster 2: Late-night Hot Coffee Promo
    p2 = Image.new("RGBA", (768, 1024), (42, 32, 28, 255))
    d = ImageDraw.Draw(p2)
    d.rectangle([24, 24, 744, 1000], outline=(206, 168, 112, 255), width=6)
    d.text((96, 68), "深夜现磨热咖啡", fill=(238, 214, 174, 255), font=_load_font(FONT_SERIF_REG, 82))
    d.text((112, 182), "LATE NIGHT FRESH COFFEE", fill=(184, 146, 98, 255), font=_load_font(FONT_SANS_BOLD, 38))
    # Coffee cup illustration
    d.polygon([(250, 320), (518, 320), (476, 650), (292, 650)], fill=(224, 214, 198, 255))
    d.rectangle([232, 290, 536, 330], fill=(56, 46, 40, 255))
    d.rectangle([272, 430, 496, 540], fill=(142, 86, 44, 255))
    d.text((130, 688), "夜间特惠  ¥8 / 杯", fill=(236, 168, 72, 255), font=_load_font(FONT_SANS_BOLD, 76))
    d.text((104, 804), "美式 / 拿铁 / 热可可  免费加奶", fill=(214, 202, 184, 255), font=_load_font(FONT_SANS_BOLD, 38))
    d.text((146, 886), "营业时间 22:00 - 次日 06:00", fill=(172, 156, 134, 255), font=_load_font(FONT_SERIF_REG, 36))
    p2 = _add_paper_and_aging(p2, seed=202, fade=0.26, yellowing=0.12, drip_strength=0.30, tear_corners=("tl",))
    paths["poster_02_coffee"] = os.path.join(out_dir, "poster_02_coffee.png")
    p2.save(paths["poster_02_coffee"])

    # Poster 3: Old Neighborhood Apartment Rental Flyer (faded yellow/pink paper)
    p3 = Image.new("RGBA", (640, 820), (236, 218, 164, 255))
    d = ImageDraw.Draw(p3)
    d.rectangle([18, 18, 622, 802], outline=(168, 36, 32, 255), width=8)
    d.rectangle([18, 18, 622, 168], fill=(168, 36, 32, 255))
    d.text((92, 46), "房 东 直 租", fill=(248, 236, 196, 255), font=_load_font(FONT_SANS_BOLD, 88))
    d.text((66, 206), "本小区步梯三楼 两室一厅", fill=(28, 26, 24, 255), font=_load_font(FONT_SERIF_REG, 46))
    d.text((66, 286), "南北通透 家具家电齐全", fill=(40, 36, 32, 255), font=_load_font(FONT_SERIF_REG, 44))
    d.text((66, 366), "近公交站 便利店楼上", fill=(40, 36, 32, 255), font=_load_font(FONT_SERIF_REG, 44))
    d.text((66, 450), "押一付三  非诚勿扰", fill=(168, 36, 32, 255), font=_load_font(FONT_SANS_BOLD, 54))
    d.line([(50, 555), (590, 555)], fill=(80, 70, 60, 255), width=4)
    d.text((54, 588), "电话: 138-0921-6042", fill=(22, 22, 22, 255), font=_load_font(FONT_SANS_BOLD, 52))
    d.text((180, 678), "李阿姨 (看房随时)", fill=(56, 48, 42, 255), font=_load_font(FONT_SERIF_REG, 42))
    p3 = _add_paper_and_aging(p3, seed=303, fade=0.32, yellowing=0.22, drip_strength=0.34, tear_corners=("bl", "tr"))
    paths["poster_03_rent"] = os.path.join(out_dir, "poster_03_rent.png")
    p3.save(paths["poster_03_rent"])

    # Poster 4: 24H Locksmith Small Sticker/Flyer (sun-bleached blue ink)
    p4 = Image.new("RGBA", (600, 760), (228, 232, 235, 255))
    d = ImageDraw.Draw(p4)
    d.rectangle([0, 0, 600, 155], fill=(28, 72, 134, 255))
    d.text((66, 34), "专 业 开 锁", fill=(242, 244, 246, 255), font=_load_font(FONT_SANS_BOLD, 86))
    d.text((48, 195), "防盗门 / 汽车锁 / 保险柜", fill=(28, 62, 114, 255), font=_load_font(FONT_SANS_BOLD, 44))
    d.text((48, 278), "更换超C级防盗锁芯", fill=(176, 38, 34, 255), font=_load_font(FONT_SANS_BOLD, 54))
    d.text((48, 372), "公安备案 · 24小时快速上门", fill=(36, 40, 44, 255), font=_load_font(FONT_SERIF_REG, 42))
    d.rectangle([38, 470, 562, 620], fill=(28, 72, 134, 255))
    d.text((72, 502), "8824-7190", fill=(246, 232, 138, 255), font=_load_font(FONT_SANS_BOLD, 84))
    d.text((88, 658), "老街区服务十五年 信誉保证", fill=(54, 62, 70, 255), font=_load_font(FONT_SERIF_REG, 34))
    p4 = _add_paper_and_aging(p4, seed=404, fade=0.35, yellowing=0.18, drip_strength=0.32, tear_corners=("br",))
    paths["poster_04_locksmith"] = os.path.join(out_dir, "poster_04_locksmith.png")
    p4.save(paths["poster_04_locksmith"])

    # Poster 5: Night-Shift Cashier Hiring Notice
    p5 = Image.new("RGBA", (640, 860), (238, 232, 222, 255))
    d = ImageDraw.Draw(p5)
    d.rectangle([22, 22, 618, 838], outline=(182, 42, 34, 255), width=10)
    d.text((130, 58), "诚  聘", fill=(182, 42, 34, 255), font=_load_font(FONT_SANS_BOLD, 112))
    d.text((86, 210), "夜班收银理货员 2名", fill=(28, 28, 28, 255), font=_load_font(FONT_SANS_BOLD, 52))
    d.line([(60, 298), (580, 298)], fill=(182, 42, 34, 255), width=4)
    d.text((66, 338), "· 年龄 18-42 岁 身体健康", fill=(42, 42, 42, 255), font=_load_font(FONT_SERIF_REG, 40))
    d.text((66, 418), "· 班次 22:00 - 07:00", fill=(42, 42, 42, 255), font=_load_font(FONT_SERIF_REG, 40))
    d.text((66, 498), "· 薪资面议  包夜宵餐", fill=(42, 42, 42, 255), font=_load_font(FONT_SERIF_REG, 40))
    d.text((66, 578), "· 有意者请直接进店咨询", fill=(162, 42, 34, 255), font=_load_font(FONT_SANS_BOLD, 44))
    d.text((146, 710), "晚风便利店店长室", fill=(74, 70, 66, 255), font=_load_font(FONT_SERIF_REG, 40))
    p5 = _add_paper_and_aging(p5, seed=505, fade=0.24, yellowing=0.16, drip_strength=0.22, tear_corners=("tl",))
    paths["poster_05_hiring"] = os.path.join(out_dir, "poster_05_hiring.png")
    p5.save(paths["poster_05_hiring"])

    # Poster 6: Retro Neighborhood Dry Cleaner Ad (90s/2000s duotone)
    p6 = Image.new("RGBA", (720, 960), (226, 224, 206, 255))
    d = ImageDraw.Draw(p6)
    d.rectangle([0, 0, 720, 196], fill=(24, 98, 102, 255))
    d.rectangle([0, 196, 720, 222], fill=(192, 66, 42, 255))
    d.text((68, 48), "老街坊精洗干洗店", fill=(244, 240, 224, 255), font=_load_font(FONT_SANS_BOLD, 74))
    d.text((92, 266), "羽绒服精洗 · 羊绒大衣", fill=(24, 72, 76, 255), font=_load_font(FONT_SANS_BOLD, 52))
    d.text((92, 356), "皮衣上油 · 织补改裤脚", fill=(48, 48, 46, 255), font=_load_font(FONT_SERIF_REG, 50))
    d.rounded_rectangle([78, 474, 642, 636], radius=18, fill=(192, 66, 42, 255))
    d.text((112, 514), "换季优惠 满50减10", fill=(248, 240, 212, 255), font=_load_font(FONT_SANS_BOLD, 60))
    d.text((86, 704), "地址：便利店旁巷口左转 50 米", fill=(38, 42, 42, 255), font=_load_font(FONT_SERIF_REG, 40))
    d.text((130, 792), "营业时间 08:30 - 21:00", fill=(78, 76, 70, 255), font=_load_font(FONT_SANS_BOLD, 38))
    p6 = _add_paper_and_aging(p6, seed=606, fade=0.38, yellowing=0.25, drip_strength=0.38, tear_corners=("bl", "br"))
    paths["poster_06_laundry"] = os.path.join(out_dir, "poster_06_laundry.png")
    p6.save(paths["poster_06_laundry"])

    return paths


def generate_interior_menu_board(out_path: str) -> str:
    """Generate behind-counter convenience store menu board texture."""
    w, h = 1024, 384
    img = Image.new("RGB", (w, h), (34, 42, 44))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, 74], fill=(22, 92, 84))
    draw.text((34, 16), "热食点单区  HOT FOOD & COFFEE", fill=(244, 240, 224), font=_load_font(FONT_SANS_BOLD, 38))

    cols = [
        ("关东煮 ODEN", [("萝卜/海带", "¥3"), ("鱼丸/甜不辣", "¥4"), ("福袋/肥牛卷", "¥6")]),
        ("现磨咖啡 COFFEE", [("美式热咖啡", "¥8"), ("香浓拿铁", "¥10"), ("热巧克力", "¥9")]),
        ("蒸包热饮 STEAMED", [("鲜肉大包", "¥3.5"), ("豆沙/奶黄包", "¥3"), ("热豆浆/玉米", "¥5")]),
    ]
    f_h = _load_font(FONT_SANS_BOLD, 30)
    f_i = _load_font(FONT_SANS_BOLD, 26)
    for idx, (title, items) in enumerate(cols):
        x0 = 28 + idx * 332
        draw.text((x0, 96), title, fill=(238, 178, 84), font=f_h)
        draw.line([(x0, 140), (x0 + 295, 140)], fill=(96, 112, 108), width=2)
        for j, (name, price) in enumerate(items):
            y = 160 + j * 64
            draw.text((x0, y), name, fill=(232, 232, 226), font=f_i)
            draw.text((x0 + 225, y), price, fill=(244, 198, 112), font=f_i)

    img.save(out_path)
    return out_path


def generate_product_atlas(out_path: str) -> str:
    """Generate a 4x4 grid of realistic packaged merchandise labels for store shelves."""
    w, h = 1024, 1024
    img = Image.new("RGB", (w, h), (230, 230, 225))
    draw = ImageDraw.Draw(img)

    items = [
        ((38, 128, 62), (242, 242, 232), "绿茶", "GREEN TEA"),
        ((152, 82, 34), (245, 232, 196), "乌龙茶", "OOLONG"),
        ((186, 36, 34), (246, 244, 240), "冰可乐", "COLA"),
        ((34, 94, 158), (240, 246, 250), "矿泉水", "WATER"),
        ((212, 142, 32), (44, 30, 18), "柠檬C", "LEMON"),
        ((228, 226, 220), (36, 98, 166), "鲜牛奶", "MILK"),
        ((194, 48, 38), (248, 224, 118), "红烧面", "RAMEN"),
        ((216, 112, 34), (248, 244, 234), "薯片", "CHIPS"),
        ((46, 112, 92), (244, 238, 212), "苏打水", "SODA"),
        ((122, 46, 92), (245, 238, 242), "葡萄汁", "GRAPE"),
        ((58, 42, 34), (236, 206, 156), "冰拿铁", "LATTE"),
        ((198, 164, 52), (42, 34, 24), "饼干", "BISCUIT"),
        ((44, 72, 118), (240, 242, 246), "酸奶", "YOGURT"),
        ((172, 62, 42), (246, 238, 224), "牛肉干", "SNACK"),
        ((64, 134, 98), (244, 246, 240), "薄荷糖", "MINT"),
        ((196, 94, 46), (248, 240, 224), "饭团", "ONIGIRI"),
    ]
    f_cn = _load_font(FONT_SANS_BOLD, 44)
    f_en = _load_font(FONT_SANS_BOLD, 22)

    cell = 256
    for idx, (bg, fg, cn, en) in enumerate(items):
        r, c = divmod(idx, 4)
        x0, y0 = c * cell, r * cell
        draw.rectangle([x0, y0, x0 + cell, y0 + cell], fill=bg)
        draw.rectangle([x0 + 12, y0 + 24, x0 + cell - 12, y0 + 46], fill=fg)
        draw.rectangle([x0 + 12, y0 + cell - 46, x0 + cell - 12, y0 + cell - 24], fill=fg)
        draw.text((x0 + 46, y0 + 82), cn, fill=fg, font=f_cn)
        draw.text((x0 + 54, y0 + 150), en, fill=fg, font=f_en)

    img.save(out_path)
    return out_path


def generate_neighbor_shop_signs(out_dir: str) -> Dict[str, str]:
    """Generate realistic aged closed-shop fascia signs for adjacent block buildings."""
    out: Dict[str, str] = {}

    # 1. East Neighbor Shop 1: Hardware & Plumbing (老周五金水电 — closed at night)
    s1 = Image.new("RGB", (1280, 320), (36, 62, 104))
    d = ImageDraw.Draw(s1)
    d.rectangle([0, 0, 1280, 26], fill=(168, 52, 42))
    d.rectangle([0, 294, 1280, 320], fill=(168, 52, 42))
    d.text((64, 58), "老周五金建材 · 水电维修", fill=(230, 224, 206), font=_load_font(FONT_SANS_BOLD, 92))
    d.text((70, 186), "管件阀门 · 开关插座 · 电动工具 · 电话 8821-4093", fill=(198, 206, 214), font=_load_font(FONT_SANS_BOLD, 42))
    s1 = _add_paper_and_aging(s1, seed=701, fade=0.35, yellowing=0.14, drip_strength=0.40).convert("RGB")
    out["sign_neighbor_hardware"] = os.path.join(out_dir, "sign_neighbor_hardware.png")
    s1.save(out["sign_neighbor_hardware"])

    # 2. East Neighbor Shop 2: Community Pharmacy (康民大药房 — dim green pharmacy sign)
    s2 = Image.new("RGB", (1280, 320), (222, 228, 218))
    d = ImageDraw.Draw(s2)
    d.rectangle([0, 0, 1280, 48], fill=(28, 118, 72))
    d.rectangle([0, 272, 1280, 320], fill=(28, 118, 72))
    # Green pharmacy cross icon
    d.rectangle([92, 92, 152, 228], fill=(28, 126, 74))
    d.rectangle([54, 130, 190, 190], fill=(28, 126, 74))
    d.text((238, 68), "康民大药房", fill=(24, 96, 58), font=_load_font(FONT_SANS_BOLD, 104))
    d.text((244, 196), "医保定点 · 中西成药 · 营业 08:00-22:00", fill=(58, 72, 64), font=_load_font(FONT_SANS_BOLD, 38))
    s2 = _add_paper_and_aging(s2, seed=702, fade=0.28, yellowing=0.12, drip_strength=0.32).convert("RGB")
    out["sign_neighbor_pharmacy"] = os.path.join(out_dir, "sign_neighbor_pharmacy.png")
    s2.save(out["sign_neighbor_pharmacy"])

    # 3. North Neighbor Side-Street Shop: Neighborhood Barbershop & Noodles (老街理发)
    s3 = Image.new("RGB", (1280, 320), (142, 46, 42))
    d = ImageDraw.Draw(s3)
    d.rectangle([18, 18, 1262, 302], outline=(230, 206, 154), width=6)
    d.text((88, 56), "老街精剪理发 · 烫染护理", fill=(242, 232, 204), font=_load_font(FONT_SANS_BOLD, 88))
    d.text((94, 188), "洗剪吹 25元  |  十五年社区老店", fill=(236, 204, 140), font=_load_font(FONT_SERIF_REG, 44))
    s3 = _add_paper_and_aging(s3, seed=703, fade=0.38, yellowing=0.18, drip_strength=0.42).convert("RGB")
    out["sign_neighbor_barber"] = os.path.join(out_dir, "sign_neighbor_barber.png")
    s3.save(out["sign_neighbor_barber"])

    return out


def generate_all_textures(textures_dir: str) -> Dict[str, str]:
    """Generate all scene textures into textures_dir and return a path registry."""
    os.makedirs(textures_dir, exist_ok=True)
    registry: Dict[str, str] = {}
    registry["sign_fascia_main"] = generate_main_fascia_sign(
        os.path.join(textures_dir, "sign_fascia_main.png")
    )
    registry["sign_blade_vertical"] = generate_blade_sign(
        os.path.join(textures_dir, "sign_blade_vertical.png")
    )
    registry["interior_menu_board"] = generate_interior_menu_board(
        os.path.join(textures_dir, "interior_menu_board.png")
    )
    registry["product_labels_atlas"] = generate_product_atlas(
        os.path.join(textures_dir, "product_labels_atlas.png")
    )
    registry.update(generate_posters(textures_dir))
    registry.update(generate_neighbor_shop_signs(textures_dir))
    return registry


if __name__ == "__main__":
    out = generate_all_textures(os.path.join(os.path.dirname(__file__), "..", "textures"))
    print(f"Generated {len(out)} textures:")
    for k, v in out.items():
        print(f"  {k}: {v}")

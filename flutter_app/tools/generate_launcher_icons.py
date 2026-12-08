from PIL import Image, ImageDraw, ImageFont, ImageOps
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOGO = ROOT / 'assets' / 'logo' / 'default_logo.png'
RES_DIR = ROOT / 'android' / 'app' / 'src' / 'main' / 'res'

SIZES = {
    'mipmap-mdpi': 48,
    'mipmap-hdpi': 72,
    'mipmap-xhdpi': 96,
    'mipmap-xxhdpi': 144,
    'mipmap-xxxhdpi': 192,
}


def ensure_placeholder_logo(path: Path):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))
    from PIL import ImageDraw
    draw = ImageDraw.Draw(img)
    # Soft pink/purple gradient background.
    for y in range(1024):
        t = y / 1024
        r = int(255 - (255 - 254) * t)
        g = int(193 - (193 - 60) * t)
        b = int(229 - (229 - 114) * t)
        draw.line([(0, y), (1024, y)], fill=(r, g, b, 255))
    # Big letter N for placeholder.
    try:
        from PIL import ImageFont
        font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 520)
    except Exception:
        font = ImageFont.load_default()
    txt = 'N'
    bbox = draw.textbbox((0, 0), txt, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = (1024 - tw) / 2 - bbox[0]
    y = (1024 - th) / 2 - bbox[1]
    draw.text((x, y), txt, fill=(255, 255, 255, 255), font=font)
    img.save(path)


def resize_logo_to_android(source: Path, target: Path, size: int):
    img = Image.open(source).convert('RGBA')
    img = ImageOps.fit(img, (size, size), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    img.save(target)


def generate_default_icon():
    ensure_placeholder_logo(DEFAULT_LOGO)
    for folder, size in SIZES.items():
        folder_path = RES_DIR / folder
        folder_path.mkdir(parents=True, exist_ok=True)
        target = folder_path / 'ic_launcher.png'
        resize_logo_to_android(DEFAULT_LOGO, target, size)


def draw_app_icon(size: int, bg_color: tuple[int, int, int], app_kind: str) -> Image.Image:
    canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Rounded square background with soft Google-like gradient feel.
    bg = Image.new('RGBA', (size, size), bg_color + (255,))
    mask = Image.new('L', (size, size), 255)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle((0, 0, size, size), radius=max(26, size // 7), fill=0)
    bg.putalpha(mask)
    canvas = Image.alpha_composite(canvas, bg)

    white = (255, 255, 255, 255)
    dark = (25, 35, 60, 255)
    accent = (230, 240, 255, 255)

    if app_kind == 'music':
        # Music note icon: rounded square base with two white bars and note circle.
        draw.rounded_rectangle((size * 0.18, size * 0.24, size * 0.82, size * 0.78), radius=26, fill=(255, 255, 255, 245))
        draw.rounded_rectangle((size * 0.38, size * 0.26, size * 0.48, size * 0.74), radius=12, fill=bg_color + (255,))
        draw.rounded_rectangle((size * 0.56, size * 0.22, size * 0.66, size * 0.8), radius=12, fill=bg_color + (255,))
        draw.ellipse((size * 0.52, size * 0.18, size * 0.76, size * 0.42), fill=(255, 255, 255, 255))
        draw.ellipse((size * 0.34, size * 0.18, size * 0.58, size * 0.42), fill=(255, 255, 255, 255))
    elif app_kind == 'calculator':
        draw.rounded_rectangle((size * 0.2, size * 0.18, size * 0.8, size * 0.84), radius=28, fill=(255, 255, 255, 255))
        draw.rounded_rectangle((size * 0.3, size * 0.28, size * 0.7, size * 0.42), radius=16, fill=accent)
        for x, y in [(0.32, 0.52), (0.5, 0.52), (0.68, 0.52), (0.32, 0.64), (0.5, 0.64), (0.68, 0.64), (0.32, 0.76), (0.5, 0.76), (0.68, 0.76)]:
            draw.rounded_rectangle((size * x, size * y, size * (x + 0.12), size * (y + 0.1)), radius=8, fill=(255, 202, 92, 255))
        draw.text((size * 0.39, size * 0.48), '÷', fill=dark, font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', max(48, size // 8)))
    elif app_kind == 'camera':
        draw.rounded_rectangle((size * 0.18, size * 0.3, size * 0.82, size * 0.76), radius=30, fill=white)
        draw.ellipse((size * 0.26, size * 0.38, size * 0.74, size * 0.7), fill=(230, 238, 255, 255))
        draw.ellipse((size * 0.4, size * 0.46, size * 0.6, size * 0.66), fill=white)
        draw.rectangle((size * 0.14, size * 0.42, size * 0.26, size * 0.48), fill=white)
        draw.ellipse((size * 0.68, size * 0.22, size * 0.82, size * 0.36), fill=white)
    elif app_kind == 'chat':
        draw.rounded_rectangle((size * 0.18, size * 0.28, size * 0.82, size * 0.8), radius=28, fill=white)
        draw.polygon([(size * 0.18, size * 0.62), (size * 0.12, size * 0.72), (size * 0.3, size * 0.72)], fill=white)
        draw.text((size * 0.32, size * 0.38), 'Hi', fill=dark, font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', max(54, size // 10)))
    elif app_kind == 'maps':
        draw.ellipse((size * 0.18, size * 0.14, size * 0.82, size * 0.82), fill=white)
        draw.ellipse((size * 0.3, size * 0.26, size * 0.7, size * 0.66), fill=(220, 238, 255, 255))
        draw.polygon([(size * 0.5, size * 0.2), (size * 0.72, size * 0.72), (size * 0.5, size * 0.9), (size * 0.28, size * 0.72)], fill=white)
        draw.ellipse((size * 0.42, size * 0.42, size * 0.58, size * 0.58), fill=(18, 184, 166, 255))
    else:
        draw.text((size * 0.26, size * 0.24), app_kind[0].upper(), fill=white, font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', max(220, size // 2)))
    return canvas


def generate_variant(name: str, bg_color: tuple[int, int, int], app_kind: str):
    for folder, size in SIZES.items():
        folder_path = RES_DIR / folder
        folder_path.mkdir(parents=True, exist_ok=True)
        target = folder_path / f'ic_launcher_{name}.png'
        img = draw_app_icon(size, bg_color, app_kind)
        img.save(target)


if __name__ == '__main__':
    generate_default_icon()
    for name, value in {
        'music': (255, 79, 140, 'music'),
        'calculator': (34, 197, 94, 'calculator'),
        'camera': (245, 158, 11, 'camera'),
        'chat': (59, 130, 246, 'chat'),
        'maps': (20, 184, 166, 'maps'),
        'pulse': (124, 58, 237, 'pulse'),
        'wave': (6, 182, 212, 'wave'),
        'royal': (244, 185, 66, 'royal'),
        'aurora': (34, 197, 94, 'aurora'),
    }.items():
        generate_variant(name, value[:3], value[3])
    print('Launcher icons generated successfully.')

"""Dessine icon.ico (à relancer seulement pour changer l'icône)."""
from pathlib import Path

from PIL import Image, ImageDraw

S = 1024
im = Image.new("RGBA", (S, S))
d = ImageDraw.Draw(im)
d.rounded_rectangle((32, 32, S - 32, S - 32), 220, fill="#18181c")
back = Image.new("RGBA", (S, S))
ImageDraw.Draw(back).rounded_rectangle((300, 210, 720, 770), 60, fill="#8f8d1a")
im.alpha_composite(back.rotate(13, resample=Image.Resampling.BICUBIC, center=(S / 2, S / 2)))
d.rounded_rectangle((322, 252, 742, 812), 60, fill="#fffc00")  # une photo, une vidéo
d.polygon([(465, 415), (465, 650), (650, 532)], fill="#18181c")
im.save(Path(__file__).with_name("icon.ico"), sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

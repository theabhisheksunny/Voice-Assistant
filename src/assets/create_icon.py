"""Generate app icon and logo."""
from PIL import Image, ImageDraw
import os

def create_logo():
    size = 256
    img = Image.new("RGBA", (size, size), (0,0,0,0))
    d = ImageDraw.Draw(img)
    d.ellipse([10,10,246,246], fill=(26,26,46))
    d.ellipse([30,30,226,226], fill=(15,52,96))
    d.ellipse([55,55,201,201], fill=(22,33,62))
    d.ellipse([80,80,176,176], fill=(233,69,96))
    d.ellipse([95,95,161,161], fill=(255,100,120))
    d.ellipse([105,105,130,130], fill=(255,180,180,200))
    d.ellipse([110,110,120,120], fill=(255,255,255,180))
    # Sound waves
    for i in range(3):
        a = 200 - i*50
        d.arc([40-i*8, 128-35+i*10, 70-i*8, 128+35-i*10], 120, 240, fill=(0,212,170,a), width=3)
        d.arc([186+i*8, 128-35+i*10, 216+i*8, 128+35-i*10], -60, 60, fill=(0,212,170,a), width=3)

    out = os.path.dirname(os.path.abspath(__file__))
    img.save(os.path.join(out, "logo.png"))
    img.save(os.path.join(out, "icon.ico"), format="ICO",
             sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
    print("Icon generated.")

if __name__ == "__main__":
    create_logo()

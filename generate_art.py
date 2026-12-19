"""Draw original celestial badges for the public art edition."""
from colorsys import hsv_to_rgb
from math import cos, sin, tau
from pathlib import Path
from random import Random
from PIL import Image, ImageDraw
from portraits import KEYS


def badge(key, hero, index):
    rng = Random(key)
    hue = (index * .618 + .52) % 1

    def tint(offset, saturation, brightness):
        return tuple(round(c*255) for c in hsv_to_rgb((hue+offset)%1, saturation, brightness))

    def point(angle, radius):
        return 600 + radius*sin(angle), 600 - radius*cos(angle)

    image = Image.new("RGBA", (1200, 1200))
    draw = ImageDraw.Draw(image)
    gold, ivory = "#ffdb94", "#fffce6"
    dark = tint(.08, .74, .44)
    for radius in range(588, 0, -2):
        t = radius/588

        draw.ellipse((600-radius,)*2+(600+radius,)*2,
                     fill=tint(.15*t, .48+.28*t, .98-.49*t))
    for radius, width in [(576,9), (536,3), (406,4)]:
        draw.ellipse((600-radius,)*2+(600+radius,)*2, outline=gold, width=width)
    for i in range(96):
        a = tau*i/96
        draw.line([point(a,538),point(a,558 if i%4==0 else 546)],gold,4)
        x,y = point(rng.random()*tau, rng.uniform(210,520))
        r = rng.uniform(1,5)
        draw.ellipse((x-r,y-r,x+r,y+r),fill=ivory)
    for i in range(8):
        x,y = point(i*tau/8,465)
        r = 57 if i%2==0 else 30
        draw.polygon([(x+cos(j*tau/8)*(r if j%2==0 else r/4),
                       y+sin(j*tau/8)*(r if j%2==0 else r/4)) for j in range(8)], ivory)
    count = 4 + index % 6
    for i in range(count):
        a = i*tau/count
        spread = (.39 if hero else .27)*tau/count
        tip = point(a,395 if hero or i%2==0 else 315)
        left, right = (point(a+d,210+index%3*23) for d in (-spread,spread))
        base = point(a, 65)
        draw.polygon([tip,left,base],tint(-.04,.26,1))
        draw.polygon([tip,right,base],tint(.08,.76,.82))
        draw.line([tip,left,base,right,tip],ivory,9)
        draw.line([tip,base],gold,5)
    n = 6 if hero else 4
    edges = [point(tau*i/n,162 if hero or i%2==0 else 112) for i in range(n)]
    draw.polygon(edges,dark,outline=gold,width=12)
    draw.polygon([point(tau*i/8,96 if i%2==0 else 25) for i in range(8)],ivory)
    return image.resize((400,400),Image.Resampling.LANCZOS)


if __name__ == "__main__":
    target = Path(__file__).parent/"build"/"art"/"portraits"
    target.mkdir(parents=True,exist_ok=True)
    for index, ((kind, _), key) in enumerate(KEYS.items()):
        badge(key, kind=="角色", index).save(target/(key+".png"))

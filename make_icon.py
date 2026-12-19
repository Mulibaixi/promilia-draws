"""Build the original compass icon, Pillow is only needed for this script."""
from PIL import Image, ImageDraw
from math import sin, cos, pi

im = Image.new("RGBA",(1024,1024))
d = ImageDraw.Draw(im)
for y in range(1024):
    t = y/1024
    d.line((0,y,1024,y),fill=(int(34+22*t),int(91+119*t),int(180+47*t)))
mask = Image.new("L",im.size)
ImageDraw.Draw(mask).rounded_rectangle((8,8,1016,1016),240,fill=255)
im.putalpha(mask)
d.arc((190,190,834,834),-38,266,fill="#b5f5ff",width=39)
def star(x,y,r,color):
    points = []
    for i in range(8):
        a = i*pi/4
        length = r if i%2==0 else r*.34
        points.append((x+length*cos(a),y+length*sin(a)))
    d.polygon(points,color)
star(512,512,432,"white")
star(512,512,242,"#ffca60")
star(771,233,128,"#ffe498")
im.save("compass.ico",sizes=[(s,s) for s in [16,24,32,48,64,128,256]])
im.resize((64,64),Image.Resampling.LANCZOS).save("compass.png")

"""Plot host-request medians and the six paired differences (Pillow)."""
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent/"evidence"


def face(size,bold):
    for font in (("segoeuib.ttf","DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf","DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(font,size)
        except OSError:
            pass
    raise OSError("Install Segoe UI or DejaVu Sans")


def draw(data):
    ink,muted,grid="#162838","#475867","#dfe6eb"
    inverse="#b94626"
    im=Image.new("RGB",(1760,825),"white")
    g=ImageDraw.Draw(im)
    def text(x,y,s,size=29,color=ink,bold=False,anchor="lm"):
        g.text((x,y),s,font=face(size,bold),fill=color,anchor=anchor)
    text(58,62,"Recovering a late duration edit from two fuel states",45,bold=True)
    text(58,118,"Static curtain at frame 36   /   CPU host packet   /   6 processes × 6 trials per method",31,muted)
    text(58,197,"Median request time (ms)",34,bold=True)
    text(992,197,"Extra time for inversion (ms)",34,bold=True)
    for i,(color,label) in enumerate((("#14638e","First, 7.5 s"),("#7eacbf","Events retained, 5 s"))):
        x=(295,550)[i]
        g.rectangle((x,242,x+22,264),color)
        text(x+34,252,label,25)
    text(992,252,"First request vs. faster forward method in each process",23,muted)
    for i in range(6):
        x=300+110*i
        text(x,309,str(i),24,muted,anchor="mm")
        g.line((x,332,x,700),grid,2)
    for i,(m,label) in enumerate((("B","Binary search"),("F","Direct scan"),("I","Inverse walk"))):
        y=385+125*i
        text(58,y,label,28,ink,True)
        for z,task in enumerate(("first","cached")):
            yy=y-22+44*z
            v=data[task]["routes"][m]["total"]["median"]
            end=300+110*v
            g.rectangle((300,yy-15,end,yy+15),("#14638e","#7eacbf")[z])
            text(end+12,yy,f"{v:.3f}",25)
    for i in range(4):
        x=1095+i*165
        text(x,309,f"{i/10:.1f}",24,muted,anchor="mm")
        g.line((x,332,x,700),grid,2)
    vals=data["first"]["inverse_savings"]["BF"]["signed_saving_ms"]
    for i,v in enumerate(vals):
        y=360+i*62
        text(1025,y,str(i+1),27,muted)
        end=1095-1650*v
        g.line((1095,y,end,y),inverse,4)
        g.ellipse((end-9,y-9,end+9,y+9),fill=inverse)
        text(end+22,y,f"{-v:+.3f}",27,inverse,True)
    text(58,767,"The source is already in host memory. Disk loading, independent checks and GPU delivery are excluded.",28,muted)
    return im


if __name__=="__main__":
    draw(json.loads((HERE/"SCORE.json").read_bytes())).save(HERE/"cost.png")

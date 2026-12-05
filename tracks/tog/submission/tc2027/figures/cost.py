"""Pairwise signed latency differences, including negative observations."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import json
from statistics import median
import math

here=Path(__file__).resolve().parent
tasks=here.parents[2]/"tasks"
def read(k):
    return json.loads((tasks/k).read_bytes())

groups=[("Full replay", [v["saved_s"] for v in read("t171-shot-comparison/evidence/DELIVERY.json")["pairs"]]),
        ("Forward search",read("t172-matched-recovery/evidence/SCORE.json")["ordinary_minus_inverse_s"]["samples"])]
im=Image.new("RGB",(1200,672),"white")
d=ImageDraw.Draw(im)
def write(x,y,label,c="#1c303d",size=41,anchor="lm",bold=False):
    font=ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf",size)
    d.text((x,y),label,font=font,fill=c,anchor=anchor)
values=[k for _,v in groups for k in v]
a=min(-2,math.floor(min(values)))
b=max(8,math.ceil(max(values)))
def x(v):
    return round(351+(v-a)*753/(b-a))

write(8,40,"Paired time saved with backward lookup (s)",size=45,bold=True)
for k in sorted(set([a,b,*range(0,b,2)])):
    d.line((x(k),99,x(k),547),fill="#283c4d" if k==0 else "#ccd6db",width=4 if k==0 else 3)
    write(x(k),580,str(k),anchor="mm",size=40)
for j,(label,series) in enumerate(groups):
    y=119+229*j
    color=("#106c8b","#aa491e")[j]
    write(8,y+40,label,color,size=38,bold=True)
    write(8,y+92,f"{median(series):+.2f} s",size=40)
    for i,v in enumerate(series):
        u=y+i*48
        d.line((x(0),u,x(v),u),fill=color,width=7)
        d.ellipse((x(v)-12,u-12,x(v)+12,u+12),fill=color)
write(8,641,"Each dot is a pair. Labels give the median saving.",size=37)
im.save(here/"cost.png",dpi=(360,360))

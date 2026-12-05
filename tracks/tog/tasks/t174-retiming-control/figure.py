"""Draw the mask disagreement series and relative residuals for the three distances."""
from PIL import Image, ImageDraw, ImageFont
from compare_times import HERE,read,np

OUT=HERE/"evidence"
INK="#152939"
BLUE="#105b89"
OCHRE="#c04d22"
GRAY="#536373"
LINE="#d8e1e8"


def label(g,x,y,text,size=28,color=INK,anchor="lm",bold=False):
    names=("segoeuib.ttf","DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf","DejaVuSans.ttf")
    for name in names:
        try:
            font=ImageFont.truetype(name,size)
            break
        except OSError:
            pass
    else:
        raise OSError("Install Segoe UI or DejaVu Sans")
    g.text((x,y),text,anchor=anchor,fill=color,font=font)


def draw():
    with np.load(OUT/"matrices.npz") as f:
        material=f["mask_xor"]
    report=read(OUT/"SCORE.json")
    im=Image.new("RGB",(1720,800),"white")
    g=ImageDraw.Draw(im)
    label(g,52,58,"Can a different frame reproduce the retrospective edit?",42,bold=True)
    label(g,52,113,"1.6 s curtain burn   /   For every target time, independently choose any recorded frame of the forward switch.",27,GRAY)
    label(g,52,187,"Sites with different exhaustion status",32,bold=True)
    for x,c,title in ((130,OCHRE,"Same frame"),(405,BLUE,"Best recorded frame")):
        g.line((x,246,x+38,246),c,6)
        label(g,x+52,246,title,25,c)
    def X(i):
        return 135+830*i/132
    def Y(v):
        return 625-.88*v
    for v in range(0,351,50):
        label(g,115,Y(v),str(v),24,GRAY,"rm")
        g.line((135,Y(v),965,Y(v)),LINE,2)
    for frame in (36,60,84,108,132,156,168):
        label(g,X(frame-36),655,str(frame),23,GRAY,"mm")
    label(g,550,702,"Target frame",27,GRAY,"mm")
    for series,color in ((material.diagonal(),OCHRE),(material.min(axis=1),BLUE)):
        points=[(X(i),Y(int(v))) for i,v in enumerate(series)]
        g.line(points,color,4,joint="curve")
    label(g,1050,187,"Error remaining after the best picks",30,bold=True)
    label(g,1050,246,"As a share of the total error at equal times",24,GRAY)
    entries=[("count_gap","Exhausted count gap","36–168"),("mask_xor","Disagreeing sites","36–168"),
             ("rgb_sad","Displayed RGB error","142–168")]
    for i,(key,name,frames) in enumerate(entries):
        y=330+i*128
        val=report[key]["all"]["fraction_remaining"]
        label(g,1050,y,name,27,bold=True)
        label(g,1620,y,"Frames "+frames,23,GRAY,"rm")
        g.rectangle((1050,y+30,1485,y+64),"#e0e8ef")
        g.rectangle((1050,y+30,1050+435*val,y+64),BLUE)
        label(g,1620,y+47,f"{100*val:.1f}%",29,BLUE,"rm",True)
    label(g,52,761,"Each metric may choose different frames. The test covers recorded frames only and uses unweighted full-image RGB codes.",25,GRAY)
    im.save(OUT/"retiming.png")


if __name__=="__main__":
    draw()

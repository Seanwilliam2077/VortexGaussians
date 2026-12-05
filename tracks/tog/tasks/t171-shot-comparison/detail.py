"""Chinese detail reel with a fixed symmetric crop, then a separately marked error view."""
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import compare
from stills import palette

OUT = Path(sys.argv[1])
W,H = 1920,1080
fg, dim, mark = "#f4f4ef","#bdc9cb","#68e1ca"
xpos = [64,672,1280]

def text(d,x,y,value,size,color=fg,bold=False):
    f = ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc",size)
    d.text((x,y),value,font=f,anchor="lm",fill=color)

def board(heat):
    im=Image.new("RGB",(W,H),"#11191e")
    d=ImageDraw.Draw(im)
    text(d,64,58,"第 36 帧修改燃烧时长     10 秒 → 7.5 秒",44,bold=True)
    text(d,1200,58,"同机位  ·  中央裁切  ·  24 fps 原速",32,dim)
    d.line((64,107,1856,107),fill="#485459",width=2)
    labels=["A   从第 37 帧直接切换","B   修正过去，再续算",
            "差分   A 与 B 的色阶差" if heat else "C   从第一帧重算"]
    for j,lab in enumerate(labels):
        text(d,xpos[j],164,lab,37,mark if j==1 else fg,True)
    if heat:
        text(d,64,980,"右栏是诊断图，颜色表示 RGB 三通道中最大的绝对差。",29,dim)
        for j,col in enumerate(palette()):
            d.rectangle((1370+j*11,968,1381+j*11,994),fill=tuple(map(int,col)))
        text(d,1323,980,"0",26)
        text(d,1752,980,"≥32",26)
    else:
        text(d,64,980,"三栏均为原始合成画面中央 144 × 180 像素，等倍放大，无亮度调整。",29,dim)
    return im

def make():
    data=[compare.display(compare.load_frames(OUT/(k+".npz"))[..., :3].astype(float)) for k in compare.PANELS]
    diff=np.abs(data[0].astype(np.int16)-data[1]).max(axis=-1)
    hot=palette()[np.minimum(diff,32)]
    cmd=["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-video_size","1920x1080",
         "-framerate","24","-i","pipe:0","-c:v","libx264","-crf","10","-threads","4","-preset","fast",
         "-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
         "-colorspace","bt709","-color_primaries","bt709","-color_trc","iec61966-2-1",
         "-movflags","+faststart",str(OUT/"detail-zh.mp4")]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as enc:
        for section in range(2):
            template = board(section)
            for loop in range(6):
                for i in range(27):
                    im=template.copy()
                    d=ImageDraw.Draw(im)
                    for j,x in enumerate(xpos):
                        arr=hot if section==1 and j==2 else data[j]
                        center=Image.fromarray(arr[i,:,88:232,:])
                        im.paste(center.resize((576,720),Image.Resampling.NEAREST),(x,208))
                    text(d,64,1034,f"第 {142+i} 帧     ·     第 {loop+1} / 6 遍",26,mark)
                    d.rectangle((460,1031,1855,1035),fill="#405059")
                    d.rectangle((460,1031,460+round(1395*(i+1)/27),1035),fill=mark)
                    if section and i==26 and loop==0:
                        im.save(OUT/"detail-168.png")
                    enc.stdin.write(im.tobytes())
        enc.stdin.close()
        assert enc.wait()==0

if __name__=="__main__":
    make()

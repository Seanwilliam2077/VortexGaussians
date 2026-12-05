"""Paired wall-clock observations with zero-based bars and storage sensitivity."""
import json
from PIL import Image, ImageDraw
from detail import OUT, text, fg, dim, mark

v=json.loads((OUT/"DELIVERY.json").read_bytes())
pairs=v["pairs"]
im=Image.new("RGB",(1600,994),"#11191e")
d=ImageDraw.Draw(im)
text(d,60,62,"从修改请求到交付 27 帧视频",45,bold=True)
text(d,60,126,"单一窗帘镜头   /   两路均已预热   /   计时截止于本地 MP4 写盘",28,dim)
for x,color,lab in [(60,"#95afd0","从头重算"),(325,mark,"追溯编辑")]:
    d.rectangle((x,183,x+25,208),fill=color)
    text(d,x+40,196,lab,27,color,True)
text(d,1120,196,"省时",29,bold=True)
text(d,1330,196,"计入存档后",29,bold=True)
max_time=max(max(r["ordinary_s"],r["rebuilt_s"]) for r in pairs)
for i,r in enumerate(pairs):
    y=255+i*134
    d.line((60,y-19,1540,y-19),fill="#31424b",width=2)
    text(d,60,y+40,f"第 {i+1} 组",27,fg)
    text(d,184,y+40,"先追溯" if r["order"]=="RO" else "先重算",24,dim)
    for j,(key,c) in enumerate([("ordinary_s","#95afd0"),("rebuilt_s",mark)]):
        a=y+j*49
        end=330+round(556*r[key]/max_time)
        d.rectangle((330,a,end,a+28),fill=c)
        text(d,end+16,a+15,f"{r[key]:.2f} 秒",26,fg)
    for x,k in [(1120,"saved_s"),(1330,"storage_charged_s")]:
        text(d,x,y+40,f"{r[k]:+.2f} 秒",28,fg,True)
m=v["medians"]
d.line((60,792,1540,792),fill="#60747c",width=2)
text(d,60,849,f"配对省时中位数    {m['saved_s']:.2f} 秒   /   {m['saved_pct']:.1f}%",36,mark,True)
text(d,60,922,f"若另计约 {v['checkpoint_increment_estimate_s']:.2f} 秒采集和存档开销，省时中位数为 {m['storage_charged_s']:.2f} 秒。正值代表更快。",28,dim)
im.save(OUT/"timing-zh.png")

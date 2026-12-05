"""Two fixed duration edits at the authored shot endpoint, on one color scale."""
from build import HERE, TASKS, PANELS, INK, face, load_frames, display, Image, ImageDraw, palette, json, np, hashlib

im=Image.new("RGB",(2520,1230),"white")
d=ImageDraw.Draw(im)
colors=palette()
def write(x,y,s,size=8.8,bold=False):
    d.text((x,y),s,font=face(size,bold),anchor="mm",fill=INK)
for k,title in enumerate(["A   Future switch","B   Rebuild","C   Full replay","Max |A − B|"]):
    write(554+494*k,44,title,9.3,True)
for row,(folder,name,duration) in enumerate([("t171-shot-comparison","SCORE","7.5 s"),("t173-site-window","IMAGE_SCORE","1.6 s")]):
    path=TASKS/folder/"evidence"
    records=json.loads((path/(name+".json")).read_bytes())
    data=[]
    for arm in PANELS:
        raw=load_frames(path/(arm+".npz"))
        assert hashlib.sha256(raw.tobytes()).hexdigest()==records["sources_rgba_sha256"][arm]
        data.append(display(raw[-1,...,:3].astype(float)))
    change=np.abs(data[0].astype(np.int16)-data[1]).max(axis=-1)
    assert change.max()==records["pairs"]["forward_vs_rebuilt"]["frames"][-1]["max_display_channel_delta"]
    data.append(colors[np.minimum(32,change)])
    top=94+580*row
    write(146,top+221,"10 s to",8.8)
    write(146,top+301,duration,12,True)
    for k,img in enumerate(data):
        im.paste(Image.fromarray(img[:,88:232]).resize((432,540),Image.Resampling.NEAREST),
                 (338+494*k,top))
write(2390,45,"sRGB",8.8,True)
for y in range(155,1156):
    d.line((2312,y,2358,y),fill=tuple(map(int,colors[round(32*(1155-y)/1000)])))
for v in range(0,33,8):
    y=round(1155-1000*v/32)
    d.line((2359,y,2375,y),fill=INK,width=4)
    write(2442,y,"32+" if v==32 else str(v))
im.save(HERE/"edits.png",dpi=(360,360))

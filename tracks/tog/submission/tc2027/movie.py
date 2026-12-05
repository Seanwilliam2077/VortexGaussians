"""Anonymous viewing copy. Rebuild only after checking both physical ledgers."""
from pathlib import Path
import sys
import json
import subprocess
import numpy as np
from PIL import Image,ImageDraw,ImageFont
root=Path(__file__).resolve().parent
tasks=root.parents[1]/"tasks"
folders=[tasks/"t171-shot-comparison/evidence",tasks/"t173-site-window/evidence"]
sys.path.insert(0,str(folders[0].parent))
from compare import display, load_frames
W,H=1440,810
light,muted,accent="#f6f4f0","#b8c7ce","#6fe1ce"
def say(im,x,y,s,size=26,color=light,b=False):
    font=ImageFont.truetype("segoeuib.ttf" if b else "segoeui.ttf",size)
    d=ImageDraw.Draw(im)
    assert x+d.textlength(s,font=font)<1427,(x,s)
    d.text((x,y),s,fill=color,anchor="lm",font=font)
def base(tag,title):
    im=Image.new("RGB",(W,H),"#111a20")
    say(im,48,42,tag,23,accent,True)
    say(im,48,100,title,42,light,True)
    ImageDraw.Draw(im).line((48,144,1392,144),fill="#42545a",width=2)
    return im
def slide(title,tag,figure,blocks,footer):
    im=base(tag,title)
    art=Image.open(root/"figures"/figure).convert("RGB")
    art.thumbnail((710,417),Image.Resampling.LANCZOS)
    d=ImageDraw.Draw(im)
    d.rectangle((48,194,798,640),fill="white")
    im.paste(art,(423-art.width//2,418-art.height//2))
    for j,(head,*rows) in enumerate(blocks):
        y=239+j*145
        say(im,852,y,head,31,accent,True)
        for i,s in enumerate(rows):
            say(im,852,y+47+i*34,s,25)
    say(im,48,746,footer,26,muted)
    return im

def movie(path):
    flags=["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-video_size","1440x810",
           "-framerate","24","-i","pipe:0","-c:v","libx264","-threads","4","-preset","fast","-crf","14",
           "-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
           "-colorspace","bt709","-color_primaries","bt709","-color_trc","iec61966-2-1",
           "-movflags","+faststart",str(path)]
    with subprocess.Popen(flags,stdin=subprocess.PIPE) as enc:
        def send(im,n=1):
            buf=im.tobytes()
            for i in range(n):
                enc.stdin.write(buf)
        head=slide("Can we change how fast a surface burned in the past?",
             "01   /   RETROACTIVE BURN EDITS","fuel.png",[
                ("Save at frame 36","The first 112 updates are done.","The original burn duration was 10 s."),
                ("Infer when fuel use began","Use initial fuel, saved fuel and","the recorded step lengths."),
                ("Rebuild the saved fuel","If emission stayed saturated,","keep the gas and resume.")],
                "One curtain site. The lines show stored fuel with two different burn durations.")
        send(head,24*9)
        for j,folder in enumerate(folders):
            stacks=[display(load_frames(folder/(k+".npz"))[...,:3].astype(float))
                    for k in ("forward","rebuilt","ordinary")]
            for detail in ([False,True] if j else [False]):
                tag=("04   /   CENTRAL CROP" if detail else
                     "03   /   ORIGINAL VIEW" if j else "02   /   ORIGINAL VIEW")
                scene=base(tag,"10 s to "+("1.6" if j else "7.5")+" s   ·   Change requested after frame 36")
                labels=["A   Switch at frame 37","B   Rebuild and resume","C   Replay from the start"]
                for k,lab in enumerate(labels):
                    say(scene,48+456*k,179 if detail else 259,lab,29,accent if k==1 else light,True)
                if not detail:
                    msg=("At this rate, checking the remaining fuel at each site permits reuse of the saved gas."
                         if j else "The future-only switch leaves excess fuel. The visible change is small in this view.")
                    say(scene,48,637,msg,27,muted)
                for run in range(5):
                    for i in range(27):
                        im=scene.copy()
                        for k,stack in enumerate(stacks):
                            px=stack[i,:,88:232] if detail else stack[i]
                            size=(432,540) if detail else (432,243)
                            im.paste(Image.fromarray(px).resize(size,Image.Resampling.NEAREST),(48+456*k,205 if detail else 298))
                        say(im,48,777,f"Frame {142+i} / 168     ·     24 fps     ·     Pass {run+1} / 5",22,muted)
                        d=ImageDraw.Draw(im)
                        d.line((682,777,1392,777),fill="#415761",width=4)
                        d.line((682,777,682+round(710*(i+1)/27),777),fill=accent,width=4)
                        send(im)
        pattern=slide("Switching only future steps changes where the fire burns out",
            "05   /   THE 1.6 s EDIT","exhaustion.png",[
              ("First exhaustion","Frame 45 with correction.","Frame 67 with a future-only switch."),
              ("The ordering reverses","At the end the switch leaves","219 more sites exhausted."),
              ("A timing shift is insufficient","Only 2 of 124 nonempty target masks","occur in any saved switch frame.")],
            "Exhaustion is measured on the same 19,326 sites. Rebuilding and replay agree at every saved frame.")
        send(pattern,24*9)
        tail=slide("Skipping the first 36 frames saves time",
           "06   /   WARM DELIVERY OF THE 7.5 s EDIT","cost.png",[
             ("6.80 seconds saved","Median of four pairs against replay.","Includes rendering and MP4 export."),
             ("One exact video file","Both history searches reproduced","the independently replayed MP4."),
             ("Searches were competitive","Forward search recovered the state","slightly faster than inverse lookup.")],
             "Single GPU and scene. Timing covers the 27 delivered frames. Floating point renders vary slightly.")
        send(tail,24*9)
        enc.stdin.close()
        assert enc.wait()==0

if __name__=="__main__":
    assert json.loads((folders[1]/"EXIT.json").read_bytes())["status"]=="complete"
    movie(root/"burn-edits.mp4")

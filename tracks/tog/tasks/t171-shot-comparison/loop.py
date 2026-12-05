"""Lossless full-view APNG, including an exact pixel check after decoding."""
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image,ImageDraw
import compare

root=Path(sys.argv[1])
out=root/"loop.png"
stacks=[compare.display(compare.load_frames(root/(k+".npz"))[..., :3].astype(float)) for k in compare.PANELS]
cmd=["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-video_size","1024x274",
     "-framerate","24","-i","pipe:0","-plays","0","-final_delay","1/24","-f","apng",str(out)]
x=[16,352,688]
labels=["A    Switch at frame 37","B    Rebuild and continue","C    Replay from the start"]
with subprocess.Popen(cmd,stdin=subprocess.PIPE) as enc:
    for i in range(27):
        im=Image.new("RGB",(1024,274),"#11191e")
        draw=ImageDraw.Draw(im)
        for j in range(3):
            im.paste(Image.fromarray(stacks[j][i]),(x[j],47))
            draw.text((x[j],22),labels[j],font=compare.face(21,True),anchor="lm",
                      fill="#67dfca" if j==1 else "#f6f6f4")
        draw.text((16,249),"Curtain   ·   10 s to 7.5 s   /   Original view   /   24 fps",font=compare.face(18),
                  anchor="lm",fill="#becace")
        draw.line((526,249,841,249),fill="#405662",width=4)
        draw.line((526,249,526+round(315*(i+1)/27),249),fill="#67dfca",width=4)
        draw.text((1008,249),f"Frame {142+i} / 168",font=compare.face(18),fill="#ffffff",anchor="rm")
        enc.stdin.write(im.tobytes())
    enc.stdin.close()
    assert enc.wait()==0
with Image.open(out) as im:
    assert im.n_frames==27
    for i in range(27):
        im.seek(i)
        pixels=np.asarray(im.convert("RGB"))
        assert abs(im.info["duration"]-1000/24)<.02
        for j in range(3):
            assert np.array_equal(pixels[47:227,x[j]:x[j]+320],stacks[j][i])

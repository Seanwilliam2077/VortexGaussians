"""T171 renderer, unchanged warm-up followed by an explicit scene switch."""
import sys
from unittest.mock import patch
import predict as p

sys.path.insert(0,str(p.T/"t171-shot-comparison"))
import serve

draw=serve.draw


def target_draw(engine,scene,frame,out,reference):
    if scene.data["spread"]["burn_time"]==7.5:
        pixels,result=draw(engine,scene,frame,out,reference)
        scene.data["spread"]["burn_time"]=p.DURATION
        p.require(p.digest(scene.to_dict())==p.digest(p.target()),"Renderer target switch")
    else:
        p.require(reference is not None and scene.data["spread"]["burn_time"]==p.DURATION,
                  "Expected target scene with physical audit")
        pixels,result=draw(engine,scene,frame,out,reference)
        result["scene_sha256"]=p.digest(scene.to_dict())
    return pixels,result


if __name__=="__main__":
    with patch.object(serve,"draw",target_draw):
        serve.images.main(serve.serve,__file__)

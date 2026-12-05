"""Inspect one native preset and its local object database without network or GPU."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PIN="e2ac951dbfabc6060073943e4c344439ac5f4555"


def inspect(root):
    def git(*args):
        return subprocess.check_output(["git","--no-lazy-fetch","-C",str(root),*args], timeout=5)
    if git("rev-parse","HEAD").decode().strip()!=PIN or git("status","--porcelain"):
        raise ValueError("Wrong native checkout")
    sys.path.insert(0,str(root))
    from blackbody.scene.presets import make
    from blackbody.engine.mesh import BAKE_VERSION,cache_dir
    scene=make("armchair_fire",fps=24)
    [(path,frame)] = scene.mesh_items(1)
    path=Path(path)
    relative=path.relative_to(root).as_posix()
    if frame is not None or scene.mesh_items(336)!=scene.mesh_items(1):
        raise ValueError("Dynamic geometry")
    domain=scene.data["domain"]
    blob=git("rev-parse",f"HEAD:{relative}").decode().strip()
    size=int(git("cat-file","-s",blob))
    if size>16*1024**2:
        raise ValueError("Large asset")
    contents=git("cat-file","blob",blob)
    if hashlib.sha1(b"blob "+str(size).encode()+b"\0"+contents).hexdigest()!=blob:
        raise ValueError("Wrong blob")
    lines=contents.splitlines()
    key=hashlib.sha1(contents).hexdigest()[:20]
    cache=cache_dir()/f"{key}_{domain['mesh_resolution']}_v{BAKE_VERSION}.npz"
    return dict(pin=PIN,mesh=relative,blob=blob,bytes=size,sha256=hashlib.sha256(contents).hexdigest(),
                vertices=sum(l.startswith(b"v ") for l in lines),faces=sum(l.startswith(b"f ") for l in lines),
                installed=path.is_file(),installed_exact=path.is_file() and path.read_bytes()==contents,
                baked_cache=cache.name,cache_present=cache.is_file(),animated=scene.colliders_animated(),
                counts={k:len(scene.to_dict()[k]) for k in ["emitters","colliders","matter","strands","fabrics","shots"]},
                features=scene.features(),end=scene.data["render"]["end"],duration=scene.data["spread"]["burn_time"],
                domain={k:domain[k] for k in ("resolution","mesh_resolution","grow","preroll")})


if __name__=="__main__":
    print(json.dumps(inspect(Path(sys.argv[1]).resolve()),indent=2))

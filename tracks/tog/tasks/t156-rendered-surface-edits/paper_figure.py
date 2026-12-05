"""Draw the material histories and original camera captures used in the paper."""
import io
import json
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from score_images import ARMS, metrics

HERE = Path(__file__).resolve().parent
SIM = HERE.parent / "t151-surface-preignition/evidence"
DEST = HERE.parents[1] / "submission/sig2027/curtain-comparison.pdf"
INK = "#202a30"
GRAY = "#55636c"
BLUE = "#206994"
ORANGE = "#b45116"


def label(c, x, y, text, size=7.5, bold=False):
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.drawString(x, y, text)


def make():
    score = json.loads((SIM / "SCORE.json").read_bytes())
    c = Canvas(str(DEST), pagesize=(550, 170), invariant=1)
    c.setTitle("Material progress and the original curtain camera")
    c.setAuthor("Anonymous")
    x0, y0, w, h = 24, 33, 220, 97
    def x(v): return x0 + w*v/24
    def y(v): return y0 + h*v
    label(c, 0, 155, "A   The first 24 surface updates", 9, True)
    label(c, 272, 155, "B   Original camera at frame 36", 9, True)
    c.setFillColor("#e5f1f2")
    end = score["guaranteed_prefix_updates"]
    c.rect(x0, y0, x(end)-x0, h, fill=1, stroke=0)
    for value in (0, .5, 1):
        c.setStrokeColor("#bdc6cb"); c.setLineWidth(.35); c.line(x0,y(value),x(24),y(value))
        label(c, 4, y(value)-2, f"{value:.1f}", 7)
    for value in range(0, 25, 4):
        label(c,x(value)-3,y0-12,str(value),7)
    label(c, x(7), 5, "Native gas update", 8)
    label(c, x0, 138, "Maximum surface catch progress", 7)
    first_gas = score["first_sampled_gas_difference"]["index"]
    for k in (end, first_gas):
        c.setDash(2,2); c.setLineWidth(.6); c.setStrokeColor(GRAY); c.line(x(k),y0,x(k),y(1))
    c.setDash()
    colors = (ORANGE, BLUE)
    for arm,color in zip(ARMS, colors):
        rows = [json.loads(z) for z in (SIM / (arm+".jsonl")).read_text().splitlines()]
        measured = [r for r in rows if r["kind"] in ("initialized", "post_update") and r["index"] <= 24]
        assert [r["index"] for r in measured] == list(range(25))
        line = c.beginPath()
        for i,r in enumerate(measured):
            pt = (x(i), y(r["atlas"]["max_progress"]))
            if i == 0: line.moveTo(*pt)
            else: line.lineTo(*pt)
        c.setStrokeColor(color); c.setLineWidth(1.4); c.drawPath(line)
    label(c, x0+3, y(.87), "Certified common gas", 6.7)
    label(c, x(first_gas)+2, y0+5, "Gas differs", 6.7)
    for i,(color,caption) in enumerate(zip(colors, ("0.35 s","0.70 s"))):
        xleg = 148 + 47*i
        c.setStrokeColor(color); c.line(xleg,140,xleg+11,140); label(c,xleg+13,137,caption,7)

    _, pairs = metrics(HERE / "evidence")
    for i,caption in enumerate(("0.35 s","0.70 s")):
        xpos = 272+i*139
        label(c,xpos,138,"Catch time "+caption,7.5,True)
        for images, ypos in ((pairs["composite"],69),(pairs["emission"],0)):
            data = io.BytesIO()
            Image.fromarray(images[i]).save(data,format="PNG")
            c.drawImage(ImageReader(io.BytesIO(data.getvalue())),xpos,ypos,width=120,height=67.5)
    c.showPage();c.save()


if __name__ == "__main__":
    make()

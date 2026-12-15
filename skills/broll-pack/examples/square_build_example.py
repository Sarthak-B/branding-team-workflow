"""Example reel builder: 16 s, one of every main block. Copy it to work/<your slug>/build.py and replace the shots.
Run:  python3 examples/build_example.py  →  src/reels/example/editPlan.json + work/example/sfx.json
Needs these assets in public/reels/example/ (yours will differ):
  stills/arxiv-attn.png + stills/wiki-llm.png (tools/capture.sh), demo/huddle.mp4 (1920x1080, 60 fps), thumbs/<YouTube id>.jpg,
  thumbs/cl-projects.jpg, cl-skills.jpg, cl-artifacts.jpg (16:9), stock/b_team.mp4 (square), logos/pdf.svg
Times are absolute seconds from transcript.json; every shot ≥ ~0.75 s, a cut every ~1.5 s."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import plan
from plan import ov, kw, centre, page, M, rec, yt, build

SLUG = "example"
plan.setup(SLUG, fps=60)
DUR = 962 / 60                      # master frame count / fps

S = [
    # (id, start, end, kind, overlays) — kind "wide" / "punch" = his face under the overlays; None = the overlays fill the shot
    ("F00", 0.00, 1.60, "wide", lambda a, b: [kw(a, b, 0.40, ("sans", "manager ho?"))]),
    ("V01", 1.60, 2.84, None, lambda a, b: [ov("SqBRoll", a, b, src=plan.SK + "b_team.mp4", label="AI seekhna hai?", labelAt=1.95, startSec=0.3)]),
    ("F01", 2.84, 4.28, "punch", lambda a, b: [centre(a, b, "Deep", 3.42, size=250)]),
    ("V02", 4.28, 5.66, None, lambda a, b: rec(a, b, "huddle", [1920, 1080], "huddlemate.ai", "screen recording", 4.40, view=[380, 140, 1180, 720])),
    ("V03", 5.66, 7.00, None, lambda a, b: yt(a, b, "KA_pExdDSUo", "Introducing NotebookLM Video Overviews", "Google", "Jul 2025")),
    ("F02", 7.00, 8.70, "punch", lambda a, b: [kw(a, b, 7.12, ("serif", "dimaag utna nahi chalta"), stagger=0.1)]),
    ("V04", 8.70, 9.80, None, lambda a, b: page(a, b, "arxiv-attn", True, zoom=True, crop=[0, 150, 1800, 1100],
                                               marks=[M(8.80, [40, 212, 606, 56]), M(9.30, [882, 548, 214, 32], "underline")])),
    ("V05", 9.80, 10.90, None, lambda a, b: page(a, b, "wiki-llm", clip=True, tilt=-1.6, crop=[0, 100, 1800, 1000], caption="LLM", captionAt=9.94,
                                                marks=[M(9.96, [425, 456, 66, 36])])),
    ("V06", 10.90, 13.30, None, lambda a, b: [ov("SqRoadmap", a, b, header="Claude mein seekho", headerAt=10.95, steps=[
        {"thumb": plan.TH + "cl-projects.jpg", "label": "Projects", "at": 11.30}, {"thumb": plan.TH + "cl-skills.jpg", "label": "Skills", "at": 11.90},
        {"thumb": plan.TH + "cl-artifacts.jpg", "label": "Artifacts", "at": 12.50}])]),
    ("V07", 13.30, 14.90, None, lambda a, b: [ov("SqChecklist", a, b, title="// kyun seekho", items=["Productivity ↑", "Kaam aasaan", "Edge"],
                                                 titleAt=13.32, firstAt=13.50, secondAt=13.95, thirdAt=14.40)]),
    ("V08", 14.90, DUR, None, lambda a, b: [ov("SqDMPack", a, b, True, comment="roadmap", commentAt=14.92, dmAt=15.25, doneAt=15.50,
                                              file="AI Roadmap.pdf", pdfIcon=plan.LG + "pdf.svg", items=["Claude", "NotebookLM", "Automation"])]),
]

build(SLUG, "Example: square explainer fast cut", DUR, S)

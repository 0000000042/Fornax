"""Image formats and CSV output shared by the desktop and web interfaces."""
import csv
import os
from pathlib import Path
from tempfile import mkdtemp

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".jfif"}

SUMMARY_FIELDS = ["file", "time", "person_count", "max_person_conf", "scene", "scene_p",
                  "mean_N_FO", "mean_N_GPT", "occupations"]


def append_summary(r, out_dir):
    path = os.path.join(out_dir, "汇总.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"file": r["file"], "time": r["time"], "person_count": r["person_count"],
                    "max_person_conf": r["max_person_conf"], "scene": r["scene"]["zh"],
                    "scene_p": r["scene"]["p"], "mean_N_FO": r.get("mean_N_FO", ""),
                    "mean_N_GPT": r.get("mean_N_GPT", ""),
                    "occupations": "; ".join(q["occupation_zh"] for q in r["people"])})

def process_one(engine, image_path, output_dir):
    """Keep earlier exports when two inputs have the same stem."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    stem = Path(image_path).stem
    target = output
    marker = output / (stem + "_必要性.lock")
    try:
        reservation = marker.open("x")
    except FileExistsError:
        reservation = None
    try:
        if reservation is None or any((output / (stem + "_必要性" + ext)).exists()
                                      for ext in (".jpg", ".json")):
            target = Path(mkdtemp(prefix=stem[:32] + "-", dir=output))
        result = engine.process(image_path, target)
        append_summary(result, output)
        return result
    finally:
        if reservation is not None:
            reservation.close()
            marker.unlink(missing_ok=True)

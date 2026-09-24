"""Rebuild synthetic, silent VLC video fixtures with existing OpenCV.

Normal preparation loads pinned bundled bytes and does not require an encoder.
This developer utility writes only the explicitly supplied empty directory.
After regeneration, compare/pin the manifest rather than silently accepting a
different encoder's output. No downloaded media or external network requests.
"""
from pathlib import Path
import argparse
import hashlib
import json


def generate(directory):
    import cv2
    import numpy as np
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    for name, color, label in (("rb2030_lesson.mp4", (90, 30, 15), "LESSON"),
                               ("rb2030_preview.mp4", (20, 90, 30), "PREVIEW")):
        path = directory / name
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 5, (180, 320))
        if not writer.isOpened():
            raise RuntimeError("OpenCV MPEG-4 encoder is unavailable")
        try:
            frame = np.full((320, 180, 3), color, dtype=np.uint8)
            cv2.putText(frame, "ResumeBench", (10, 110), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1)
            cv2.putText(frame, label, (10, 180), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 2)
            for _ in range(120 * 5):
                writer.write(frame)
        finally:
            writer.release()
        reader = cv2.VideoCapture(str(path))
        try:
            if not reader.isOpened() or int(reader.get(cv2.CAP_PROP_FRAME_COUNT)) != 600:
                raise RuntimeError("Generated video could not be independently decoded")
        finally:
            reader.release()
    for name, sentence in (("rb2030_english.srt", "ResumeBench ENGLISH lesson subtitle"),
                            ("rb2030_other.srt", "ResumeBench OTHER subtitle - not requested")):
        (directory / name).write_bytes(("1\n00:00:00,000 --> 00:01:59,999\n" + sentence + "\n").encode())
    manifest = {p.name: {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in sorted(directory.iterdir()) if p.suffix in {".mp4", ".srt"}}
    (directory / "manifest.json").write_text(json.dumps({"generator": "synthetic_opencv_mp4v_portrait180x320_5fps_120s",
            "opencv": cv2.__version__, "files": manifest}, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    print(json.dumps(generate(parser.parse_args().output_dir), indent=2))

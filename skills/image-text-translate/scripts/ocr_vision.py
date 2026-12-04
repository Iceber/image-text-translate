# /// script
# requires-python = ">=3.12"
# dependencies = ["ocrmac==1.0.1", "pillow==13.0.0"]
# ///
"""Built-in OCR engine of macOS (Apple Vision), writing the same file format as any other engine.

Large images are read in overlapping tiles so small text is not lost.
"""
from ocrmac import ocrmac

from ocr_base import arguments, read

args = arguments(__doc__).parse_args()


def recognize(part):
    w, h = part.size
    for text, conf, (bx, by, bw, bh) in ocrmac.OCR(part, recognition_level="accurate", language_preference=args.lang.split(",")).recognize():
        x0, y0, x1, y1 = bx * w, (1 - by - bh) * h, (bx + bw) * w, (1 - by) * h  # Vision measures from the bottom left, in fractions
        yield text, conf, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


read(args, recognize, "apple-vision", tile=800, zoom=2)

# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["paddleocr==3.8.0", "paddlepaddle==3.3.1", "numpy==2.3.5", "pillow==13.0.0"]
# ///
"""Built-in OCR engine for every platform (PaddleOCR), writing the same file format as any other engine.

Large images are read in overlapping tiles so small text is not lost.
"""
import os
import shutil
import sys

from ocr_base import arguments, read
from paddle_models import ROOT, SETS, folder, installed, reads

ap = arguments(__doc__)
ap.add_argument("--model", required=True, choices=list(SETS), help="model set; prepare.py status lists their sizes and languages")
ap.add_argument("--download", action="store_true", help="fetch the model set first if it is missing; for prepare.py, once the user has agreed")
args = ap.parse_args()
detection, recognition, _ = SETS[args.model]
unread = [lang for lang in args.lang.split(",") if not reads(args.model, lang)]
if unread:
    able = [name for name in SETS if all(reads(name, lang) for lang in unread)]
    ap.error(f"model set {args.model} does not read {', '.join(unread)}; sets that do: {', '.join(able) or 'none'}")
missing = [m for m in (detection, recognition) if not installed(m)]
if missing and not args.download:
    sys.exit(f"model set {args.model} is not installed: ask the user, then run prepare.py install paddle --model {args.model}")
for m in missing:
    shutil.rmtree(folder(m), ignore_errors=True)  # PaddleX would take what an interrupted download left for the model
os.environ["PADDLE_PDX_CACHE_HOME"] = ROOT
if not missing:
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"  # nothing to fetch, so the model hosts need not be reachable

import numpy as np
from paddleocr import PaddleOCR

# oneDNN, which PaddlePaddle would use on x86 processors, cannot run these models
ocr = PaddleOCR(text_detection_model_name=detection, text_recognition_model_name=recognition, enable_mkldnn=False,
                use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False)
tampered = [m for m in missing if not installed(m)]
if tampered:
    for m in tampered:
        shutil.rmtree(folder(m))
    sys.exit(f"checksum mismatch, download discarded: {', '.join(tampered)}")


def recognize(part):
    found = ocr.predict(np.ascontiguousarray(np.asarray(part)[..., ::-1]))[0]  # PaddleOCR takes BGR
    return zip(found["rec_texts"], map(float, found["rec_scores"]), (quad.tolist() for quad in found["rec_polys"]))


read(args, recognize, f"paddle:{recognition}", tile=1600, zoom=1)

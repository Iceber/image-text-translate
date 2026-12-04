# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""What the skill needs on this machine: report it, install a part once the user has agreed, remember the user's OCR choice.

Every other script is run with `uv run --offline`, so only `install` here ever downloads anything.
"""
import argparse
import itertools
import json
import os
import platform
import subprocess
import sys
import tempfile
import urllib.request

from paddle_models import MODELS, SETS, installed
from runtime import HOME, LAMA, intact

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SELFTEST = os.path.join(os.path.dirname(SCRIPTS), "assets", "selftest.png")  # reads "OCR 2468"
PREFERENCE = os.path.join(HOME, "ocr_preference.json")
LAMA_URL = "https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt"
LAMA_SHA = "7ba7aa7ac37a4d41fdbbeba3a2af7ead18058552997e3a3cd1a3b2210c9e6b4c"
PLATFORMS = {"darwin": "arm64", "linux": "x86_64", "win32": "amd64"}
PARTS = {  # part: (scripts whose packages it installs, MB of packages to download on each platform it exists on)
    "core": (("master.py", "items.py", "measure.py", "view.py", "verify.py", "export.py", "render.py", "fonts.py"), {"darwin": 190, "linux": 310, "win32": 210}),
    "vision": (("ocr_vision.py",), {"darwin": 6}),
    "paddle": (("ocr_paddle.py",), {"darwin": 240, "linux": 350, "win32": 220}),
}


def uv(*args, **options):
    """Run uv itself: uv run puts its own path in UV, and its VIRTUAL_ENV is this script's, not the one uv is asked about."""
    return subprocess.run([os.environ["UV"], *args], env={k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}, **options)


def available(part):
    return PLATFORMS.get(sys.platform) == platform.machine().lower() and sys.platform in PARTS[part][1]


def ready(part):
    """Whether the part's scripts start without downloading anything."""
    return all(uv("run", "--offline", os.path.join(SCRIPTS, name), "--help", capture_output=True).returncode == 0 for name in PARTS[part][0])


def packages(part):
    if not available(part):
        return "not available on this platform"
    return "installed" if ready(part) else f"not installed, about {PARTS[part][1][sys.platform]} MB of packages"


def megabytes(name):
    return sum(MODELS[model][0] for model in SETS[name][:2])


def status():
    print("platform:", sys.platform, platform.machine())
    print("data folder:", HOME)
    print("core:", packages("core"))
    print("inpainting model:", "installed" if intact(LAMA_SHA, LAMA) else "not installed, 196 MB, wanted only when render.py asks for it")
    print("ocr vision:", packages("vision"))
    print("ocr paddle:", packages("paddle"))
    if available("paddle"):
        print("ocr paddle model sets, with the languages they read (* installed):")
        for languages, names in itertools.groupby(SETS, key=lambda name: SETS[name][2]):
            sets = ", ".join(f"{name} {megabytes(name)} MB{' *' if all(map(installed, SETS[name][:2])) else ''}" for name in names)
            print(f"  {sets}: {' '.join(languages)}")
    if os.path.exists(PREFERENCE):
        with open(PREFERENCE, encoding="utf-8") as f:
            choice = json.load(f)
        print(f"ocr preference: {choice['method']}, chosen among {', '.join(choice['among'])}")
    else:
        print("ocr preference: none")


def selftest(engine, *options):
    """Run an OCR engine on the bundled test image and insist that it reads it."""
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "ocr.json")
        uv("run", *([] if "--download" in options else ["--offline"]), os.path.join(SCRIPTS, engine), SELFTEST, out, *options, check=True)
        with open(out, encoding="utf-8") as f:
            text = "".join(block["text"] for block in json.load(f)["blocks"]).replace(" ", "")
    if "OCR2468" not in text:
        sys.exit(f"{engine} did not read the test image, it saw {text!r}")


def install(part, model):
    if part == "lama":
        if not intact(LAMA_SHA, LAMA):
            os.makedirs(HOME, exist_ok=True)
            # a mirror can be given in ITT_MODEL_URL; only a download with the right checksum gets the final name
            urllib.request.urlretrieve(os.environ.get("ITT_MODEL_URL", LAMA_URL), LAMA + ".part")
            if not intact(LAMA_SHA, LAMA + ".part"):
                os.remove(LAMA + ".part")
                sys.exit("checksum mismatch, download discarded")
            os.replace(LAMA + ".part", LAMA)
        return
    if not available(part):
        sys.exit(f"{part} is not available on this platform")
    for name in PARTS[part][0]:
        uv("sync", "--script", os.path.join(SCRIPTS, name), check=True)
    if part == "vision":
        selftest("ocr_vision.py")
    elif part == "paddle":
        selftest("ocr_paddle.py", "--model", model, "--lang", SETS[model][2][0], "--download")


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("status", help="what is installed, and what installing the rest would download")
p = sub.add_parser("install", help="download and check one part; only after the user has agreed")
p.add_argument("part", choices=[*PARTS, "lama"])
p.add_argument("--model", choices=list(SETS), help="the model set to install with paddle")
p = sub.add_parser("prefer", help="remember the OCR method the user wants from now on")
p.add_argument("method", help="e.g. vision, paddle:small, or the name of another OCR skill or tool")
p.add_argument("among", nargs="+", help="every method the user chose it among; a method not listed here later means asking again")
sub.add_parser("forget", help="drop the remembered OCR method")
args = ap.parse_args()
if args.cmd == "status":
    status()
elif args.cmd == "install":
    if (args.part == "paddle") != bool(args.model):
        ap.error("--model goes with paddle, and paddle needs it")
    try:
        install(args.part, args.model)
    except subprocess.CalledProcessError as failed:  # uv or the engine has already said why
        sys.exit(failed.returncode)
    print("installed:", *sys.argv[2:])
elif args.cmd == "prefer":
    os.makedirs(HOME, exist_ok=True)
    with open(PREFERENCE, "w", encoding="utf-8") as f:
        json.dump({"method": args.method, "among": args.among}, f, ensure_ascii=False)
elif os.path.exists(PREFERENCE):
    os.remove(PREFERENCE)

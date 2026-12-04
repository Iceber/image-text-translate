# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==13.0.0"]
# ///
"""Inspect the master before starting an image translation project."""
import argparse
import hashlib
import json
import sys

from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def inspect(image):
    if image.format == "TIFF":
        bits = image.tag_v2.get(258, (1,))
        return max(bits if isinstance(bits, tuple) else (bits,))
    if image.format == "PNG":
        return 16 if image.tile and ";16" in image.tile[0].args else 8
    return 32 if image.mode in ("I", "F") else 16 if image.mode.startswith("I;16") else 8


def digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def convertible(image, bits):
    sample_format = image.tag_v2.get(339, (1,)) if image.format == "TIFF" else (1,)
    formats = sample_format if isinstance(sample_format, tuple) else (sample_format,)
    return bits == 16 and all(value == 1 for value in formats) and (image.mode in ("RGB", "RGBA", "CMYK", "L", "LA") or image.mode.startswith("I;16"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    args = parser.parse_args()
    with Image.open(args.image) as image:
        bits = inspect(image)
        if bits > 8:
            message = "conversion to 8-bit loses precision. Ask the user before continuing." if convertible(image, bits) else "automatic conversion is unsupported for this pixel format."
            print(f"warning: {bits}-bit master; {message}", file=sys.stderr, flush=True)
        print(json.dumps({"format": image.format, "mode": image.mode, "bits_per_channel": bits,
                          "conversion_supported": convertible(image, bits) if bits > 8 else None,
                          "sha256": digest(args.image) if bits > 8 else None}))


if __name__ == "__main__":
    main()
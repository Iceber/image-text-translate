"""What every script shares: where the skill keeps its data, UTF-8 output on any platform, and file checksums."""
import hashlib
import os
import sys

HOME = os.environ.get("ITT_HOME") or os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "image-text-translate")
LAMA = os.path.join(HOME, "big-lama.pt")
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8")  # a piped stream on Windows would otherwise use the locale code page


def intact(digest, *paths):
    """Whether the files exist and their contents, in order, hash to the SHA-256 digest."""
    sha = hashlib.sha256()
    try:
        for path in paths:
            with open(path, "rb") as f:
                while chunk := f.read(1 << 20):
                    sha.update(chunk)
    except FileNotFoundError:
        return False
    return sha.hexdigest() == digest

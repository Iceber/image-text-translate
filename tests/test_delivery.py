# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "opencv-python-headless==5.1.0.95", "pillow==13.0.0", "pypng==0.20220715.0", "tifffile==2026.11.26"]
# ///
import json
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
import cv2
import png
import tifffile
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "image-text-translate" / "scripts"
CMYK_MASTER = Path(os.environ.get("ITT_TEST_CMYK_MASTER", ROOT / "trials" / "leonida" / "Leonida_Map_Poster_Printable.jpg"))


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        (self.root / "items.json").write_text("[]", encoding="utf-8")
        (self.root / "styles.json").write_text("{}", encoding="utf-8")

    def run_script(self, name, *args, success=True):
        result = subprocess.run(["uv", "run", "--offline", str(SCRIPTS / name), str(self.root), *args],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def build(self, image, name, profile=None):
        exif = Image.Exif()
        exif[270] = "delivery test"
        image.save(self.root / name, icc_profile=profile, dpi=(300, 300), exif=exif)
        (self.root / "project.json").write_text(json.dumps({"master": name, "target_language": "en", "review_confirmed": "test"}),
                                                encoding="utf-8")
        self.run_script("render.py")
        extension = ".tif" if image.mode == "CMYK" else ".png"
        output = self.root / "out" / (Path(name).stem + "_en" + extension)
        with Image.open(output) as delivered, Image.open(self.root / name) as master:
            self.assertEqual(delivered.mode, master.mode)
            self.assertEqual(delivered.size, master.size)
            self.assertEqual(delivered.info.get("icc_profile"), master.info.get("icc_profile"))
            self.assertEqual(delivered.getexif().get(270), "delivery test")
            np.testing.assert_array_equal(np.asarray(delivered), np.asarray(master))
        self.run_script("verify.py")
        return output

    def test_png_modes_and_missing_output(self):
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        for mode, color, name, icc in (("RGB", (40, 80, 120), "rgb.jpg", profile),
                                       ("RGB", (40, 80, 120), "rgb.webp", profile),
                                       ("RGBA", (40, 80, 120, 123), "rgba.png", profile),
                                       ("L", 80, "gray.png", None), ("LA", (80, 123), "gray-alpha.png", None)):
            with self.subTest(mode=mode):
                output = self.build(Image.new(mode, (64, 64), color), name, icc)
                output.unlink()
                intermediate = self.root / "work" / "result.png"
                with Image.open(intermediate) as result:
                    result.copy().save(intermediate, icc_profile=result.info.get("icc_profile"))
                self.run_script("render.py", "--changed")
                self.assertTrue(output.exists())
                with Image.open(output) as delivered:
                    self.assertEqual(delivered.getexif().get(270), "delivery test")
                    pixels = np.asarray(delivered).copy()
                    info = delivered.info.copy()
                pixels.flat[0] ^= 1
                metadata = {key: info[key] for key in ("icc_profile", "dpi") if key in info}
                Image.fromarray(pixels, mode).save(output, **metadata)
                self.run_script("verify.py", success=False)

    @unittest.skipUnless(CMYK_MASTER.exists(), "CMYK test master is not available")
    def test_cmyk_tiff_and_switch_to_png(self):
        with Image.open(CMYK_MASTER) as master:
            image = master.crop((0, 0, 64, 64))
            profile = master.info["icc_profile"]
        self.build(image, "cmyk.jpg", profile)
        self.build(Image.new("RGB", (64, 64), (40, 80, 120)), "rgb.jpg")
        project = json.loads((self.root / "project.json").read_text(encoding="utf-8"))
        project["exports"] = [{"name": "extra.png"}]
        (self.root / "project.json").write_text(json.dumps(project), encoding="utf-8")
        self.run_script("export.py")
        with Image.open(self.root / "out" / "extra.png") as extra:
            self.assertEqual(extra.mode, "RGB")

    @unittest.skipUnless(CMYK_MASTER.exists(), "CMYK test master is not available")
    def test_cmyk_without_dpi(self):
        with Image.open(CMYK_MASTER) as master:
            profile = master.info["icc_profile"]
        master_path = self.root / "no-dpi.tif"
        Image.new("CMYK", (64, 64)).save(master_path, icc_profile=profile, tiffinfo={296: 1})
        (self.root / "project.json").write_text(json.dumps({"master": master_path.name, "target_language": "en", "review_confirmed": "test"}),
                                                encoding="utf-8")
        self.run_script("render.py")
        self.run_script("verify.py")
        with Image.open(self.root / "out" / "no-dpi_en.tif") as output:
            self.assertNotIn("dpi", output.info)

    def test_high_bit_depth_requires_confirmation(self):
        parent = self.root
        for extension in ("png", "tif"):
            for channels in (1, 3, 4):
                with self.subTest(extension=extension, channels=channels):
                    self.root = parent / f"{extension}-{channels}"
                    self.root.mkdir()
                    (self.root / "items.json").write_text("[]", encoding="utf-8")
                    (self.root / "styles.json").write_text("{}", encoding="utf-8")
                    shape = (32, 32) if channels == 1 else (32, 32, channels)
                    pixels = np.full(shape, 33000, dtype=np.uint16)
                    master = self.root / f"master.{extension}"
                    self.assertTrue(cv2.imwrite(str(master), pixels))
                    project = {"master": master.name, "target_language": "en", "review_confirmed": "test"}
                    project_path = self.root / "project.json"
                    project_path.write_text(json.dumps(project), encoding="utf-8")
                    result = subprocess.run(["uv", "run", "--offline", str(SCRIPTS / "master.py"), str(master)],
                                            capture_output=True, text=True, encoding="utf-8", check=True)
                    inspected = json.loads(result.stdout)
                    self.assertEqual(inspected["bits_per_channel"], 16)
                    self.assertEqual(inspected["sha256"], hashlib.sha256(master.read_bytes()).hexdigest())
                    self.assertIn("warning", result.stderr)
                    self.assertIn("confirmation required", self.run_script("render.py", success=False).stderr)
                    project["bit_depth_conversion_confirmed"] = hashlib.sha256(master.read_bytes()).hexdigest()
                    project_path.write_text(json.dumps(project), encoding="utf-8")
                    self.run_script("render.py")
                    self.run_script("verify.py")
                    with Image.open(self.root / "out" / "master_en.png") as output:
                        self.assertEqual(np.asarray(output).dtype, np.uint8)
                        self.assertEqual(np.asarray(output).flat[0], 128)
                    pixels.flat[0] = 10000
                    self.assertTrue(cv2.imwrite(str(master), pixels))
                    self.assertIn("confirmation required", self.run_script("render.py", success=False).stderr)
        self.root = parent

    def test_float_master_is_not_silently_converted(self):
        master = self.root / "float.tif"
        Image.fromarray(np.full((32, 32), 0.5, dtype=np.float32)).save(master)
        (self.root / "project.json").write_text(json.dumps({"master": master.name, "target_language": "en", "review_confirmed": "test",
                                                             "bit_depth_conversion_confirmed": hashlib.sha256(master.read_bytes()).hexdigest()}),
                                                encoding="utf-8")
        result = subprocess.run(["uv", "run", "--offline", str(SCRIPTS / "master.py"), str(master)],
                                capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(result.stdout)["bits_per_channel"], 32)
        self.assertFalse(json.loads(result.stdout)["conversion_supported"])
        self.assertIn("automatic conversion is unsupported", result.stderr)
        self.assertIn("unsupported 32-bit", self.run_script("render.py", success=False).stderr)

    def test_16_bit_grayscale_alpha(self):
        master = self.root / "gray-alpha.png"
        with master.open("wb") as stream:
            png.Writer(32, 32, greyscale=True, alpha=True, bitdepth=16).write(stream, [[33000, 10000] * 32 for row in range(32)])
        result = subprocess.run(["uv", "run", "--offline", str(SCRIPTS / "master.py"), str(master)],
                                capture_output=True, text=True, encoding="utf-8", check=True)
        info = json.loads(result.stdout)
        self.assertTrue(info["conversion_supported"])
        (self.root / "project.json").write_text(json.dumps({"master": master.name, "target_language": "en", "review_confirmed": "test",
                                                             "bit_depth_conversion_confirmed": info["sha256"]}), encoding="utf-8")
        self.run_script("render.py")
        self.run_script("verify.py")
        with Image.open(self.root / "out" / "gray-alpha_en.png") as output:
            self.assertEqual(output.mode, "LA")
            self.assertEqual(output.getpixel((0, 0)), (128, 39))

    def test_signed_16_bit_is_not_silently_converted(self):
        master = self.root / "signed.tif"
        tifffile.imwrite(master, np.full((32, 32), -100, dtype=np.int16))
        result = subprocess.run(["uv", "run", "--offline", str(SCRIPTS / "master.py"), str(master)],
                                capture_output=True, text=True, encoding="utf-8", check=True)
        info = json.loads(result.stdout)
        self.assertEqual(info["bits_per_channel"], 16)
        self.assertFalse(info["conversion_supported"])
        (self.root / "project.json").write_text(json.dumps({"master": master.name, "target_language": "en", "review_confirmed": "test",
                                                             "bit_depth_conversion_confirmed": info["sha256"]}), encoding="utf-8")
        self.assertIn("unsupported 16-bit", self.run_script("render.py", success=False).stderr)

    @unittest.skipUnless(CMYK_MASTER.exists(), "CMYK test master is not available")
    def test_16_bit_cmyk_tiff(self):
        with Image.open(CMYK_MASTER) as master:
            profile = master.info["icc_profile"]
        master = self.root / "cmyk16.tif"
        tifffile.imwrite(master, np.full((32, 32, 4), 33000, dtype=np.uint16), photometric="separated",
                         extratags=[(34675, "B", len(profile), profile, False)])
        result = subprocess.run(["uv", "run", "--offline", str(SCRIPTS / "master.py"), str(master)],
                                capture_output=True, text=True, encoding="utf-8", check=True)
        info = json.loads(result.stdout)
        self.assertTrue(info["conversion_supported"])
        (self.root / "project.json").write_text(json.dumps({"master": master.name, "target_language": "en", "review_confirmed": "test",
                                                             "bit_depth_conversion_confirmed": info["sha256"]}), encoding="utf-8")
        self.run_script("render.py")
        self.run_script("verify.py")
        with Image.open(self.root / "out" / "cmyk16_en.tif") as output:
            self.assertEqual(output.mode, "CMYK")
            self.assertEqual(output.info.get("icc_profile"), profile)
            self.assertEqual(np.asarray(output).flat[0], 128)


if __name__ == "__main__":
    unittest.main()
"""The Paddle model sets the skill offers: their models, the languages they read, where they live and what they must hash to."""
import os

from runtime import HOME, intact

ROOT = os.path.join(HOME, "paddle")  # given to PaddleX as its cache home; it keeps each model in official_models/<name>
FILES = ("inference.json", "inference.pdiparams", "inference.yml")
MODELS = {  # name: (MB to download, SHA-256 over FILES)
    "PP-OCRv6_tiny_det": (2, "98324cb7c5112cb08a9dbcf912d6d5fa959525a0c4212af9b588f6e363cf6368"),
    "PP-OCRv6_tiny_rec": (5, "ab3cfc28f293ae98947bc2e5f43d427dd3358e4aa949c8504143ff5cb812bc0f"),
    "PP-OCRv6_small_det": (10, "3762513ae41d71644132e639a1ae59afb249387c1021eeace6a660df7cf20520"),
    "PP-OCRv6_small_rec": (21, "e08d3440ad78122b3956cd8da1cc0c733d0fad8b00c9c3b81b163c204d2df4f0"),
    "PP-OCRv6_medium_det": (62, "392084fac40f65dac509195c13b1e8feeb313ef1dfcc2d82a5fda2dff428a6a2"),
    "PP-OCRv6_medium_rec": (77, "239981523f0995ac30f4ea95275b8cdbf641ca6d54fca29b6896cc32fe86a984"),
    "PP-OCRv5_server_det": (88, "4b061e5e472144fc5be2f95fdd08510687b4da509a64ab5a54c0212129f2baef"),
    "korean_PP-OCRv5_mobile_rec": (14, "14a244a3078ab291142c831ad072830e77d4afc2d4d04a3a049a91314b040a3d"),
    "eslav_PP-OCRv5_mobile_rec": (8, "3b0b075971a287f91423e570ba0738d5c4f66fa0d40f71300b5199c23cbe53d7"),
    "cyrillic_PP-OCRv5_mobile_rec": (8, "cc1845a867eab9438e379d4104d03b250fe749523463b5bc57270800c1e951e7"),
    "arabic_PP-OCRv5_mobile_rec": (8, "892207f5188015f229d3f52be7e714e22de7c204bbb223edffcf3b269a273499"),
    "devanagari_PP-OCRv5_mobile_rec": (8, "9e5ee00cb1c5f627ac42f8f5dadf7a68f78e44b10e5a0bab3e4ab796de3dd8ea"),
    "th_PP-OCRv5_mobile_rec": (8, "cd71e9a2706c0d115a57bd380ddddc8b8a9cfbbc183893f990f80b8eb656a4e1"),
    "el_PP-OCRv5_mobile_rec": (8, "bb40373e28a873cc5e61fdb868c4f81988003ca1e0ffed8c0ac4d52d18e48627"),
    "ta_PP-OCRv5_mobile_rec": (8, "7015426daa78ecad82043308bf6854e17ae5c9c036f49a5fe0880aaddfda113f"),
    "te_PP-OCRv5_mobile_rec": (8, "6ac88ac79fc0c1e7960d3a149e55b00c62995946e0b2d3970ab50a83190f19b9"),
}
# languages are lower-case BCP 47 tags, or primary subtags standing for every tag that starts with them
GENERAL = ("zh", "en", "ja", "af", "az", "bs", "ca", "cs", "cy", "da", "de", "es", "et", "eu", "fi", "fr", "ga", "gl", "hr", "hu", "id", "is", "it", "ku",
           "la", "lb", "lt", "lv", "mi", "ms", "mt", "nl", "no", "oc", "pl", "pt", "qu", "rm", "ro", "sk", "sl", "sq", "sr-latn", "sv", "sw", "tl", "tr",
           "uz", "vi")
SETS = {  # name: (detection model, recognition model, languages)
    "tiny": ("PP-OCRv6_tiny_det", "PP-OCRv6_tiny_rec", GENERAL),
    "small": ("PP-OCRv6_small_det", "PP-OCRv6_small_rec", GENERAL),
    "medium": ("PP-OCRv6_medium_det", "PP-OCRv6_medium_rec", GENERAL),
    "korean": ("PP-OCRv5_server_det", "korean_PP-OCRv5_mobile_rec", ("ko", "en")),
    "eslav": ("PP-OCRv5_server_det", "eslav_PP-OCRv5_mobile_rec", ("ru", "uk", "be", "en")),
    "cyrillic": ("PP-OCRv5_server_det", "cyrillic_PP-OCRv5_mobile_rec",
                 ("bg", "sr", "mk", "mn", "kk", "ky", "tg", "tt", "ba", "cv", "abq", "ady", "ava", "bua", "che", "dar", "inh", "kaa", "kbd", "kv", "lbe",
                  "lez", "mhr", "mo", "os", "sah", "tab", "tyv", "udm", "xal", "en")),
    "arabic": ("PP-OCRv5_server_det", "arabic_PP-OCRv5_mobile_rec", ("ar", "fa", "ur", "ug", "ps", "sd", "bal", "en")),
    "devanagari": ("PP-OCRv5_server_det", "devanagari_PP-OCRv5_mobile_rec",
                   ("hi", "mr", "ne", "sa", "bh", "mai", "ang", "bgc", "bho", "gom", "mah", "new", "sck", "en")),
    "thai": ("PP-OCRv5_server_det", "th_PP-OCRv5_mobile_rec", ("th", "en")),
    "greek": ("PP-OCRv5_server_det", "el_PP-OCRv5_mobile_rec", ("el", "en")),
    "tamil": ("PP-OCRv5_server_det", "ta_PP-OCRv5_mobile_rec", ("ta", "en")),
    "telugu": ("PP-OCRv5_server_det", "te_PP-OCRv5_mobile_rec", ("te", "en")),
}


def folder(model):
    return os.path.join(ROOT, "official_models", model)


def installed(model):
    return intact(MODELS[model][1], *(os.path.join(folder(model), name) for name in FILES))


def reads(name, lang):
    """Whether the model set reads a language given as a BCP 47 tag such as en-US or zh-Hans."""
    tag = lang.strip().lower()
    return tag in SETS[name][2] or tag.split("-")[0] in SETS[name][2]

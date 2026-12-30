"""HarfBuzz shaping and FreeType glyph-ID rasterisation (portable wheels)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import freetype
import uharfbuzz as hb
from fontTools.ttLib import TTFont
import numpy as np
from app.utils import raster
from app.domain import variation_pairs

SCRIPT_TAGS = {"Han": "Hani", "Hiragana": "Hira", "Katakana": "Kana", "Hangul": "Hang", "Latin": "Latn"}


class FontShaper:
    def __init__(self, path: Path):
        if path.suffix.lower() not in {".ttf", ".otf"} or path.stat().st_size > 40 * 1024 * 1024:
            raise ValueError("Unsupported or excessive font file")
        self.data = path.read_bytes()
        self.checksum = hashlib.sha256(self.data).hexdigest()
        self.font = hb.Font(hb.Face(self.data))
        self.upem = self.font.face.upem
        if not 16 <= self.upem <= 16384:
            raise ValueError('Invalid font units per em')
        self.font.scale = (self.upem, self.upem)
        self.face = freetype.Face(str(path))
        with TTFont(path, lazy=True) as tt:
            self.names = tt.getGlyphOrder()
            self.gsub = {item.FeatureTag for item in tt["GSUB"].table.FeatureList.FeatureRecord} \
                if "GSUB" in tt and tt["GSUB"].table.FeatureList else set()

    def shape(self, text: str, *, locale: str | None = None, script: str | None = None,
              vertical: bool = False, features: dict | None = None):
        if not text or len(text) > 32:
            raise ValueError("Shape one bounded Unicode sequence")
        pairs = variation_pairs(text)
        if pairs is None or any(not self.font.get_variation_glyph(base, selector) for base, selector in pairs):
            return None
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        if locale:
            buffer.language = locale
        if script:
            buffer.script = SCRIPT_TAGS.get(script, script)
        buffer.direction = "ttb" if vertical else "ltr"
        enabled = {"locl": 1, "vert": int(vertical and "vert" in self.gsub), "vrt2": 0, **(features or {})}
        if enabled["vert"] and enabled["vrt2"]:
            raise ValueError("Choose one vertical substitution strategy")
        hb.shape(self.font, buffer, enabled)
        if any(info.codepoint == 0 for info in buffer.glyph_infos):
            return None
        return buffer, {"engine": "harfbuzz-freetype", "harfbuzz_version": hb.version_string(),
                        "source_sequence": text, "font_glyph_ids": [i.codepoint for i in buffer.glyph_infos],
                        "glyph_names": [self.names[i.codepoint] for i in buffer.glyph_infos],
                        "features": enabled, "locale": locale, "script": script,
                        "direction": "ttb" if vertical else "ltr", "font_sha256": self.checksum}

    def render(self, text: str, *, size: int = 768, **options):
        result = self.shape(text, **options)
        if result is None:
            return None
        buffer, metadata = result
        pixels = round(size * 0.82)
        self.face.set_pixel_sizes(0, pixels)
        factor = pixels / self.upem
        tiles = []
        pen_x = pen_y = 0
        for info, position in zip(buffer.glyph_infos, buffer.glyph_positions):
            extents = self.font.get_glyph_extents(info.codepoint)
            if extents and (max(abs(extents.width),abs(extents.height))*factor > 16000 or abs(extents.width*extents.height)*factor**2 > 32_000_000):
                raise ValueError('Excessive glyph raster bounds')
            self.face.load_glyph(info.codepoint, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
            slot = self.face.glyph
            bitmap = slot.bitmap
            if bitmap.width and bitmap.rows:
                mask = np.frombuffer(bytes(bitmap.buffer), np.uint8).reshape(bitmap.rows, abs(bitmap.pitch))[:, :bitmap.width]
                x = round((pen_x + position.x_offset) * factor) + slot.bitmap_left
                y = -round((pen_y + position.y_offset) * factor) - slot.bitmap_top
                tiles.append((mask, x, y))
            pen_x += position.x_advance
            pen_y += position.y_advance
        if not tiles:
            return None
        left = min(x for mask, x, y in tiles)
        top = min(y for mask, x, y in tiles)
        right = max(x + mask.shape[1] for mask, x, y in tiles)
        bottom = max(y + mask.shape[0] for mask, x, y in tiles)
        if max(right-left,bottom-top) > 16000 or (right-left)*(bottom-top) > 32_000_000:
            raise ValueError('Excessive composed glyph bounds')
        ink = np.zeros((bottom - top, right - left), np.uint8)
        for mask, x, y in tiles:
            area = ink[y-top:y-top+mask.shape[0], x-left:x-left+mask.shape[1]]
            np.maximum(area, mask, out=area)
        fit = min(1, size * 0.88 / max(ink.shape))
        if fit < 1:
            ink = raster.resize(ink, max(1, round(ink.shape[1]*fit)), max(1, round(ink.shape[0]*fit)))
        dx, dy = (size-ink.shape[1])//2, (size-ink.shape[0])//2
        if options.get("locale", "") == "ja-JP" and text in "、。":
            dx, dy = (round(size * 0.78)-ink.shape[1]//2, round(size * 0.22)-ink.shape[0]//2) if options.get("vertical") else (round(size*0.22)-ink.shape[1]//2, round(size*0.78)-ink.shape[0]//2)
        image = np.zeros((size, size, 4), np.uint8)
        y, x = max(0, -dy), max(0, -dx)
        target = image[max(0, dy):max(0, dy+ink.shape[0]), max(0, dx):max(0, dx+ink.shape[1])]
        coverage = ink[y:y+target.shape[0], x:x+target.shape[1], None].astype(np.uint16)
        target[:] = (coverage * np.array([23, 27, 26, 255], np.uint16) + 127) // 255
        return raster.png(image), metadata

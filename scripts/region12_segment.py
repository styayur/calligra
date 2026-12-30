"""Edition-specific page segmentation and conservative, provisional Han labels."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

import numpy as np
from visual_raster import raster
import regex

from historical_packs import ROOT  # sets up the repository's API imports
from app.services import historical_ocr as ocr


def _average(profile, size):
    return np.convolve(profile, np.ones(size) / size, mode="same")


def _peak(profile, start, end):
    return start + int(profile[start:end].argmax())


def _gap(profile, expected, radius):
    """Seek a local valley without drifting to whitespace within a character."""
    center = round(expected)
    left, right = max(center - radius, 0), min(center + radius + 1, len(profile))
    penalty = .15 * ((np.arange(left, right) - center) / radius) ** 2
    return left + int((profile[left:right] + penalty).argmin())


def korean_boxes(pixels):
    """The two Goryeosa volumes have nine columns of seventeen full-size characters."""
    height, width = pixels.shape
    if width != 1500 or not 1950 <= height <= 2300:
        return
    ink = pixels < 128
    lines = _average(ink.mean(axis=1), 10)
    top = _peak(lines, 210, 470)
    bottom = _peak(lines, height - 340, height - 70)
    if min(lines[top], lines[bottom]) < .3 or not 1450 < bottom - top < 1660:
        return
    edges = _average(ink[top+50:bottom-50].mean(axis=0), 8)
    outer = max((_peak(edges, 50, 220), _peak(edges, 1280, 1450)), key=edges.__getitem__)
    if edges[outer] < .36:
        return
    sign = 1 if outer < 750 else -1
    # Fit the grid locally. A page may be tilted on both axes and the folding
    # margin may move independently of the outer rule.
    bounds = []
    for col in range(9):
        x = outer + sign * (13 + 146 * col + 73)
        local = _average(ink[:, max(0, x-90):x+90].mean(axis=1), 8)
        y0 = _peak(local, top-30, top+31) + 9
        y1 = _peak(local, bottom-30, bottom+31) - 10
        bounds.append(np.linspace(y0, y1, 18))
    for row in range(17):
        mid = round(top + (bottom - top) * (row + .5) / 17)
        vertical = _average(ink[mid-118:mid+118].mean(axis=0), 9)
        rule = _peak(vertical, outer-39, outer+40)
        if vertical[rule] < .48:
            continue
        cuts = [rule + sign * 12]
        for col in range(1, 10):
            expected = rule + sign * (12 + col * 146)
            pos = _gap(vertical, np.clip(expected, 1, width - 2), 26)
            cuts.append(pos)
        for col in range(9):
            left, right = sorted(cuts[col:col+2])
            # Exclude the interior hairlines from the crop on both sides.
            left, right = left + 4, right - 4
            if right - left < 104:
                continue
            y = bounds[col]
            lo, hi = round(y[row]), round(y[row + 1])
            segment = ink[lo-22:hi+22, left:right]
            profile = _average(segment.mean(axis=1), 3)
            y0 = lo - 22 + _gap(profile, 22, 15)
            y1 = lo - 22 + _gap(profile, hi - lo + 22, 15)
            if 68 <= y1 - y0 <= 117:
                yield left, y0, right, y1


PLATES = {
    # Columns and rows per half-leaf, with horizontal and vertical insets.
    "200350720": (7, 15, .072, .033),
    "200351946": (5, 8, .025, .004),
    "200352400": (4, 8, .018, .020),
}
LIGHT_PAPER = {"200335315", "200325808", "200353385"}


def _sutra(pixels, key):
    if key == "200353385":
        # Qian Chenqun. Follow the two horizontal rules, with 13 rows between.
        ink = pixels < 121
        profile = ink[:, 325:1940].mean(axis=1)
        top = _peak(profile, 350, 590)
        bottom = _peak(profile, 2220, 2460)
        if profile[top] > .25 and profile[bottom] > .25:
            yield from _grid(pixels, 288, top+10, 1980, bottom-9, 10, 13, False)
        return
    if key == "200335315":
        # Wen Zhenmeng, two regular six-column panels on light paper.
        for left in (1603, 664):
            yield from _grid(pixels, left, 414, left + 789, 1954, 6, 15, False)
        return
    if key == "200325808":
        for left in (1464, 337):
            yield from _grid(pixels, left, 435, left + 983, 2042, 8, 22, False)
        return
    dark = pixels < 104
    center = pixels.shape[1] // 2
    # Two albums on dark paper, with different decorative borders.
    xmask = dark[370:1780].mean(axis=0) > .5
    left = right = center
    while left > 50 and xmask[left]:
        left -= 1
    while right < len(xmask) - 50 and xmask[right]:
        right += 1
    ys = np.flatnonzero(dark[:, center-455:center+455].mean(axis=1) > .5)
    if len(ys) < 1500 or right - left < 1500:
        return
    top, bottom = int(ys[0]), int(ys[-1])
    dx, dy = right - left, bottom - top
    if key == "200326982":
        for offset in (.514, .008):
            x = left + offset * dx
            yield from _grid(pixels, x, top + .184 * dy, x + .48 * dx, top + .883 * dy, 5, 15, True)
    elif key == "200351280":
        for offset in (.52, .081):
            x = left + offset * dx
            yield from _grid(pixels, x, top + .119 * dy, x + .395 * dx, top + .907 * dy, 8, 20, True)


def _jiucheng(pixels):
    """Follow the bright mounted rules on either side of each column."""
    if pixels.shape != (2292, 3054):
        return
    ink = pixels > 113
    for origin in (1626, 610):
        vertical = _average(ink[365:1860].mean(axis=0), 4)
        rules = []
        for expected in range(origin, origin + 829, 207):
            # The light backing starts outside the ruled rectangle. Locate
            # the frame first so that backing pixels cannot win the peak.
            left, right = expected - 40, expected + 40
            if expected == origin:
                dark = np.flatnonzero(vertical[left:right] < .30)
                if not len(dark):
                    break
                left += int(dark[0])
            elif expected == origin + 828:
                dark = np.flatnonzero(vertical[left:right] < .30)
                if not len(dark):
                    break
                right = left + int(dark[-1]) + 1
            rules.append(_peak(vertical, left, right))
        if len(rules) != 5 or not all(180 <= b-a <= 232 for a, b in zip(rules, rules[1:])):
            continue
        for col in reversed(range(4)):
            x, right = rules[col]+8, rules[col+1]-8
            profile = _average(ink[:, x:right].mean(axis=1), 4)
            top = _peak(profile, 322, 363) + 7
            bottom = _peak(profile, 1876, 1917) - 7
            cuts = [top] + [_gap(profile, top+(bottom-top)*i/7, 44) for i in range(1, 7)] + [bottom]
            for y, end in zip(cuts, cuts[1:]):
                yield x, y, right, end


def chinese_boxes(pixels, key):
    """Locate the two dark panels independently, then refine along local gutters."""
    if key == "200351494":
        yield from _jiucheng(pixels)
        return
    if key not in PLATES:
        yield from _sutra(pixels, key)
        return
    columns, rows, margin_x, margin_y = PLATES[key]
    height, width = pixels.shape
    dark = pixels < 118
    for center in (.66, .34):
        # In these albums the calibration target and catalogue slip are outside
        # the page. Require broad, dense rectangular panels in the book itself.
        origin = round(width * center)
        profile = dark[:, origin-180:origin+180].mean(axis=1)
        ys = np.flatnonzero(profile > .45)
        ys = ys[(ys > .075 * height) & (ys < .90 * height)]
        if len(ys) < .48 * height:
            continue
        y0, y1 = int(ys[0]), int(ys[-1])
        present = dark[y0+40:y1-40].mean(axis=0) > .38
        left = right = origin
        while left > (.50 if center > .5 else .074) * width and present[left]:
            left -= 1
        while right < (.93 if center > .5 else .50) * width and present[right]:
            right += 1
        if not .21 * width <= right - left <= .39 * width:
            continue
        a, b = (right - left) * margin_x, (y1 - y0) * margin_y
        yield from _grid(pixels, left+a, y0+b, right-a, y1-b, columns, rows, True)


def _grid(pixels, x0, y0, x1, y1, columns, rows, reverse):
    xs = np.linspace(x0, x1, columns + 1).round().astype(int).tolist()
    ys = np.linspace(y0, y1, rows + 1).round().astype(int).tolist()
    w, h = xs[1] - xs[0], ys[1] - ys[0]
    block = pixels[ys[0]:ys[-1], xs[0]:xs[-1]]
    ink = block > 114 if reverse else block < 126
    xp = _average(ink.mean(axis=0), max(3, w // 22))
    cuts = [0] + [_gap(xp, x - xs[0], round(w * .20)) for x in xs[1:-1]] + [block.shape[1]]
    for col in reversed(range(columns)):
        x, right = cuts[col:col+2]
        yp = _average(ink[:, x:right].mean(axis=1), max(3, h // 34))
        levels = [0] + [_gap(yp, y - ys[0], round(h * .21)) for y in ys[1:-1]] + [block.shape[0]]
        for y, bottom in zip(levels, levels[1:]):
            profile = _average(ink[y:bottom].mean(axis=0), max(3, w // 34))
            a = _gap(profile, x, round(w * .12)) if x else 0
            b = _gap(profile, right, round(w * .12)) if right < block.shape[1] else right
            yield xs[0] + a, ys[0] + y, xs[0] + b, ys[0] + bottom


def ink_mask(array, rubbing):
    """Black-ink alpha, preserving each native sample and source coordinates."""
    if rubbing:
        # Separate the warm paper from its charcoal ground at the local scale.
        ground, paper = np.percentile(array, (28, 98))
        if paper - ground < 42:
            return None
        alpha = (array.astype(np.float32) - ground - 17) * (255 / (paper - ground - 22))
    elif rubbing is None:
        # Handwritten ink over warm, low-contrast paper.
        ink, ground = np.percentile(array, (2, 76))
        if ground - ink < 58:
            return None
        alpha = (ground - array.astype(np.float32) - 24) * (255 / (ground - ink - 30))
    else:
        alpha = (234 - array.astype(np.float32)) * 1.22
        # Some columns abut a thin vertical rule. Suppress only isolated,
        # narrow, near-straight edge marks with a clear gap to the body.
        for view in (alpha, alpha[:, ::-1]):
            profile = (view[:, :14] > 108).mean(axis=0)
            peak = int(profile[:10].argmax())
            if profile[peak] >= .18 and np.count_nonzero(profile[:peak+1] > .05) <= 4:
                for stop in range(peak + 1, peak + 4):
                    if profile[stop:stop+2].max() < .022:
                        view[:, :stop] = 0
                        break
    return np.clip(alpha, 0, 255).astype(np.uint8)


def quality(mask):
    if mask is None:
        return "low_contrast"
    ink = mask > 108
    if not .057 <= ink.mean() <= .44:
        return "density"
    if max(edge.mean() for edge in (ink[:2], ink[-2:], ink[:, :2], ink[:, -2:])) > .095:
        return "edge"
    rows, cols = ink.mean(axis=1), ink.mean(axis=0)
    if (rows > .03).mean() < .39 or (cols > .03).mean() < .41:
        return "extent"
    return None


class Consensus:
    """Reuse verified runtime assets. Neither model is a reference transcription."""

    def __init__(self, root: Path = ROOT / "work/ocr-fetched"):
        import onnxruntime as ort

        self.sessions = {}
        self.alphabets = {}
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        for key in ("hanmun_ko", "ppocr_zh"):
            profile = ocr.PROFILES[key]
            self.alphabets[key] = json.loads(profile.alphabet.read(root))
            self.sessions[key] = ort.InferenceSession(profile.model.read(root), sess_options=options,
                                                     providers=["CPUExecutionProvider"])
        self.alphabets["ppocr_zh"].append(" ")

    def label(self, mask, counts, catalogue=False):
        # Use a square recognition view for horizontally stretched scans. The
        # actual asset is the native mask. The second recognizer has a dynamic
        # width axis, so only 16 columns of right padding are needed here.
        crop = raster.resize(255 - mask, 58, 58, kernel="cubic")
        tile = np.pad(crop, 3, constant_values=255)
        first, confidence = ocr._hanmun(self.sessions["hanmun_ko"], tile, self.alphabets["hanmun_ko"])
        if confidence < .8 or not regex.fullmatch(r"\p{Unified_Ideograph}", first):
            if catalogue:
                return "", 0, *self.paddle(tile)
            counts["hanmun_abstain"] += 1
            return None
        second, score = self.paddle(tile)
        if catalogue:
            return first, int(confidence * 100), second, score
        if not second:
            counts["ppocr_length"] += 1
            return None
        if second != first or score < 75:
            counts["disagree_or_weak"] += 1
            return None
        return first, int(confidence * 100), score

    def paddle(self, tile):
        pixels = np.zeros((1, 3, 48, 64), dtype=np.float32)
        pixels[0, :, :, :48] = np.asarray(raster.resize(tile, 48, 48, kernel="cubic"), dtype=np.float32) / 127.5 - 1
        session = self.sessions["ppocr_zh"]
        sequence = session.run(None, {session.get_inputs()[0].name: pixels})[0][0]
        indices = sequence.argmax(axis=1)
        # Reject extra CTC tokens, even repeats separated by a blank.
        starts = np.flatnonzero((indices != 0) & (np.r_[0, indices[:-1]] != indices))
        if len(starts) != 1:
            return "", 0
        t = starts[0]
        token = indices[t]
        second = self.alphabets["ppocr_zh"][token - 1]
        score = sequence[t, token]
        return second, int(score * 100)

    def extract(self, pixels, boxes, rubbing, catalogue=False):
        result = []
        counts = Counter()
        for x, y, right, bottom in boxes:
            if not (0 <= x < right <= pixels.shape[1] and 0 <= y < bottom <= pixels.shape[0]):
                raise ValueError("Invalid computed image crop")
            mask = ink_mask(pixels[y:bottom, x:right], rubbing)
            reason = quality(mask)
            if reason:
                counts[reason] += 1
                if catalogue:
                    result.append(None)
                continue
            label = self.label(mask, counts, catalogue)
            if label:
                result.append([*label, x, y, right - x, bottom - y])
                counts["evaluated" if catalogue else "consensus"] += 1
        return result, counts

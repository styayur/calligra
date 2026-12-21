"""Check machine readings against the transcription printed in each NPM PDF."""
from collections import Counter, defaultdict

import regex


def transcription(reader):
    pages = [p for p in reader.pages if not p.images]
    appendix = "\n".join(p.extract_text() for p in pages)
    if "CC BY 4.0" not in appendix:
        raise ValueError("Missing attribution in document")
    text = appendix.split("Transcriptions", 1)[1].split("授權與引用", 1)[0]
    text = regex.sub(r"文物統一編號\s*釋文|(?:故書|中書|贈拓)\d+N\d+|（[^）]*）", "", text)
    return "".join(regex.findall(r"[\p{Unified_Ideograph}□�]", text))


def _votes(cell):
    if not cell:
        return set()
    first, a, second, b = cell[:4]
    return {c for c, score in ((first, a), (second, b))
            if score >= 80 and regex.fullmatch(r"\p{Unified_Ideograph}", c)}


def align(reference, pages):
    """Find local exact anchors. Never assign a catalogue character by position alone."""
    positions = defaultdict(list)
    for index, char in enumerate(reference):
        positions[char].append(index)
    cells = [cell for page in pages for cell in page["labels"]]
    offsets = [[pos - i for char in _votes(cell) for pos in positions[char]] for i, cell in enumerate(cells)]
    accepted = []
    claimed = set()
    for i, cell in enumerate(cells):
        accepted.append(None)
        if not cell:
            continue
        first, a, second, b = cell[:4]
        neighbours = Counter(shift for j in range(max(i - 10, 0), min(i + 11, len(cells))) if i != j
                             for shift in offsets[j])
        best = neighbours.most_common(2)
        strong = best and best[0][1] >= 4 and (len(best) == 1 or best[0][1] > best[1][1])
        if strong:
            index = i + best[0][0]
            if not 0 <= index < len(reference) or index in claimed:
                continue
            text = reference[index]
            if text not in _votes(cell):
                continue
            claimed.add(index)
            accepted[-1] = (text, index, best[0][1])
        elif first and first == second and a >= 90 and b >= 90:
            accepted[-1] = (first, None, 0)
    return accepted

"""Independent geometric test rasters in an NCCU-compatible directory layout."""
import numpy as np
from app.utils import raster
import cv2


def make_cursive_fixture(root):
    for character in "春山":
        for index, directory in enumerate((character, character + "2")):
            target = root / "Test" / directory
            target.mkdir(parents=True)
            image = np.zeros((96, 96), np.uint8)
            line = np.array([(16, 28 + index * 3), (74, 28), (32, 77), (66, 62)], np.int32)
            cv2.polylines(image, [line], False, 255, thickness=6)
            if character == "春":
                cv2.rectangle(image, (35, 37), (56, 65), 255, thickness=3)
            (target / f"fixture-{index}.png").write_bytes(raster.png(image))
    return root

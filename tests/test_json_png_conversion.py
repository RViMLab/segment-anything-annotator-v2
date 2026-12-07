"""Pixel-level overlap checks and CLI conversion on temporary datasets."""

from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from convert_json_png import colour_preview, main, parse_order, rasterize


def rectangle(group, box=(2, 2, 9, 9)):
    x1, y1, x2, y2 = box
    return {"group_id": group, "label": f"User class {group}",
            "shape_type": "polygon",
            "points": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]}


def document(shapes):
    return {"imageWidth": 16, "imageHeight": 16, "shapes": shapes}


class MaskConversionTests(unittest.TestCase):
    def test_default_preserves_json_order_for_any_class(self):
        for group in (0, 2, 3, 5, 7, 8, 13, 255):
            for pair in ((1, group), (group, 1)):
                with self.subTest(pair=pair):
                    data = document([rectangle(value) for value in pair])
                    before = deepcopy(data)
                    mask = rasterize(data)
                    self.assertEqual(mask.getpixel((6, 6)), pair[-1])
                    self.assertEqual(mask.getpixel((0, 0)), 0)
                    self.assertEqual(data, before)

    def test_custom_order_overrides_json_order(self):
        for pair in ((1, 7), (7, 1)):
            with self.subTest(pair=pair):
                data = document([rectangle(value) for value in pair])
                self.assertEqual(rasterize(data, [1, 7]).getpixel((6, 6)), 7)
                self.assertEqual(rasterize(data, [7, 1]).getpixel((6, 6)), 1)

    def test_omitted_classes_stay_below_listed_classes(self):
        data = document([rectangle(7), rectangle(13), rectangle(8)])
        self.assertEqual(rasterize(data, [7]).getpixel((6, 6)), 7)
        self.assertEqual(rasterize(data, []).getpixel((6, 6)), 8)

    def test_parts_preserve_hole_and_union_same_class(self):
        ring = [rectangle(7, box) for box in
                ((2, 2, 12, 4), (2, 10, 12, 12), (2, 5, 4, 9), (10, 5, 12, 9))]
        for order in (None, [7]):
            mask = rasterize(document(ring), order)
            for y in range(16):
                for x in range(16):
                    expected = 7 if (2 <= x <= 12 and 2 <= y <= 12
                                     and not (5 <= x <= 9 and 5 <= y <= 9)) else 0
                    self.assertEqual(mask.getpixel((x, y)), expected)

    def test_all_nonzero_classes_have_visible_consistent_preview_colours(self):
        mask = Image.new("L", (256, 1))
        mask.putdata(range(256))
        first, second = colour_preview(mask), colour_preview(mask)
        self.assertEqual(first.mode, "RGB")
        self.assertEqual(first.tobytes(), second.tobytes())
        self.assertEqual(first.getpixel((0, 0)), (0, 0, 0))
        self.assertTrue(all(first.getpixel((value, 0)) != (0, 0, 0)
                            for value in range(1, 256)))

    def test_invalid_ids_and_orders_fail_explicitly(self):
        for value in (None, -1, 256, True, 1.5, "retina"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                rasterize(document([rectangle(value)]))
        for order in ("1,1", "1,no", "", "256", "1,"):
            with self.subTest(order=order), self.assertRaises(ValueError):
                parse_order(order)
        self.assertEqual(parse_order(" 7, 1, 13 "), [7, 1, 13])

    def test_cli_default_custom_and_interactive_write_correct_pngs(self):
        cases = [([], None, 1), (["--draw-order", "1,7"], None, 7),
                 (["--interactive"], "1,7", 7), (["--interactive"], "", 1)]
        for flags, answer, expected in cases:
            with self.subTest(flags=flags, answer=answer), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = root / "video" / "json" / "frame.json"
                source.parent.mkdir(parents=True)
                source.write_text(json.dumps(document([rectangle(7), rectangle(1)])))
                before = source.read_bytes()
                with patch("builtins.input", return_value=answer), redirect_stdout(io.StringIO()):
                    main([str(root), *flags])
                with Image.open(root / "video" / "masks" / "frame.png") as mask:
                    self.assertEqual(mask.mode, "L")
                    self.assertEqual(mask.size, (16, 16))
                    self.assertEqual(mask.getpixel((6, 6)), expected)
                with Image.open(root / "video" / "vis_mask" / "frame.png") as preview:
                    self.assertEqual(preview.mode, "RGB")
                    self.assertNotEqual(preview.getpixel((6, 6)), (0, 0, 0))
                self.assertEqual(source.read_bytes(), before)

    def test_cli_accepts_direct_json_folder_and_video_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "video"
            folder = video / "json"
            folder.mkdir(parents=True)
            (folder / "frame.json").write_text(json.dumps(document([rectangle(13)])))
            for root in (folder, video):
                with redirect_stdout(io.StringIO()):
                    main([str(root)])
                self.assertTrue((video / "masks" / "frame.png").exists())

    def test_empty_input_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                main([tmp])
            self.assertEqual(error.exception.code, 1)


if __name__ == "__main__":
    unittest.main()

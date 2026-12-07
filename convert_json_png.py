"""Convert polygon JSONs to class-ID PNGs and coloured previews.

Default: draw polygons in JSON order; later polygons win overlaps.
Optional class order: bottom to top, with omitted classes drawn first.
"""

import argparse
import colorsys
import json
from pathlib import Path

from PIL import Image, ImageDraw


def class_id(value):
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
        raise ValueError(f"Invalid group_id {value!r}; expected an integer from 0 to 255")
    return value


def parse_order(text):
    try:
        order = [class_id(part.strip()) for part in text.split(",")]
    except ValueError as error:
        raise ValueError("Draw order must be comma-separated class IDs from 0 to 255") from error
    if len(order) != len(set(order)):
        raise ValueError("Draw order must not contain duplicate class IDs")
    return order


def rasterize(data, order=None):
    """Return an 8-bit mask without changing IDs or the input JSON."""
    width, height = data["imageWidth"], data["imageHeight"]
    if (isinstance(width, bool) or isinstance(height, bool)
            or not isinstance(width, int) or not isinstance(height, int)
            or width <= 0 or height <= 0):
        raise ValueError("imageWidth and imageHeight must be positive integers")
    shapes = list(data["shapes"])
    for shape in shapes:
        class_id(shape.get("group_id"))
        if shape.get("shape_type", "polygon") not in (None, "polygon"):
            raise ValueError("Only polygon annotations are supported")
        if len(shape.get("points", [])) < 3:
            raise ValueError("A polygon must have at least three points")
    if order is not None:
        priorities = {value: index for index, value in enumerate(order)}
        shapes.sort(key=lambda shape: priorities.get(class_id(shape["group_id"]), -1))
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    for shape in shapes:
        points = [(int(x), int(y)) for x, y in shape["points"]]
        draw.polygon(points, fill=class_id(shape["group_id"]))
    return mask


def colour_preview(mask):
    """Use a consistent generated colour for each ID across converted files."""
    palette = [0, 0, 0]
    for value in range(1, 256):
        rgb = colorsys.hsv_to_rgb((value * 0.61803398875) % 1, 0.75, 1)
        palette.extend(round(channel * 255) for channel in rgb)
    preview = mask.copy()
    preview.putpalette(palette)
    return preview.convert("RGB")


def find_json_folders(roots):
    """Accept a JSON folder, a video folder, or a parent of video folders."""
    found = set()
    for root in roots:
        root = Path(root)
        if not root.is_dir():
            raise ValueError(f"Not a directory: {root}")
        if (root / "json").is_dir():
            candidates = [root / "json"]
        elif any(root.glob("*.json")):
            candidates = [root]
        else:
            candidates = [child / "json" for child in sorted(root.iterdir())
                          if child.is_dir() and (child / "json").is_dir()]
        found.update(folder.resolve() for folder in candidates)
    return sorted(found)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path,
                        help="JSON folder, video folder, or parent of video folders")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--draw-order", metavar="IDS",
                         help="Comma-separated class IDs, bottom to top (e.g. 1,7,3)")
    options.add_argument("--interactive", action="store_true",
                         help="Show classes found in JSONs and ask for a draw order")
    args = parser.parse_args(argv)
    try:
        order = parse_order(args.draw_order) if args.draw_order is not None else None
        folders = find_json_folders(args.roots)
        files = [path for folder in folders for path in sorted(folder.glob("*.json"))]
        if not files:
            raise ValueError("No annotation JSON files found")
        if args.interactive:
            classes = {}
            for path in files:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                for shape in data["shapes"]:
                    value = class_id(shape.get("group_id"))
                    classes.setdefault(value, set()).add(str(shape.get("label", "")))
            print("Classes found:")
            for value, labels in sorted(classes.items()):
                print(f"  {value}: {', '.join(sorted(labels))}")
            choice = input("Class IDs bottom to top, comma-separated; Enter keeps JSON order: ").strip()
            order = parse_order(choice) if choice else None
        print("Draw order: " + ("JSON order (later polygons win)" if order is None
                               else f"{order} bottom to top; omitted classes first"))
        print("Mask pixels equal group_id; 0 is also the unannotated background value.")
        for path in files:
            try:
                mask = rasterize(json.loads(path.read_text(encoding="utf-8-sig")), order)
            except (ValueError, KeyError, TypeError, OverflowError) as error:
                raise ValueError(f"{path}: {error}") from error
            output = path.parent.parent if path.parent.name.lower() == "json" else path.parent
            mask_folder, preview_folder = output / "masks", output / "vis_mask"
            mask_folder.mkdir(exist_ok=True)
            preview_folder.mkdir(exist_ok=True)
            mask.save(mask_folder / f"{path.stem}.png")
            colour_preview(mask).save(preview_folder / f"{path.stem}.png")
        print(f"Done: converted {len(files)} JSON files.")
    except (ValueError, KeyError, TypeError, OSError, EOFError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()

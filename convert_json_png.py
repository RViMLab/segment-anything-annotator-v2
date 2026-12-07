import os
import json
import numpy as np
from PIL import Image, ImageDraw

# CLASS PRIORITY (stacking)

PRIORITY = {
    1: 0,  # retina (bottom)
    2: 2,  # lighttorch
    3: 2,  # forceps
    5: 2,  # vitrector
}

# VISUALIZATION COLOR MAP

COLOR_MAP = {
    0: (0, 0, 0),         # background
    1: (220, 20, 60),     # retina
    2: (0, 255, 255),     # lighttorch
    3: (255, 255, 0),     # forceps
    5: (0, 255, 0),       # vitrector
}


# ROOT CONFIG

ROOT_PATHS = ["C:\\Users\\an24\\Documents\\PhD\\Moorfields\\Labels"]  # add more if needed

print(f"Rooth paths: {ROOT_PATHS}")

for root_path in ROOT_PATHS:

    video_folders = [
        f for f in os.listdir(root_path)
        if os.path.isdir(os.path.join(root_path, f))
    ]

    for video_folder in video_folders:

        print(f"Processing {video_folder}...")
        video_path = os.path.join(root_path, video_folder)
        json_path = os.path.join(video_path, "json")
        print(f"Looking for JSON files in {json_path}...")
        print(f"Found {len(os.listdir(json_path))} JSON files")
        

        mask_path = os.path.join(video_path, "masks")
        vis_path = os.path.join(video_path, "vis_mask")

        os.makedirs(mask_path, exist_ok=True)
        os.makedirs(vis_path, exist_ok=True)

        print(f"Output paths: {mask_path}, {vis_path}")

        filenames = [
            os.path.splitext(f)[0]
            for f in os.listdir(json_path)
            if f.endswith(".json")
        ]

        print(f"{video_folder} --> {len(filenames)} frames")

        for filename in filenames:

            # LOAD JSON
            with open(os.path.join(json_path, f"{filename}.json"), "r") as f:
                data = json.load(f)

            height = data["imageHeight"]
            width = data["imageWidth"]

            
            # CREATE EMPTY MASK
            mask = Image.new("L", (width, height), 0)
            draw = ImageDraw.Draw(mask)

            # SORT SHAPES BY PRIORITY
            shapes = data["shapes"]

            shapes_sorted = sorted(
                shapes,
                key=lambda s: PRIORITY.get(s["group_id"], 0)
            )

            # DRAW POLYGONS
            for shape in shapes_sorted:

                class_id = shape["group_id"]

                polygon = [
                    (int(x), int(y))
                    for x, y in shape["points"]
                ]

                draw.polygon(polygon, fill=class_id)

            # SAVE GRAYSCALE TRAINING MASK
            mask_np = np.array(mask, dtype=np.uint8)
            Image.fromarray(mask_np).save(
                os.path.join(mask_path, f"{filename}.png")
            )

            # CREATE RGB VISUAL MASK
            rgb_mask = np.zeros((height, width, 3), dtype=np.uint8)

            for class_id, color in COLOR_MAP.items():
                rgb_mask[mask_np == class_id] = color

            Image.fromarray(rgb_mask).save(
                os.path.join(vis_path, f"{filename}.png")
            )

print("Done")

from pathlib import Path


def calculate_preempt(ar):
    if ar < 5:
        return 1200 + 600 * (5 - ar) / 5

    return 1200 - 750 * (ar - 5) / 5


def load_beatmap_info(path):
    ar = 5.0

    with open(path, "r", encoding="utf-8-sig") as file:
        for line in file:
            line = line.strip()

            if line.startswith("ApproachRate:"):
                ar = float(line.split(":")[1])
                break

    return {
        "ar": ar,
        "preempt": calculate_preempt(ar),
    }

def load_beatmap(path):
    """
    Read basic hit object information from an .osu file.

    Returns circles, sliders and spinners in osu! coordinates.
    """

    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Beatmap not found: {path}")

    objects = []
    reading_objects = False

    with open(path, "r", encoding="utf-8-sig") as file:
        for line in file:
            line = line.strip()

            if line == "[HitObjects]":
                reading_objects = True
                continue

            if line.startswith("[") and reading_objects:
                break

            if not reading_objects or not line:
                continue

            parts = line.split(",")

            if len(parts) < 5:
                continue

            x = float(parts[0])
            y = float(parts[1])
            time = int(parts[2])
            object_type = int(parts[3])

            # Circle
            if object_type & 1:
                objects.append({
                    "type": "circle",
                    "x": x,
                    "y": y,
                    "time": time,
                })

            # Slider
            elif object_type & 2:
                curve = parts[5].split("|")

                control_points = [(x, y)]

                for point in curve[1:]:
                    px, py = point.split(":")
                    control_points.append((float(px), float(py)))

                slides = int(parts[6])
                pixel_length = float(parts[7])

                objects.append({
                    "type": "slider",
                    "x": x,
                    "y": y,
                    "time": time,
                    "control_points": control_points,
                    "slides": slides,
                    "pixel_length": pixel_length,
                })

            # Spinner
            elif object_type & 8:
                objects.append({
                    "type": "spinner",
                    "x": x,
                    "y": y,
                    "time": time,
                    "end_time": int(parts[5]),
                })

    return objects

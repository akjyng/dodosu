
from pathlib import Path
import dodosu_rs


def calculate_preempt(ar):
    if ar < 5:
        return 1200 + 600 * (5 - ar) / 5

    return 1200 - 750 * (ar - 5) / 5


def load_beatmap_info(path):
    ar = 5.0
    cs = 5.0

    with open(path, "r", encoding="utf-8-sig") as file:
        for line in file:
            line = line.strip()

            if line.startswith("ApproachRate:"):
                ar = float(line.split(":")[1])

            elif line.startswith("CircleSize:"):
                cs = float(line.split(":")[1])

    return {
        "ar": ar,
        "cs": cs,
        "preempt": calculate_preempt(ar),
    }


def load_beatmap(path):
    """
    Load hit objects from an .osu file.

    Rust handles object timing.
    Python handles the visual data.
    """

    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Beatmap not found: {path}")

    # Get accurate object timings from Rust.
    timed_objects = dodosu_rs.get_beatmap_objects(str(path))

    objects = []
    object_index = 0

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
            object_type = int(parts[3])

            if object_type & 1:
                obj = {
                    "type": "circle",
                    "x": x,
                    "y": y,
                }

            elif object_type & 2:
                curve = parts[5].split("|")

                control_points = [(x, y)]

                for point in curve[1:]:
                    px, py = point.split(":")
                    control_points.append((float(px), float(py)))

                slides = int(parts[6])
                pixel_length = float(parts[7])

                obj = {
                    "type": "slider",
                    "x": x,
                    "y": y,
                    "control_points": control_points,
                    "slides": slides,
                    "pixel_length": pixel_length,
                }

            elif object_type & 8:
                obj = {
                    "type": "spinner",
                    "x": x,
                    "y": y,
                }

            else:
                continue

            # Attach timing information from the matching Rust object.
            timing = timed_objects[object_index]

            obj["time"] = timing["start_time"]
            obj["end_time"] = timing["end_time"]
            obj["duration"] = timing["duration"]

            objects.append(obj)
            object_index += 1

    if object_index != len(timed_objects):
        raise ValueError(
            f"Object count mismatch: Python parsed {object_index}, "
            f"Rust parsed {len(timed_objects)}"
        )

    return objects

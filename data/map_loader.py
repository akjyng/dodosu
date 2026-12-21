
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


def load_beatmap(path, mod_bits=0, classic=True):
    """
    Load a processed beatmap using the Rust backend.

    Rust handles:
    - Object timing
    - Slider path calculation
    - Slider anchors and curve types
    - Slider ticks, repeats and tails
    - Stacking
    - Difficulty and object scaling

    Python receives the processed data for visualization.
    """

    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Beatmap not found: {path}")

    map_data = dodosu_rs.get_processed_beatmap(
        str(path),
        mod_bits,
        classic,
    )

    objects = []

    for rust_obj in map_data["objects"]:
        obj = dict(rust_obj)

        # Preserve the old timing field names.
        obj["time"] = obj["start_time"]

        if obj["type"] == "slider":
            # The processed path contains absolute beatmap coordinates.
            obj["path"] = list(obj["path"])

            # Compatibility with the old viewer's path drawing.
            # These are sampled path points, not original anchors.
            obj["control_points"] = obj["path"]

            # Old "slides" represented the repeat count.
            obj["slides"] = obj["span_count"] - 1

            # Keep all processed judgement events.
            obj["events"] = list(obj["events"])

        objects.append(obj)

    return objects, map_data["rate"], map_data["hidden"]

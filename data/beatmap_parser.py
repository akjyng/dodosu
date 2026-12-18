#!/usr/bin/env python3

"""
Parse osu! .osu beatmaps into Parquet datasets.

Input:
    data/maps/*.osu

Output:
    data/processed/beatmaps.parquet
    data/processed/hit_objects.parquet
    data/processed/timing_points.parquet
    data/processed/beatmap_failures.csv

Each beatmap is identified by its MD5 hash, allowing direct
matching with replay metadata in replays.parquet.
"""

import csv
import hashlib
import json
import logging
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


# ---------------------------------------------------------
# Paths
# ---------------------------------------------------------

DATA_DIR = Path(__file__).resolve().parent
MAPS_DIR = DATA_DIR / "maps"
PROCESSED_DIR = DATA_DIR / "processed"

BEATMAPS_OUT = PROCESSED_DIR / "beatmaps.parquet"
OBJECTS_OUT = PROCESSED_DIR / "hit_objects.parquet"
TIMING_OUT = PROCESSED_DIR / "timing_points.parquet"
FAILURES_OUT = PROCESSED_DIR / "beatmap_failures.csv"


# ---------------------------------------------------------
# Logging
# ---------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)

log = logging.getLogger("beatmap_parser")


# ---------------------------------------------------------
# Parquet schemas
# ---------------------------------------------------------

BEATMAP_SCHEMA = pa.schema([
    ("beatmap_hash", pa.string()),
    ("file_name", pa.string()),
    ("format_version", pa.int32()),
    ("title", pa.string()),
    ("title_unicode", pa.string()),
    ("artist", pa.string()),
    ("artist_unicode", pa.string()),
    ("creator", pa.string()),
    ("version", pa.string()),
    ("source", pa.string()),
    ("tags", pa.string()),
    ("beatmap_id", pa.int64()),
    ("beatmap_set_id", pa.int64()),
    ("audio_filename", pa.string()),
    ("background_filename", pa.string()),
    ("mode", pa.int8()),
    ("circle_size", pa.float64()),
    ("approach_rate", pa.float64()),
    ("overall_difficulty", pa.float64()),
    ("hp_drain", pa.float64()),
    ("slider_multiplier", pa.float64()),
    ("slider_tick_rate", pa.float64()),
    ("object_count", pa.int32()),
    ("circle_count", pa.int32()),
    ("slider_count", pa.int32()),
    ("spinner_count", pa.int32()),
    ("hold_count", pa.int32()),
])

OBJECT_SCHEMA = pa.schema([
    ("beatmap_hash", pa.string()),
    ("object_index", pa.int32()),
    ("object_type", pa.string()),
    ("type_flags", pa.int32()),
    ("x", pa.float64()),
    ("y", pa.float64()),
    ("start_time", pa.float64()),
    ("end_time", pa.float64()),
    ("hit_sound", pa.int32()),
    ("slider_curve_type", pa.string()),
    ("slider_control_points", pa.string()),
    ("slider_repeat_count", pa.int32()),
    ("slider_length", pa.float64()),
    ("hit_sample", pa.string()),
])

TIMING_SCHEMA = pa.schema([
    ("beatmap_hash", pa.string()),
    ("timing_index", pa.int32()),
    ("time", pa.float64()),
    ("beat_length", pa.float64()),
    ("meter", pa.int32()),
    ("sample_set", pa.int32()),
    ("sample_index", pa.int32()),
    ("volume", pa.int32()),
    ("uninherited", pa.bool_()),
    ("effects", pa.int32()),
])


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def md5_file(path):
    """Calculate the MD5 hash used by osu! to identify beatmaps."""

    hasher = hashlib.md5()

    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            hasher.update(chunk)

    return hasher.hexdigest()


def read_sections(path):
    """Read an .osu file and split it into named sections."""

    sections = {}
    current_section = None

    with path.open("r", encoding="utf-8-sig") as f:
        for raw_line in f:
            line = raw_line.strip()

            if not line or line.startswith("//"):
                continue

            if line.startswith("[") and line.endswith("]"):
                current_section = line[1:-1]
                sections[current_section] = []
                continue

            if current_section is not None:
                sections[current_section].append(line)

    return sections


def section_values(lines):
    """Convert key:value lines into a dictionary."""

    result = {}

    for line in lines:
        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        result[key.strip()] = value.strip()

    return result


def get_float(values, key, default=None):
    value = values.get(key)

    if value is None or value == "":
        return default

    return float(value)


def get_int(values, key, default=None):
    value = values.get(key)

    if value is None or value == "":
        return default

    return int(value)


def get_timing_points(lines, beatmap_hash):
    """Parse timing points and preserve inherited slider velocity."""

    points = []

    for index, line in enumerate(lines):
        parts = line.split(",")

        if len(parts) < 2:
            continue

        points.append({
            "beatmap_hash": beatmap_hash,
            "timing_index": index,
            "time": float(parts[0]),
            "beat_length": float(parts[1]),
            "meter": int(parts[2]) if len(parts) > 2 else 4,
            "sample_set": int(parts[3]) if len(parts) > 3 else 0,
            "sample_index": int(parts[4]) if len(parts) > 4 else 0,
            "volume": int(parts[5]) if len(parts) > 5 else 100,
            "uninherited": (
                parts[6].strip() == "1"
                if len(parts) > 6 else True
            ),
            "effects": int(parts[7]) if len(parts) > 7 else 0,
        })

    return sorted(points, key=lambda p: (p["time"], p["timing_index"]))


def slider_timing(start_time, pixel_length, repeats, timing_points, slider_multiplier):
    """
    Estimate slider end time using the active beat length and
    inherited slider velocity at the slider's start time.
    """

    beat_length = 500.0
    slider_velocity = 1.0

    for point in timing_points:
        if point["time"] > start_time:
            break

        if point["uninherited"]:
            if point["beat_length"] > 0:
                beat_length = point["beat_length"]
            slider_velocity = 1.0

        elif point["beat_length"] < 0:
            slider_velocity = max(
                0.1,
                min(10.0, -100.0 / point["beat_length"])
            )

    velocity = slider_multiplier * 100.0 * slider_velocity

    if velocity <= 0:
        return start_time

    duration = (
        pixel_length / velocity
    ) * beat_length * repeats

    return start_time + duration


# ---------------------------------------------------------
# Beatmap parsing
# ---------------------------------------------------------

def parse_hit_objects(lines, beatmap_hash, timing_points, slider_multiplier):
    """Parse circles, sliders, spinners and mania holds."""

    objects = []

    for index, line in enumerate(lines):
        parts = line.split(",")

        if len(parts) < 5:
            continue

        x = float(parts[0])
        y = float(parts[1])
        start_time = float(parts[2])
        type_flags = int(parts[3])
        hit_sound = int(parts[4])

        is_circle = bool(type_flags & 1)
        is_slider = bool(type_flags & 2)
        is_spinner = bool(type_flags & 8)
        is_hold = bool(type_flags & 128)

        curve_type = None
        control_points = None
        repeats = None
        slider_length = None
        hit_sample = None
        end_time = start_time

        if is_spinner:
            object_type = "spinner"
            if len(parts) > 5:
                end_time = float(parts[5])

        elif is_hold:
            object_type = "hold"
            if len(parts) > 5:
                hold_parts = parts[5].split(":")
                end_time = float(hold_parts[0])
                hit_sample = ":".join(hold_parts[1:]) or None

        elif is_slider:
            object_type = "slider"

            if len(parts) < 8:
                raise ValueError(
                    f"Malformed slider at object {index}"
                )

            curve_parts = parts[5].split("|")

            curve_type = curve_parts[0]

            points = []

            for point in curve_parts[1:]:
                px, py = point.split(":")
                points.append({
                    "x": float(px),
                    "y": float(py),
                })

            control_points = json.dumps(points)

            repeats = int(parts[6])
            slider_length = float(parts[7])

            end_time = slider_timing(
                start_time,
                slider_length,
                repeats,
                timing_points,
                slider_multiplier,
            )

            if len(parts) > 10:
                hit_sample = parts[10]

        elif is_circle:
            object_type = "circle"

            if len(parts) > 5:
                hit_sample = parts[5]

        else:
            object_type = "unknown"

        objects.append({
            "beatmap_hash": beatmap_hash,
            "object_index": index,
            "object_type": object_type,
            "type_flags": type_flags,
            "x": x,
            "y": y,
            "start_time": start_time,
            "end_time": end_time,
            "hit_sound": hit_sound,
            "slider_curve_type": curve_type,
            "slider_control_points": control_points,
            "slider_repeat_count": repeats,
            "slider_length": slider_length,
            "hit_sample": hit_sample,
        })

    return objects


def parse_beatmap(path):
    """Parse one .osu file into metadata, objects and timing points."""

    sections = read_sections(path)

    general = section_values(sections.get("General", []))
    metadata = section_values(sections.get("Metadata", []))
    difficulty = section_values(sections.get("Difficulty", []))

    format_version = 0

    with path.open("r", encoding="utf-8-sig") as f:
        first_line = f.readline().strip()

    if first_line.startswith("osu file format v"):
        format_version = int(first_line.rsplit("v", 1)[1])

    beatmap_hash = md5_file(path)

    timing_points = get_timing_points(
        sections.get("TimingPoints", []),
        beatmap_hash,
    )

    slider_multiplier = get_float(
        difficulty,
        "SliderMultiplier",
        1.4,
    )

    objects = parse_hit_objects(
        sections.get("HitObjects", []),
        beatmap_hash,
        timing_points,
        slider_multiplier,
    )

    counts = {
        name: sum(obj["object_type"] == name for obj in objects)
        for name in ("circle", "slider", "spinner", "hold")
    }

    background_filename = None

    for line in sections.get("Events", []):
        parts = line.split(",")

        if len(parts) >= 3 and parts[0] == "0":
            background_filename = parts[2].strip().strip('"')
            break

    beatmap = {
        "beatmap_hash": beatmap_hash,
        "file_name": path.name,
        "format_version": format_version,
        "title": metadata.get("Title"),
        "title_unicode": metadata.get("TitleUnicode"),
        "artist": metadata.get("Artist"),
        "artist_unicode": metadata.get("ArtistUnicode"),
        "creator": metadata.get("Creator"),
        "version": metadata.get("Version"),
        "source": metadata.get("Source"),
        "tags": metadata.get("Tags"),
        "beatmap_id": get_int(metadata, "BeatmapID", 0),
        "beatmap_set_id": get_int(metadata, "BeatmapSetID", 0),
        "audio_filename": general.get("AudioFilename"),
        "background_filename": background_filename,
        "mode": get_int(general, "Mode", 0),
        "circle_size": get_float(difficulty, "CircleSize", 5.0),
        "approach_rate": get_float(difficulty, "ApproachRate", 5.0),
        "overall_difficulty": get_float(difficulty, "OverallDifficulty", 5.0),
        "hp_drain": get_float(difficulty, "HPDrainRate", 5.0),
        "slider_multiplier": slider_multiplier,
        "slider_tick_rate": get_float(difficulty, "SliderTickRate", 1.0),
        "object_count": len(objects),
        "circle_count": counts["circle"],
        "slider_count": counts["slider"],
        "spinner_count": counts["spinner"],
        "hold_count": counts["hold"],
    }

    return beatmap, objects, timing_points


# ---------------------------------------------------------
# Main processing
# ---------------------------------------------------------

def write_parquet(rows, schema, output_path):
    """Write rows using a fixed schema, including when empty."""

    table = pa.Table.from_pylist(rows, schema=schema)

    pq.write_table(
        table,
        output_path,
        compression="zstd",
    )


def run():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    if not MAPS_DIR.exists():
        raise SystemExit(f"Beatmap directory not found: {MAPS_DIR}")

    osu_files = sorted(MAPS_DIR.rglob("*.osu"))

    if not osu_files:
        raise SystemExit(f"No .osu files found in {MAPS_DIR}")

    log.info("Found %s beatmap files.", len(osu_files))

    beatmaps = []
    all_objects = []
    all_timing_points = []
    failures = []

    for index, path in enumerate(osu_files, start=1):
        try:
            beatmap, objects, timing_points = parse_beatmap(path)

            beatmaps.append(beatmap)
            all_objects.extend(objects)
            all_timing_points.extend(timing_points)

        except Exception as exc:
            failures.append({
                "file_name": str(path),
                "error_type": type(exc).__name__,
                "error": str(exc),
            })

            log.warning(
                "Failed: %s (%s: %s)",
                path.name,
                type(exc).__name__,
                exc,
            )

        if index % 25 == 0 or index == len(osu_files):
            log.info(
                "Progress: %s/%s | Parsed: %s | Failed: %s | Objects: %s",
                index,
                len(osu_files),
                len(beatmaps),
                len(failures),
                len(all_objects),
            )

    write_parquet(
        beatmaps,
        BEATMAP_SCHEMA,
        BEATMAPS_OUT,
    )

    write_parquet(
        all_objects,
        OBJECT_SCHEMA,
        OBJECTS_OUT,
    )

    write_parquet(
        all_timing_points,
        TIMING_SCHEMA,
        TIMING_OUT,
    )

    with open(FAILURES_OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["file_name", "error_type", "error"],
        )
        writer.writeheader()
        writer.writerows(failures)

    log.info("-----------------------------------")
    log.info("BEATMAP PROCESSING COMPLETE")
    log.info("Files found: %s", len(osu_files))
    log.info("Parsed: %s", len(beatmaps))
    log.info("Failed: %s", len(failures))
    log.info("Hit objects: %s", len(all_objects))
    log.info("Timing points: %s", len(all_timing_points))
    log.info("-----------------------------------")
    log.info("Beatmaps: %s", BEATMAPS_OUT)
    log.info("Objects: %s", OBJECTS_OUT)
    log.info("Timing: %s", TIMING_OUT)
    log.info("Failures: %s", FAILURES_OUT)


if __name__ == "__main__":
    run()

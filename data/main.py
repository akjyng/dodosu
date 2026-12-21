
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import uuid

import pyarrow as pa
import pyarrow.parquet as pq
import dodosu_rs


# Paths
DATA_DIR = Path(__file__).parent
REPLAY_DIR = DATA_DIR / "raw"
BEATMAP_DIR = DATA_DIR / "maps"
OUTPUT_DIR = DATA_DIR / "parquet"

MAPS_OUTPUT = OUTPUT_DIR / "maps.parquet"
REPLAYS_OUTPUT = OUTPUT_DIR / "replays.parquet"
FRAMES_OUTPUT = OUTPUT_DIR / "frames.parquet"
STRAINS_OUTPUT = OUTPUT_DIR / "strains.parquet"

BATCH_SIZE = 250_000


def get_beatmap_hash(path: Path) -> str:
    """Return the MD5 hash of a beatmap file."""
    return hashlib.md5(path.read_bytes()).hexdigest()


def get_replay_data(replay: Path) -> dict | None:
    """Decode replay metadata and frames through Rust."""
    try:
        return dodosu_rs.get_replay_data(str(replay))
    except (ValueError, OSError, RuntimeError) as error:
        print(f"\n[BAD REPLAY] {replay.name}: {error}")
        return None


def parse_beatmap(path: Path) -> dict:
    """Extract useful metadata from an .osu file."""

    sections = {}
    current_section = None

    object_counts = {
        "circles": 0,
        "sliders": 0,
        "spinners": 0,
    }

    lines = path.read_text(encoding="utf-8-sig").splitlines()

    for line in lines:
        line = line.strip()

        if not line or line.startswith("//"):
            continue

        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1]
            sections.setdefault(current_section, {})
            continue

        if current_section == "HitObjects":
            parts = line.split(",")

            if len(parts) < 4:
                continue

            try:
                object_type = int(parts[3])
            except ValueError:
                continue

            if object_type & 1:
                object_counts["circles"] += 1
            if object_type & 2:
                object_counts["sliders"] += 1
            if object_type & 8:
                object_counts["spinners"] += 1

        elif current_section and ":" in line:
            key, value = line.split(":", 1)
            sections[current_section][key.strip()] = value.strip()

    general = sections.get("General", {})
    metadata = sections.get("Metadata", {})
    difficulty = sections.get("Difficulty", {})

    bpms = []

    for line in sections.get("TimingPoints", {}).values():
        pass

    current_section = None

    for line in lines:
        line = line.strip()

        if line.startswith("[") and line.endswith("]"):
            current_section = line[1:-1]
            continue

        if current_section != "TimingPoints" or not line or line.startswith("//"):
            continue

        parts = line.split(",")

        if len(parts) < 7:
            continue

        try:
            beat_length = float(parts[1])
            uninherited = int(parts[6])
        except ValueError:
            continue

        if uninherited == 1 and beat_length > 0:
            bpms.append(60000 / beat_length)

    return {
        "map_id": get_beatmap_hash(path),
        "map_file": path.name,

        "title": metadata.get("Title"),
        "title_unicode": metadata.get("TitleUnicode"),
        "artist": metadata.get("Artist"),
        "artist_unicode": metadata.get("ArtistUnicode"),
        "creator": metadata.get("Creator"),
        "difficulty_name": metadata.get("Version"),
        "source": metadata.get("Source"),
        "tags": metadata.get("Tags"),
        "beatmap_id": metadata.get("BeatmapID"),
        "beatmap_set_id": metadata.get("BeatmapSetID"),

        "audio_filename": general.get("AudioFilename"),
        "mode": general.get("Mode"),

        "hp": difficulty.get("HPDrainRate"),
        "cs": difficulty.get("CircleSize"),
        "od": difficulty.get("OverallDifficulty"),
        "ar": difficulty.get("ApproachRate"),
        "slider_multiplier": difficulty.get("SliderMultiplier"),
        "slider_tick_rate": difficulty.get("SliderTickRate"),

        "bpm_min": min(bpms) if bpms else None,
        "bpm_max": max(bpms) if bpms else None,

        **object_counts,
        "total_objects": sum(object_counts.values()),
    }

def extract_map_strains(path: Path, map_id: str) -> list[dict]:
    """Extract rosu-pp strain values for every section of a beatmap."""

    try:
        strains = dodosu_rs.get_strains(str(path), 0)
    except (ValueError, OSError, RuntimeError) as error:
        print(f"\n[STRAIN ERROR] {path.name}: {error}")
        return []

    section_length = strains["section_length"]

    return [
        {
            "map_id": map_id,
            "section_index": i,
            "section_time": i * section_length,
            "aim": aim,
            "aim_no_sliders": aim_no_sliders,
            "speed": speed,
            "flashlight": flashlight,
        }
        for i, (aim, aim_no_sliders, speed, flashlight) in enumerate(
            zip(
                strains["aim"],
                strains["aim_no_sliders"],
                strains["speed"],
                strains["flashlight"],
            )
        )
    ]

def build_beatmap_index() -> dict[str, dict]:
    """Index beatmaps by MD5, using that hash as the map ID."""

    index = {}

    for path in BEATMAP_DIR.glob("*.osu"):
        try:
            map_info = parse_beatmap(path)
            index[map_info["map_id"]] = map_info
        except (OSError, UnicodeError) as error:
            print(f"\n[BAD MAP] {path.name}: {error}")

    return index


def convert_replay_timestamp(timestamp: int):
    """Convert Windows FILETIME ticks to a UTC ISO timestamp."""

    if not timestamp:
        return None

    try:
        unix_seconds = (timestamp - 116444736000000000) / 10_000_000
        return datetime.fromtimestamp(
            unix_seconds, timezone.utc
        ).isoformat()
    except (ValueError, OverflowError, OSError):
        return None


def write_parquet_atomic(table, destination: Path):
    """Write a Parquet file without damaging the previous version."""

    temporary = destination.with_name(destination.name + ".tmp")

    try:
        pq.write_table(
            table,
            temporary,
            compression="zstd",
        )
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    beatmaps = build_beatmap_index()
    strain_rows = []

    print("Extracting beatmap strains...")

    for map_info in beatmaps.values():
        map_path = BEATMAP_DIR / map_info["map_file"]

        rows = extract_map_strains(map_path, map_info["map_id"])
        strain_rows.extend(rows)

    print(f"Extracted {len(strain_rows):,} strain sections")
    replay_paths = sorted(REPLAY_DIR.glob("*.osr"))

    replay_rows = []
    frame_batch = []

    matched = 0
    unmatched = 0
    failed = 0
    total_frames = 0

    frame_temp = FRAMES_OUTPUT.with_name(FRAMES_OUTPUT.name + ".tmp")
    frame_writer = None

    print(f"Found {len(beatmaps)} beatmaps")
    print(f"Found {len(replay_paths)} replays")
    print("Building datasets...\n")

    try:
        for index, replay_path in enumerate(replay_paths, start=1):
            data = get_replay_data(replay_path)

            if data is None:
                failed += 1
                continue

            map_id = data["beatmap_md5"]
            replay_id = replay_path.stem

            if map_id in beatmaps:
                matched += 1
            else:
                unmatched += 1

            replay_rows.append({
                "replay_id": replay_id,
                "replay_file": replay_path.name,
                "map_id": map_id,

                "player_name": data["player_name"],
                "mods": data["mods"],
                "score": data["score"],
                "max_combo": data["max_combo"],

                "count_300": data["count_300"],
                "count_100": data["count_100"],
                "count_50": data["count_50"],
                "geki": data["geki"],
                "katu": data["katu"],
                "misses": data["misses"],

                "game_mode": data["game_mode"],
                "replay_version": data["version"],
                "timestamp_filetime": data["timestamp"],
                "timestamp_utc": convert_replay_timestamp(
                    data["timestamp"]
                ),

                "map_found": map_id in beatmaps,
            })

            frames = data["frames"]
            total_frames += len(frames)

            for frame_index, frame in enumerate(frames):
                time, x, y, left, right, smoke = frame

                frame_batch.append({
                    "replay_id": replay_id,
                    "map_id": map_id,
                    "frame_index": frame_index,
                    "time": time,
                    "x": x,
                    "y": y,
                    "left": left,
                    "right": right,
                    "smoke": smoke,
                })

                if len(frame_batch) >= BATCH_SIZE:
                    table = pa.Table.from_pylist(frame_batch)

                    if frame_writer is None:
                        frame_writer = pq.ParquetWriter(
                            frame_temp,
                            table.schema,
                            compression="zstd",
                        )

                    frame_writer.write_table(table)
                    frame_batch.clear()

            if index % 25 == 0 or index == len(replay_paths):
                print(
                    f"\rProcessed {index}/{len(replay_paths)} "
                    f"| Frames: {total_frames:,}",
                    end="",
                    flush=True,
                )

        # Write remaining frames.
        if frame_batch:
            table = pa.Table.from_pylist(frame_batch)

            if frame_writer is None:
                frame_writer = pq.ParquetWriter(
                    frame_temp,
                    table.schema,
                    compression="zstd",
                )

            frame_writer.write_table(table)
            frame_batch.clear()

        if frame_writer is not None:
            frame_writer.close()
            frame_writer = None

        # Save all three datasets only after extraction succeeds.
        map_table = pa.Table.from_pylist(list(beatmaps.values()))
        replay_table = pa.Table.from_pylist(replay_rows)
        strain_table = pa.Table.from_pylist(strain_rows)

        write_parquet_atomic(map_table, MAPS_OUTPUT)
        write_parquet_atomic(replay_table, REPLAYS_OUTPUT)
        write_parquet_atomic(strain_table, STRAINS_OUTPUT)

        if frame_temp.exists():
            frame_temp.replace(FRAMES_OUTPUT)
        else:
            # An empty frame dataset still gets a valid schema.
            empty_frames = pa.table({
                "replay_id": pa.array([], type=pa.string()),
                "map_id": pa.array([], type=pa.string()),
                "frame_index": pa.array([], type=pa.int64()),
                "time": pa.array([], type=pa.float64()),
                "x": pa.array([], type=pa.float32()),
                "y": pa.array([], type=pa.float32()),
                "left": pa.array([], type=pa.bool_()),
                "right": pa.array([], type=pa.bool_()),
                "smoke": pa.array([], type=pa.bool_()),
            })
            write_parquet_atomic(empty_frames, FRAMES_OUTPUT)

    finally:
        if frame_writer is not None:
            frame_writer.close()

        frame_temp.unlink(missing_ok=True)

    print("\n\n--- Dataset complete ---")
    print(f"Maps:              {len(beatmaps):,}")
    print(f"Replays processed: {len(replay_rows):,}")
    print(f"Matched maps:      {matched:,}")
    print(f"Missing maps:      {unmatched:,}")
    print(f"Failed replays:    {failed:,}")
    print(f"Total frames:      {total_frames:,}")

    print("\nSaved:")
    print(f"  {MAPS_OUTPUT}")
    print(f"  {REPLAYS_OUTPUT}")
    print(f"  {FRAMES_OUTPUT}")
    print(f"  {STRAINS_OUTPUT}")


if __name__ == "__main__":
    main()

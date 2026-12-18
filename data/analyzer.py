
#!/usr/bin/env python3

"""
Parse osu! .osr replay files into Parquet datasets.

Input:
    data/raw/**/*.osr

Output:
    data/processed/replays.parquet
    data/processed/replay_frames.parquet
    data/processed/failures.csv

Individual 300/100/50/miss timestamps are NOT available directly from
osrparse. Replay frames and key presses are preserved for later analysis.
"""

import argparse
import csv
import logging
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from osrparse import Replay


# ---------------------------------------------------------
# Paths
# ---------------------------------------------------------

DATA_DIR = Path(__file__).resolve().parent
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

REPLAYS_OUT = PROCESSED_DIR / "replays.parquet"
FRAMES_OUT = PROCESSED_DIR / "replay_frames.parquet"
FAILURES_OUT = PROCESSED_DIR / "failures.csv"


# ---------------------------------------------------------
# Logging
# ---------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)

log = logging.getLogger("analyzer")


# ---------------------------------------------------------
# Parquet schemas
# ---------------------------------------------------------

REPLAY_SCHEMA = pa.schema([
    ("replay_file", pa.string()),
    ("username", pa.string()),
    ("timestamp", pa.string()),
    ("beatmap_hash", pa.string()),
    ("replay_hash", pa.string()),
    ("game_version", pa.int64()),
    ("mode", pa.int64()),
    ("mods", pa.int64()),
    ("mods_text", pa.string()),
    ("score", pa.int64()),
    ("accuracy", pa.float64()),
    ("count_300", pa.int32()),
    ("count_100", pa.int32()),
    ("count_50", pa.int32()),
    ("count_geki", pa.int32()),
    ("count_katu", pa.int32()),
    ("count_miss", pa.int32()),
    ("max_combo", pa.int32()),
    ("perfect", pa.bool_()),
    ("replay_id", pa.int64()),
    ("rng_seed", pa.int64()),
])

FRAME_SCHEMA = pa.schema([
    ("replay_file", pa.string()),
    ("event_index", pa.int32()),
    ("time_delta_ms", pa.int64()),
    ("time_ms", pa.int64()),
    ("frame_type", pa.string()),
    ("x", pa.float64()),
    ("y", pa.float64()),
    ("keys", pa.int64()),
    ("key_down_mask", pa.int64()),
    ("dashing", pa.bool_()),
])


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def calculate_accuracy(replay):
    """
    Calculate standard osu! accuracy from replay hit counts.

    Returns a percentage between 0 and 100.
    Returns None for non-standard modes.
    """

    if replay.mode.value != 0:
        return None

    n300 = replay.count_300
    n100 = replay.count_100
    n50 = replay.count_50
    misses = replay.count_miss

    total = n300 + n100 + n50 + misses

    if total == 0:
        return None

    weighted = (
        300 * n300
        + 100 * n100
        + 50 * n50
    )

    return (weighted / (300 * total)) * 100


def parse_metadata(replay, relative_path):
    """Extract metadata from a parsed replay."""

    return {
        "replay_file": relative_path,
        "username": replay.username,
        "timestamp": replay.timestamp.isoformat(),
        "beatmap_hash": replay.beatmap_hash,
        "replay_hash": replay.replay_hash,
        "game_version": replay.game_version,
        "mode": int(replay.mode.value),
        "mods": int(replay.mods),
        "mods_text": str(replay.mods),
        "score": replay.score,
        "accuracy": calculate_accuracy(replay),
        "count_300": replay.count_300,
        "count_100": replay.count_100,
        "count_50": replay.count_50,
        "count_geki": replay.count_geki,
        "count_katu": replay.count_katu,
        "count_miss": replay.count_miss,
        "max_combo": replay.max_combo,
        "perfect": bool(replay.perfect),
        "replay_id": replay.replay_id,
        "rng_seed": replay.rng_seed,
    }


def extract_frames(replay, relative_path):
    """
    Extract raw replay frames.

    time_ms is the cumulative time relative to the replay stream.
    Negative time deltas are preserved but not added to the clock.

    key_down_mask identifies bits that changed from unpressed to pressed.
    It is an input event, NOT proof of a successful hit.
    """

    elapsed = 0
    previous_keys = 0

    for index, event in enumerate(replay.replay_data):
        delta = int(event.time_delta)

        if delta > 0:
            elapsed += delta

        raw_keys = getattr(event, "keys", None)

        if raw_keys is not None:
            keys = int(raw_keys)
            key_down_mask = keys & (~previous_keys & 0xFFFFFFFF)
            previous_keys = keys
        else:
            keys = None
            key_down_mask = None

        x = getattr(event, "x", None)
        y = getattr(event, "y", None)
        dashing = getattr(event, "dashing", None)

        yield {
            "replay_file": relative_path,
            "event_index": index,
            "time_delta_ms": delta,
            "time_ms": elapsed,
            "frame_type": type(event).__name__,
            "x": float(x) if x is not None else None,
            "y": float(y) if y is not None else None,
            "keys": keys,
            "key_down_mask": key_down_mask,
            "dashing": dashing,
        }


# ---------------------------------------------------------
# Main processing
# ---------------------------------------------------------

def run(limit=None, progress_every=500):

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    if not RAW_DIR.exists():
        raise SystemExit(f"Raw replay directory not found: {RAW_DIR}")

    replay_files = sorted(RAW_DIR.rglob("*.osr"))

    if limit is not None:
        replay_files = replay_files[:limit]

    total = len(replay_files)

    if total == 0:
        raise SystemExit(f"No .osr files found in {RAW_DIR}")

    log.info("Found %s replay files.", total)

    successful = 0
    failed = 0
    frame_count = 0

    metadata_buffer = []
    frame_buffer = []

    metadata_writer = pq.ParquetWriter(
        REPLAYS_OUT,
        REPLAY_SCHEMA,
        compression="zstd",
    )

    frames_writer = pq.ParquetWriter(
        FRAMES_OUT,
        FRAME_SCHEMA,
        compression="zstd",
    )

    with open(FAILURES_OUT, "w", newline="", encoding="utf-8") as failure_file:

        failure_writer = csv.DictWriter(
            failure_file,
            fieldnames=["replay_file", "error_type", "error"],
        )
        failure_writer.writeheader()

        try:
            for index, path in enumerate(replay_files, start=1):

                relative_path = path.relative_to(RAW_DIR).as_posix()

                try:
                    replay = Replay.from_path(str(path))

                    metadata = parse_metadata(replay, relative_path)
                    metadata_buffer.append(metadata)

                    for frame in extract_frames(replay, relative_path):
                        frame_buffer.append(frame)
                        frame_count += 1

                    successful += 1

                except Exception as exc:
                    failed += 1

                    failure_writer.writerow({
                        "replay_file": relative_path,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    })

                    log.warning(
                        "Failed: %s (%s: %s)",
                        relative_path,
                        type(exc).__name__,
                        exc,
                    )

                # Write metadata in batches.
                if len(metadata_buffer) >= 500:
                    table = pa.Table.from_pylist(
                        metadata_buffer,
                        schema=REPLAY_SCHEMA,
                    )
                    metadata_writer.write_table(table)
                    metadata_buffer.clear()

                # Write frames in batches to keep memory usage reasonable.
                if len(frame_buffer) >= 50000:
                    table = pa.Table.from_pylist(
                        frame_buffer,
                        schema=FRAME_SCHEMA,
                    )
                    frames_writer.write_table(table)
                    frame_buffer.clear()

                if index % progress_every == 0 or index == total:
                    log.info(
                        "Progress: %s/%s | Successful: %s | Failed: %s | Frames: %s",
                        index,
                        total,
                        successful,
                        failed,
                        frame_count,
                    )

        finally:
            # Write whatever remains in memory.
            if metadata_buffer:
                metadata_writer.write_table(
                    pa.Table.from_pylist(
                        metadata_buffer,
                        schema=REPLAY_SCHEMA,
                    )
                )

            if frame_buffer:
                frames_writer.write_table(
                    pa.Table.from_pylist(
                        frame_buffer,
                        schema=FRAME_SCHEMA,
                    )
                )

            metadata_writer.close()
            frames_writer.close()

    log.info("-----------------------------------")
    log.info("PROCESSING COMPLETE")
    log.info("Total files: %s", total)
    log.info("Successful: %s", successful)
    log.info("Failed: %s", failed)
    log.info("Replay frames: %s", frame_count)
    log.info("-----------------------------------")
    log.info("Metadata: %s", REPLAYS_OUT)
    log.info("Frames: %s", FRAMES_OUT)
    log.info("Failures: %s", FAILURES_OUT)


# ---------------------------------------------------------
# CLI
# ---------------------------------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Parse osu! replay files into Parquet datasets."
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only process the first N replays.",
    )

    parser.add_argument(
        "--progress-every",
        type=int,
        default=500,
        help="Print progress every N replays.",
    )

    args = parser.parse_args()

    run(
        limit=args.limit,
        progress_every=args.progress_every,
    )

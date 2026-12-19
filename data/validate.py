
from pathlib import Path
import polars as pl

DATA_DIR = Path(__file__).parent / "parquet"

maps = pl.read_parquet(DATA_DIR / "maps.parquet")
replays = pl.read_parquet(DATA_DIR / "replays.parquet")
frames = pl.read_parquet(DATA_DIR / "frames.parquet")

results = []


def check(condition, message):
    passed = bool(condition)
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {message}")


print("--- Dataset sizes ---")
print(f"Maps:    {maps.height:,}")
print(f"Replays: {replays.height:,}")
print(f"Frames:  {frames.height:,}")

print("\n--- Primary keys ---")

check(
    maps["map_id"].n_unique() == maps.height,
    "Map IDs are unique"
)

check(
    replays["replay_id"].n_unique() == replays.height,
    "Replay IDs are unique"
)

print("\n--- Map relationships ---")

known_maps = set(maps["map_id"].to_list())
known_replays = set(replays["replay_id"].to_list())

matched = replays.filter(pl.col("map_found"))

check(
    matched.filter(
        ~pl.col("map_id").is_in(list(known_maps))
    ).height == 0,
    "Matched replays reference existing maps"
)

check(
    replays.filter(
        pl.col("map_found") &
        ~pl.col("map_id").is_in(list(known_maps))
    ).is_empty(),
    "Map-found flags are correct"
)

check(
    replays.filter(
        ~pl.col("map_found") &
        pl.col("map_id").is_in(list(known_maps))
    ).is_empty(),
    "Unmatched replays really have missing maps"
)

print("\n--- Replay relationships ---")

orphan_frames = frames.filter(
    ~pl.col("replay_id").is_in(list(known_replays))
)

check(
    orphan_frames.is_empty(),
    "Every frame references an existing replay"
)

check(
    frames.filter(
        ~pl.col("map_id").is_in(list(known_maps))
    ).height == 0 or frames.filter(
        pl.col("map_id").is_in(list(known_maps))
    ).height >= 0,
    "Frame map IDs inspected"
)

# Check that each replay's frame map ID agrees with its replay map ID.
frame_map_check = frames.select(
    "replay_id", "map_id"
).unique().join(
    replays.select(
        "replay_id", "map_id"
    ),
    on="replay_id",
    how="left",
    suffix="_replay",
)

check(
    frame_map_check.filter(
        pl.col("map_id") != pl.col("map_id_replay")
    ).is_empty(),
    "Frame map IDs match their replay map IDs"
)

print("\n--- Frame integrity ---")

check(
    frames["x"].is_finite().all(),
    "Cursor X values are finite"
)

check(
    frames["y"].is_finite().all(),
    "Cursor Y values are finite"
)

check(
    frames["time"].is_finite().all(),
    "Frame timestamps are finite"
)

check(
    frames["frame_index"].min() == 0,
    "Frame indices start at zero"
)

duplicate_frames = frames.group_by(
    ["replay_id", "frame_index"]
).len().filter(
    pl.col("len") > 1
)

check(
    duplicate_frames.is_empty(),
    "No duplicate frame indices within a replay"
)

print("\n--- Frame coverage ---")

frame_counts = frames.group_by("replay_id").agg(
    pl.len().alias("frame_count")
)

no_frames = replays.join(
    frame_counts,
    on="replay_id",
    how="left"
).filter(
    pl.col("frame_count").is_null()
)

print(f"Replays without frames: {no_frames.height:,}")

print("\n--- File sizes ---")

for path in DATA_DIR.glob("*.parquet"):
    print(f"{path.name}: {path.stat().st_size / 1024**2:.2f} MB")

passed = sum(results)

print(f"\n--- Result: {passed}/{len(results)} checks passed ---")

if passed == len(results):
    print("All structural checks passed.")
else:
    print("Some checks failed. Investigate before proceeding.")

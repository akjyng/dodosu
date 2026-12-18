
from pathlib import Path

import pyarrow.dataset as ds
import pyarrow.parquet as pq

from beatmap_loader import load_beatmap


ROOT = Path(__file__).resolve().parent

META_FILE = ROOT / "processed/replays.parquet"
FRAMES_FILE = ROOT / "processed/replay_frames.parquet"


replays = pq.read_table(META_FILE).to_pandas()

print("Select a replay:")
for i, replay in replays.head(20).iterrows():
    print(
        f"{i + 1}. {replay['username']} | "
        f"{replay['beatmap_hash'][:12]}"
    )

choice = int(input("> ")) - 1
replay = replays.iloc[choice]

from osrparse import Replay

replay_path = Path(replay["replay_file"])

if not replay_path.is_absolute():
    replay_path = ROOT / "raw" / replay_path

raw_replay = Replay.from_path(replay_path)
print("\n========== RAW OSR METADATA ==========")
print("Replay timestamp:", raw_replay.timestamp)
print("Game version:", raw_replay.game_version)
print("Replay mode:", raw_replay.mode)
print("Replay frame count:", len(raw_replay.replay_data))

print("\nFirst 10 raw replay frames:")
for frame in raw_replay.replay_data[:10]:
    print(frame)

frames = ds.dataset(
    FRAMES_FILE,
    format="parquet"
).to_table(
    filter=ds.field("replay_file") == replay["replay_file"]
).to_pandas()

frames = frames.sort_values("event_index").reset_index(drop=True)

beatmap = load_beatmap(replay["beatmap_hash"])
objects = beatmap.hit_objects

print("\n========== REPLAY TIMING ==========")
print("First replay frames:")
print(frames[["event_index", "time_delta_ms", "time_ms", "x", "y", "keys"]].head(20).to_string(index=False))

print("\nLast replay frames:")
print(frames[["event_index", "time_ms", "x", "y", "keys"]].tail(10).to_string(index=False))

print("\n========== BEATMAP TIMING ==========")
print("First hit objects:")
print(objects[["object_index", "object_type", "start_time", "x", "y"]].head(20).to_string(index=False))

print("\nFirst object time:", objects["start_time"].min())
print("Last object time:", objects["start_time"].max())

print("\nReplay first timestamp:", frames["time_ms"].iloc[0])
print("Replay last timestamp:", frames["time_ms"].iloc[-1])

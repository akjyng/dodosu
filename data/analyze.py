
from pathlib import Path
import dodosu_rs
import polars as pl


# Paths
DATA_DIR = Path(__file__).parent
PARQUET_DIR = DATA_DIR / "parquet"
REPLAY_DIR = DATA_DIR / "raw"
BEATMAP_DIR = DATA_DIR / "maps"

MAPS_FILE = PARQUET_DIR / "maps.parquet"
REPLAYS_FILE = PARQUET_DIR / "replays.parquet"
FRAMES_FILE = PARQUET_DIR / "frames.parquet"


def load_datasets():
    """Load the replay and map indexes."""

    maps = pl.read_parquet(MAPS_FILE)
    replays = pl.read_parquet(REPLAYS_FILE)

    return maps, replays


def get_replay(replays: pl.DataFrame, replay_id: str):
    """Find a replay by its ID."""

    result = replays.filter(
        pl.col("replay_id") == replay_id
    )

    if result.is_empty():
        raise ValueError(f"Replay not found: {replay_id}")

    return result.row(0, named=True)


def get_beatmap(maps: pl.DataFrame, map_id: str):
    """Find a map using its MD5 identifier."""

    result = maps.filter(
        pl.col("map_id") == map_id
    )

    if result.is_empty():
        raise ValueError(f"Beatmap not found: {map_id}")

    return result.row(0, named=True)


def load_replay_frames(replay_id: str):
    """Load cursor frames for one replay."""

    return (
        pl.scan_parquet(FRAMES_FILE)
        .filter(pl.col("replay_id") == replay_id)
        .sort("frame_index")
        .collect()
    )



def main():
    maps, replays = load_datasets()

    print(f"Loaded {maps.height} maps")
    print(f"Loaded {replays.height} replays")

    # Pick the first replay that has a matching map.
    selected = replays.filter(
        pl.col("map_found")
    ).row(0, named=True)

    replay_id = selected["replay_id"]
    map_id = selected["map_id"]

    replay = get_replay(replays, replay_id)
    beatmap = get_beatmap(maps, map_id)

    # Define file paths BEFORE using them.
    replay_path = REPLAY_DIR / replay["replay_file"]
    beatmap_path = BEATMAP_DIR / beatmap["map_file"]

    assert replay_path.exists(), "Original replay file is missing"
    assert beatmap_path.exists(), "Original beatmap file is missing"

    print("\n--- Rust gameplay analysis ---")

    judgement = dodosu_rs.judge_replay(
        str(beatmap_path),
        str(replay_path),
    )

    print(f"Score:       {judgement['total_score']:,}")
    print(f"Max combo:   {judgement['max_combo']:,}")
    print(f"Accuracy:    {judgement['accuracy'] * 100:.2f}%")
    print(f"Unstable:    {judgement['unstable_rate']:.2f}")
    print(
        f"300 / 100 / 50 / Miss: "
        f"{judgement['count_300']} / "
        f"{judgement['count_100']} / "
        f"{judgement['count_50']} / "
        f"{judgement['misses']}"
    )
    print(f"Slider breaks: {judgement['stable_slider_breaks']}")
    print(f"Judgement events: {judgement['judgement_events']}")

    frames = load_replay_frames(replay_id)

    print("\n--- Frame data ---")
    print(frames.head(5))

    print("\n--- Frame statistics ---")
    print(f"Duration: {frames['time'].max() - frames['time'].min():.2f} ms")
    print(f"X range:  {frames['x'].min():.1f} to {frames['x'].max():.1f}")
    print(f"Y range:  {frames['y'].min():.1f} to {frames['y'].max():.1f}")
    print(f"Left clicks:  {frames['left'].sum()}")
    print(f"Right clicks: {frames['right'].sum()}")

    print("\n--- Selected replay ---")
    print(f"Player:  {replay['player_name']}")
    print(f"Map:     {beatmap['title']} - {beatmap['difficulty_name']}")
    print(f"Replay:  {replay_path.name}")
    print(f"Beatmap: {beatmap_path.name}")
    print(f"Frames:  {frames.height:,}")

    print("\nReplay and beatmap successfully loaded.")

if __name__ == "__main__":
    main()

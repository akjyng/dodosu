
from dataclasses import dataclass
from pathlib import Path

import pyarrow.dataset as ds
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parent
PROCESSED = ROOT / "processed"
MAPS = ROOT / "maps"


@dataclass
class BeatmapData:
    metadata: dict
    hit_objects: object
    timing_points: object
    osu_file: Path
    background_file: Path | None
    audio_file: Path | None


def load_beatmap(beatmap_hash: str) -> BeatmapData:
    # Load map metadata.
    maps = pq.read_table(PROCESSED / "beatmaps.parquet")
    map_table = maps.filter(
        ds.field("beatmap_hash") == beatmap_hash
    )

    if map_table.num_rows == 0:
        raise ValueError(f"Beatmap not found: {beatmap_hash}")

    metadata = map_table.to_pylist()[0]

    # Load only objects belonging to this map.
    object_dataset = ds.dataset(
        PROCESSED / "hit_objects.parquet",
        format="parquet"
    )

    object_table = object_dataset.to_table(
        filter=ds.field("beatmap_hash") == beatmap_hash
    )

    # Load only timing points belonging to this map.
    timing_dataset = ds.dataset(
        PROCESSED / "timing_points.parquet",
        format="parquet"
    )

    timing_table = timing_dataset.to_table(
        filter=ds.field("beatmap_hash") == beatmap_hash
    )

    hit_objects = object_table.to_pandas()
    timing_points = timing_table.to_pandas()

    hit_objects = hit_objects.sort_values(
        "object_index"
    ).reset_index(drop=True)

    timing_points = timing_points.sort_values(
        "timing_index"
    ).reset_index(drop=True)

    # The collector stores maps as <beatmap_hash>.osu.
    osu_file = MAPS / f"{beatmap_hash}.osu"

    if not osu_file.exists():
        raise FileNotFoundError(
            f"Original .osu file not found: {osu_file}"
        )

    # These assets are optional for now. The current map
    # collection only copies .osu files, not their media.
    background_file = None
    audio_file = None

    return BeatmapData(
        metadata=metadata,
        hit_objects=hit_objects,
        timing_points=timing_points,
        osu_file=osu_file,
        background_file=background_file,
        audio_file=audio_file,
    )


from pathlib import Path
import polars as pl
import dodosu_rs


DATA_DIR = Path(__file__).parent

MAP_PATH = DATA_DIR / "maps" / "040c8245bf015d905ab754d1d763c7c3.osu"
REPLAY_PATH = DATA_DIR / "raw" / "040c8245bf015d905ab754d1d763c7c3-134295596027684167.osr"


def inspect_result(name, result):
    print(f"\n{'=' * 60}")
    print(name)
    print("=" * 60)

    for key, value in result.items():
        print(f"\n{key}:")
        print(f"  Type: {type(value).__name__}")

        if isinstance(value, list):
            print(f"  Length: {len(value)}")

            if value:
                print(f"  First entry: {value[0]}")

        elif isinstance(value, dict):
            for subkey, subvalue in value.items():
                print(f"  {subkey}: {type(subvalue).__name__}")

        else:
            print(f"  Value: {value}")


def inspect_parquet(name, path):
    print(f"\n{'=' * 60}")
    print(f"{name} PARQUET")
    print("=" * 60)

    df = pl.scan_parquet(path)

    print("\nColumns and data types:")
    for column, dtype in df.collect_schema().items():
        print(f"  {column}: {dtype}")

    print("\nRow count:")
    print(df.select(pl.len()).collect().item())

    print("\nFirst row:")
    print(df.head(1).collect())


def main():
    print("\nINSPECTING RUST EXTENSION")

    replay_data = dodosu_rs.get_replay_data(str(REPLAY_PATH))
    inspect_result("GET REPLAY DATA", replay_data)

    judgement = dodosu_rs.judge_replay(
        str(MAP_PATH),
        str(REPLAY_PATH),
    )
    inspect_result("JUDGE REPLAY", judgement)

    print("\n\nINSPECTING PARQUET DATASETS")

    inspect_parquet("MAPS", DATA_DIR / "parquet" / "maps.parquet")
    inspect_parquet("REPLAYS", DATA_DIR / "parquet" / "replays.parquet")
    inspect_parquet("FRAMES", DATA_DIR / "parquet" / "frames.parquet")


if __name__ == "__main__":
    main()

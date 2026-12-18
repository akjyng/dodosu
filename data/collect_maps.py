
from pathlib import Path
import hashlib
import shutil

import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parent

SONGS_DIR = Path(
    "/home/foil/.local/share/osu-wine/osu!/Songs"
)

MAPS_DIR = ROOT / "maps"
META_FILE = ROOT / "processed/replays.parquet"


def md5_file(path):
    hasher = hashlib.md5()

    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            hasher.update(chunk)

    return hasher.hexdigest()


def main():
    MAPS_DIR.mkdir(parents=True, exist_ok=True)

    # Get all unique beatmap hashes from our replays.
    table = pq.read_table(
        META_FILE,
        columns=["beatmap_hash"]
    )

    required_hashes = set(
        table.column("beatmap_hash").to_pylist()
    )

    print(f"Unique beatmaps needed: {len(required_hashes)}")
    print("Scanning osu! Songs folder...")

    found = set()

    for osu_file in SONGS_DIR.rglob("*.osu"):
        try:
            file_hash = md5_file(osu_file)
        except OSError as e:
            print(f"Could not read {osu_file}: {e}")
            continue

        if file_hash in required_hashes:
            destination = MAPS_DIR / f"{file_hash}.osu"

            if not destination.exists():
                shutil.copy2(osu_file, destination)

            found.add(file_hash)

            print(f"Found: {osu_file.name}")

            if found == required_hashes:
                break

    missing = required_hashes - found

    print("\n========== RESULTS ==========")
    print(f"Required beatmaps: {len(required_hashes)}")
    print(f"Found: {len(found)}")
    print(f"Missing: {len(missing)}")
    print(f"Saved to: {MAPS_DIR}")

    if missing:
        print("\nMissing hashes:")
        for h in sorted(missing):
            print(h)


if __name__ == "__main__":
    main()

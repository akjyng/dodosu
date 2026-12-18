
from pathlib import Path
import sys

import pygame
import pyarrow.dataset as ds
import pyarrow.parquet as pq
import pandas as pd
from beatmap_loader import load_beatmap
from replay_renderer import ReplayRenderer

ROOT = Path(__file__).resolve().parent
META_FILE = ROOT / "processed/replays.parquet"
FRAMES_FILE = ROOT / "processed/replay_frames.parquet"
WIDTH, HEIGHT = 1024, 768
SCALE = 2
PLAYFIELD_OFFSET_X = 0
PLAYFIELD_OFFSET_Y = -70
FPS = 120
PLAYFIELD_W, PLAYFIELD_H = 512, 384

BG = (18, 18, 25)
FIELD = (30, 30, 42)
WHITE = (240, 240, 245)
CYAN = (70, 210, 255)
PINK = (255, 100, 180)
GREY = (130, 130, 145)


def load_replays():
    table = pq.read_table(META_FILE)
    return table.to_pandas()

def choose_replay(replays):
    print("\n========== REPLAY LIBRARY ==========\n")

    for i, row in replays.head(20).iterrows():
        print(
            f"[{i + 1}] {row['username']} | "
            f"Score: {row['score']} | "
            f"Accuracy: {row['accuracy']:.2f}% | "
            f"Map: {row['beatmap_hash'][:12]}"
        )

    print("\nEnter a replay number (Enter = first replay)")
    choice = input("> ").strip()

    if not choice:
        choice = "1"

    index = int(choice) - 1

    if index < 0 or index >= len(replays):
        raise ValueError("Invalid replay number.")

    return replays.iloc[index]


def load_frames(replay_file):
    dataset = ds.dataset(FRAMES_FILE, format="parquet")

    table = dataset.to_table(
        filter=ds.field("replay_file") == replay_file
    )

    if table.num_rows == 0:
        raise ValueError("No frames found for this replay.")

    frames = table.to_pandas()
    frames = frames.sort_values(
        "event_index", kind="stable"
    ).reset_index(drop=True)

    return frames


def draw_text(screen, font, text, x, y, color=WHITE):
    surface = font.render(str(text), True, color)
    screen.blit(surface, (x, y))


def main():
    required_files = [
        META_FILE,
        FRAMES_FILE,
        ROOT / "processed/beatmaps.parquet",
        ROOT / "processed/hit_objects.parquet",
        ROOT / "processed/timing_points.parquet",
    ]

    missing = [str(path) for path in required_files if not path.exists()]

    if missing:
        print("Missing required files:")
        for path in missing:
            print(f"  - {path}")
        sys.exit(1)

    replays = load_replays()

    if replays.empty:
        print("No replays found.")
        return

    replay = choose_replay(replays)
    frames = load_frames(replay["replay_file"])

    # Load the selected replay's matching beatmap.
    beatmap = load_beatmap(replay["beatmap_hash"])

    renderer = ReplayRenderer(beatmap)

    print(f"\nLoaded {len(frames):,} replay frames.")
    print(
        f"Loaded map: {beatmap.metadata['artist']} - "
        f"{beatmap.metadata['title']} "
        f"[{beatmap.metadata['version']}]"
    )
    print(f"Hit objects: {len(beatmap.hit_objects):,}")
    print(f"Timing points: {len(beatmap.timing_points):,}")

    print("Starting viewer...")

    pygame.init()

    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Dodosu Replay Viewer")

    clock = pygame.time.Clock()
    font = pygame.font.SysFont("monospace", 20)
    small_font = pygame.font.SysFont("monospace", 15)

    # Replay timestamps are milliseconds.
    times = frames["time_ms"].to_numpy(dtype=float)
    xs = frames["x"].to_numpy(dtype=float)
    ys = frames["y"].to_numpy(dtype=float)
    keys = frames["keys"].to_numpy()

    start_time = times[0]
    end_time = times[-1]
    duration = max(1, end_time - start_time)

    index = 0
    playing = False
    speed = 1.0
    playback_time = start_time

    trail = []
    max_trail = 35

    running = True

    while running:
        dt = clock.tick(FPS) / 1000.0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    playing = not playing

                elif event.key == pygame.K_RIGHT:
                    playback_time = min(end_time, playback_time + 100)
                    playing = False

                elif event.key == pygame.K_LEFT:
                    playback_time = max(start_time, playback_time - 100)
                    playing = False

                elif event.key == pygame.K_UP:
                    speed = min(4.0, speed * 2)

                elif event.key == pygame.K_DOWN:
                    speed = max(0.25, speed / 2)

                elif event.key == pygame.K_HOME:
                    playback_time = start_time
                    playing = False

        if playing:
            playback_time += dt * 1000 * speed

            if playback_time >= end_time:
                playback_time = end_time
                playing = False

        # Find the latest recorded frame at or before playback time.
        while index < len(times) - 1 and times[index + 1] <= playback_time:
            index += 1

        while index > 0 and times[index] > playback_time:
            index -= 1

        x = xs[index]
        y = ys[index]

        trail.append((
        int(x * SCALE) + PLAYFIELD_OFFSET_X,
        int(y * SCALE) + PLAYFIELD_OFFSET_Y
        ))
        if len(trail) > max_trail:
            trail.pop(0)

        screen.fill(BG)

        # Playfield
        pygame.draw.rect(
            screen,
            FIELD,
            (0, 0, WIDTH, HEIGHT),
            border_radius=8
        )

        # Draw beatmap objects.
        renderer.draw(screen, playback_time)\

        # Cursor trail
        if len(trail) > 1:
            for i in range(1, len(trail)):
                alpha = i / len(trail)
                color = (
                    int(CYAN[0] * alpha),
                    int(CYAN[1] * alpha),
                    int(CYAN[2] * alpha)
                )
                pygame.draw.line(
                    screen,
                    color,
                    trail[i - 1],
                    trail[i],
                    max(1, int(5 * alpha))
                )

        # Cursor
        cursor_pos = (
        int(x * SCALE) + PLAYFIELD_OFFSET_X,
        int(y * SCALE) + PLAYFIELD_OFFSET_Y
        )

        pygame.draw.circle(screen, WHITE, cursor_pos, 9, 2)
        pygame.draw.circle(screen, CYAN, cursor_pos, 3)

        # Current key state
        key_value = keys[index]

        draw_text(
            screen,
            font,
            f"Player: {replay['username']}",
            15, 15
        )

        draw_text(
            screen,
            small_font,
            f"Accuracy: {replay['accuracy']:.2f}%"
            f"   Score: {replay['score']}",
            15, 45, GREY
        )

        draw_text(
            screen,
            small_font,
            f"Frame: {index + 1:,}/{len(frames):,}",
            15, 70, GREY
        )

        draw_text(
            screen,
            small_font,
            f"Keys: {key_value}",
            15, 95, PINK
        )

        # Timeline
        progress = (playback_time - start_time) / duration
        bar_y = HEIGHT - 35

        pygame.draw.rect(
            screen, GREY,
            (20, bar_y, WIDTH - 40, 8),
            border_radius=4
        )

        pygame.draw.rect(
            screen, CYAN,
            (20, bar_y, int((WIDTH - 40) * progress), 8),
            border_radius=4
        )

        draw_text(
            screen,
            small_font,
            f"{(playback_time - start_time) / 1000:.2f}s / "
            f"{duration / 1000:.2f}s",
            20, HEIGHT - 65
        )

        status = "PLAYING" if playing else "PAUSED"

        draw_text(
            screen,
            font,
            f"{status} | {speed}x",
            WIDTH - 250, 15,
            CYAN if playing else GREY
        )

        draw_text(
            screen,
            small_font,
            "SPACE: Play/Pause | LEFT/RIGHT: Seek 100ms",
            15, HEIGHT - 100, GREY
        )

        draw_text(
            screen,
            small_font,
            "UP/DOWN: Speed | HOME: Restart",
            15, HEIGHT - 80, GREY
        )

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()

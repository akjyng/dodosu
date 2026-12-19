
from pathlib import Path

import pygame
import polars as pl
from map_loader import load_beatmap, load_beatmap_info
# --------------------------------------------------
# Configuration
# --------------------------------------------------

DATA_DIR = Path(__file__).parent
PARQUET_DIR = DATA_DIR / "parquet"

REPLAYS_FILE = PARQUET_DIR / "replays.parquet"
MAPS_FILE = PARQUET_DIR / "maps.parquet"
FRAMES_FILE = PARQUET_DIR / "frames.parquet"

WINDOW_WIDTH = 1000
WINDOW_HEIGHT = 760

FIELD_X = 40
FIELD_Y = 80
FIELD_SCALE = 1.5

FIELD_WIDTH = int(512 * FIELD_SCALE)
FIELD_HEIGHT = int(384 * FIELD_SCALE)

FPS = 120

BACKGROUND = (25, 25, 30)
FIELD_COLOR = (15, 15, 20)
WHITE = (240, 240, 240)
GREY = (150, 150, 160)
BLUE = (80, 170, 255)
GREEN = (80, 220, 130)
RED = (240, 90, 90)


# --------------------------------------------------
# Load replay list
# --------------------------------------------------

def load_replays():
    replays = pl.read_parquet(REPLAYS_FILE)
    maps = pl.read_parquet(MAPS_FILE)

    maps = maps.select([
        "map_id",
        "map_file",
        "title",
        "artist",
        "difficulty_name",
    ])

    return (
        replays
        .join(maps, on="map_id", how="left")
        .sort("timestamp_filetime", descending=True)
        .to_dicts()
    )


# --------------------------------------------------
# Load selected replay frames
# --------------------------------------------------

def load_frames(replay_id):
    frames = (
        pl.scan_parquet(FRAMES_FILE)
        .filter(pl.col("replay_id") == replay_id)
        .sort("frame_index")
        .collect()
    )

    if frames.is_empty():
        raise ValueError("This replay has no frame data.")

    return [
        (time, x, y, left, right, smoke)
        for _, _, _, time, x, y, left, right, smoke
        in frames.iter_rows()
    ]


# --------------------------------------------------
# Drawing helpers
# --------------------------------------------------

def format_mods(mods):
    mod_list = [
        (1 << 0, "NF"),
        (1 << 1, "EZ"),
        (1 << 2, "TD"),
        (1 << 3, "HD"),
        (1 << 4, "HR"),
        (1 << 5, "SD"),
        (1 << 6, "DT"),
        (1 << 7, "RX"),
        (1 << 8, "HT"),
        (1 << 9, "NC"),
        (1 << 10, "FL"),
        (1 << 11, "AT"),
        (1 << 12, "SO"),
        (1 << 13, "AP"),
        (1 << 14, "PF"),
        (1 << 20, "FI"),
        (1 << 21, "RD"),
        (1 << 22, "CN"),
        (1 << 23, "TP"),
        (1 << 30, "MR"),
    ]

    if mods == 0:
        return "NM"

    # Nightcore includes Double Time.
    if mods & (1 << 9):
        mods &= ~(1 << 6)

    # Perfect includes Sudden Death.
    if mods & (1 << 14):
        mods &= ~(1 << 5)

    return " ".join(
        abbreviation
        for bit, abbreviation in mod_list
        if mods & bit
    )

def draw_text(screen, font, text, x, y, color=WHITE):
    surface = font.render(str(text), True, color)
    screen.blit(surface, (x, y))


def draw_playfield(screen):
    pygame.draw.rect(
        screen,
        FIELD_COLOR,
        (
            FIELD_X,
            FIELD_Y,
            FIELD_WIDTH,
            FIELD_HEIGHT,
        ),
    )

    pygame.draw.rect(
        screen,
        WHITE,
        (
            FIELD_X,
            FIELD_Y,
            FIELD_WIDTH,
            FIELD_HEIGHT,
        ),
        2,
    )


# --------------------------------------------------
# Replay selection screen
# --------------------------------------------------

def select_replay(screen, clock, font, small_font, replays):
    selected = 0
    scroll = 0
    visible_rows = 15

    while True:
        screen.fill(BACKGROUND)

        draw_text(
            screen,
            font,
            "Dodosu - Select Replay",
            30,
            25,
        )

        draw_text(
            screen,
            small_font,
            "UP/DOWN: Select   ENTER: Play   ESC: Quit",
            30,
            55,
            GREY,
        )

        if not replays:
            draw_text(screen, font, "No replays found.", 30, 120)
            pygame.display.flip()
            return None

        if selected < scroll:
            scroll = selected

        if selected >= scroll + visible_rows:
            scroll = selected - visible_rows + 1

        for i in range(scroll, min(scroll + visible_rows, len(replays))):
            replay = replays[i]
            y = 105 + (i - scroll) * 40

            title = replay.get("title") or "Unknown map"
            difficulty = replay.get("difficulty_name") or "Unknown difficulty"

            label = (
                f"{replay['player_name']} | "
                f"{title} [{difficulty}] | "
                f"{replay['score']:,}"
            )

            color = BLUE if i == selected else WHITE

            if i == selected:
                pygame.draw.rect(
                    screen,
                    (45, 55, 75),
                    (20, y - 5, 950, 35),
                    border_radius=5,
                )

            draw_text(screen, small_font, label, 30, y, color)

        draw_text(
            screen,
            small_font,
            f"Replay {selected + 1} / {len(replays)}",
            30,
            720,
            GREY,
        )

        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return None

                elif event.key == pygame.K_UP:
                    selected = max(0, selected - 1)

                elif event.key == pygame.K_DOWN:
                    selected = min(len(replays) - 1, selected + 1)

                elif event.key == pygame.K_RETURN:
                    return replays[selected]

        clock.tick(60)


# --------------------------------------------------
# Replay playback
# --------------------------------------------------


def draw_map_objects(screen, objects, current_time, preempt, cs):
    circle_radius = int((108.8 - 8.96 * cs) * FIELD_SCALE / 2)
    for obj in objects:
        start_time = obj["time"]
        approach_start = start_time - preempt

        # Don't show the object before its approach time.
        if current_time < approach_start:
            continue

        # Keep sliders and spinners visible until they finish.
        end_time = obj.get("end_time", start_time)

        if current_time > end_time:
            continue
        progress = (current_time - approach_start) / preempt

        x = FIELD_X + int(obj["x"] * FIELD_SCALE)
        y = FIELD_Y + int(obj["y"] * FIELD_SCALE)

        if obj["type"] == "circle":
            pygame.draw.circle(
                screen,
                (220, 100, 180),
                (x, y),
                circle_radius,
                3,
            )

            # Shrinking approach circle.
            approach_radius = int(circle_radius * (3 - 2 * progress))

            if approach_radius > circle_radius:
                pygame.draw.circle(
                    screen,
                    (220, 100, 180),
                    (x, y),
                    approach_radius,
                    2,
                )

        elif obj["type"] == "slider":
            points = [
                (
                    FIELD_X + int(px * FIELD_SCALE),
                    FIELD_Y + int(py * FIELD_SCALE),
                )
                for px, py in obj["control_points"]
            ]

            if len(points) >= 2:
                pygame.draw.lines(
                    screen,
                    (80, 180, 255),
                    False,
                    points,
                    12,
                )

            pygame.draw.circle(
                screen,
                (80, 180, 255),
                (x, y),
                circle_radius,
                3,
            )

            approach_radius = int(circle_radius * (3 - 2 * progress))

            if approach_radius > circle_radius:
                pygame.draw.circle(
                    screen,
                    (80, 180, 255),
                    (x, y),
                    approach_radius,
                    2,
                )

        elif obj["type"] == "spinner":
            pygame.draw.circle(
                screen,
                (240, 190, 70),
                (x, y),
                35,
                3,
            )



def play_replay(screen, clock, font, small_font, replay, frames, map_objects, map_info):
    frame_index = 0
    playhead = 0.0
    paused = False

    first_time = frames[0][0]
    last_time = frames[-1][0]
    duration = max(0.0, last_time - first_time)

    player = replay["player_name"]
    title = replay.get("title") or "Unknown map"
    difficulty = replay.get("difficulty_name") or ""
    mods_text = format_mods(replay["mods"])

    running = True

    while running:
        dt = clock.tick(FPS)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return True

                elif event.key == pygame.K_SPACE:
                    paused = not paused

                elif event.key == pygame.K_r:
                    playhead = 0.0
                    frame_index = 0

        if not paused:
            playhead += dt
            playhead = min(playhead, duration)

        target_time = first_time + playhead

        while (
            frame_index + 1 < len(frames)
            and frames[frame_index + 1][0] <= target_time
        ):
            frame_index += 1

        current = frames[frame_index]

        time, x, y, left, right, smoke = current

        # ------------------------------------------
        # Draw playfield
        # ------------------------------------------

        screen.fill(BACKGROUND)

        draw_text(
            screen,
            font,
            f"{player} - {title} [{difficulty}]",
            30,
            25,
        )

        draw_playfield(screen)
        draw_map_objects(
            screen,
            map_objects,
            target_time,
            map_info["preempt"],
            map_info["cs"],
        )
        draw_text(
            screen,
            small_font,
            f"Mods: {mods_text}",
            FIELD_X + FIELD_WIDTH + 35,
            FIELD_Y + 190,
            BLUE,
        )
        # Convert osu! coordinates to screen coordinates.
        cursor_x = FIELD_X + int(x * FIELD_SCALE)
        cursor_y = FIELD_Y + int(y * FIELD_SCALE)

        # Cursor ring.
        pygame.draw.circle(
            screen,
            BLUE,
            (cursor_x, cursor_y),
            15,
            2,
        )

        # Cursor center.
        pygame.draw.circle(
            screen,
            WHITE,
            (cursor_x, cursor_y),
            3,
        )

        # ------------------------------------------
        # Input indicators
        # ------------------------------------------

        info_x = FIELD_X + FIELD_WIDTH + 35

        draw_text(screen, font, "INPUT", info_x, FIELD_Y)

        pygame.draw.circle(
            screen,
            GREEN if left else GREY,
            (info_x + 15, FIELD_Y + 55),
            10,
        )

        draw_text(
            screen,
            small_font,
            "Left",
            info_x + 35,
            FIELD_Y + 45,
        )

        pygame.draw.circle(
            screen,
            GREEN if right else GREY,
            (info_x + 15, FIELD_Y + 90),
            10,
        )

        draw_text(
            screen,
            small_font,
            "Right",
            info_x + 35,
            FIELD_Y + 80,
        )

        draw_text(
            screen,
            small_font,
            f"Smoke: {'ON' if smoke else 'OFF'}",
            info_x,
            FIELD_Y + 125,
        )

        # ------------------------------------------
        # Playback information
        # ------------------------------------------

        info_y = FIELD_Y + FIELD_HEIGHT + 25

        draw_text(
            screen,
            small_font,
            f"Time: {playhead / 1000:.2f}s / {duration / 1000:.2f}s",
            FIELD_X,
            info_y,
        )

        draw_text(
            screen,
            small_font,
            f"Cursor: X {x:.1f} | Y {y:.1f}",
            FIELD_X + 300,
            info_y,
        )

        # Timeline.
        bar_x = FIELD_X
        bar_y = info_y + 35
        bar_width = FIELD_WIDTH
        bar_height = 8

        pygame.draw.rect(
            screen,
            GREY,
            (bar_x, bar_y, bar_width, bar_height),
            border_radius=4,
        )

        progress = playhead / duration if duration > 0 else 0

        pygame.draw.rect(
            screen,
            BLUE,
            (
                bar_x,
                bar_y,
                int(bar_width * progress),
                bar_height,
            ),
            border_radius=4,
        )

        status = "PAUSED" if paused else "PLAYING"

        draw_text(
            screen,
            font,
            status,
            FIELD_X,
            bar_y + 25,
            RED if paused else GREEN,
        )

        draw_text(
            screen,
            small_font,
            "SPACE: Pause/Resume    R: Restart    ESC: Replay selection",
            FIELD_X + 130,
            bar_y + 30,
            GREY,
        )

        pygame.display.flip()

        if playhead >= duration and not paused:
            paused = True


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():
    pygame.init()

    screen = pygame.display.set_mode(
        (WINDOW_WIDTH, WINDOW_HEIGHT)
    )

    pygame.display.set_caption("Dodosu Replay Viewer")

    clock = pygame.time.Clock()

    font = pygame.font.SysFont("Arial", 22)
    small_font = pygame.font.SysFont("Arial", 16)

    print("Loading replay index...")
    replays = load_replays()

    print(f"Loaded {len(replays)} replays.")

    running = True

    while running:
        replay = select_replay(
            screen,
            clock,
            font,
            small_font,
            replays,
        )

        if replay is None:
            break

        print(f"Loading replay: {replay['replay_id']}")

        try:
            frames = load_frames(replay["replay_id"])
            beatmap_path = DATA_DIR / "maps" / replay["map_file"]

            map_objects = load_beatmap(beatmap_path)
            map_info = load_beatmap_info(beatmap_path)

            print(f"Loaded {len(map_objects)} beatmap objects.")
            print(f"Approach Rate: {map_info['ar']}")
            print(f"Preempt: {map_info['preempt']} ms")
            print(f"Loaded {len(frames):,} frames.")

            running = play_replay(
                screen,
                clock,
                font,
                small_font,
                replay,
                frames,
                map_objects,
                map_info,
            )

        except Exception as error:
            print(f"Could not load replay: {error}")

    pygame.quit()


if __name__ == "__main__":
    main()


from pathlib import Path
import math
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

def get_slider_position(slider, current_time):
    """
    Calculate the slider ball position using the processed path.

    Uses cumulative path distance so progress follows the curve
    rather than simply interpolating between point indices.
    """

    path = slider["path"]

    if len(path) < 2:
        return slider["x"], slider["y"]

    span_duration = slider["span_duration"]
    span_count = slider["span_count"]

    if span_duration <= 0:
        return slider["x"], slider["y"]

    elapsed = current_time - slider["start_time"]

    span_index = min(
        int(elapsed / span_duration),
        span_count - 1,
    )

    span_progress = (elapsed - span_index * span_duration) / span_duration
    span_progress = max(0.0, min(1.0, span_progress))

    # Reverse direction on alternating spans.
    if span_index % 2 == 1:
        span_progress = 1.0 - span_progress

    # Calculate cumulative distances along the path.
    distances = [0.0]

    for i in range(1, len(path)):
        px1, py1 = path[i - 1]
        px2, py2 = path[i]

        segment_length = ((px2 - px1) ** 2 + (py2 - py1) ** 2) ** 0.5
        distances.append(distances[-1] + segment_length)

    total_length = distances[-1]

    if total_length == 0:
        return path[0]

    target_distance = total_length * span_progress

    for i in range(1, len(path)):
        if distances[i] >= target_distance:
            segment_length = distances[i] - distances[i - 1]

            if segment_length == 0:
                return path[i]

            progress = (
                (target_distance - distances[i - 1])
                / segment_length
            )

            x = path[i - 1][0] + (path[i][0] - path[i - 1][0]) * progress
            y = path[i - 1][1] + (path[i][1] - path[i - 1][1]) * progress

            return x, y

    return path[-1]


def get_slider_outline(path, radius):
    clean_path = []

    for point in path:
        if not clean_path:
            clean_path.append(point)
            continue

        dx = point[0] - clean_path[-1][0]
        dy = point[1] - clean_path[-1][1]

        if dx * dx + dy * dy > 0.01:
            clean_path.append(point)

    if len(clean_path) < 2:
        return [], []

    directions = []

    for i in range(len(clean_path) - 1):
        dx = clean_path[i + 1][0] - clean_path[i][0]
        dy = clean_path[i + 1][1] - clean_path[i][1]

        length = math.hypot(dx, dy)

        directions.append((dx / length, dy / length))

    left_edge = []
    right_edge = []

    def add_arc(edge, x, y, start_angle, end_angle):
        delta = end_angle - start_angle

        while delta > math.pi:
            delta -= 2 * math.pi

        while delta < -math.pi:
            delta += 2 * math.pi

        steps = max(2, int(abs(delta) / (math.pi / 18)))

        for step in range(steps + 1):
            angle = start_angle + delta * step / steps

            edge.append((
                x + math.cos(angle) * radius,
                y + math.sin(angle) * radius,
            ))

    # Start point.
    dx, dy = directions[0]
    normal_angle = math.atan2(dx, -dy)

    left_edge.append((
        clean_path[0][0] + math.cos(normal_angle) * radius,
        clean_path[0][1] + math.sin(normal_angle) * radius,
    ))

    right_edge.append((
        clean_path[0][0] - math.cos(normal_angle) * radius,
        clean_path[0][1] - math.sin(normal_angle) * radius,
    ))

    # Rounded joins at every internal path point.
    for i in range(1, len(clean_path) - 1):
        x, y = clean_path[i]

        prev_dx, prev_dy = directions[i - 1]
        next_dx, next_dy = directions[i]

        prev_angle = math.atan2(prev_dx, -prev_dy)
        next_angle = math.atan2(next_dx, -next_dy)

        add_arc(left_edge, x, y, prev_angle, next_angle)

        add_arc(
            right_edge,
            x,
            y,
            prev_angle + math.pi,
            next_angle + math.pi,
        )

    # End point.
    dx, dy = directions[-1]
    normal_angle = math.atan2(dx, -dy)

    x, y = clean_path[-1]

    left_edge.append((
        x + math.cos(normal_angle) * radius,
        y + math.sin(normal_angle) * radius,
    ))

    right_edge.append((
        x - math.cos(normal_angle) * radius,
        y - math.sin(normal_angle) * radius,
    ))

    return left_edge, right_edge

def draw_map_objects(screen, objects, current_time, preempt, cs):
    for obj in objects:
        start_time = obj["start_time"]
        end_time = obj["end_time"]

        approach_start = start_time - obj["time_preempt"]

        if current_time < approach_start:
            continue

        if current_time > end_time:
            continue

        progress = (current_time - approach_start) / obj["time_preempt"]
        progress = max(0.0, min(1.0, progress))

        x = FIELD_X + int(obj["x"] * FIELD_SCALE)
        y = FIELD_Y + int(obj["y"] * FIELD_SCALE)

        radius = max(1, int(obj["radius"] * FIELD_SCALE))

        approach_radius = int(radius * (3 - 2 * progress))

        if obj["type"] == "circle":
            pygame.draw.circle(
                screen,
                (220, 100, 180),
                (x, y),
                radius,
                3,
            )

            if approach_radius > radius:
                pygame.draw.circle(
                    screen,
                    (220, 100, 180),
                    (x, y),
                    approach_radius,
                    2,
                )

        elif obj["type"] == "slider":
            path = obj["path"]

            screen_points = [
                (
                    FIELD_X + int(px * FIELD_SCALE),
                    FIELD_Y + int(py * FIELD_SCALE),
                )
                for px, py in path
            ]
            # Draw the two blue outer edges of the slider trail.
            if len(screen_points) >= 2:
                left_edge, right_edge = get_slider_outline(
                    screen_points,
                    radius,
                )

                if len(left_edge) >= 2:
                    pygame.draw.lines(
                        screen,
                        BLUE,
                        False,
                        left_edge,
                        2,
                    )

                    pygame.draw.lines(
                        screen,
                        BLUE,
                        False,
                        right_edge,
                        2,
                    )
            # Slider head outline.
            pygame.draw.circle(
                screen,
                (80, 180, 255),
                (x, y),
                radius,
                2,
            )

            if approach_radius > radius:
                pygame.draw.circle(
                    screen,
                    (80, 180, 255),
                    (x, y),
                    approach_radius,
                    2,
                )

            # Grey slider endpoint.
            end_x = FIELD_X + int(obj["end_x"] * FIELD_SCALE)
            end_y = FIELD_Y + int(obj["end_y"] * FIELD_SCALE)

            pygame.draw.circle(
                screen,
                GREY,
                (end_x, end_y),
                radius,
                2,
            )

            # Slider ball follows the path during playback.
            if start_time <= current_time <= end_time:
                ball_x, ball_y = get_slider_position(
                    obj,
                    current_time,
                )

                ball_screen_x = FIELD_X + int(ball_x * FIELD_SCALE)
                ball_screen_y = FIELD_Y + int(ball_y * FIELD_SCALE)

                pygame.draw.circle(
                    screen,
                    WHITE,
                    (ball_screen_x, ball_screen_y),
                    max(2, radius // 2),
                )

                pygame.draw.circle(
                    screen,
                    (80, 180, 255),
                    (ball_screen_x, ball_screen_y),
                    radius,
                    3,
                )

            # Mark slider repeat points.
            for event in obj["events"]:
                event_type, event_time = event[0], event[1]

                if event_type == "repeat" and current_time <= event_time:
                    repeat_x = FIELD_X + int(event[5] * FIELD_SCALE)
                    repeat_y = FIELD_Y + int(event[6] * FIELD_SCALE)

                    pygame.draw.circle(
                        screen,
                        WHITE,
                        (repeat_x, repeat_y),
                        max(2, radius // 3),
                        2,
                    )


        elif obj["type"] == "spinner":
            pygame.draw.circle(
                screen,
                (240, 190, 70),
                (x, y),
                radius,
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

import time
from bisect import bisect_right
from pathlib import Path
import math
import pygame
import polars as pl
from map_loader import load_beatmap, load_beatmap_info
import dodosu_rs
def render_slider_body(points, radius):
    start = time.perf_counter()

    result = dodosu_rs.render_slider_body(
        points,
        radius,
        BLUE,
    )

    rust_time = (time.perf_counter() - start) * 1000
    if rust_time > 2:
        print(
            f"SLOW SLIDER: {rust_time:.2f} ms | "
            f"points: {len(points)} | "
            f"radius: {radius}"
        )
    if result is None:
        return None

    min_x, min_y, width, height, rgba = result

    start = time.perf_counter()

    surface = pygame.image.frombuffer(
        rgba,
        (width, height),
        "RGBA",
    ).convert_alpha()

    surface_time = (time.perf_counter() - start) * 1000

    SLIDER_DEBUG["rust_ms"] += rust_time
    SLIDER_DEBUG["surface_ms"] += surface_time
    SLIDER_DEBUG["render_calls"] += 1
    SLIDER_DEBUG["max_pixels"] = max(
        SLIDER_DEBUG["max_pixels"],
        width * height,
    )
    SLIDER_DEBUG["max_points"] = max(
        SLIDER_DEBUG["max_points"],
        len(points),
    )

    return surface, (min_x, min_y)
# --------------------------------------------------
# Configuration
# --------------------------------------------------

DATA_DIR = Path(__file__).parent
PARQUET_DIR = DATA_DIR / "parquet"

REPLAYS_FILE = PARQUET_DIR / "replays.parquet"
MAPS_FILE = PARQUET_DIR / "maps.parquet"
FRAMES_FILE = PARQUET_DIR / "frames.parquet"
STRAINS_FILE = PARQUET_DIR / "strains.parquet"

WINDOW_WIDTH = 1450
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
SLIDER_DEBUG = {
    "rust_ms": 0.0,
    "surface_ms": 0.0,
    "render_calls": 0,
    "draw_ms": 0.0,
    "blit_ms": 0.0,
    "blit_calls": 0,
    "max_pixels": 0,
    "max_points": 0,
}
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

def load_strains(map_id):
    strains = (
        pl.read_parquet(STRAINS_FILE)
        .filter(pl.col("map_id") == map_id)
        .sort("section_index")
    )

    return {
        "times": strains["section_time"].to_list(),
        "aim": strains["aim"].to_list(),
        "aim_no_sliders": strains["aim_no_sliders"].to_list(),
        "speed": strains["speed"].to_list(),
        "flashlight": strains["flashlight"].to_list(),
    }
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
def draw_health_bar(screen, font, small_font, health, x, y, width=130):
    health = max(0.0, min(1.0, health))

    if health > 0.5:
        color = GREEN
    elif health > 0.2:
        color = (240, 190, 70)
    else:
        color = RED

    draw_text(
        screen,
        font,
        "HEALTH",
        x,
        y - 30,
    )

    pygame.draw.rect(
        screen,
        (55, 55, 65),
        (x, y, width, 14),
        border_radius=4,
    )

    pygame.draw.rect(
        screen,
        color,
        (x, y, int(width * health), 14),
        border_radius=4,
    )

    draw_text(
        screen,
        small_font,
        f"{health * 100:.1f}%",
        x,
        y + 20,
        color,
    )

def draw_hit_judgements(screen, font, timeline, current_time):
    visible_judgements = {
        "Ok": "100",
        "Meh": "50",
        "Miss": "Miss",
    }

    lifetime = 700  # milliseconds

    for event in timeline:
        event_time = event[0]
        object_type = event[2]
        judgement = event[3]

        if judgement not in visible_judgements:
            continue

        if object_type not in ("circle", "slider"):
            continue

        age = current_time - event_time

        if not 0 <= age <= lifetime:
            continue

        x = FIELD_X + int(event[9] * FIELD_SCALE)
        y = FIELD_Y + int(event[10] * FIELD_SCALE)

        text = visible_judgements[judgement]
        color = RED if judgement == "Miss" else WHITE

        surface = font.render(text, True, color)
        surface.set_alpha(int(255 * (1 - age / lifetime)))

        rect = surface.get_rect(center=(x, y - 35))
        screen.blit(surface, rect)

def get_current_score_combo(timeline, current_time):
    if not timeline:
        return 0, 0, 0.0

    event_times = [event[0] for event in timeline]
    index = bisect_right(event_times, current_time) - 1

    if index < 0:
        return 0, 0, 0.0

    event = timeline[index]

    score = event[5]
    combo = event[4]
    accuracy = event[7] * 100

    return score, combo, accuracy

def draw_score_combo(screen, font, small_font, score, combo, accuracy, x, y):
    draw_text(screen, small_font, "SCORE", x, y, GREY)
    draw_text(screen, font, f"{score:,}", x, y + 22, WHITE)

    draw_text(screen, small_font, "ACCURACY", x, y + 65, GREY)
    draw_text(screen, font, f"{accuracy:.2f}%", x, y + 87, WHITE)

    draw_text(screen, small_font, "COMBO", x, y + 130, GREY)
    draw_text(screen, font, f"{combo}x", x, y + 152, WHITE)

def draw_strain_graphs(screen, font, small_font, strains, current_time):
    graph_x = 860
    graph_y = 400

    graph_width = 540
    graph_height = 52
    graph_gap = 26

    graphs = [
        ("AIM", "aim", BLUE),
        ("AIM NO SLIDERS", "aim_no_sliders", GREEN),
        ("SPEED", "speed", (240, 190, 70)),
        ("FLASHLIGHT", "flashlight", (190, 130, 255)),
    ]

    times = strains["times"]

    if not times:
        return

    total_time = max(times[-1], 1)

    current_x = graph_x + int(
        max(0, min(total_time, current_time)) / total_time * graph_width
    )

    for index, (label, key, color) in enumerate(graphs):
        y = graph_y + index * (graph_height + graph_gap)
        values = strains[key]

        if not values:
            continue

        draw_text(screen, small_font, label, graph_x, y - 20, color)

        rect = pygame.Rect(
            graph_x,
            y,
            graph_width,
            graph_height,
        )

        pygame.draw.rect(screen, (35, 35, 45), rect)
        pygame.draw.rect(screen, (65, 65, 75), rect, 1)

        max_value = max(values) or 1.0

        points = []

        for section_time, value in zip(times, values):
            px = graph_x + int(section_time / total_time * graph_width)
            py = y + graph_height - int(value / max_value * graph_height)

            points.append((px, py))

        if len(points) > 1:
            pygame.draw.lines(screen, color, False, points, 2)

        pygame.draw.line(
            screen,
            WHITE,
            (current_x, y),
            (current_x, y + graph_height),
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
        fps = clock.get_fps()

        draw_text(
            screen,
            small_font,
            f"FPS: {fps:.0f}",
            WINDOW_WIDTH - 110,
            25,
            GREEN if fps >= 100 else RED,
        )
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
            draw_text(
                screen,
                small_font,
                f"FPS: {clock.get_fps():.0f}",
                WINDOW_WIDTH - 110,
                25,
                GREEN if clock.get_fps() >= 100 else RED,
            )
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
        fps = clock.get_fps()

        draw_text(
            screen,
            small_font,
            f"FPS: {fps:.0f}",
            WINDOW_WIDTH - 110,
            25,
            GREEN if fps >= 100 else RED,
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
    path = slider["path"]
    distances = slider["path_distances"]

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

    if span_index % 2 == 1:
        span_progress = 1.0 - span_progress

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

def prepare_slider_paths(objects):
    for obj in objects:
        if obj["type"] != "slider":
            continue

        path = obj["path"]
        distances = [0.0]

        for i in range(1, len(path)):
            dx = path[i][0] - path[i - 1][0]
            dy = path[i][1] - path[i - 1][1]

            distances.append(
                distances[-1] + math.sqrt(dx * dx + dy * dy)
            )

        obj["path_distances"] = distances

def prepare_slider_bodies(objects):
    for obj in objects:
        if obj["type"] != "slider":
            continue

        screen_points = tuple(
            (
                FIELD_X + int(px * FIELD_SCALE),
                FIELD_Y + int(py * FIELD_SCALE),
            )
            for px, py in obj["path"]
        )

        radius = max(1, int(obj["radius"] * FIELD_SCALE))

        obj["rendered_body"] = None

        if len(screen_points) >= 2:
            obj["rendered_body"] = render_slider_body(
                screen_points,
                radius,
            )
def get_slider_quads(points, radius):
    precision = 0.01
    segments = [
        (points[i], points[i + 1])
        for i in range(len(points) - 1)
    ]

    if not segments:
        return []

    quads = []

    def draw_segment(segment, previous_direction, location, end_cap):
        start, end = segment

        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length_squared = dx * dx + dy * dy

        if length_squared < precision * precision:
            direction = (1.0, 0.0)
        else:
            length = math.sqrt(length_squared)
            direction = (dx / length, dy / length)

        thickness = (-direction[1] * radius, direction[0] * radius)
        cap = (direction[0] * radius, direction[1] * radius)

        end_offset = cap if end_cap else (0.0, 0.0)
        start_offset = cap

        if location == "inside":
            start_offset = (0.0, 0.0)

        elif location == "end":
            dir2 = (-previous_direction[0], -previous_direction[1])

            dot = direction[0] * dir2[0] + direction[1] * dir2[1]

            if dot < 0:
                p_dot = direction[0] * dir2[1] - direction[1] * dir2[0]
                theta = abs(math.atan(p_dot / dot))
                scale = math.sin(theta)
                start_offset = (
                    start_offset[0] * scale,
                    start_offset[1] * scale,
                )

        def add(a, b):
            return (a[0] + b[0], a[1] + b[1])

        def sub(a, b):
            return (a[0] - b[0], a[1] - b[1])

        quads.append([
            sub(add(start, thickness), start_offset),
            add(add(end, thickness), end_offset),
            add(sub(end, thickness), end_offset),
            sub(sub(start, thickness), start_offset),
        ])

    segment = segments[0]
    location = "outside"
    next_location = "end"

    last_direction = (
        segment[1][0] - segment[0][0],
        segment[1][1] - segment[0][1],
    )

    for i in range(1, len(segments)):
        direction = (
            segment[1][0] - segment[0][0],
            segment[1][1] - segment[0][1],
        )

        length_squared = direction[0] ** 2 + direction[1] ** 2
        next_vertex = segments[i][1]

        if length_squared < precision:
            segment = (segment[0], next_vertex)
            continue

        direction_to_next = (
            next_vertex[0] - segment[0][0],
            next_vertex[1] - segment[0][1],
        )

        p_dot = (
            direction[0] * direction_to_next[1]
            - direction[1] * direction_to_next[0]
        )

        if p_dot * p_dot / length_squared < precision * precision:
            next_location = "inside"

            dot = (
                direction[0] * direction_to_next[0]
                + direction[1] * direction_to_next[1]
            )

            if dot < 0:
                segment = (next_vertex, segment[1])
                location = "outside"

            elif dot > length_squared:
                segment = (segment[0], next_vertex)
                next_location = "end"

        else:
            draw_segment(
                segment,
                last_direction,
                location,
                next_location == "inside",
            )

            last_direction = direction
            segment = segments[i]
            location = next_location
            next_location = "end"

    draw_segment(segment, last_direction, location, True)

    return quads



def draw_map_objects(screen, objects, current_time, preempt, cs):
    draw_start = time.perf_counter()
    for obj in objects:
        start_time = obj["start_time"]
        end_time = obj["end_time"]

        approach_start = start_time - obj["time_preempt"]

        if current_time < approach_start or current_time > end_time:
            continue

        progress = (current_time - approach_start) / obj["time_preempt"]
        progress = max(0.0, min(1.0, progress))

        x = FIELD_X + int(obj["x"] * FIELD_SCALE)
        y = FIELD_Y + int(obj["y"] * FIELD_SCALE)

        radius = max(1, int(obj["radius"] * FIELD_SCALE))
        approach_radius = int(radius * (3 - 2 * progress))

        if obj["type"] == "circle":
            pygame.draw.circle(
                screen, (220, 100, 180), (x, y), radius, 3
            )

            if approach_radius > radius:
                pygame.draw.circle(
                    screen, (220, 100, 180), (x, y), approach_radius, 2
                )

        elif obj["type"] == "slider":
            rendered = obj.get("rendered_body")

            if rendered is not None:
                body_surface, (body_x, body_y) = rendered

                blit_start = time.perf_counter()
                screen.blit(body_surface, (body_x, body_y))
                blit_elapsed = (time.perf_counter() - blit_start) * 1000

                SLIDER_DEBUG["blit_ms"] += blit_elapsed
                SLIDER_DEBUG["blit_calls"] += 1

                SLIDER_DEBUG["max_pixels"] = max(
                    SLIDER_DEBUG["max_pixels"],
                    body_surface.get_width() * body_surface.get_height(),
)

            # Slider head outline.
            pygame.draw.circle(screen, (80, 180, 255), (x, y), radius, 2)

            if approach_radius > radius:
                pygame.draw.circle(
                    screen, (80, 180, 255), (x, y), approach_radius, 2
                )

            # Slider endpoint.
            end_x = FIELD_X + int(obj["end_x"] * FIELD_SCALE)
            end_y = FIELD_Y + int(obj["end_y"] * FIELD_SCALE)

            pygame.draw.circle(
                screen, GREY, (end_x, end_y), radius, 2
            )

            # Slider ball.
            if start_time <= current_time <= end_time:
                ball_x, ball_y = get_slider_position(obj, current_time)

                ball_screen_x = FIELD_X + int(ball_x * FIELD_SCALE)
                ball_screen_y = FIELD_Y + int(ball_y * FIELD_SCALE)

                pygame.draw.circle(
                    screen, WHITE, (ball_screen_x, ball_screen_y),
                    max(2, radius // 2)
                )

                pygame.draw.circle(
                    screen, (80, 180, 255),
                    (ball_screen_x, ball_screen_y), radius, 3
                )

            # Repeat markers.
            for event in obj["events"]:
                event_type, event_time = event[0], event[1]

                if event_type == "repeat" and current_time <= event_time:
                    repeat_x = FIELD_X + int(event[5] * FIELD_SCALE)
                    repeat_y = FIELD_Y + int(event[6] * FIELD_SCALE)

                    pygame.draw.circle(
                        screen, WHITE, (repeat_x, repeat_y),
                        max(2, radius // 3), 2
                    )

        elif obj["type"] == "spinner":
            pygame.draw.circle(
                screen, (240, 190, 70), (x, y), radius, 3
            )
    SLIDER_DEBUG["draw_ms"] += (
    time.perf_counter() - draw_start
    ) * 1000



def play_replay(
    screen, clock, font, small_font,
    replay, frames, map_objects, map_info,
    playback_rate, health_data
):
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
    strains = load_strains(replay["map_id"])
    running = True
    debug_frames = 0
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
            playhead += dt * playback_rate
            playhead = min(playhead, duration)

        target_time = first_time + playhead
        score, combo, accuracy = get_current_score_combo(
            health_data["timeline"],
            target_time,
        )
        health = dodosu_rs.get_health_at(
            health_data["health_events"],
            health_data["health_drain_rate"],
            health_data["health_drain_start"],
            health_data["health_no_drain"],
            target_time,
        )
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
        fps = clock.get_fps()
        draw_text(
            screen,
            small_font,
            f"FPS: {fps:.0f}",
            WINDOW_WIDTH - 110,
            25,
            GREEN if fps >= 100 else RED,
        )
        draw_playfield(screen)
        draw_map_objects(
            screen,
            map_objects,
            target_time,
            map_info["preempt"],
            map_info["cs"],
        )
        draw_hit_judgements(
            screen,
            font,
            health_data["timeline"],
            target_time,
        )

        debug_frames += 1

        if debug_frames >= 120:
            calls = SLIDER_DEBUG["render_calls"]
            blits = SLIDER_DEBUG["blit_calls"]

            print(f"\n--- PERFORMANCE DEBUG ({debug_frames} frames) ---")
            print(f"Slider renders: {calls}")
            print(f"Total map drawing: {SLIDER_DEBUG['draw_ms'] / debug_frames:.2f} ms/frame")
            print(f"Slider blits: {blits}")
            print(f"Average blit: {SLIDER_DEBUG['blit_ms'] / max(blits, 1):.3f} ms")
            print(f"Total blit time: {SLIDER_DEBUG['blit_ms'] / debug_frames:.3f} ms/frame")
            print(f"Largest active slider: {SLIDER_DEBUG['max_pixels']:,} pixels")

            for key in SLIDER_DEBUG:
                SLIDER_DEBUG[key] = 0

            debug_frames = 0

            debug_frames = 0
        draw_text(
            screen,
            small_font,
            f"Mods: {mods_text}",
            860,
            FIELD_Y + 165,
            BLUE,
        )
        draw_health_bar(
            screen,
            font,
            small_font,
            health,
            860,
            FIELD_Y + 220,
            width=130,
        )
        draw_score_combo(
            screen,
            font,
            small_font,
            score,
            combo,
            accuracy,
            1060,
            FIELD_Y + 140,
        )
        draw_strain_graphs(
            screen,
            font,
            small_font,
            strains,
            target_time,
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

        info_x = 860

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
        print("Replay fields:", replay.keys())
        print("Replay data:", replay)
        try:
            load_start = time.perf_counter()

            frames = load_frames(replay["replay_id"])
            frames_time = (time.perf_counter() - load_start) * 1000

            beatmap_path = DATA_DIR / "maps" / replay["map_file"]

            stage_start = time.perf_counter()
            map_objects, playback_rate, hidden = load_beatmap(
                beatmap_path,
                replay["mods"],
                classic=True,
            )
            map_time = (time.perf_counter() - stage_start) * 1000

            stage_start = time.perf_counter()
            prepare_slider_paths(map_objects)
            paths_time = (time.perf_counter() - stage_start) * 1000

            stage_start = time.perf_counter()
            prepare_slider_bodies(map_objects)
            bodies_time = (time.perf_counter() - stage_start) * 1000

            print("\n--- REPLAY LOADING DEBUG ---")
            print(f"Frame loading:       {frames_time:.2f} ms")
            print(f"Beatmap loading:     {map_time:.2f} ms")
            print(f"Slider path setup:   {paths_time:.2f} ms")
            print(f"Slider body render:  {bodies_time:.2f} ms")
            print(f"Total:               {frames_time + map_time + paths_time + bodies_time:.2f} ms")
            print(f"Slider count:        {SLIDER_DEBUG['render_calls']}")
            print(f"Rust rendering:      {SLIDER_DEBUG['rust_ms']:.2f} ms")
            print(f"Surface conversion:  {SLIDER_DEBUG['surface_ms']:.2f} ms")
            print(
                f"Pre-rendered {SLIDER_DEBUG['render_calls']} slider bodies | "
                f"Rust: {SLIDER_DEBUG['rust_ms']:.2f} ms | "
                f"Surface conversion: {SLIDER_DEBUG['surface_ms']:.2f} ms"
            )

            for key in SLIDER_DEBUG:
                SLIDER_DEBUG[key] = 0
            map_info = load_beatmap_info(beatmap_path)
            health_data = dodosu_rs.judge_replay(
                str(beatmap_path),
                str(DATA_DIR / "raw" / replay["replay_file"]),
            )
            print("\n--- PP TIMELINE INSPECTION ---")

            for event in health_data["timeline"][:20]:
                print("Length:", len(event), "| Event:", event)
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
                playback_rate,
                health_data,
            )

        except Exception as error:
            print(f"Could not load replay: {error}")

    pygame.quit()


if __name__ == "__main__":
    main()

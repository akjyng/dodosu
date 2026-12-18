
import math

import numpy as np
import pygame


# Playfield coordinates are 512 x 384.
SCALE = 2
PLAYFIELD_OFFSET_X = 0
PLAYFIELD_OFFSET_Y = -70

# Colours
CIRCLE_FILL = (45, 95, 145)
CIRCLE_OUTLINE = (220, 235, 255)
APPROACH_COLOR = (100, 210, 255)


class ReplayRenderer:

    def __init__(self, beatmap):
        self.beatmap = beatmap
        self.metadata = beatmap.metadata

        # Convert object data to NumPy arrays once.
        objects = beatmap.hit_objects

        self.object_types = objects["object_type"].to_numpy()
        self.xs = objects["x"].to_numpy(dtype=float)
        self.ys = objects["y"].to_numpy(dtype=float)
        self.start_times = objects["start_time"].to_numpy(dtype=float)

        # Ensure objects are ordered by hit time.
        order = np.argsort(self.start_times, kind="stable")

        self.object_types = self.object_types[order]
        self.xs = self.xs[order]
        self.ys = self.ys[order]
        self.start_times = self.start_times[order]

        # Calculate approach time from Approach Rate.
        ar = float(self.metadata["approach_rate"])

        if ar < 5:
            self.preempt = 1800 - 120 * ar
        else:
            self.preempt = 1200 - 150 * (ar - 5)

        # Calculate circle radius from Circle Size.
        cs = float(self.metadata["circle_size"])
        self.circle_radius = (54.4 - 4.48 * cs) * SCALE

        # Approach circles begin larger than hit circles.
        self.approach_start_radius = self.circle_radius * 3.5

        self.visible_types = {"circle"}

    def draw(self, screen, playback_time):

        # Find objects whose approach windows have started.
        first_visible = np.searchsorted(
            self.start_times,
            playback_time,
            side="left"
        )

        # Only inspect objects that could currently be visible.
        earliest_time = playback_time
        latest_time = playback_time + self.preempt

        first_visible = np.searchsorted(
            self.start_times,
            earliest_time,
            side="left"
        )

        last_visible = np.searchsorted(
            self.start_times,
            latest_time,
            side="right"
        )

        for i in range(first_visible, last_visible):

            object_type = self.object_types[i]

            # First version only renders standard hit circles.
            if object_type not in self.visible_types:
                continue

            hit_time = self.start_times[i]
            time_until_hit = hit_time - playback_time

            if time_until_hit < 0 or time_until_hit > self.preempt:
                continue

            x = int(self.xs[i] * SCALE) + PLAYFIELD_OFFSET_X
            y = int(self.ys[i] * SCALE) + PLAYFIELD_OFFSET_Y

            # 1.0 at the beginning, 0.0 at hit time.
            progress = time_until_hit / self.preempt

            # Approach circle shrinks towards the hit circle.
            approach_radius = self.circle_radius + (
                self.approach_start_radius - self.circle_radius
            ) * progress

            position = (x, y)

            # Approach circle.
            pygame.draw.circle(
                screen,
                APPROACH_COLOR,
                position,
                max(1, int(approach_radius)),
                width=3
            )

            # Main hit circle.
            pygame.draw.circle(
                screen,
                CIRCLE_FILL,
                position,
                int(self.circle_radius)
            )

            pygame.draw.circle(
                screen,
                CIRCLE_OUTLINE,
                position,
                int(self.circle_radius),
                width=3
            )

            # Inner detail.
            pygame.draw.circle(
                screen,
                APPROACH_COLOR,
                position,
                max(1, int(self.circle_radius * 0.65)),
                width=2
            )

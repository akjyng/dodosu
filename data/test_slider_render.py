import time
import pygame
import numpy as np
import dodosu_rs

from replay_viewer import render_slider_body, BLUE

points = (
    (100, 100),
    (120, 80),
    (150, 90),
    (170, 130),
    (200, 110),
    (220, 150),
)

radius = 25

def numpy_render():
    return render_slider_body(points, radius)

def rust_render():
    return dodosu_rs.render_slider_body(points, radius, BLUE)

# Warm up
for _ in range(10):
    numpy_render()
    rust_render()

iterations = 100

start = time.perf_counter()
for _ in range(iterations):
    numpy_render()
numpy_time = time.perf_counter() - start

start = time.perf_counter()
for _ in range(iterations):
    rust_render()
rust_time = time.perf_counter() - start

print(f"NumPy: {numpy_time / iterations * 1000:.3f} ms/render")
print(f"Rust:  {rust_time / iterations * 1000:.3f} ms/render")
print(f"Speedup: {numpy_time / rust_time:.2f}x")

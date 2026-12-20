use rosu_pp::{Beatmap, Difficulty};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict};

use osu_replay_judge::{
    beatmap,
    engine::Engine,
    mods::Mods,
    process,
    replay,
    score::HitResult,
};

#[pyfunction]
fn get_replay_data<'py>(
    py: Python<'py>,
    path: &str,
) -> PyResult<Bound<'py, PyDict>> {
    let data = std::fs::read(path)
    .map_err(|e| PyValueError::new_err(e.to_string()))?;

    let replay = replay::decode(&data, 0)
    .map_err(PyValueError::new_err)?;

    let header = replay.header;
    let result = PyDict::new(py);

    result.set_item("beatmap_md5", header.beatmap_md5)?;
    result.set_item("player_name", header.player_name)?;
    result.set_item("mods", header.mods)?;
    result.set_item("score", header.total_score)?;
    result.set_item("max_combo", header.max_combo)?;
    result.set_item("count_300", header.count300)?;
    result.set_item("count_100", header.count100)?;
    result.set_item("count_50", header.count50)?;
    result.set_item("geki", header.geki)?;
    result.set_item("katu", header.katu)?;
    result.set_item("misses", header.misses)?;
    result.set_item("game_mode", header.game_mode)?;
    result.set_item("version", header.version)?;
    result.set_item("timestamp", header.timestamp)?;

    let frames: Vec<(f64, f32, f32, bool, bool, bool)> = replay
    .frames
    .iter()
    .map(|frame| (
        frame.time,
        frame.position.0,
        frame.position.1,
        frame.left,
        frame.right,
        frame.smoke,
    ))
    .collect();

    result.set_item("frames", frames)?;

    Ok(result)
}

#[pyfunction]
fn judge_replay<'py>(
    py: Python<'py>,
    beatmap_path: &str,
    replay_path: &str,
) -> PyResult<Bound<'py, PyDict>> {
    // Decode beatmap.
    let beatmap_content = std::fs::read_to_string(beatmap_path)
    .map_err(|e| PyValueError::new_err(e.to_string()))?;

    let map = beatmap::decode(&beatmap_content)
    .map_err(PyValueError::new_err)?;

    // Decode replay using the actual beatmap version.
    let rep = replay::decode_file(replay_path, map.version)
    .map_err(PyValueError::new_err)?;

    let header = &rep.header;

    if header.game_mode != 0 {
        return Err(PyValueError::new_err(
            "Only osu!standard replays are supported",
        ));
    }

    // Match the CLI's Classic/lazer detection.
    let is_legacy_score = (header.version as i64) < 30_000_000;

    let mods = Mods::from_legacy(header.mods, is_legacy_score)
    .map_err(PyValueError::new_err)?;

    let difficulty = process::apply_difficulty_mods(
        map.difficulty,
        mods.hard_rock,
        mods.easy,
    );

    let processed = process::process(
        &map,
        difficulty,
        mods.classic,
        mods.hard_rock,
    );

    let mut engine = Engine::new(processed, &mods);
    engine.run(&rep.frames);

    let score = &engine.score;
    let result = PyDict::new(py);

    result.set_item("player_name", &header.player_name)?;
    result.set_item("beatmap_md5", &header.beatmap_md5)?;
    result.set_item("mods", header.mods)?;
    result.set_item("mode", if mods.classic { "classic" } else { "lazer" })?;

    result.set_item("total_score", score.total_score())?;
    result.set_item("classic_display_score", score.classic_display_score())?;
    result.set_item("max_combo", score.highest_combo)?;
    result.set_item("accuracy", score.accuracy())?;

    result.set_item(
        "unstable_rate",
        score.unstable_rate(),
    )?;

    result.set_item("count_300", score.get_count(HitResult::Great))?;
    result.set_item("count_100", score.get_count(HitResult::Ok))?;
    result.set_item("count_50", score.get_count(HitResult::Meh))?;
    result.set_item("misses", score.get_count(HitResult::Miss))?;
    result.set_item("stable_slider_breaks", engine.stable_slider_breaks())?;

    result.set_item("judgement_events", score.hit_events.len())?;
    result.set_item("timeline_events", engine.timeline.len())?;
    result.set_item("frame_snapshots", engine.snapshots.len())?;

    // Return judgement timeline.
    let timeline: Vec<(
        f64, usize, String, String, i32, i64, i64, f64, f64, f64, f64
    )> = engine.timeline
    .iter()
    .map(|event| (
        event.time,
        event.object_index,
        event.label.clone(),
                  format!("{:?}", event.result),
                      event.combo,
                      event.score,
                      event.classic_score,
                      event.accuracy,
                      event.time_offset,
                      event.cursor.x as f64,
                      event.cursor.y as f64,
    ))
    .collect();

    result.set_item("timeline", timeline)?;

    // Return engine frame snapshots for playback/visualization.
    let snapshots: Vec<(f64, f32, f32, bool, bool, bool)> = engine.snapshots
    .iter()
    .map(|frame| (
        frame.time,
        frame.cursor.x,
        frame.cursor.y,
        frame.left,
        frame.right,
        frame.smoke,
    ))
    .collect();

    result.set_item("snapshots", snapshots)?;

    result.set_item("health_failed", engine.health.failed)?;
    result.set_item("health_drain_rate", engine.health.drain_rate)?;
    result.set_item("health_drain_start", engine.health.drain_start)?;
    result.set_item("health_drain_end", engine.health.drain_end)?;
    result.set_item("health_no_drain", engine.health.no_drain.clone())?;
    result.set_item("health_events", engine.health.events.clone())?;
    Ok(result)
}

#[pyfunction]
fn get_health_at(
    mut events: Vec<(f64, f64)>,
                 drain_rate: f64,
                 drain_start: f64,
                 no_drain: Vec<(f64, f64)>,
                 time: f64,
) -> f64 {
    // health_at uses binary search, so events must be sorted by time.
    events.sort_by(|a, b| a.0.total_cmp(&b.0));

    let health = osu_replay_judge::health::HealthInfo {
        events,
        drain_rate,
        drain_start,
        drain_end: 0.0,
        no_drain,
        failed: false,
    };

    osu_replay_judge::health::health_at(&health, time)
}

#[pyfunction]
fn get_beatmap_objects<'py>(
    py: Python<'py>,
    beatmap_path: &str,
) -> PyResult<Vec<Bound<'py, PyDict>>> {
    let content = std::fs::read_to_string(beatmap_path)
    .map_err(|e| PyValueError::new_err(e.to_string()))?;

    let map = beatmap::decode(&content)
    .map_err(PyValueError::new_err)?;

    let mut objects = Vec::new();

    for object in &map.objects {
        let start_time = object.start_time;

        let (object_type, end_time, repeat_count) = match &object.raw {
            beatmap::RawHitObject::Circle { .. } => {
                ("circle", start_time, 0)
            }

            beatmap::RawHitObject::Spinner { end_time } => {
                ("spinner", *end_time, 0)
            }

            beatmap::RawHitObject::Slider {
                path,
                repeat_count,
                ..
            } => {
                let timing = map.timing_point_at(start_time);
                let repeats = *repeat_count + 1;

                let duration =
                path.distance()
                * repeats as f64
                * timing.beat_length
                / (
                    100.0
                    * map.difficulty.slider_multiplier as f64
                    * object.slider_velocity_multiplier
                );

                ("slider", start_time + duration, *repeat_count)
            }
        };

        let result = PyDict::new(py);

        result.set_item("type", object_type)?;
        result.set_item("start_time", start_time)?;
        result.set_item("end_time", end_time)?;
        result.set_item("duration", end_time - start_time)?;
        result.set_item("repeat_count", repeat_count)?;

        objects.push(result);
    }

    Ok(objects)
}

#[pyfunction]
fn get_processed_beatmap<'py>(
    py: Python<'py>,
    beatmap_path: &str,
    mod_bits: u32,
    classic: bool,
) -> PyResult<Bound<'py, PyDict>> {
    use osu_replay_judge::process::{NestedKind, ProcKind};

    let content = std::fs::read_to_string(beatmap_path)
    .map_err(|e| PyValueError::new_err(e.to_string()))?;

    let map = beatmap::decode(&content)
    .map_err(PyValueError::new_err)?;

    // Use the same mod interpretation and processing as the judge.
    let mods = Mods::from_legacy(mod_bits, classic)
    .map_err(PyValueError::new_err)?;

    let difficulty = process::apply_difficulty_mods(
        map.difficulty,
        mods.hard_rock,
        mods.easy,
    );

    let processed = process::process(
        &map,
        difficulty,
        mods.classic_slider_behaviour,
        mods.hard_rock,
    );

    let result = PyDict::new(py);
    result.set_item("rate", mods.rate)?;
    result.set_item("hidden", mods.hidden)?;
    result.set_item("ar", processed.difficulty.ar)?;
    result.set_item("cs", processed.difficulty.cs)?;
    result.set_item("od", processed.difficulty.od)?;
    result.set_item("hp", processed.difficulty.hp)?;
    result.set_item("slider_multiplier", processed.difficulty.slider_multiplier)?;
    result.set_item("slider_tick_rate", processed.difficulty.slider_tick_rate)?;

    let mut objects = Vec::new();

    for object in &processed.objects {
        let item = PyDict::new(py);

        let stack_offset = object.stack_offset();
        let head_position = object.stacked_position();
        let tail_position = object.end_position + stack_offset;

        item.set_item("start_time", object.start_time)?;
        item.set_item("end_time", object.end_time)?;
        item.set_item("duration", object.end_time - object.start_time)?;

        item.set_item("x", head_position.x)?;
        item.set_item("y", head_position.y)?;
        item.set_item("end_x", tail_position.x)?;
        item.set_item("end_y", tail_position.y)?;

        item.set_item("stack_height", object.stack_height)?;
        item.set_item("scale", object.scale)?;
        item.set_item("radius", object.radius)?;
        item.set_item("time_preempt", object.time_preempt)?;

        item.set_item("new_combo", object.new_combo)?;
        item.set_item("combo_index", object.combo_index_with_offsets)?;
        item.set_item("index_in_combo", object.index_in_current_combo)?;

        match &object.kind {
            ProcKind::Circle => {
                item.set_item("type", "circle")?;
            }

            ProcKind::Spinner {
                spins_required,
                maximum_bonus_spins,
                ticks,
            } => {
                item.set_item("type", "spinner")?;
                item.set_item("spins_required", spins_required)?;
                item.set_item("maximum_bonus_spins", maximum_bonus_spins)?;
                item.set_item("spinner_ticks", ticks)?;
            }

            ProcKind::Slider {
                path,
                nested,
                velocity,
                span_count,
                span_duration,
                duration,
            } => {
                item.set_item("type", "slider")?;
                item.set_item("velocity", velocity)?;
                item.set_item("span_count", span_count)?;
                item.set_item("span_duration", span_duration)?;
                item.set_item("duration", duration)?;

                // Calculated path points are relative to the slider head.
                // Convert them to absolute, stacked playfield coordinates.
                let path_points: Vec<(f32, f32)> = path
                .calculated_path()
                .iter()
                .map(|point| {
                    let absolute = head_position + *point;
                    (absolute.x, absolute.y)
                })
                .collect();

                item.set_item("path", path_points)?;

                // Export every nested slider event with its actual position.
                let events: Vec<(
                    String,
                    f64,
                    usize,
                    f64,
                    f64,
                    f32,
                    f32,
                )> = nested
                .iter()
                .map(|event| {
                    let kind = match event.kind {
                        NestedKind::Head => "head",
                        NestedKind::Tick => "tick",
                        NestedKind::Repeat => "repeat",
                        NestedKind::Tail => "tail",
                    };

                    let position =
                    head_position + path.position_at(event.path_progress);

                    (
                        kind.to_string(),
                     event.time,
                     event.span_index,
                     event.span_start_time,
                     event.path_progress,
                     position.x,
                     position.y,
                    )
                })
                .collect();

                item.set_item("events", events)?;
            }
        }

        objects.push(item);
    }

    result.set_item("objects", objects)?;

    Ok(result)
}


#[pyfunction]
fn render_slider_body<'py>(
    py: Python<'py>,
    points: Vec<(f32, f32)>,
                           radius: f32,
                           accent: (u8, u8, u8),
) -> Option<(i32, i32, usize, usize, Bound<'py, PyBytes>)> {
    if points.len() < 2 || radius <= 0.0 {
        return None;
    }

    let margin = radius.ceil() as i32 + 2;

    let min_px = points.iter().map(|p| p.0).fold(f32::INFINITY, f32::min);
    let min_py = points.iter().map(|p| p.1).fold(f32::INFINITY, f32::min);
    let max_px = points.iter().map(|p| p.0).fold(f32::NEG_INFINITY, f32::max);
    let max_py = points.iter().map(|p| p.1).fold(f32::NEG_INFINITY, f32::max);

    let min_x = min_px.floor() as i32 - margin;
    let min_y = min_py.floor() as i32 - margin;
    let max_x = max_px.ceil() as i32 + margin;
    let max_y = max_py.ceil() as i32 + margin;

    let width = (max_x - min_x + 1) as usize;
    let height = (max_y - min_y + 1) as usize;

    if width == 0 || height == 0 {
        return None;
    }
    let estimated_checks =
    (points.len() - 1) as u64 * width as u64 * height as u64;

    if estimated_checks > 10_000_000 {
        println!(
            "EXPENSIVE SLIDER: {} points | {}x{} | {:.1} million checks",
            points.len(),
                 width,
                 height,
                 estimated_checks as f64 / 1_000_000.0
        );
    }

    // Equivalent to NumPy's float32 coverage array.
    let mut coverage = vec![0.0f32; width * height];

    // osu! PathPrepass: maximum blending of segment coverage.
    // osu! PathPrepass: maximum blending of segment coverage.
    // Only scan pixels within each segment's radius-expanded bounding box.
    for i in 0..points.len() - 1 {
        let start = points[i];
        let end = points[i + 1];

        let dx = end.0 - start.0;
        let dy = end.1 - start.1;

        let length_squared = dx * dx + dy * dy;

        // Conservative bounds: include extra pixels to avoid missing
        // any pixel centers that could receive coverage.
        let col_start = ((start.0.min(end.0) - radius
        - min_x as f32 - 0.5)
        .floor() as isize - 1)
        .max(0) as usize;

        let col_end = ((start.0.max(end.0) + radius
        - min_x as f32 - 0.5)
        .ceil() as isize + 2)
        .clamp(0, width as isize) as usize;

        let row_start = ((start.1.min(end.1) - radius
        - min_y as f32 - 0.5)
        .floor() as isize - 1)
        .max(0) as usize;

        let row_end = ((start.1.max(end.1) + radius
        - min_y as f32 - 0.5)
        .ceil() as isize + 2)
        .clamp(0, height as isize) as usize;

        for row in row_start..row_end {
            let pixel_y = (row as f32 + min_y as f32) + 0.5;

            for col in col_start..col_end {
                let pixel_x = (col as f32 + min_x as f32) + 0.5;

                let distance = if length_squared < 0.000001 {
                    let diff_x = pixel_x - start.0;
                    let diff_y = pixel_y - start.1;

                    (diff_x * diff_x + diff_y * diff_y).sqrt()
                } else {
                    let diff_x = pixel_x - start.0;
                    let diff_y = pixel_y - start.1;

                    let mut t = (diff_x * dx + diff_y * dy) / length_squared;
                    t = t.clamp(0.0, 1.0);

                    let closest_x = start.0 + t * dx;
                    let closest_y = start.1 + t * dy;

                    let dist_x = pixel_x - closest_x;
                    let dist_y = pixel_y - closest_y;

                    (dist_x * dist_x + dist_y * dist_y).sqrt()
                };

                let segment_coverage =
                (1.0 - distance / radius).clamp(0.0, 1.0);

                let index = row * width + col;

                coverage[index] =
                coverage[index].max(segment_coverage);
            }
        }
    }

    // Default osu! slider body gradient.
    let border_portion = 0.128f32;
    let gradient_portion = 1.0 - border_portion;
    let aa_portion = 0.02f32;

    let border = (25u8, 35u8, 55u8);

    // RGBA output, row-major.
    let mut rgba = Vec::with_capacity(width * height * 4);

    for value in coverage {
        let is_border = value <= border_portion;

        let progress = ((value - border_portion) / gradient_portion)
        .clamp(0.0, 1.0);

        let accent_alpha = 0.8f32 - 0.5f32 * progress;

        let mut alpha = if is_border {
            1.0f32
        } else {
            accent_alpha
        };

        // SmoothPath outer-edge antialiasing.
        alpha *= (value / aa_portion).clamp(0.0, 1.0);

        let rgb = if is_border {
            border
        } else {
            accent
        };

        rgba.push(rgb.0);
        rgba.push(rgb.1);
        rgba.push(rgb.2);
        rgba.push((alpha * 255.0).clamp(0.0, 255.0) as u8);
    }

    Some((min_x, min_y, width, height, PyBytes::new(py, &rgba)))
}

#[pyfunction]
fn get_strains<'py>(
    py: Python<'py>,
    beatmap_path: &str,
    mod_bits: u32,
) -> PyResult<Bound<'py, PyDict>> {
    let map = Beatmap::from_path(beatmap_path)
    .map_err(|e| PyValueError::new_err(format!("Failed to load beatmap: {e}")))?;

    let difficulty = Difficulty::new().mods(mod_bits);
    let strains_result = difficulty.strains(&map);

    let section_length = strains_result.section_len();

    let rosu_pp::any::Strains::Osu(strains) = strains_result else {
        return Err(PyValueError::new_err(
            "Strain extraction currently supports osu!standard only",
        ));
    };

    let result = PyDict::new(py);

    result.set_item("section_length", section_length)?;
    result.set_item("aim", strains.aim)?;
    result.set_item("aim_no_sliders", strains.aim_no_sliders)?;
    result.set_item("speed", strains.speed)?;
    result.set_item("flashlight", strains.flashlight)?;

    Ok(result)
}

#[pymodule]
fn dodosu_rs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(get_replay_data, m)?)?;
    m.add_function(wrap_pyfunction!(judge_replay, m)?)?;
    m.add_function(wrap_pyfunction!(get_beatmap_objects, m)?)?;
    m.add_function(wrap_pyfunction!(get_processed_beatmap, m)?)?;
    m.add_function(wrap_pyfunction!(render_slider_body, m)?)?;
    m.add_function(wrap_pyfunction!(get_health_at, m)?)?;
    m.add_function(wrap_pyfunction!(get_strains, m)?)?;
    Ok(())
}

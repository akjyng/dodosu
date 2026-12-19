
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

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

    Ok(result)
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

#[pymodule]
fn dodosu_rs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(get_replay_data, m)?)?;
    m.add_function(wrap_pyfunction!(judge_replay, m)?)?;
    m.add_function(wrap_pyfunction!(get_beatmap_objects, m)?)?;
    Ok(())
}

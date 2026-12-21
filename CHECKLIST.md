## gheanfoil: data pipeline, plots & experiments

### Setup
- [x] Setup python virtual env, confirm it runs
- [x] Review schema draft and comment before it's finalised

### Replay parsing
- [x] Pick a replay parsing library and parse a handful of .osr files by hand
- [x] Run the parser over all ~22k replays; log and count any failures
- [x] Extract per-replay metadata: timestamp, beatmap hash, mods, mode, score/acc/misses
- [x] Extract per-replay hit events: time of each hit/miss and its result (300/100/50/miss)
- [x] Write both to Parquet following the agreed schema

### Matching replays to maps
- [x] Build a lookup from beatmap hash → .osu file in the Songs  (not in the songs folder but close enough)
- [x] Report the match rate (how many replays have their map available)
- [ ] Download missing maps where possible; list the ones that can't be found (We need a beatmap mirror for that)

### Difficulty / strains
- [x] Compute strain values (aim, speed, etc.) per map with rosu-pp-py
- [x] Handle mods correctly (DT/HT change timing, HR/EZ change difficulty)
- [x] Write per-map strains to Parquet (one row per map + mods + strain section)
- [x] Hand over small sample files early so alignment work can start

### Break detection
- [ ] Find gaps in play history using decided definition of a "break"
- [ ] Output a table of breaks: start, end, length

### Plotting module
- [ ] Functions that take the analysis tables and draw:
  - [ ] skill over time (per skill)
  - [ ] breaks shaded on the timeline
  - [ ] decay/recovery around each break
- [ ] Keep plotting separate from analysis logic (plots take tables in, return figures)

### Experiments
- [ ] "Reward passes" pp rework, scored with the shared evaluation harness

### Very Important
- [ ] For some reason integrating osu-replay-judge directly has weird slider judgement which needs to be fixed 
- [ ] rosu-pp has been implemented but there should be more data you could get from the library
---

## akjyng: lead, core analysis & evaluation

### Repo setup
- [ ] Turn on branch protection for main (PRs only)
- [ ] Add .gitignore + .gitkeep files in data/raw, data/maps, data/processed
- [ ] Set up the folder skeleton (src/osu_skill/, scripts/, notebooks/, tests/)
- [ ] Add .env.example with the path settings

### Lead duties (ongoing)
- [ ] Turn ghean's list into GitHub Issues, each with input, output and "done when"
- [ ] Review his PRs promptly (he's blocked while waiting)
- [ ] Define what counts as a break, so he can build break detection

### Data inventory (step 0)
- [ ] Count replays per month from 2018 to now and plot it
- [ ] Work out which timestamp is trustworthy (replay data vs file name vs file metadata)
- [ ] Check whether fails/quits have replays, or only completed plays
- [ ] Mod breakdown and non-standard mode count
- [ ] Write a short inventory summary and share it with ghean

### Schema (you draft, he reviews)
- [ ] Draft schema.py: replay metadata table, hit events table, per-map strain table, aligned per-hit table
- [ ] Get ghean's review, then merge it as its own PR
- [ ] Build small fake tables matching the schema, to work against before real data lands

### Alignment (core)
- [ ] Join each hit event to the map's strain at that moment
- [ ] Handle mod timing (DT) consistently with his strain output
- [ ] Decide how a miss is attributed to a skill (aim vs speed vs ...)
- [ ] Tests in tests/test_align.py using fixtures

### Evaluation setup (step 1)
- [ ] Define what "good metric" means: what does it predict, over what time window?
- [ ] Decide the time-based train/test split (no peeking at the future)
- [ ] Choose a scoring measure for predictions
- [ ] Build the evaluation harness against the fake tables

### Baseline (step 2)
- [ ] Implement the dumbest reasonable baseline (e.g. rolling hit rate or rolling star rating on passes)
- [ ] Score it with the harness; this is the number everything else has to beat

### Analysis (step 3)
- [ ] Swap in the real tables once his pipeline is ready
- [ ] Per-skill scores (aim/speed/etc.) from the aligned table
- [ ] Measure decay during breaks and recovery time, per skill (using his breaks table)
- [ ] Hand analysis tables to his plotting module
- [ ] Note the survivorship bias if only completed plays are saved
- [ ] Score his pp-rework experiment with the harness when it's ready

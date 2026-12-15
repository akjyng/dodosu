import pandas as pd

SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Conventions
# ---------------------------------------------------------------------------

TIME_UNIT = "ms"          
TIMELINE = "SCALED"       # e.g. DT will be time / 1.5
TIMEZONE = "UTC"          
MISSING_VALUE = pd.NA     # null


# ---------------------------------------------------------------------------
# Categorical values
# ---------------------------------------------------------------------------

# one judgement per hit object (one row per object in HIT_EVENTS):
#   - circles:  judged by timing of the press
#   - sliders:  judged by the fraction of slider parts hit (head, ticks,
#               repeats, end), as osu stable does for the whole slider
#   - spinners: judged by spin count / score (to be decided?)

HIT_RESULTS = [
    "300", "100", "50", "MISS"
]

OBJECT_TYPES = [
    "HIT_CIRCLE", "SLIDER", "SPINNER"
]


# ---------------------------------------------------------------------------
# Column names
# ---------------------------------------------------------------------------

REPLAY_ID = "replay_id"
PLAYED_AT = "played_at"
BEATMAP_HASH = "beatmap_hash" # MD5 of the .osu file - 32-char hex + always lowercase
MODS = "mods"
MAX_COMBO = "max_combo"
SCORE = "score"
SOURCE_FILE = "source_file"
GAME_VERSION= "game_version"

# ---------------------------------------------------------------------------
# Tables
# Each table: {column_name: dtype}, plus which columns form the key
# ---------------------------------------------------------------------------

# one row per play
REPLAYS = {
    "columns": {
        REPLAY_ID: "string",
        PLAYED_AT: "datetime64[ns, UTC]",
        BEATMAP_HASH: "string",
        MODS: "int64",
        MAX_COMBO: "int64",
        SCORE: "int64",
        SOURCE_FILE: "string",
        GAME_VERSION: "string",
    },
    "key": [REPLAY_ID],
}

HIT_EVENTS = {
    "columns": {
        REPLAY_ID: "TODO",
        # TODO: object index, object type, object time, hit time/error, result
    },
    "key": [
        # TODO: which columns uniquely identify a row?
    ],
}

MAP_STRAINS = {
    "columns": {
        BEATMAP_HASH: "TODO",
        MODS: "TODO",
        # TODO: section index, section start time, one column per skill strain
    },
    "key": [
        # TODO
    ],
}

ALIGNED_HITS = {
    "columns": {
        # TODO: hit_events columns + played_at, mods, strain values for the section
    },
    "key": [
        # TODO
    ],
}

BREAKS = {
    "columns": {
        # TODO: start, end, length
    },
    "key": [
        # TODO
    ],
}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate(df, table):
    """
    Check a DataFrame matches a table definition above.

    TODO — things worth checking:
      - are all expected columns present? any unexpected extras?
      - do the dtypes match?
      - is the key actually unique?
      - are categorical columns only using allowed values?
    Raise an error with a clear message on the first problem found.
    """
    raise NotImplementedError
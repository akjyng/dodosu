# dodosu
A tracker for osu! skill over time from replay data: per-skill (aim, speed, reading, tapping).

---

## Getting Started

### Dependencies 

Python version 3.11 or later.

### Installing

Clone the repository, create a virtual environment, activate it, and install with the dev extras.
After doing so, edit `.env` with the necessary paths.

```
git clone https://github.com/akjyng/dodosu.git
cd dodosu
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

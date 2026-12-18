# uv

Version: 0.11.32

- `uv sync --locked` installs from `uv.lock` and fails if the lock file is out of date with `pyproject.toml`. ([Locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/))
- `[project.scripts]` entries become commands that `uv run` can start. ([Configuring projects: entry points](https://docs.astral.sh/uv/concepts/projects/config/#entry-points))
- `.python-version` sets the Python version that uv uses for the project. ([Python versions](https://docs.astral.sh/uv/concepts/python-versions/))

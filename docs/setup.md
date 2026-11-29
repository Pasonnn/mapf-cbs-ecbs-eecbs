# Setup and Development

This project uses [uv](https://docs.astral.sh/uv/) to create and manage its local Python environment. The environment lives in `.venv/`, dependencies are declared in `pyproject.toml`, and `uv.lock` records resolved dependency versions.

## Install uv

Install [uv](https://docs.astral.sh/uv/) once if it is not already available:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Open a new terminal if the `uv` command is not available immediately after installation.

## Create the project environment

From the repository root, install development and visualization dependencies:

```bash
uv sync --extra all
```

This creates or updates `.venv/` automatically. Do not commit `.venv/`; it is excluded by `.gitignore`. `uv run` selects the project environment automatically, so activating it manually is optional.

## Run checks

```bash
uv run pytest
uv run ruff check .
```

## Run the Matplotlib demo

On Linux, install Tk once to enable the interactive animation window:

```bash
sudo apt-get update
sudo apt-get install -y python3-tk
```

Then, from the repository root:

```bash
uv run python -m mapf.visualization
```

If the demo reports `FigureCanvasAgg is non-interactive`, either Tk is missing or the current session has no graphical desktop available.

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
uv sync --locked --extra all
```

This creates or updates `.venv/` automatically. Do not commit `.venv/`;
it is excluded by `.gitignore`. `uv run` selects the project environment.

See [Verification](verification.md) for the complete test command, including the
benchmark-analysis tests.

## Run the demo

From the repository root, run `scripts/demo.sh`. It saves GIFs without a graphical
desktop. For an interactive window, custom paths, or the walkthrough transcript,
see [Demo](demo.md).

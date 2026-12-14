"""Shared export paths and inline previews for the analysis notebooks."""

import os
from pathlib import Path


def figure_folder(study: Path) -> Path:
    override = os.environ.get("RESILIENCE_FIGURES_ROOT")
    folder = Path(override) / study.name if override else study / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def show_figures(folder: Path, *names: str) -> None:
    from IPython.display import Image, display

    for name in names:
        display(Image(filename=str(folder / f"{name}.png")))

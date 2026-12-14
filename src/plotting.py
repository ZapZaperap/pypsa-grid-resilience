"""Figure export shared by the two studies."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.figure import Figure


def diagram_buses(buses):
    """Keep the eastern solar spur below the bypass in five-bus diagrams."""
    return {**buses, "Solar": (buses["Solar"][0], 3.45, -0.83)}


def save(fig: Figure, folder: Path, name: str) -> None:
    for extension in ("png", "pdf"):
        fig.savefig(folder / f"{name}.{extension}", dpi=240, bbox_inches="tight")
    plt.close(fig)

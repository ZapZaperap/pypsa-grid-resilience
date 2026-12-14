"""Compatibility entry point for the relocated single-outage figures."""

from single_outage.plots import (
    COLORS, MARKERS, ROOT, battery, curves, dispatch, main, plot, sensitivity, topology,
)

from .plotting import save

__all__ = [
    "COLORS", "MARKERS", "ROOT", "battery", "curves", "dispatch", "plot",
    "save", "sensitivity", "topology",
]

if __name__ == "__main__":
    main()

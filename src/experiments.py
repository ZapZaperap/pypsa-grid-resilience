"""Compatibility entry point for the relocated single-outage study."""

from single_outage.experiments import ROOT, main, run, simulate

__all__ = ["ROOT", "run", "simulate"]

if __name__ == "__main__":
    main()

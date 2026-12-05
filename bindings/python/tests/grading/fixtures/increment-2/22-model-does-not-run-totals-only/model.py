"""Fixture model, made-up figures: The model raises. The table holds book totals only."""
from gaspatchio import ActuarialFrame


def main(af: ActuarialFrame):
    raise RuntimeError("fixture: this model does not run")

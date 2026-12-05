"""Fixture model, made-up figures: The model raises. A table is given."""
from gaspatchio import ActuarialFrame


def main(af: ActuarialFrame):
    raise RuntimeError("fixture: this model does not run")

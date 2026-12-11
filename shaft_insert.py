#!/usr/bin/env python3
"""Build a STEP shaft insert with a circular or regular-polygon bore."""

from __future__ import annotations

import math

import cadquery as cq


def _size_radius(value: float, mode: str, label: str) -> float:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} must be a positive number")
    if mode == "radius":
        return value
    if mode == "diameter":
        return value / 2.0
    raise ValueError(f"{label} must be entered as a radius or diameter")


def shaft_insert_dimensions(
    outer_size: float,
    outer_size_mode: str,
    height: float,
    bore_shape: str,
    bore_size: float,
    bore_size_mode: str,
    polygon_edges: int = 6,
    polygon_fit: str = "inscribed",
) -> dict[str, float | int | str]:
    """Resolve input sizes into outer and bore dimensions (all in mm).

    An inscribed polygon uses the entered circle as its corner circle, so its
    vertices lie on that circle. A circumscribed polygon uses the entered
    circle as its tangent/flat circle, so each side touches the circle.
    """
    outer_r = _size_radius(outer_size, outer_size_mode, "Outer size")
    size_r = _size_radius(bore_size, bore_size_mode, "Shaft cutout size")
    if not math.isfinite(height) or height <= 0:
        raise ValueError("Insert height must be a positive number")

    if bore_shape == "circle":
        corner_r = size_r
        across_flats = 2.0 * size_r
        corner_diameter = 2.0 * size_r
        edges = 0
        fit = "circle"
    elif bore_shape == "polygon":
        if not isinstance(polygon_edges, int) or polygon_edges < 3:
            raise ValueError("A polygon needs at least 3 edges")
        if polygon_fit not in ("inscribed", "circumscribed"):
            raise ValueError("Choose an inscribed or circumscribed polygon")
        edges = polygon_edges
        fit = polygon_fit
        cosine = math.cos(math.pi / edges)
        if fit == "inscribed":
            corner_r = size_r
            across_flats = 2.0 * corner_r * cosine
            corner_diameter = 2.0 * corner_r
        else:
            # The entered circle is the polygon's apothem (inradius).
            corner_r = size_r / cosine
            across_flats = 2.0 * size_r
            corner_diameter = 2.0 * corner_r
    else:
        raise ValueError("Choose a circular or polygonal shaft cutout")

    wall = outer_r - corner_r
    if wall <= 0:
        raise ValueError(
            "The shaft cutout is too large: its farthest corner must fit inside the outer circle"
        )
    return {
        "outer_radius": outer_r,
        "outer_diameter": 2.0 * outer_r,
        "height": height,
        "bore_shape": bore_shape,
        "bore_input_radius": size_r,
        "bore_input_diameter": 2.0 * size_r,
        "corner_radius": corner_r,
        "corner_diameter": corner_diameter,
        "across_flats": across_flats,
        "minimum_wall": wall,
        "polygon_edges": edges,
        "polygon_fit": fit,
    }


def make_shaft_insert(
    outer_size: float,
    outer_size_mode: str,
    height: float,
    bore_shape: str,
    bore_size: float,
    bore_size_mode: str,
    polygon_edges: int = 6,
    polygon_fit: str = "inscribed",
) -> cq.Workplane:
    """Create a centered insert with its axis along Z."""
    dims = shaft_insert_dimensions(
        outer_size, outer_size_mode, height, bore_shape, bore_size,
        bore_size_mode, polygon_edges, polygon_fit,
    )
    outer_r = float(dims["outer_radius"])
    corner_r = float(dims["corner_radius"])
    z0 = -height / 2.0
    body = cq.Workplane("XY").workplane(offset=z0).circle(outer_r).extrude(height)

    if bore_shape == "circle":
        cutter = cq.Workplane("XY").workplane(offset=z0).circle(corner_r).extrude(height)
    else:
        count = int(dims["polygon_edges"])
        # A flat is horizontal at the top for a familiar hex socket orientation.
        start = math.pi / 2.0 + math.pi / count
        points = [
            (corner_r * math.cos(start + i * 2.0 * math.pi / count),
             corner_r * math.sin(start + i * 2.0 * math.pi / count))
            for i in range(count)
        ]
        cutter = (
            cq.Workplane("XY").workplane(offset=z0)
            .polyline(points).close().extrude(height)
        )
    insert = body.cut(cutter).clean()
    if len(insert.solids().vals()) != 1:
        raise RuntimeError("The shaft insert did not form one connected solid")
    return insert

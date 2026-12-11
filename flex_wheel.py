#!/usr/bin/env python3
"""Generate a V-spoke flex wheel and export it as a STEP solid.

Requires CadQuery: python -m pip install cadquery
All dimensions are in millimetres.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import cadquery as cq


def _spoke_outline(hub_r, rim_inner_r, rim_outer_r, width,
                   start_angle, pitch, v_angle_degrees, v_position_percent):
    """Create a straight sided V strip with a fixed outward apex."""
    # Extend the ends into the adjoining solids. Coincident faces can appear
    # connected in a viewer while remaining separate solids in the STEP file.
    hub_overlap = max(width, (rim_inner_r - hub_r) * 0.05)
    # Only enter a small part of the rim wall so the spoke end stays enclosed.
    rim_overlap = min(max(width * 0.15, 0.15), (rim_outer_r - rim_inner_r) * 0.2)
    spoke_start_r = hub_r - hub_overlap
    spoke_end_r = rim_inner_r + rim_overlap
    # Place the apex along the hub-to-rim span, then solve endpoint spread for
    # the requested included angle.
    apex_r = hub_r + (rim_inner_r - hub_r) * (v_position_percent / 100.0)
    mid_angle = start_angle + pitch * 0.275
    target_angle = math.radians(v_angle_degrees)

    def points(delta):
        p0 = (spoke_start_r * math.cos(mid_angle - delta),
              spoke_start_r * math.sin(mid_angle - delta))
        p2 = (spoke_end_r * math.cos(mid_angle + delta),
              spoke_end_r * math.sin(mid_angle + delta))
        apex = (apex_r * math.cos(mid_angle), apex_r * math.sin(mid_angle))
        return p0, apex, p2

    def included_angle(delta):
        p0, apex, p2 = points(delta)
        a, b = (p0[0] - apex[0], p0[1] - apex[1]), (p2[0] - apex[0], p2[1] - apex[1])
        cosine = (a[0] * b[0] + a[1] * b[1]) / (math.hypot(*a) * math.hypot(*b))
        return math.acos(max(-1.0, min(1.0, cosine)))

    lo, hi = 0.0, math.pi / 2.0
    for _ in range(48):
        delta = (lo + hi) / 2.0
        if included_angle(delta) > target_angle:
            lo = delta
        else:
            hi = delta
    p0, apex, p2 = points((lo + hi) / 2.0)

    def unit(v):
        length = math.hypot(*v)
        if length == 0:
            raise ValueError("Could not create spoke outline")
        return (v[0] / length, v[1] / length)

    d1, d2 = unit((apex[0] - p0[0], apex[1] - p0[1])), unit((p2[0] - apex[0], p2[1] - apex[1]))
    n1, n2 = (-d1[1], d1[0]), (-d2[1], d2[0])
    miter = unit((n1[0] + n2[0], n1[1] + n2[1]))
    scale = (width / 2.0) / (miter[0] * n1[0] + miter[1] * n1[1])
    mx, my = miter[0] * scale, miter[1] * scale
    half = width / 2.0
    return [
        (p0[0] + n1[0] * half, p0[1] + n1[1] * half),
        (apex[0] + mx, apex[1] + my),
        (p2[0] + n2[0] * half, p2[1] + n2[1] * half),
        (p2[0] - n2[0] * half, p2[1] - n2[1] * half),
        (apex[0] - mx, apex[1] - my),
        (p0[0] - n1[0] * half, p0[1] - n1[1] * half),
    ]


def make_flex_wheel(
    outer_radius: float,
    hub_radius: float,
    spoke_count: int,
    wheel_height: float,
    outer_wall_thickness: float,
    spoke_thickness: float,
    hub_hole_wall_thickness: float,
    spoke_v_angle_degrees: float = 140.0,
    spoke_v_position_percent: float = 72.0,
) -> cq.Workplane:
    """Build a wheel centered on Z=0 with a through bore along its axis.

    ``hub_radius`` is the outside radius of the hub. The bore radius is
    ``hub_radius - hub_hole_wall_thickness``. ``spoke_thickness`` is the
    in-plane width of each V-shaped spoke; the spokes span the full wheel height.
    """
    vals = {
        "outer_radius": outer_radius,
        "hub_radius": hub_radius,
        "wheel_height": wheel_height,
        "outer_wall_thickness": outer_wall_thickness,
        "spoke_thickness": spoke_thickness,
        "hub_hole_wall_thickness": hub_hole_wall_thickness,
    }
    for name, value in vals.items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name.replace('_', ' ')} must be a positive number")
    if not isinstance(spoke_count, int) or spoke_count < 3:
        raise ValueError("spoke count must be an integer of at least 3")

    rim_inner_radius = outer_radius - outer_wall_thickness
    bore_radius = hub_radius - hub_hole_wall_thickness
    if rim_inner_radius <= hub_radius:
        raise ValueError("outer radius minus outer wall thickness must exceed hub radius")
    if bore_radius <= 0:
        raise ValueError("hub-hole wall thickness must be less than hub radius")

    z0 = -wheel_height / 2.0
    rim = (
        cq.Workplane("XY").workplane(offset=z0)
        .circle(outer_radius).circle(rim_inner_radius).extrude(wheel_height)
    )
    hub = (
        cq.Workplane("XY").workplane(offset=z0)
        .circle(hub_radius).circle(bore_radius).extrude(wheel_height)
    )

    if not math.isfinite(spoke_v_angle_degrees) or not 80 <= spoke_v_angle_degrees <= 180:
        raise ValueError("spoke V angle must be between 80 and 180 degrees")
    if not math.isfinite(spoke_v_position_percent) or not 55 <= spoke_v_position_percent <= 90:
        raise ValueError("spoke V point position must be between 55 and 90 percent")
    pitch = 2.0 * math.pi / spoke_count
    spokes = []
    for index in range(spoke_count):
        outline = _spoke_outline(
            hub_radius, rim_inner_radius, outer_radius, spoke_thickness,
            index * pitch, pitch, spoke_v_angle_degrees, spoke_v_position_percent,
        )
        spoke = (
            cq.Workplane("XY").workplane(offset=z0)
            .polyline(outline).close().extrude(wheel_height)
        )
        spokes.append(spoke)

    wheel = rim.union(hub)
    for spoke in spokes:
        wheel = wheel.union(spoke)
    # Re-cut the bore after fusing spokes so a wide spoke cannot intrude into it.
    bore = (
        cq.Workplane("XY").workplane(offset=z0)
        .circle(bore_radius).extrude(wheel_height)
    )
    wheel = wheel.cut(bore).clean()
    solid_count = len(wheel.solids().vals())
    if solid_count != 1:
        raise RuntimeError(
            f"Wheel did not fuse into one connected solid ({solid_count} solids)."
        )
    return wheel


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a curved-spoke flex wheel STEP file (dimensions in mm)."
    )
    parser.add_argument("--outer-radius", type=float, required=True,
                        help="outside radius of the wheel rim")
    parser.add_argument("--hub-radius", type=float, required=True,
                        help="outside radius of the hub")
    parser.add_argument("--spoke-count", type=int, required=True,
                        help="number of curved spokes (at least 3)")
    parser.add_argument("--wheel-height", type=float, required=True,
                        help="wheel thickness along its axis")
    parser.add_argument("--outer-wall-thickness", type=float, required=True,
                        help="radial thickness of the outer rim")
    parser.add_argument("--spoke-thickness", type=float, required=True,
                        help="in-plane width of each spoke")
    parser.add_argument("--hub-hole-wall-thickness", type=float, required=True,
                        help="hub material thickness around the center bore")
    parser.add_argument("-o", "--output", type=Path, default=Path("flex_wheel.step"),
                        help="output STEP filename (default: flex_wheel.step)")
    args = parser.parse_args()

    wheel = make_flex_wheel(
        outer_radius=args.outer_radius,
        hub_radius=args.hub_radius,
        spoke_count=args.spoke_count,
        wheel_height=args.wheel_height,
        outer_wall_thickness=args.outer_wall_thickness,
        spoke_thickness=args.spoke_thickness,
        hub_hole_wall_thickness=args.hub_hole_wall_thickness,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(wheel, str(args.output), exportType="STEP")
    print(f"Wrote {args.output.resolve()}")


if __name__ == "__main__":
    main()

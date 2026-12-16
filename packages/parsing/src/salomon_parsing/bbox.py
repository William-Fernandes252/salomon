"""Shared geometry helper for DocumentParser adapters."""


def clamp_top_left_bbox(
    left: float, top: float, right: float, bottom: float
) -> tuple[float, float, float, float]:
    """Orders and clamps normalized top-left coordinates into `[x0, y0, x1, y1]` within `[0, 1]`."""
    x0 = min(max(min(left, right), 0.0), 1.0)
    y0 = min(max(min(top, bottom), 0.0), 1.0)
    x1 = min(max(max(left, right), 0.0), 1.0)
    y1 = min(max(max(top, bottom), 0.0), 1.0)
    return (x0, y0, x1, y1)

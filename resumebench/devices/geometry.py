"""Pure control-relative geometry shared by private flows and public references."""
import math


def validate_destination_anchor(value):
    """Validate an explicit fractional point; omission is handled by callers."""
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("destination_anchor requires [fx, fy]")
    if any(type(v) not in (int, float) or not 0 <= v <= 1 or not math.isfinite(v) for v in value):
        raise ValueError("destination_anchor coordinates must be finite numbers in [0,1]")
    return value


def point_in_rect(bounds, anchor):
    """Map a fraction into integer half-open bounds, preserving old center rounding."""
    if (not isinstance(bounds, (list, tuple)) or len(bounds) != 4
            or any(type(v) is not int for v in bounds)):
        raise ValueError("Element bounds must contain four integers")
    x1, y1, x2, y2 = bounds
    if not (0 <= x1 < x2 and 0 <= y1 < y2):
        raise ValueError("Element bounds must be nonnegative and have positive area")
    fx, fy = validate_destination_anchor(anchor)
    width, height = x2 - x1, y2 - y1
    return [x1 + min(width - 1, math.floor(width * fx)),
            y1 + min(height - 1, math.floor(height * fy))]

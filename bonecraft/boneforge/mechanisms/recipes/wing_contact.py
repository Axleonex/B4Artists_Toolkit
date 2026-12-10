"""Native wing contact timing and clearance math for a Mechanisms shot."""


def pin_keys(attach, release):
    """Three stepped keys keep the prop out of the free portions of the shot."""
    return [(attach - 1, 0.0, "CONSTANT", ""),
            (attach, 1.0, "CONSTANT", ""),
            (release, 0.0, "CONSTANT", "")]


def segment_hits_box(start, end, minimum, maximum):
    """Clip a segment to an axis-aligned box in the clearance object's space."""
    first, last = 0.0, 1.0
    for origin, target, lower, upper in zip(start, end, minimum, maximum):
        delta = target - origin
        if abs(delta) < 1e-10:
            if origin < lower or origin > upper:
                return False
            continue
        near, far = sorted(((lower - origin) / delta, (upper - origin) / delta))
        first, last = max(first, near), min(last, far)
        if first > last:
            return False
    return True


def opposite_pole(root, tip, pole):
    """Reflect a pole across the root-to-tip line, selecting the other two-link bend."""
    direction = tip - root
    if direction.length_squared < 1e-10:
        raise ValueError("The wing tip is too close to the root to choose a bend.")
    offset = pole - root
    projection = direction * (offset.dot(direction) / direction.length_squared)
    if (offset - projection).length_squared < 1e-10:
        raise ValueError("The pole is on the wing axis. Move it away from the axis.")
    return root + 2.0 * projection - offset

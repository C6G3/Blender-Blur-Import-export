"""Closed shapes around the parts of a car: convex hulls for bumping into things, and the outline that throws its shadow.

A hull starts with the places that reach furthest along the axes, so it is as long, wide and high as what it goes around. Then it
takes in whatever sticks out of it most, until nothing sticks out by more than CLOSE, or it has CORNERS corners. The parts of the
game's own cars have up to 20 corners, and are 4 to 10 cm off in places; the shapes around a whole car have up to 60.
"""

import bmesh
import numpy as np

CORNERS = 32
CLOSE = 0.01            # metres; this near to the real shape is good enough
THIN = 0.02             # flat things get this much body on both sides, or they have no inside
CENTRED = 0.05          # metres from the middle of the car: what is nearer gets the same shape on both sides
TUCKED = 0.05           # metres; the shape of a part that the car doesn't have


def hull(points):
    """(corners, triangles facing out) of the tightest convex shape around the points."""
    bm = bmesh.new()
    try:
        for place in np.unique(np.round(points, 5), axis=0).tolist():
            bm.verts.new(place)
        made = bmesh.ops.convex_hull(bm, input=bm.verts[:], use_existing_faces=False)
        inner = [v for v in made["geom_interior"] + made["geom_unused"] if isinstance(v, bmesh.types.BMVert)]
        bmesh.ops.delete(bm, geom=list(dict.fromkeys(inner)), context="VERTS")
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.verts.index_update()
        corners = np.array([v.co[:] for v in bm.verts])
        triangles = np.array([[v.index for v in f.verts] for f in bm.faces])
    finally:
        bm.free()
    if len(corners) < 4 or not len(triangles):
        raise ValueError("these points are flat: there is no closed shape around them")
    return corners, _facing_out(corners, triangles, np.repeat([corners.mean(0)], len(triangles), 0))


def _normals(triangles):
    across = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    return across / np.maximum(np.linalg.norm(across, axis=1, keepdims=True), 1e-12)


def _facing_out(corners, triangles, middles):
    """The triangles turned so that they face away from `middles`, one place for each."""
    placed = corners[triangles]
    inward = ((placed.mean(1) - middles) * _normals(placed)).sum(1) < 0
    triangles = triangles.copy()
    triangles[inward] = triangles[inward][:, [0, 2, 1]]
    return triangles


def fitted(points, corners=CORNERS, mirrored=None):
    """(corners, triangles, how far the points still stick out of it: metres). mirrored: the same on the left and the right of
    x = 0; left out: for what lies in the middle of the car."""
    points = _with_body(np.asarray(points, float))
    if mirrored is None:
        mirrored = abs(points[:, 0].min() + points[:, 0].max()) < CENTRED
    if mirrored:
        points = np.concatenate([points, points * (-1, 1, 1)])
    far = _outermost(points)
    middle, half = (far.max(0) + far.min(0)) / 2, np.maximum(np.ptp(far, axis=0) / 2, 1e-3)
    # not quite along the axes: of a straight edge or a flat side, take a corner
    ways = np.concatenate([np.eye(3), -np.eye(3)]) + (0.02, 0.013, 0.007)
    chosen = []

    def take(number):
        for one in (number, _twin(far, number)) if mirrored else (number,):
            if one not in chosen:
                chosen.append(one)

    for number in (((far - middle) / half) @ ways.T).argmax(0).tolist():
        take(number)
    while _flat(far[chosen]):
        take(int(np.abs((far - far[chosen].mean(0)) @ _across(far[chosen])).argmax()))
    while True:
        made, triangles = hull(far[chosen])
        normals = _normals(made[triangles])
        out = (far @ normals.T - (made[triangles[:, 0]] * normals).sum(1)).max(1)
        furthest = int(out.argmax())
        if len(made) >= corners or out[furthest] < CLOSE or furthest in chosen:
            return made, triangles, max(float(out[furthest]), 0.0)
        take(furthest)


def _twin(points, number):
    """The point that is where `number` would be on the other side of the car."""
    return int(np.abs(points - points[number] * (-1, 1, 1)).sum(1).argmin())


def _across(points):
    """The direction in which the points reach least."""
    return np.linalg.svd(np.cov((points - points.mean(0)).T))[0][:, 2]


def _flat(points):
    return len(points) < 4 or np.ptp(points @ _across(points)) < THIN / 2


def _with_body(points):
    """A flat cloud of points with some thickness."""
    way = _across(points)
    if np.ptp(points @ way) >= THIN:
        return points
    return np.concatenate([points + way * THIN, points - way * THIN])


def _outermost(points, ways=1500):
    """The few points that reach furthest in some direction: all that a hull can be made of."""
    number = np.arange(ways) + 0.5
    height = 1 - 2 * number / ways
    turn, flat = np.pi * (1 + np.sqrt(5)) * number, np.sqrt(1 - height ** 2)
    ball = np.concatenate([np.stack([flat * np.cos(turn), flat * np.sin(turn), height], 1), np.eye(3), -np.eye(3)])
    middle, half = points.mean(0), np.maximum(np.ptp(points, axis=0), 1e-3)
    level = (points - middle) / half
    found = [(level @ ball[start:start + 64].T).argmax(0) for start in range(0, len(ball), 64)]
    return points[np.unique(np.concatenate(found))]


def box(points):
    """The lowest and the highest corner of the box around the points."""
    return np.array([np.min(points, 0), np.max(points, 0)], float)


def moved(points, old, new):
    """Where points in and around the box `old` are in and around the box `new`: the same share of it, or as far outside."""
    points = np.asarray(points, float)
    outside = np.where(points > old.mean(0), points - old[1] + new[1], points - old[0] + new[0])
    share = (points - old[0]) / np.maximum(old[1] - old[0], 1e-3)
    return np.where((share < 0) | (share > 1), outside, new[0] + share * (new[1] - new[0]))


def stretched(points, old, new):
    """The shape that has the corners `points` around the box `old`, made to fit the box `new`."""
    return hull(moved(points, old, new))


def tucked_away(points, whole):
    """A shape made small and put inside the car, near where it was."""
    points, size = np.asarray(points, float), whole[1] - whole[0]
    place = np.clip(points.mean(0), whole[0] + size * 0.3, whole[1] - size * 0.3)
    return hull((points - points.mean(0)) / np.maximum(np.ptp(points, axis=0), 1e-6) * TUCKED + place)


def outline(points, stations=8):
    """(corners, triangles) of a closed shape of about 100 triangles that follows the car from its tail to its nose: enough for
    its shadow. The same on the left and the right."""
    points = np.asarray(points, float)
    points = np.concatenate([points, points * (-1, 1, 1)])
    back, front = points[:, 1].min(), points[:, 1].max()
    places, reach = np.linspace(back, front, stations), (front - back) / (stations - 1) / 2
    right = [np.radians(angle) for angle in (-65, 5, 70)]
    angles = np.array(right + [np.pi - angle for angle in reversed(right)])
    ways = np.stack([np.cos(angles), np.sin(angles)], 1)
    rings = []
    for place in places:
        near = points[np.abs(points[:, 1] - place) <= reach][:, [0, 2]]
        if not len(near):
            near = points[np.abs(points[:, 1] - place).argsort()[:50]][:, [0, 2]]
        middle, half = (near.max(0) + near.min(0)) / 2, np.maximum(np.ptp(near, axis=0) / 2, 1e-3)
        corner = near[(((near - middle) / half) @ ways.T).argmax(0)]
        rings.append(np.stack([corner[:, 0], np.full(len(angles), place), corner[:, 1]], 1))
    count, corners, centres = len(angles), np.concatenate(rings), [ring.mean(0) for ring in rings]
    triangles, middles = [], []
    for station in range(stations - 1):
        first, second = station * count, (station + 1) * count
        for k in range(count):
            after = (k + 1) % count
            triangles += [(first + k, first + after, second + after), (first + k, second + after, second + k)]
            middles += [(centres[station] + centres[station + 1]) / 2] * 2
    for start in (0, (stations - 1) * count):
        for k in range(1, count - 1):
            triangles.append((start, start + k, start + k + 1))
            middles.append((centres[0] + centres[-1]) / 2)
    return corners, _facing_out(corners, np.array(triangles), np.array(middles))

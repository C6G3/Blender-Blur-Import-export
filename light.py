"""Daylight in the corners of a car's meshes.

Blur doesn't work out while one drives how much daylight reaches a spot of a car: every corner carries it, as its vertex colour.
Measured on the game's own cars (tools/measure_light.py): rays go out to all sides above a surface, more of them straight up
from it than flat, and those that meet nothing see the sky. The colour says how many do, and where they go on average (those
that meet something count as nothing):

    red    MIDDLE + REACH * forward      blue   OPEN * the share that sees the sky
    green  MIDDLE - REACH * up           alpha  MIDDLE - REACH * right
"""

import math

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import materials

NAME = "Color"                      # what importer.py calls it, too
MIDDLE, REACH, OPEN = 0.497, 0.361, 0.415
NEUTRAL = (0.5, 0.5, 0.3, 0.5)      # no direction, a good part of the sky: for meshes that nobody baked
RAYS = 48
START = 0.002                       # metres above the surface, so that a ray doesn't meet the face it starts on
FAR = 20.0                          # metres; no car is as big
SEE_THROUGH = ("veh_glass", "veh_alpha", "veh_shadow")


def sky(rays):
    """That many directions over the half sphere around +Z, the more the nearer to it."""
    number = np.arange(rays) + 0.5
    height = np.sqrt(1 - number / rays)
    around = number * math.pi * (3 - math.sqrt(5))
    flat = np.sqrt(1 - height ** 2)
    return np.stack([flat * np.cos(around), flat * np.sin(around), height], axis=1)


def _frames(normals):
    """For each normal a matrix that turns +Z onto it (rows: sideways, sideways, normal)."""
    helper = np.where(np.abs(normals[:, :1]) < 0.9, [[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]])
    one = np.cross(helper, normals)
    one /= np.maximum(np.linalg.norm(one, axis=1, keepdims=True), 1e-9)
    return np.stack([one, np.cross(normals, one), normals], axis=1)


def measure(places, normals, tree, rays=RAYS):
    """(how much of the sky each place sees, 0 to 1; the mean direction of what it sees)."""
    ways = sky(rays)
    frames = _frames(normals)
    seen, mean = np.zeros(len(places)), np.zeros((len(places), 3))
    cast = tree.ray_cast
    for i, (place, normal, frame) in enumerate(zip(places, normals, frames)):
        start = Vector(place + normal * START)
        around = ways @ frame
        free = np.fromiter((cast(start, Vector(way), FAR)[0] is None for way in around), bool, rays)
        seen[i] = free.mean()
        if free.any():
            mean[i] = around[free].sum(0) / rays
    return seen, mean


def colours(seen, mean):
    """What Blur has in a corner for that: red, green, blue, alpha."""
    return np.stack([MIDDLE + REACH * mean[:, 1], MIDDLE - REACH * mean[:, 2], OPEN * seen, MIDDLE - REACH * mean[:, 0]], axis=1)


def is_solid(mat):
    return mat is None or not (materials.material_effect(mat) or "").lower().startswith(SEE_THROUGH)


def corners(obj, world):
    """(place, normal) of every corner of an object's mesh, in the car."""
    mesh = obj.data
    vertex = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", vertex)
    where = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", where)
    normals = np.empty(len(mesh.loops) * 3, np.float32)
    mesh.corner_normals.foreach_get("vector", normals)
    matrix = np.array(world, np.float64)
    normals = normals.reshape(-1, 3) @ np.linalg.inv(matrix[:3, :3])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    return where.reshape(-1, 3)[vertex] @ matrix[:3, :3].T + matrix[:3, 3], normals


def tree_of(objects, world_of):
    """All that throws a shadow."""
    points, faces = [], []
    for obj in objects:
        solid = [is_solid(mat) for mat in obj.data.materials] or [True]
        world, first = world_of(obj), len(points)
        points.extend((world @ v.co)[:] for v in obj.data.vertices)
        faces.extend([first + v for v in face.vertices] for face in obj.data.polygons if solid[min(face.material_index, len(solid) - 1)])
    return BVHTree.FromPolygons(points, faces) if faces else None


def carries_light(mat):
    """Whether what is drawn with a material needs daylight in its corners: all that belongs to a car."""
    return (materials.material_effect(mat) or "").lower().startswith("veh_") if mat is not None else False


def lacks_light(obj):
    """Whether a mesh of a car has no daylight: what other programs keep in the vertex colours means something else."""
    return obj.data.color_attributes.get(NAME) is None and any(map(carries_light, obj.data.materials))


def bake(objects, everything, world_of):
    """Writes the daylight into the corners of `objects`; `everything` throws shadows. world_of: where an object is in the car.
    Returns the number of places that were worked out."""
    tree, done = tree_of(everything, world_of), 0
    for obj in objects:
        if obj.data.users > 1 and sum(other.data is obj.data for other in everything) > 1:
            obj.data = obj.data.copy()          # the same mesh on the other side of the car gets other light
        mesh = obj.data
        if not len(mesh.loops):
            continue
        places, normals = corners(obj, world_of(obj))
        rows = np.concatenate([np.round(places / 2e-4), np.round(normals / 0.02)], axis=1).astype(np.int64)
        _, first, number = np.unique(rows, axis=0, return_index=True, return_inverse=True)
        if tree is None:
            seen, mean = np.ones(len(first)), normals[first] * 2 / 3
        else:
            seen, mean = measure(places[first], normals[first], tree)
        old = mesh.color_attributes.get(NAME)
        if old is not None:
            mesh.color_attributes.remove(old)
        layer = mesh.color_attributes.new(NAME, "FLOAT_COLOR", "CORNER")
        layer.data.foreach_set("color", colours(seen, mean)[number.ravel()].astype(np.float32).ravel())
        mesh.color_attributes.active_color = layer
        mesh.update()
        done += len(first)
    return done

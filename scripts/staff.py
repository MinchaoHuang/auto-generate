"""Editable Emberfall staff. Local Z follows the shaft, -Y faces the viewer."""
from math import cos, pi, sin, tau

from mathutils import Vector

from mesh_ops import bevel, lathe, solid, subtract, surface, sweep_rings, wire


def gem(name, mat, x, y, z, w, d, h, angle=0):
    ob = lathe(name, mat, [(-h, w*.035), (-h*.14, w), (h*.22, w*.91), (h, w*.035)], 6)
    ob.scale.y = d/w
    ob.location = (x, y, z)
    ob.rotation_euler.y = angle
    return ob


def sweep(name, side, stations, mats, thread):
    """Catmull-Rom spine interpolates x, z, half-width and ridge height together."""
    knots = [Vector(s) for s in stations]
    points = []
    for i, (b, c) in enumerate(zip(knots, knots[1:])):
        a, d = knots[max(i-1, 0)], knots[min(i+2, len(knots)-1)]
        for j in range(4):
            t = j/4
            points.append(.5*(2*b + (c-a)*t + (2*a-5*b+4*c-d)*t*t + (3*(b-c)+d-a)*t**3))
    points.append(knots[-1])
    # Broad inset between two polished cutting edges, mirrored on the back.
    profile = [(-1, 0), (-.72, -.63), (-.58, -.78), (.22, -1), (.36, -.95), (1, 0),
               (.36, .95), (.22, 1), (-.58, .78), (-.72, .63)]
    rings = sweep_rings(points, profile, side)
    solid(name, rings, mats, [0, 1, 2, 1, 0, 0, 1, 2, 1, 0])
    for a, b in [(2, 3), (8, 7)]:
        path = []
        for row, p in zip(rings[1:-1:2], points[1:-1:2]):
            x, y, z = Vector(row[a]).lerp(Vector(row[b]), .55)
            path.append((x, y, z, min(1, p.w/.083)))
        wire("Inlaid vein", thread, path, .016)


def make_staff(spec):
    palette = spec["palette"]
    dark = surface("Midnight steel", palette["metal"], .57, .32)
    gold = surface("Chased trim", palette["trim"], .77, .26)
    bright = surface("Frosted edge", "#CEF3F5", .68, .28)
    jade = surface("Aether", palette["glow"], .43, .21, .92)
    spark = surface("Heartfire", palette["ember"], .28, .25, .8)
    leather = surface("Grip", "#30263B", .03, .64)
    z = 2.45
    span, rise, tip = spec["span"], spec["crown"], spec["tips"]
    for side in (-1, 1):
        sweep("Crescent", side, [
            (.072, 1.15, .044, .045), (.28, 1.46, .137, .104),
            (.65, 1.78, .204, .131), (span-.09, 2.16, .202, .123),
            (span, z+.12, .15, .1), (.74*span+.26*tip, z+.59*rise, .108, .072),
            (tip, z+rise, .006, .006)], [bright, gold, dark], jade)
        sweep("Spur", side, [
            (.07, 1.22, .039, .045), (.31, 1.44, .11, .087),
            (.67, 1.48, .102, .084), (span+.025, 1.65, .069, .057),
            (span+.32, 2.035, .006, .006)], [gold, bright, dark], gold)

    def disc(name, mat, r, depth):
        ob = lathe(name, mat, [(-depth, r), (depth, r)], 48)
        ob.rotation_euler.x = pi/2
        ob.location.z = z
        return ob

    cutter = disc("Bore • editable", dark, .465, .32)
    halo = disc("Solar aperture", gold, .597, .103)
    subtract(halo, cutter)
    bevel(halo, .018)
    for sign in (-1, 1):
        for r, mat, size in [(.534, dark, .036), (.535, jade, .009)]:
            y = sign*(.103 if mat == dark else .138)
            ob = wire("Orbit", mat, [(r*sin(i*pi/6), y, z+r*cos(i*pi/6), 1) for i in range(12)], size, 4)
            ob.data.splines[0].use_cyclic_u = True
    rays = spec["rays"]
    for i in range(rays):
        a = tau*i/rays
        major = i % (rays//2) == 0
        h = .26 if major else (.144 if i%2 == 0 else .093)
        r = .575 + h*.22
        gem("Corona", gold, r*sin(a), 0, z+r*cos(a), .09 if major else .056, .15, h, a)
    gem("Heart", jade, 0, 0, z, .211, .182, .392)
    for s in (-1, 1):
        gem("Iris", gold, 0, s*.15, z, .1, .055, .226)
        gem("Pupil", spark, 0, s*.199, z, .052, .035, .141)
        gem("Satellite", bright, .32*s, 0, z, .048, .045, .09)

    shaft = spec["shaft"]
    lathe("Haft", dark, [(-shaft, .101), (-shaft+.39, .078), (-.62, .081), (.61, .081),
                         (.92, .096), (1.2, .12), (1.57, .086), (1.91, .066)])
    lathe("Grip", leather, [(-.59, .099), (.59, .099)])
    wire("Helical binding", gold, [(.098*cos(i*pi/4), .098*sin(i*pi/4), -.56+1.12*i/64, 1)
                                  for i in range(65)], .012, 2)
    for h in [-shaft+.23, -.61, .61, 1.03]:
        bevel(lathe("Ferrule", gold, [(h-.072, .105), (h-.047, .132),
                                      (h+.047, .132), (h+.072, .105)]), .006)
        lathe("Flux band", jade, [(h-.013, .134), (h+.013, .134)])
    for i in range(6):
        a = tau*i/6
        gem("Haft flute", gold, .079*cos(a), .079*sin(a), (-shaft-.39)/2, .017, .017, (shaft-.91)/2)
    lathe("Pommel", gold, [(-shaft-.39, .009), (-shaft-.09, .15), (-shaft+.05, .115),
                             (-shaft+.1, .133), (-shaft+.14, .097)], 8)
    lathe("Socket", gold, [(1.12, .108), (1.21, .203), (1.38, .158), (1.52, .19), (1.9, .068)], 8)
    for s in (-1, 1):
        gem("Shield", dark, 0, .145*s, 1.49, .226, .078, .411)
        gem("Escutcheon", gold, 0, .212*s, 1.49, .14, .041, .29)
        gem("Seal", spark, 0, .25*s, 1.49, .074, .036, .19)
        gem("Tail stone", jade, 0, .108*s, -shaft-.085, .068, .044, .17)
    return {"GripSocket": (0, 0, 0), "CastSocket": (0, 0, z)}

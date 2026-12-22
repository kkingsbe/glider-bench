"""Compile a v2 member graph directly into the flight model."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

import numpy as np

from . import materials as mat
from .classes import OPEN, ClassRules
from .frame import Beam, Frame, Layer, PAD_MASS_FACTOR
from .schema import (
    METHOD_FIELDS, AirfoilSpec, DesignErrors, GliderDesignV2, LiftingSurfaceSpec, PanelStructure, PlateSection,
    SectionSpec, StructureSpec,
)
from .structure import (
    PartGeometry, SectionProps, section_geometry,
    BallastModel, BoomModel, MassElement, PodModel, StructuralModel, ValidationResult,
    _build_surface_side_model, _check_surface, _orthonormal_basis_from_x,
    _rod_inertia_world, aggregate_mass_properties, compute_cross_section,
)

SEAM_TOLERANCE_M = 0.0001
MIN_SEGMENT_M = 0.0001
MAX_SEGMENT_M = 3.0  # one straight beam element


def _directions(path, points):
    delta = np.diff([points[p] for p in path], axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    if np.any(lengths <= MIN_SEGMENT_M):
        k = int(np.argmax(lengths <= MIN_SEGMENT_M))
        raise ValueError(f"Zero or too short segment {path[k]!r} to {path[k + 1]!r} on path {path}")
    return delta / lengths[:, None], lengths


def design_warnings(design: GliderDesignV2) -> list[str]:
    """Things in a valid file that probably do not do what the designer meant. None of them makes it invalid."""
    out = []
    for name, spec in design.surfaces.items():
        path = design.surface_path(name)
        steps = [(a, b, design.points_m[b][1] - design.points_m[a][1], abs(design.points_m[b][2] - design.points_m[a][2]))
                 for a, b in zip(path, path[1:])]
        level = [(a, b, dy) for a, b, dy, dz in steps if abs(dy) >= dz and dy]
        left = [(a, b) for a, b, dy in level if dy < 0]
        effect = "its upper face points down: camber, positive incidence and positive tab deflection push it down"
        if left and len(left) == len(level):
            whose = "its `path`" if spec.path is not None else f"the path of its spar {spec.spar!r}"
            out.append(f"Surface {name!r} is drawn from right to left (toward -y), so {effect}. "
                       f"Reverse {whose} unless you want that")
        elif left:
            out.append(f"Surface {name!r} runs from right to left (toward -y) between "
                       f"{', '.join(f'{a!r} and {b!r}' for a, b in left)}, so there {effect}")
        method = design.surface_method(name)
        # A dumped design states every default, so only a changed value counts as given.
        ignored = [field for field in dict.fromkeys(sum(METHOD_FIELDS.values(), ()))
                   if field not in METHOD_FIELDS[method]
                   and getattr(spec.structure, field) != PanelStructure.model_fields[field].default]
        if ignored:
            out.append(f"Surface {name!r}: {', '.join(f'`{field}`' for field in ignored)} "
                       f"{'has' if len(ignored) == 1 else 'have'} no effect on a `{method}` surface")
    for key, section in design.sections.items():
        foil = section.airfoil
        if getattr(foil, "te_thickness_frac", 0.0) and foil.cst_upper is None:
            out.append(f"Section {key!r}: `te_thickness_frac` applies only to a CST airfoil and has no effect here")
        code = getattr(foil, "naca4", None)
        if code and code[0] != "0" and code[1] == "0":
            out.append(f"Section {key!r}: NACA {code} asks for {code[0]}% camber at position 0, which gives a symmetric "
                       f"section. The second digit is the camber position in tenths of the chord, for example "
                       f"{code[0]}4{code[2:]}")
    return out


def _chords(name, path, points, sections):
    """Construct both chord ends about each spar station in the ordered span frame."""
    span = np.diff([points[p] for p in path], axis=0)
    span[:, 0] = 0
    norm = np.linalg.norm(span, axis=1)
    if np.any(norm < 1e-5):
        raise ValueError(f"Surface {name!r} needs nonzero projected span in the y-z plane")
    span /= norm[:, None]
    axes = np.vstack((span[0], span[1:] + span[:-1], span[-1]))
    norms = np.linalg.norm(axes, axis=1)
    if np.any(norms < 1e-8):
        raise ValueError(f"Surface {name!r} has a span reversal")
    up = np.cross(axes / norms[:, None], [1., 0., 0.])
    angles = np.deg2rad([s.incidence_deg for s in sections])[:, None]
    chord = np.array([s.chord_m for s in sections])[:, None]
    fractions = np.array([s.spar_x_frac for s in sections])[:, None]
    forward = np.cos(angles) * [1., 0., 0.] + np.sin(angles) * up
    spar = np.array([points[p] for p in path])
    le = spar + fractions * chord * forward
    te = spar - (1 - fractions) * chord * forward
    # Both edges must advance along the panel. Reject folded or inverted quads.
    for edge in (le, te):
        if np.any(np.sum(np.diff(edge, axis=0) * span, axis=1) <= 1e-6):
            raise ValueError(f"Surface {name!r} has a folded or degenerate panel")
    return le, te


# The arc of a circular-arc plate is longer than its chord by 1 + 8/3 * camber^2 (parabola approximation).
def _arc_factor(camber_frac):
    return 1.0 + 8.0 / 3.0 * camber_frac**2


def _foam_core_layers(st, chord, front, geometries):
    """The solid core and, if given, the balsa sheeting around it. Unit-chord outlines of the two end
    stations are averaged and scaled by the mean chord."""
    solid = SectionProps.mean([g.props for g in geometries]).scaled(chord)
    layers = [Layer.solid(mat.stock_material(st.core_material), solid.area, solid.max_thickness, chord,
                          solid.i_flap, solid.i_chord, solid.centroid_x - front * chord)]
    if st.core_sheeting_thickness_m is not None:
        t = st.core_sheeting_thickness_m
        whole = PartGeometry.mean([g.ahead(1.0) for g in geometries]).scaled(chord)
        layers.append(Layer.cell("sheeting", mat.stock_material(st.balsa_grade), whole.arc, t, whole.area,
                                 whole.max_thickness / 2, chord / 2, t * whole.y2,
                                 t * (whole.x2 - whole.x1**2 / whole.arc), whole.x1 / whole.arc - front * chord))
    return layers


def _dbox_layer(st, chord, front, geometries, fractions):
    """The sheeted D-box: sheeting from the leading edge to the spar line plus a web there, one cell."""
    t = st.dbox_sheet_thickness_m
    x_f = float(np.mean(fractions))
    part = PartGeometry.mean([g.ahead(f) for g, f in zip(geometries, fractions)]).scaled(chord)
    web = part.thickness
    perimeter = part.arc + web
    x1 = part.x1 + web * x_f * chord
    x2 = part.x2 + web * (x_f * chord)**2
    return Layer.cell("dbox", mat.stock_material(st.balsa_grade), perimeter, t, part.area, part.max_thickness / 2,
                      x_f * chord / 2, t * (part.y2 + web**3 / 12), t * (x2 - x1**2 / perimeter),
                      x1 / perimeter - front * chord)


def _layers(construction, st, pair, summaries):
    """Load-carrying layers of one segment, from the mean of its two end stations.

    The film covering and the ribs carry no spanwise load. Camber is ignored, so every layer
    is centred on the chord line. Chordwise offsets are from the member line, aft positive. Ribs
    and covering are taken to tie the layers into one section for chordwise bending.
    """
    chord = float(np.mean([s.chord_m for s in pair]))
    front = float(np.mean([s.spar_x_frac for s in pair]))
    thickness = float(np.mean([a.max_thickness_frac for a in summaries])) * chord
    if construction == "balsa_rib":
        balsa = mat.stock_material(st.balsa_grade)
        layers = [Layer.plate("le_strip", balsa, st.le_width_m, st.le_height_m,
                              st.le_width_m / 2 - front * chord),
                  Layer.plate("te_strip", balsa, st.te_width_m, st.te_height_m,
                              (1 - front) * chord - st.te_width_m / 2)]
        if st.dbox_sheet_thickness_m is not None:
            layers.append(_dbox_layer(st, chord, front, [section_geometry(a) for a in summaries],
                                      [s.spar_x_frac for s in pair]))
        return layers
    if construction == "foam_core":
        return _foam_core_layers(st, chord, front, [section_geometry(a) for a in summaries])
    if construction == "foamboard":
        # Two layers are two full sheets laminated: twice the thickness, as the mass already counts.
        sheet = mat.FOAMBOARD_SHEET_THICKNESS_M * st.foam_layers
        return [Layer.plate("sheet", mat.stock_material("foamboard"), chord, sheet, (0.5 - front) * chord)]
    if construction == "plate":
        # Camber adds no structural depth: a thin curved sheet flattens under load, so only its thickness counts.
        return [Layer.plate("sheet", mat.stock_material(st.plate_material), chord, st.plate_thickness_m,
                            (0.5 - front) * chord)]
    return [Layer.shell(mat.stock_material(st.shell_material), st.shell_wall_thickness_m, chord,
                        thickness, (0.5 - front) * chord)]


def _section_labels(spec, path):
    """Name each station by its section and every point that uses it, since that is what has to be edited."""
    at = defaultdict(list)
    for point in path:
        at[spec.stations[point]].append(repr(point))
    return [f"section {spec.stations[p]!r} (at {', '.join(at[spec.stations[p]])})" for p in path]


def _skin(design, frame, name, path, stock, check_airfoil):
    errors = []
    spec = design.surfaces[name]
    method = design.surface_method(name)
    sections = [design.sections[spec.stations[p]] for p in path]
    le, te = _chords(name, path, frame.points, sections)
    plate = method == "plate"
    # A spar-less surface has no stock. Placeholder spar fields keep the shared builders happy;
    # `has_spar` stops them from using it.
    structure = StructureSpec(
        **spec.structure.model_dump(exclude={"covering", "balsa_grade", "method", "plate_material",
                                             "plate_thickness_m", "plate_camber_frac", "core_material",
                                             "core_sheeting_thickness_m", "dbox_sheet_thickness_m"}),
        spar_material="spruce",
        spar_shape=stock.shape if stock else "solid_rect", spar_width_m=stock.width_m if stock else 0.001,
        spar_height_m=stock.height_m if stock else None,
        spar_wall_thickness_m=stock.wall_thickness_m if stock else None,
    )
    # Reuse the material integrator, with explicit station coordinates. The spar
    # is integrated here exactly once. Only uncovered members become drag booms.
    surf = LiftingSurfaceSpec(
        name=name, parent=spec.spar or name, symmetry="single", structure=structure,
        sections=[SectionSpec(length_m=0 if i == 0 else float(np.linalg.norm(
            frame.points[p] - frame.points[path[i-1]])), chord_m=sec.chord_m,
            # A plate station has no airfoil: this stand-in is never read, `_check_surface` skips it.
            airfoil=AirfoilSpec(naca4="0012") if plate else sec.airfoil)
                  for i, (p, sec) in enumerate(zip(path, sections))],
    )
    summaries = _check_surface(surf, method, check_airfoil, errors,
                               [sec.spar_x_frac for sec in sections], has_spar=stock is not None,
                               plate_thickness_m=spec.structure.plate_thickness_m if plate else None,
                               station_labels=_section_labels(spec, path),
                               stock_id=design.members[spec.spar].stock if stock is not None else None)
    if method == "foamboard" and structure.foam_layers > 1:
        laminate = mat.FOAMBOARD_SHEET_THICKNESS_M * structure.foam_layers
        thin = {}
        for label, sec, af in zip(_section_labels(spec, path), sections, summaries):
            max_t_m = af.max_thickness_frac * sec.chord_m
            if max_t_m < laminate - 1e-4:
                thin[label] = (f"Surface {name!r} {label}: max airfoil thickness {max_t_m*1e3:.2f} mm is "
                               f"thinner than the {laminate*1e3:.1f} mm of {structure.foam_layers} foamboard layers")
        errors.extend(thin.values())
    if method == "printed_pla" and structure.rib_spacing_m < mat.MIN_RIB_SPACING_M:
        errors.append(f"Surface {name!r} printed rib spacing below {mat.MIN_RIB_SPACING_M} m")
    if errors:
        raise DesignErrors(errors)
    panels, layers = [], []
    st_v2 = spec.structure
    foam_core = ((mat.stock_material(st_v2.core_material).density_kg_m3,
                  mat.stock_material(st_v2.balsa_grade).density_kg_m3 * (st_v2.core_sheeting_thickness_m or 0.0))
                 if method == "foam_core" else None)
    dbox_areal = (mat.stock_material(st_v2.balsa_grade).density_kg_m3 * st_v2.dbox_sheet_thickness_m
                  if st_v2.dbox_sheet_thickness_m is not None else None)
    # A bare foam core has no covering, unlike a balsa_rib surface, which defaults to film.
    covering_kg_m2 = (mat.COVERINGS[st_v2.covering].areal_density_kg_m2 if st_v2.covering
                      else 0.0 if method == "foam_core"
                      else mat.COVERINGS[mat.DEFAULT_BALSA_COVERING].areal_density_kg_m2)
    plate_areal = (mat.stock_material(spec.structure.plate_material).density_kg_m3 * spec.structure.plate_thickness_m
                   * _arc_factor(spec.structure.plate_camber_frac)) if plate else None
    for i, (a, b) in enumerate(zip(path, path[1:])):
        pair = sections[i:i+2]
        points = np.array([frame.points[a], frame.points[b]])
        panel = _build_surface_side_model(
            surf, "single", le[i:i+2], te[i:i+2], np.array([s.chord_m for s in pair]),
            np.array([s.incidence_deg for s in pair]), summaries[i:i+2],
            include_root_rib=(i == 0), construction=method, spar_points=points,
            has_spar=stock is not None, lookup=mat.stock_material,
            covering_kg_m2=covering_kg_m2,
            edge_material=spec.structure.balsa_grade, spar_name=stock.material if stock else None,
            plate_areal_kg_m2=plate_areal, foam_core=foam_core, dbox_areal_kg_m2=dbox_areal,
            section_fractions=[s.spar_x_frac for s in pair],
        )
        cid = f"segment:{name if stock is None else spec.spar}:{i}"
        layers.append(_layers(method, spec.structure, pair, summaries[i:i+2]))
        frame.airfoils[cid] = tuple(
            PlateSection(camber_frac=spec.structure.plate_camber_frac, thickness_frac=spec.structure.plate_thickness_m / s.chord_m)
            if plate else s.airfoil for s in pair)
        panels.append(replace(panel, component_id=cid, side=str(i), build_method=method,
                              elements=[replace(el, component_id=cid) for el in panel.elements]))
    return panels, {p: np.array([le[i], te[i]]) for i, p in enumerate(path)}, layers


def _shell_area_m2(body) -> float:
    """Outside area of the ellipsoid shell (Knud Thomsen's approximation)."""
    a, r = body.length_m / 2, body.max_diameter_m / 2
    p = 1.6075
    return 4 * np.pi * ((2 * (a*r)**p + (r*r)**p) / 3)**(1/p)


def body_shell_mass_kg(body) -> float:
    return mat.stock_material(body.material).density_kg_m3 * _shell_area_m2(body) * body.wall_thickness_m


def _body(name, body, design, frame):
    path = design.paths()[body.member]
    k = path.index(body.center)
    axes, _ = _directions(path, frame.points)
    if 0 < k < len(path)-1 and np.linalg.norm(axes[k-1] - axes[k]) > 1e-7:
        raise ValueError(f"Body {name!r} must be mounted on a straight portion")
    axis = axes[max(0, k-1)]
    center = frame.points[body.center]
    a, r = body.length_m / 2, body.max_diameter_m / 2
    area = _shell_area_m2(body)
    mass = body_shell_mass_kg(body)
    basis = _orthonormal_basis_from_x(axis)
    inertia = basis @ (mass / 3 * np.diag([2*r*r, a*a+r*r, a*a+r*r])) @ basis.T
    key = f"body:{name}"
    frame.attachments[key] = body.center
    # Exact axis-aligned extents of the oriented ellipsoid.
    tensor = r*r*np.eye(3) + (a*a-r*r)*np.outer(axis, axis)
    offsets = tensor / np.sqrt(np.diag(tensor))[:, None]
    frame.vertices[key] = list(np.vstack((center+offsets, center-offsets)))
    return PodModel(key, name, body.member, center, axis, body.length_m, body.max_diameter_m,
                    body.wall_thickness_m, body.material, area, np.pi*r*r, mass, inertia)


def _bore_area_m2(stock) -> float:
    """Room for lead in the cross section: the bore of hollow stock, half of solid stock (lead let into
    drilled holes or a slot). The strength lost to the holes is not modelled."""
    w, h, t = stock.width_m, stock.height_m or stock.width_m, stock.wall_thickness_m
    if stock.shape == "hollow_rect":
        return max(0.0, w - 2 * t) * max(0.0, h - 2 * t)
    if stock.shape == "hollow_circle":
        return np.pi * max(0.0, w / 2 - t)**2
    return 0.5 * compute_cross_section(stock.shape, w, h).area_m2


def ballast_space(design: GliderDesignV2, point: str, points) -> tuple[float, str]:
    """Volume (m3) available to lead at a point, and where it comes from.

    A pod centred on the point offers half its internal volume; the members through the point offer
    `BALLAST_MEMBER_LENGTH_M` (or the member's whole length if shorter) of their room for lead; a point with
    both takes the larger. A spar-less surface has no stock and offers nothing."""
    bodies = [(n, b) for n, b in sorted(design.bodies.items()) if b.center == point]
    pod = sum(mat.BALLAST_POD_FILL_FRACTION * 4 / 3 * np.pi * (b.length_m / 2 - b.wall_thickness_m)
              * (b.max_diameter_m / 2 - b.wall_thickness_m)**2 for _, b in bodies)
    members, member = [], 0.0
    for name, path in sorted(design.paths().items()):
        if point not in path or name not in design.members:
            continue
        stock = design.stock[design.members[name].stock]
        total = float(sum(np.linalg.norm(points[b] - points[a]) for a, b in zip(path, path[1:])))
        room = _bore_area_m2(stock) * min(mat.BALLAST_MEMBER_LENGTH_M, total)
        members.append(f"{name!r} ({room * 1e6:.2f} cm3)")
        member += room
    if pod >= member and bodies:
        return pod, (f"half the internal volume of pod {', '.join(repr(n) for n, _ in bodies)} centred there")
    if members:
        return member, f"the stock of member {', '.join(members)}, up to {mat.BALLAST_MEMBER_LENGTH_M:g} m of each"
    return 0.0, "nothing: no pod is centred there and no member with stock passes through it"


def _check_ballast(design: GliderDesignV2, points, errors) -> None:
    """Every point's lead must fit in the space there. All masses at a point share it."""
    at = defaultdict(list)
    for name, spec in sorted(design.masses.items()):
        at[spec.at].append((name, spec.mass_kg))
    for point, items in sorted(at.items()):
        volume = sum(m for _, m in items) / mat.BALLAST_DENSITY_KG_M3
        space, source = ballast_space(design, point, points)
        if volume > space * (1 + 1e-9):
            names = ", ".join(repr(n) for n, _ in items)
            errors.append(f"Ballast at point {point!r} ({names}) is {volume * 1e6:.2f} cm3 of lead "
                          f"({sum(m for _, m in items) * 1000:.1f} g) but only {space * 1e6:.2f} cm3 fits there: {source}")


def _joint_errors(design: GliderDesignV2, paths, points):
    """Missing and pointless joints, from the paths alone, so they show together with any surface errors."""
    ends, bent = defaultdict(list), {}
    for name, path in sorted(paths.items()):
        for a, b in zip(path, path[1:]):
            ends[a].append(name)
            ends[b].append(name)
        for a, p, b in zip(path, path[1:], path[2:]):
            before, after = points[p] - points[a], points[b] - points[p]
            la, lb = np.linalg.norm(before), np.linalg.norm(after)
            if min(la, lb) > MIN_SEGMENT_M and np.linalg.norm(before / la - after / lb) > 1e-7:
                bent[p] = name
    open_points = {}
    for point, names in sorted(ends.items()):
        members = sorted(set(names))
        if point in design.joints:
            if len(names) < 2:
                yield f"Joint {point!r} needs at least two incident segments: only an end of {names[0]!r} is there"
        elif len(members) > 1:
            open_points[point] = f"{' and '.join(members)} meet"
        elif point in bent:
            open_points[point] = f"{bent[point]} bends"
        elif len(names) > 2:
            open_points[point] = f"{members[0]} passes more than once"
    if open_points:
        missing = ", ".join(f"{point!r} ({why})" for point, why in open_points.items())
        yield (f"Each shared point or bend requires a bonded joint. Missing under `joints`: {missing}. "
               f"Write for example `{next(iter(open_points))}: {{kind: bonded}}`")


def _seam_errors(design: GliderDesignV2, point, seam, chords, points):
    """Both panels of a seam must share the chord there and leave it in distinct directions."""
    diff = chords[seam[0]][point] - chords[seam[1]][point]
    if np.max(np.linalg.norm(diff, axis=1)) > SEAM_TOLERANCE_M:
        yield (f"Seam {point!r} chord endpoints of {seam[0]!r} and {seam[1]!r} differ by more than "
               f"{SEAM_TOLERANCE_M * 1e3:g} mm")
        return
    dirs = []
    for surface in seam:
        path = design.surface_path(surface)
        neighbor = path[1] if point == path[0] else path[-2]
        v = (points[neighbor] - points[point])[1:]
        dirs.append(v / np.linalg.norm(v))
    if np.dot(*dirs) > 1 - 1e-8:
        yield f"Seam {point!r} has overlapping panels"


def assemble(design: GliderDesignV2, check_airfoil, errors, rules: ClassRules = OPEN) -> ValidationResult:
    """Build the flight model. Problems that leave no model are raised together as `DesignErrors`. A model that
    breaks a limit is returned, with the reasons added to `errors`."""
    points = {name: np.array(xyz, dtype=float) for name, xyz in design.points_m.items()}
    frame = Frame(design.reference_member, points, set(design.joints))
    paths = design.paths()
    skin = {s.spar or name: name for name, s in design.surfaces.items()}
    booms, sides, chords = {}, {}, {}
    elements, pods, ballasts = [], [], []
    incidence = defaultdict(list)
    edges = set()
    problems = []
    for name, path in sorted(paths.items()):
        # A spar-less surface is its own member and has no stock.
        stock = design.stock[design.members[name].stock] if name in design.members else None
        try:
            axes, lengths = _directions(path, points)
        except ValueError as exc:
            problems.append(str(exc))
            continue
        for a, b, length in zip(path, path[1:], lengths):
            if length > MAX_SEGMENT_M:
                problems.append(f"{'Member' if stock else 'Surface'} {name!r}: the segment {a!r} to {b!r} is "
                                f"{length:.3f} m long, over the {MAX_SEGMENT_M:g} m limit of one segment. Add a point "
                                f"between them to split it")
        if name in skin:
            surface = skin[name]
            try:
                panels, chords[surface], layers = _skin(design, frame, surface, path, stock, check_airfoil)
            except DesignErrors as exc:
                problems += exc.errors
                continue
            except ValueError as exc:
                problems.append(str(exc))
                continue
        elif min(stock.width_m, stock.height_m or stock.width_m) < mat.MIN_BOOM_DIM_M:
            problems.append(f"Member {name!r} is bare (no surface has it as `spar`), and its stock "
                            f"{design.members[name].stock!r} is below the minimum {mat.MIN_BOOM_DIM_M} m width and height "
                            f"of a bare member")
            continue
        if stock is not None:
            cs = compute_cross_section(stock.shape, stock.width_m, stock.height_m or stock.width_m,
                                       stock.wall_thickness_m)
            material = mat.stock_material(stock.material)
        else:
            cs = material = None
        for i, (a, b) in enumerate(zip(path, path[1:])):
            pair = frozenset((design.points_m[a], design.points_m[b]))
            if pair in edges:
                problems.append(f"Duplicate beam segment {a!r} to {b!r}")
                continue
            edges.add(pair)
            cid = f"segment:{name}:{i}"
            length, axis = float(lengths[i]), axes[i]
            up = panels[i].spar_stations[-1].normal_up if name in skin else None
            basis = _orthonormal_basis_from_x(axis, up)
            beam = Beam(name, a, b, length, basis, cs, material, stock is not None and stock.shape.endswith("circle"))
            frame.beams[cid] = beam
            incidence[a].append(beam)
            incidence[b].append(beam)
            if name in skin:
                panel = panels[i]
                beam.surface, beam.side = surface, str(i)
                beam.layers.extend(layers[i])
                sides[surface, str(i)] = panel
                elements.extend(panel.elements)
                frame.vertices[cid] = [*panel.station_le_m, *panel.station_te_m]
            else:
                mass = length * cs.area_m2 * material.density_kg_m3
                center = (points[a] + points[b]) / 2
                inertia = _rod_inertia_world(mass, length, cs, basis)
                booms[cid] = BoomModel(cid, f"{name}:{i}", points[a], points[b], length, axis,
                                       basis, stock.material, cs, mass, center, inertia, None)
                elements.append(MassElement(cid, mass, center, inertia, length/2))
                frame.vertices[cid] = [points[a], points[b]]
    problems += _joint_errors(design, paths, points)
    for point, joint in sorted(design.joints.items()):
        # A surface that failed above has no chords to compare.
        if joint.seam and all(surface in chords for surface in joint.seam):
            problems += _seam_errors(design, point, joint.seam, chords, points)
    if problems:
        # What needs no finished model is still worth reporting now.
        for name, spec in sorted(design.bodies.items()):
            try:
                _body(name, spec, design, frame)
            except ValueError as exc:
                problems.append(str(exc))
        _check_ballast(design, points, problems)
        raise DesignErrors(dict.fromkeys(problems))
    for point, beams in sorted(incidence.items()):
        if point not in design.joints:
            continue
        key = f"joint:{point}"
        frame.attachments[key] = point
        mass = PAD_MASS_FACTOR * sum(b.gauge * b.mass_per_length for b in beams)
        elements.append(MassElement(key, mass, points[point], np.zeros((3, 3))))
    lost = frame.disconnected(set())
    if lost:
        raise ValueError(f"Disconnected from reference_member: {sorted(lost)}. Members connect only where their paths "
                         f"share a point ID that has a joint, not where they cross or have equal coordinates")
    for name, spec in sorted(design.bodies.items()):
        pod = _body(name, spec, design, frame)
        pods.append(pod)
        elements.append(MassElement(pod.component_id, pod.mass_kg, pod.centroid_m, pod.inertia_local_kg_m2))
    for name, spec in sorted(design.masses.items()):
        key = f"mass:{name}"
        frame.attachments[key] = spec.at
        radius = (3 * spec.mass_kg / (4 * np.pi * mat.BALLAST_DENSITY_KG_M3))**(1/3)
        inertia = np.eye(3) * 0.4 * spec.mass_kg * radius**2
        center = points[spec.at]
        ballasts.append(BallastModel(key, name, spec.at, spec.mass_kg, center, 0., inertia))
        elements.append(MassElement(key, spec.mass_kg, center, inertia))
        frame.vertices[key] = list(np.vstack((center + radius*np.eye(3), center - radius*np.eye(3))))
    _check_ballast(design, points, errors)
    vertices = [tuple(map(float, v)) for group in frame.vertices.values() for v in group]
    length, span, height = map(float, np.ptp(vertices, axis=0))
    for label, value, limit in (("span", span, rules.max_span_m), ("height", height, rules.max_height_m),
                                ("length", length, rules.max_length_m)):
        if value > limit + 1e-6:
            errors.append(f"Assembled airframe {label} {value:.3f} m exceeds the {limit:g} m envelope of "
                          f"class {rules.name!r}")
    total, cg, inertia = aggregate_mass_properties(elements)
    if not np.isfinite(inertia).all() or np.linalg.eigvalsh(inertia)[0] <= 0:
        raise ValueError("Invalid mass or inertia")
    speed = mat.max_launch_speed(total)
    if design.launch.speed_mps > speed + 1e-9:
        errors.append(f"Launch speed exceeds human throw limit {speed:.3f} m/s")
    by_component = defaultdict(float)
    for el in elements:
        by_component[el.component_id] += float(el.mass_kg)
    model = StructuralModel(design.reference_member, booms, sides, ballasts, elements, total, cg,
                            inertia, vertices, pods, design.construction, frame)
    if not errors:
        frame.solver(elements, set()).check_droop()
    return ValidationResult(
        valid=not errors, errors=errors, mass_kg=float(total), cg_m=tuple(map(float, cg)),
        inertia_kg_m2=inertia.tolist(), max_launch_speed_mps=speed, span_m=span,
        length_m=length, height_m=height, total_wing_area_m2=sum(s.planform_area_m2 for s in sides.values()),
        bounding_vertices=vertices, component_masses=dict(by_component), structural_model=model,
    )

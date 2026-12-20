"""Free-flight 3D beam network for version 2. SI units throughout.

Each segment has two Euler-Bernoulli elements. The interior node resolves
distributed loads even on a segment with both ends bonded. A finite end
compliance models each incident bond pad. Six constraints remove rigid drift
from the free-free solve without using the reference member as a support.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import bmat, coo_matrix, csc_matrix
from scipy.sparse.linalg import splu

from .materials import GRAVITY_MPS2, MaterialProperties
from .structure import ComponentLoad, CrossSectionProps, StructuralLoadResult, aggregate_mass_properties

# Benchmark pad model, scaled to the section it joins. These ratios are
# engineering assumptions, not experimental adhesive allowables.
PAD_MASS_FACTOR = 0.10
PAD_COMPLIANCE_FACTOR = 0.50
PAD_STRENGTH_FACTOR = 0.80


@dataclass
class Layer:
    """One load-carrying part of a beam section.

    `offset` is where the layer's own centroid sits along the chord, measured from the member
    line. The second moments are about the layer's own centroid. Flap bending is about the chord
    line, which every layer is centred on. Chord bending is about the section's stiffness-weighted
    centroid (`Beam.chord_axis`). Axial force and torque act at the member line: the coupling
    between axial force and chord bending, and any shear-centre offset, are not modelled.
    """

    name: str
    material: MaterialProperties
    area: float
    c_flap: float  # extreme fibre from the axis, section thickness direction
    c_chord: float  # half-width of this layer, chord direction
    i_flap: float
    i_chord: float  # about the layer's own centroid
    j: float  # torsion constant: shear stress is share * tor, the share going as G * j
    tor: float  # shear stress per unit torque carried by this layer
    shear: float = 1.5  # transverse shear stress coefficient
    round: bool = False
    offset: float = 0.0  # chordwise position of the layer's centroid from the member line

    @classmethod
    def spar(cls, cs, material, circular):
        return cls("spar", material, cs.area_m2, cs.c_height_m, cs.c_width_m, cs.iyy_area_m4,
                   cs.izz_area_m4, cs.ixx_area_m4, max(cs.c_height_m, cs.c_width_m) / cs.ixx_area_m4,
                   cs.shear_coeff, circular)

    @classmethod
    def plate(cls, name, material, chordwise, thickness, offset):
        """Open thin rectangle, centred `offset` from the axis along the chord."""
        area = chordwise * thickness
        b, t = max(chordwise, thickness), min(chordwise, thickness)
        j = b * t**3 / 3
        return cls(name, material, area, thickness / 2, chordwise / 2,
                   chordwise * thickness**3 / 12, thickness * chordwise**3 / 12,
                   j, t / j, offset=offset)

    @classmethod
    def solid(cls, material, area, thickness, chord, i_flap, i_chord, offset, name="core"):
        """Solid section from its outline. The torsion constant 4 If Ic / (If + Ic) is exact for an
        ellipse and an approximation for any other outline."""
        c_flap = thickness / 2
        return cls(name, material, area, c_flap, chord / 2, i_flap, i_chord,
                   4 * i_flap * i_chord / (i_flap + i_chord), 2 / (area * c_flap), 1.5, offset=offset)

    @classmethod
    def cell(cls, name, material, perimeter, wall, enclosed, c_flap, c_chord, i_flap, i_chord, offset):
        """Closed thin-walled single cell (Bredt) of one wall thickness around `perimeter`."""
        return cls(name, material, perimeter * wall, c_flap, c_chord, i_flap, i_chord,
                   4 * enclosed**2 * wall / perimeter, 1 / (2 * enclosed * wall), 2.0, offset=offset)

    @classmethod
    def shell(cls, material, wall, chord, thickness, offset):
        """Closed thin-walled airfoil shell. Flap stiffness keeps the 0.045 box coefficient."""
        area, enclosed = 2.1 * chord * wall, 0.68 * chord * thickness
        return cls("shell", material, area, thickness / 2, chord / 2,
                   0.045 * wall * chord * thickness**2, area * chord**2 / 12,
                   4 * enclosed**2 * wall / (2.1 * chord), 1 / (2 * enclosed * wall), 2.0,
                   offset=offset)


@dataclass
class Beam:
    member: str
    start: str
    end: str
    length: float
    basis: np.ndarray
    cs: CrossSectionProps | None = None
    material: MaterialProperties | None = None
    circular: bool = False
    surface: str | None = None
    side: str | None = None
    layers: list[Layer] = field(default_factory=list)

    def __post_init__(self):
        if self.cs is not None:
            self.layers = [Layer.spar(self.cs, self.material, self.circular), *self.layers]

    def _sum(self, field_name, weight):
        return sum(weight(layer.material) * getattr(layer, field_name) for layer in self.layers)

    @property
    def ea(self):
        return self._sum("area", _modulus)

    @property
    def eif(self):
        return self._sum("i_flap", _modulus)

    @property
    def chord_axis(self):
        """Chordwise position of the stiffness-weighted centroid, from the member line."""
        return sum(_modulus(l.material) * l.area * l.offset for l in self.layers) / self.ea

    @property
    def eic(self):
        axis = self.chord_axis
        return sum(_modulus(l.material) * (l.i_chord + l.area * (l.offset - axis)**2)
                   for l in self.layers)

    @property
    def gj(self):
        return self._sum("j", _shear_modulus)

    @property
    def ga(self):
        return self._sum("area", _shear_modulus)

    @property
    def mass_per_length(self):
        return self._sum("area", lambda m: m.density_kg_m3)

    @property
    def gauge(self):
        if self.cs is not None:
            return 2 * max(self.cs.c_width_m, self.cs.c_height_m)
        return 4 * max(layer.c_flap for layer in self.layers)


def _modulus(material):
    return material.elastic_modulus_pa


def _shear_modulus(material):
    return material.elastic_modulus_pa / 2.6  # effective isotropic Poisson ratio 0.30


def element_stiffness(beam: Beam, length: float, pad_a: bool, pad_b: bool) -> np.ndarray:
    """Local tangent stiffness condensed from tip flexibility and pad springs."""
    ea, gj, ga = beam.ea, beam.gj, beam.ga
    eiy, eiz = beam.eif, beam.eic
    # Relative translation at B subtracts the rigid rotation about A.
    b = np.hstack((-np.eye(6), np.eye(6)))
    b[1, 5], b[2, 4] = -length, length
    c = np.diag([length / ea, 0., 0., length / gj, 0., 0.])
    for v, r, ei, sign in ((1, 5, eiz, 1), (2, 4, eiy, -1)):
        c[v, v] = length**3 / (3 * ei)
        c[v, r] = c[r, v] = sign * length**2 / (2 * ei)
        c[r, r] = length / ei
    if pad_a or pad_b:
        pad = PAD_COMPLIANCE_FACTOR * beam.gauge / np.array([ea, ga, ga, gj, eiy, eiz])
        if pad_a:
            c += (b[:, :6] * pad) @ b[:, :6].T
        if pad_b:
            c += np.diag(pad)
    return b.T @ np.linalg.solve(c, b)


@dataclass
class Frame:
    reference: str
    points: dict[str, np.ndarray]
    joints: set[str]
    beams: dict[str, Beam] = field(default_factory=dict)
    attachments: dict[str, str] = field(default_factory=dict)
    airfoils: dict[str, tuple] = field(default_factory=dict)
    vertices: dict[str, list] = field(default_factory=dict)
    _solver: FrameSolver | None = field(default=None, repr=False)

    def disconnected(self, removed: set[str]) -> set[str]:
        """Find lost segments and point attachments after a break.

        A broken bond leaves independent free ends. If the reference member
        splits, follow the component retaining the most reference length.
        """
        incident = {}
        for key, edge in self.beams.items():
            if key not in removed:
                for node in (edge.start, edge.end):
                    if f"joint:{node}" not in removed:
                        incident.setdefault(node, []).append(key)
        keep, best = set(), 0.
        visited = set()
        for key, edge in self.beams.items():
            if edge.member != self.reference or key in removed or key in visited:
                continue
            pending, group, length = [key], set(), 0.
            while pending:
                cid = pending.pop()
                if cid in visited:
                    continue
                visited.add(cid)
                group.add(cid)
                seg = self.beams[cid]
                if seg.member == self.reference:
                    length += seg.length
                for node in (seg.start, seg.end):
                    pending.extend(incident.get(node, ()))
            if length > best:
                keep, best = group, length
        lost = set(self.beams) - keep
        lost.update(key for key, node in self.attachments.items()
                    if not keep.intersection(incident.get(node, ())))
        return lost - removed

    def solver(self, elements, detached: set[str]) -> FrameSolver:
        if self._solver is None or self._solver.removed != detached:
            self._solver = FrameSolver(self, elements, detached)
        return self._solver


class FrameSolver:
    """One sparse factorization per intact topology, reused across flight steps."""

    def __init__(self, frame, elements, removed):
        self.removed = frozenset(removed)
        self.frame = frame
        self.beams = {k: v for k, v in frame.beams.items() if k not in removed}
        live = [el for el in elements if el.component_id not in removed]
        _, self.cg, _ = aggregate_mass_properties(live)
        points = []
        nodes = {}
        self.indices = {}
        self.surfaces = {}
        matrices, rotations, pairs, pads = [], [], [], []
        for key, beam in self.beams.items():
            ends, bonded = [], []
            for node in (beam.start, beam.end):
                broken = f"joint:{node}" in removed
                if broken or node not in nodes:
                    if not broken:
                        nodes[node] = len(points)
                    ends.append(len(points))
                    points.append(frame.points[node])
                else:
                    ends.append(nodes[node])
                bonded.append(node in frame.joints and not broken)
            a, b = ends
            mid = len(points)
            points.append((points[a] + points[b]) / 2)
            self.indices[key] = (a, mid, b)
            if beam.surface is not None:
                self.surfaces[beam.surface, beam.side] = key
            rot = np.kron(np.eye(4), beam.basis.T)
            for i, j, left, right in ((a, mid, bonded[0], False), (mid, b, False, bonded[1])):
                k = element_stiffness(beam, beam.length / 2, left, right)
                matrices.append(k @ rot)
                rotations.append(rot)
                pairs.append((i, j))
                pads.extend([beam.start if left else None, beam.end if right else None])
        self.nodes = nodes
        self.xyz = np.array(points)
        self.local = np.array(matrices)
        self.pads = pads
        self.dofs = (6 * np.array(pairs)[:, :, None] + np.arange(6)).reshape(-1, 12)
        stiffness = np.array(rotations).transpose(0, 2, 1) @ self.local
        n = 6 * len(points)
        row = np.broadcast_to(self.dofs[:, :, None], stiffness.shape)
        col = np.broadcast_to(self.dofs[:, None, :], stiffness.shape)
        self.k = coo_matrix((stiffness.ravel(), (row.ravel(), col.ravel())), shape=(n, n)).tocsc()
        rigid = np.tile(np.eye(6), (len(points), 1, 1))
        for axis in range(3):
            rigid[:, :3, 3 + axis] = np.cross(np.eye(3)[axis], self.xyz - self.cg)
        modes = csc_matrix(rigid.reshape(n, 6))
        self.lu = splu(bmat([[self.k, modes], [modes.T, None]], format="csc"))

        self.mass = np.array([el.mass_kg for el in live])[:, None]
        self.inertia = np.stack([el.inertia_local_kg_m2 for el in live])
        self.centers = np.stack([el.centroid_m for el in live])
        self.mass_nodes = np.array([self.indices[el.component_id] if el.component_id in self.indices
                                    else (nodes[frame.attachments[el.component_id]],) * 3 for el in live])
        self.mass_map = self._map(self.mass_nodes, self.centers)
        self.aero_keys = None
        self.aero_map = None
        # Per-layer arrays, shape (beam, layer, 1), padded with inert layers (zero modulus).
        beams = list(self.beams.values())
        width = max(len(b.layers) for b in beams)

        def stack(value, fill=0.):
            return np.array([[value(l) for l in b.layers] + [fill] * (width - len(b.layers))
                             for b in beams])[:, :, None]

        def section(value):
            return np.array([value(b) for b in beams])[:, None, None]

        self.layer_names = [[l.name for l in b.layers] for b in beams]
        self.modulus = stack(lambda l: l.material.elastic_modulus_pa)
        self.c_flap = stack(lambda l: l.c_flap)
        # Chord fibre distances are from each beam's own stiffness-weighted centroid.
        self.c_chord = np.array([
            [abs(l.offset - b.chord_axis) + l.c_chord for l in b.layers] + [0.] * (width - len(b.layers))
            for b in beams])[:, :, None]
        self.tor = stack(lambda l: _shear_modulus(l.material) * l.j * l.tor)
        self.shear = stack(lambda l: _shear_modulus(l.material) * l.shear)
        self.round = stack(lambda l: l.round, False).astype(bool)
        self.sigma = stack(lambda l: l.material.yield_strength_pa, 1.)
        self.tau = stack(lambda l: l.material.shear_strength_pa, 1.)
        self.ea, self.eif, self.eic = section(lambda b: b.ea), section(lambda b: b.eif), section(lambda b: b.eic)
        self.gj, self.ga = section(lambda b: b.gj), section(lambda b: b.ga)
        self.bonded = np.array([p is not None for p in pads]).reshape(-1, 4)

    def _map(self, indices, positions):
        """Bracket each force by two nodes, preserving resultant and moment."""
        a, _, b = self.xyz[indices].transpose(1, 0, 2)
        vec = b - a
        length_sq = np.einsum("ij,ij->i", vec, vec)
        u = np.einsum("ij,ij->i", positions - a, vec) / np.maximum(length_sq, 1e-20)
        u = np.clip(u, 0, 1)
        half = (u >= 0.5).astype(int)
        i = np.arange(len(indices))
        node_ids = np.stack([indices[i, half], indices[i, half + 1]])
        t = 2 * u - half
        return node_ids, np.stack([1 - t, t])[:, :, None], positions - a - u[:, None] * vec

    @staticmethod
    def _add(rhs, mapping, forces, moments=0.):
        nodes, weights, offset = mapping
        wrench = np.column_stack([forces, np.cross(offset, forces) + moments])
        np.add.at(rhs, nodes, weights * wrench)

    def check_droop(self):
        """Bench support at the node nearest CG, exclusively for the 1g static check."""
        radius = np.linalg.norm(self.xyz - self.cg, axis=1)
        anchor = int(np.argmin(radius))
        free = np.repeat(np.arange(len(radius)) != anchor, 6)
        rhs = np.zeros((len(radius), 6))
        self._add(rhs, self.mass_map, self.mass * [0., 0., GRAVITY_MPS2])
        disp = np.zeros_like(rhs)
        disp.ravel()[free] = splu(self.k[free][:, free]).solve(rhs.ravel()[free])
        span = np.linalg.norm(self.xyz - self.xyz[anchor], axis=1)
        if not np.isfinite(disp).all() or np.any((span >= 0.15) & (np.abs(disp[:, 2]) > 0.5 * span)):
            raise ValueError("Frame exceeds the 50% static 1g droop limit")

    def solve(self, rhs):
        """Nodal translations and rotations in the free frame."""
        return self.lu.solve(np.append(rhs.ravel(), np.zeros(6)))[:-6].reshape(-1, 6)

    def loads(self, strips, specific, omega, alpha, other_forces=None, strip_moments=None):
        rhs = np.zeros((len(self.xyz), 6))
        r = self.centers - self.cg
        accel = specific + np.cross(alpha, r) + np.cross(omega, np.cross(omega, r))
        torque = self.inertia @ alpha + np.cross(omega, self.inertia @ omega)
        self._add(rhs, self.mass_map, -self.mass * accel, -torque)
        positions, forces, moments, keys = [], [], [], []
        for name, (pos, force) in strips.items():
            key = self.surfaces.get(name)
            if key:
                positions.append(pos)
                forces.append(force)
                moments.append(strip_moments[name] if strip_moments else np.zeros_like(force))
                keys.append(key)
        for key, (pos, force) in (other_forces or {}).items():
            positions.append(pos)
            forces.append(force)
            moments.append(np.zeros_like(force))
            keys.append(key)
        if keys:
            centers = np.vstack(positions)
            if keys != self.aero_keys or not np.array_equal(centers, self.aero_centers):
                indices = []
                for key, pos in zip(keys, positions):
                    if key in self.indices:
                        indices.extend([self.indices[key]] * len(pos))
                    else:
                        # A body transmits its aerodynamic load at its mounting point.
                        node = self.frame.attachments[key]
                        idx = self.nodes[node]
                        indices.extend([(idx,) * 3] * len(pos))
                self.aero_map = self._map(np.array(indices), centers)
                self.aero_keys, self.aero_centers = keys, centers
            self._add(rhs, self.aero_map, np.vstack(forces), np.vstack(moments))
        disp = self.solve(rhs)
        ends = np.einsum("ijk,ik->ij", self.local, disp.ravel()[self.dofs]).reshape(-1, 4, 6)
        fx, fy, fz, mx, my, mz = ends.transpose(2, 0, 1)
        # Every layer shares the beam's strain field (axial strain and curvatures), so a layer's
        # stress is its own modulus times that strain at its extreme fibre. Transverse shear is
        # shared by G * A and torque by G * J, which the layer arrays already carry.
        end = lambda value: abs(value)[:, None, :]
        flap, chord = end(my) / self.eif, end(mz) / self.eic
        strain = np.where(self.round, np.hypot(flap * self.c_flap, chord * self.c_chord),
                          flap * self.c_flap + chord * self.c_chord)
        normal = self.modulus * (end(fx) / self.ea + strain)
        shear = self.shear * np.hypot(end(fy), end(fz)) / self.ga + end(mx) * self.tor / self.gj
        layer_ratio = np.hypot(normal / self.sigma, shear / self.tau)
        layer = layer_ratio.argmax(axis=1)
        pick = lambda value: np.take_along_axis(value, layer[:, None, :], axis=1)[:, 0, :]
        ratios, normal_ratio, shear_ratio = pick(layer_ratio), pick(normal / self.sigma), pick(shear / self.tau)
        normal, shear = pick(normal), pick(shear)
        loads = {}
        for i, (key, beam) in enumerate(self.beams.items()):
            def record(cid, j, ratio, mode):
                if cid in loads and loads[cid].stress_ratio >= ratio:
                    return
                frac = (0., 0.5, 0.5, 1.)[j]
                loads[cid] = ComponentLoad(
                    cid, beam.surface, beam.side, frac * beam.length, frac,
                    float(np.hypot(my[i, j], mz[i, j])), float(np.hypot(fy[i, j], fz[i, j])),
                    float(normal[i, j]), float(shear[i, j]), float(ratio), mode if ratio >= 1 else "ok",
                    self.layer_names[i][layer[i, j]],
                )
            j = int(np.argmax(ratios[i]))
            mode = "bending" if normal_ratio[i, j] >= shear_ratio[i, j] else "shear"
            record(key, j, ratios[i, j], mode)
            for j in (0, 3):
                if self.bonded[i, j]:
                    record(f"joint:{self.pads[4*i+j]}", j, ratios[i, j] / PAD_STRENGTH_FACTOR, "bond")
        peak = max(loads.values(), key=lambda load: load.stress_ratio)
        # Let the network redistribute the load before breaking another connection.
        return StructuralLoadResult(peak.stress_ratio, peak.component,
                                    [peak] if peak.stress_ratio >= 1 else [], loads)

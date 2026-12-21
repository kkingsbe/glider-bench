"""Hybrid 3D VLM pre-pass and vectorized 360-deg strip-theory aerodynamics engine.

All body-frame inputs and outputs follow the FRD aerospace convention from ``schema.py``:
- +x_b: forward (nose)
- +y_b: starboard (right wing)
- +z_b: down (belly)
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Optional

import numpy as np
from numpy.typing import NDArray

from soarsim.airfoils import AirfoilPolar, parse_airfoil, plate_polar
from soarsim.materials import AIR_DENSITY_KG_M3, AIR_KINEMATIC_VISCOSITY_M2_S, get_construction_profile
from soarsim.schema import Design, PlateSection
from soarsim.structure import BoomModel, StructuralModel, SurfaceSideModel, ValidationResult, validate_design


# Trim tabs. Plain-flap thin-airfoil theory (Glauert) with an effectiveness factor for low
# Reynolds number. 0.8 is an assumption, not a measurement.
TAB_EFFECTIVENESS = 0.8


# Fewest strips to a panel of a design v2 surface (a v1 surface keeps 4). The coupled solve needs them: against a
# converged vortex-lattice solution a fin of one panel and aspect ratio 1 to 1.5 carries about 16 % too much lift
# with 4 strips, 7 % with 8 and 5 % with 12; a tailplane 6 %, 2 % and 1 %. Flight time cost is not measurable.
FRAME_MIN_STRIPS = 8


def tab_increments(chord_frac: float, deflection_deg: float) -> tuple[float, float, float]:
    """Section increments of a plain flap of chord fraction `cf` deflected `delta`, trailing edge
    toward the lower face when positive: (lift shift in angle of attack, pitching moment about the
    quarter chord, profile drag), the first in radians. The zero-lift angle moves by minus the first."""
    cf, delta = chord_frac, math.radians(deflection_deg)
    theta_f = math.acos(2.0 * cf - 1.0)
    d_alpha = TAB_EFFECTIVENESS * delta * (1.0 - (theta_f - math.sin(theta_f)) / math.pi)
    d_cm = -TAB_EFFECTIVENESS * delta * math.sin(theta_f) * (1.0 - math.cos(theta_f)) / 2.0
    d_cd = 1.7 * cf**1.38 * math.sin(delta)**2
    return d_alpha, d_cm, d_cd


@dataclass(frozen=True)
class AeroCoefficients:
    """Nondimensional aerodynamic coefficients at a uniform flight condition."""

    CL: float
    CD: float
    CY: float
    Cl: float
    Cm: float
    Cn: float


@dataclass
class AeroEvaluation:
    """Instantaneous forces, moments, and per-strip loads in FRD body frame."""

    force_body: NDArray[np.float64]  # (3,) N
    moment_body: NDArray[np.float64]  # (3,) N*m about active CG
    surface_strip_forces: dict[tuple[str, str], tuple[NDArray[np.float64], NDArray[np.float64]]]
    airspeed: float
    alpha_rad: float
    beta_rad: float
    cl_total: float = 0.0
    cd_total: float = 0.0
    other_forces: dict = field(default_factory=dict)
    strip_moments: dict = field(default_factory=dict)


@dataclass
class _StripBatch:
    """Precomputed geometry and polar grouping for all strips of a surface side."""

    component_id: str
    surface_name: str
    side: str
    centers_b: NDArray[np.float64]  # (N, 3) quarter-chord points in FRD
    e_fwd: NDArray[np.float64]  # (N, 3) unit vector toward LE
    e_span: NDArray[np.float64]  # (N, 3) unit vector along span perpendicular to chord
    e_up: NDArray[np.float64]  # (N, 3) unit suction-side normal
    e_pitch: NDArray[np.float64]  # (N, 3) e_fwd x e_up
    chords: NDArray[np.float64]  # (N,) m
    areas: NDArray[np.float64]  # (N,) m^2
    total_area: float
    polar_a: list[AirfoilPolar]
    polar_b: list[AirfoilPolar]
    polar_blend: NDArray[np.float64]  # (N,) weight for polar_b
    polar_groups: list[tuple[AirfoilPolar, NDArray[np.intp]]]
    mixed_indices: list[int]
    eta_lift: NDArray[np.float64]  # (N,) 3D lift-slope calibration factor
    k_ind: float  # 3D induced drag factor dCDi / d(CL^2)
    alpha0_rad: NDArray[np.float64]  # (N,) zero-lift angle of each strip
    edges_b: NDArray[np.float64]  # (N, 2, 3) ordered quarter-chord strip endpoints
    # Wake influence from each other source surface: source_surface_name -> (N, 3) FRD velocity/(V*CL)
    wake_from_surface: dict[str, NDArray[np.float64]] = field(default_factory=dict)
    roughness: Optional[NDArray[np.float64]] = None  # (N,) profile-drag factor of the surface's build method
    # (N,) fixed trim tab of each strip: shift of the lift angle of attack, pitching moment, profile drag.
    # None for a surface with no tab. `alpha0_rad` already includes the shift.
    tab_d_alpha: Optional[NDArray[np.float64]] = None
    tab_d_cm: Optional[NDArray[np.float64]] = None
    tab_d_cd: Optional[NDArray[np.float64]] = None


def _cross3_batch(a: NDArray[np.float64], b: NDArray[np.float64]) -> NDArray[np.float64]:
    """Fast 3-component cross product for (..., 3) arrays without np.cross overhead."""
    out = np.empty(np.broadcast_shapes(a.shape, b.shape), dtype=np.float64)
    out[..., 0] = a[..., 1] * b[..., 2] - a[..., 2] * b[..., 1]
    out[..., 1] = a[..., 2] * b[..., 0] - a[..., 0] * b[..., 2]
    out[..., 2] = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    return out


@dataclass
class _BoomSegmentBatch:
    """Discretized slender-body segments for fuselage and tail booms."""

    component_id: str
    centers_b: NDArray[np.float64]  # (M, 3)
    axis: NDArray[np.float64]  # (3,) unit vector along boom
    frontal_area: float
    axial_wetted_area: float
    cross_area_seg: float
    cd_cross: float


def _frd_to_asb(pts_frd: NDArray[np.float64]) -> NDArray[np.float64]:
    """Convert FRD (+x fwd, +y right, +z down) to AeroSandbox geometry (+x aft, +y right, +z up)."""
    out = np.empty_like(pts_frd, dtype=np.float64)
    out[..., 0] = -pts_frd[..., 0]
    out[..., 1] = pts_frd[..., 1]
    out[..., 2] = -pts_frd[..., 2]
    return out


def _asb_to_frd(pts_asb: NDArray[np.float64]) -> NDArray[np.float64]:
    """Convert AeroSandbox geometry (+x aft, +y right, +z up) to FRD (+x fwd, +y right, +z down)."""
    return _frd_to_asb(pts_asb)


def _build_asb_wing(
    surface_name: str,
    side_model: SurfaceSideModel,
    symmetric: bool,
) -> Any:
    """Build an AeroSandbox Wing from a SurfaceSideModel."""
    import aerosandbox as asb

    xsecs = []
    # Use a clean symmetric thin NACA0008 proxy in VLM since VLM only solves 3D inviscid circulation/downwash;
    # real camber, viscosity, and stall come from the NeuralFoil+Viterna 2D polars!
    af_proxy = asb.Airfoil("naca0008")
    le_asb = _frd_to_asb(side_model.station_le_m)
    for k in range(len(side_model.station_le_m)):
        xsecs.append(
            asb.WingXSec(
                xyz_le=le_asb[k].tolist(),
                chord=float(side_model.station_chords_m[k]),
                twist=float(side_model.station_twists_deg[k]),
                airfoil=af_proxy,
            )
        )
    return asb.Wing(name=surface_name, symmetric=symmetric, xsecs=xsecs)


def _estimate_zero_lift_alpha(polar: AirfoilPolar, re_ref: float = 1.0e5) -> float:
    """Estimate zero-lift angle of attack (rad) around small angles."""
    alphas = np.deg2rad(np.linspace(-10.0, 10.0, 41))
    cl, _, _ = polar.lookup(alphas, np.full_like(alphas, re_ref))
    # Find crossing nearest alpha=0
    idx = int(np.argmin(np.abs(cl)))
    if 0 < idx < len(alphas) - 1:
        # Linear interpolation around sign change
        for i in range(len(alphas) - 1):
            if cl[i] <= 0.0 <= cl[i + 1] and cl[i + 1] > cl[i]:
                frac = -cl[i] / (cl[i + 1] - cl[i])
                return float(alphas[i] + frac * (alphas[i + 1] - alphas[i]))
    return float(alphas[idx])


class AeroModel:
    """Pre-calibrated 3D VLM + vectorized 360-deg strip-theory aerodynamic evaluator."""

    def __init__(
        self,
        batches: list[_StripBatch],
        boom_batches: list[_BoomSegmentBatch],
        ref_area_m2: float,
        ref_span_m: float,
        ref_mac_m: float,
        cg_ref_m: NDArray[np.float64],
        vlm_calibrated: bool = True,
    ) -> None:
        self._batches = batches
        self._boom_batches = boom_batches
        self.ref_area_m2 = max(ref_area_m2, 1e-4)
        self.ref_span_m = max(ref_span_m, 1e-3)
        self.ref_mac_m = max(ref_mac_m, 1e-3)
        self.cg_ref_m = cg_ref_m.copy()
        self.vlm_calibrated = vlm_calibrated
        self._influence = None
        self._influence_wake = None
        self._coupling = None
        self._drag_coupling = None
        self._removed = None

        # Fast index map by surface name
        self._batches_by_surface: dict[str, list[_StripBatch]] = {}
        for b in self._batches:
            self._batches_by_surface.setdefault(b.surface_name, []).append(b)
        self._build_flat_cache()

    def _build_flat_cache(self) -> None:
        """Flatten all strip batches into contiguous arrays for single-pass vectorized eval."""
        if not self._batches:
            self._n_strips = 0
            return
        self._flat_centers = np.vstack([b.centers_b for b in self._batches])
        self._flat_e_fwd = np.vstack([b.e_fwd for b in self._batches])
        self._flat_e_span = np.vstack([b.e_span for b in self._batches])
        self._flat_e_up = np.vstack([b.e_up for b in self._batches])
        self._flat_e_pitch = np.vstack([b.e_pitch for b in self._batches])
        self._flat_chords = np.concatenate([b.chords for b in self._batches])
        self._flat_areas = np.concatenate([b.areas for b in self._batches])
        self._flat_eta = np.concatenate([b.eta_lift for b in self._batches])
        self._flat_k_ind = np.concatenate([np.full(len(b.chords), b.k_ind) for b in self._batches])
        self._flat_alpha0 = np.concatenate([b.alpha0_rad for b in self._batches])
        self._flat_rough = np.concatenate([np.ones(len(b.chords)) if b.roughness is None else b.roughness
                                           for b in self._batches])
        self._n_strips = len(self._flat_chords)
        # Tab arrays exist only if some strip has a tab, so an untabbed design runs the original code.
        self._flat_tab = None
        if any(b.tab_d_alpha is not None for b in self._batches):
            self._flat_tab = tuple(
                np.concatenate([np.zeros(len(b.chords)) if getattr(b, key) is None else getattr(b, key)
                                for b in self._batches])
                for key in ("tab_d_alpha", "tab_d_cm", "tab_d_cd"))

        self._batch_slices: list[tuple[_StripBatch, int, int]] = []
        offset = 0
        by_polar: dict[int, tuple[AirfoilPolar, list[int]]] = {}
        mixed: list[tuple[int, AirfoilPolar, AirfoilPolar, float]] = []

        for b in self._batches:
            n_b = len(b.chords)
            self._batch_slices.append((b, offset, offset + n_b))
            for i in range(n_b):
                g_i = offset + i
                pa = b.polar_a[i]
                pb = b.polar_b[i]
                if pa is pb:
                    entry = by_polar.get(id(pa))
                    if entry is None:
                        by_polar[id(pa)] = (pa, [g_i])
                    else:
                        entry[1].append(g_i)
                else:
                    mixed.append((g_i, pa, pb, float(b.polar_blend[i])))
            offset += n_b

        self._flat_polar_groups: list[tuple[AirfoilPolar, NDArray[np.intp]]] = [
            (pol, np.asarray(idxs, dtype=np.intp)) for pol, idxs in by_polar.values()
        ]
        self._flat_mixed = mixed
        # Query each pair of different station polars in a single vectorized
        # call per endpoint. A tapered panel can span many mixed strips.
        pairs = {}
        for idx, pa, pb, weight in mixed:
            pair = pairs.setdefault((id(pa), id(pb)), (pa, pb, [], []))
            pair[2].append(idx)
            pair[3].append(weight)
        self._mixed_groups = [(pa, pb, np.asarray(indices), np.asarray(weights))
                              for pa, pb, indices, weights in pairs.values()]

        # Stacked boom segment centers and CG probe
        if self._boom_batches:
            self._boom_slices: list[tuple[_BoomSegmentBatch, int, int]] = []
            b_pts = []
            boff = 0
            for bm in self._boom_batches:
                nb = len(bm.centers_b)
                self._boom_slices.append((bm, boff, boff + nb))
                b_pts.append(bm.centers_b)
                boff += nb
            self._flat_boom_centers = np.vstack(b_pts)
        else:
            self._boom_slices = []
            self._flat_boom_centers = np.zeros((0, 3), dtype=np.float64)

    @classmethod
    def from_design(
        cls,
        design: Design,
        validation: Optional[ValidationResult] = None,
        *,
        use_vlm: bool = True,
    ) -> AeroModel:
        """Construct and VLM-calibrate an ``AeroModel`` for a validated ``GliderDesign``."""
        if validation is None or validation.structural_model is None:
            validation = validate_design(design)
        model = validation.structural_model
        if model is None:
            raise ValueError("Design could not be compiled into a StructuralModel")

        polar_cache = {}
        if model.frame is None:
            profiles = {s.name: [sec.airfoil for sec in s.sections] for s in design.surfaces}

        batches: list[_StripBatch] = []
        for (s_name, side), side_model in model.surface_sides.items():
            foils = (model.frame.airfoils[side_model.component_id]
                     if model.frame is not None else profiles[s_name])
            polars = []
            for foil in foils:
                key = foil.model_dump_json()
                if key not in polar_cache:
                    polar_cache[key] = (plate_polar(foil.camber_frac, foil.thickness_frac)
                                        if isinstance(foil, PlateSection) else parse_airfoil(foil, validate=False).polar())
                polars.append(polar_cache[key])
            batch = cls._discretize_side(side_model, polars, FRAME_MIN_STRIPS if model.frame is not None else 4)
            cls._apply_tabs(batch, design, s_name, side_model)
            # Roughness belongs to the surface's build method, which is the design's unless the surface names its own.
            batch.roughness = np.full(len(batch.chords), get_construction_profile(
                side_model.build_method or getattr(design, "construction", "balsa_rib")).roughness_cd_factor)
            batches.append(batch)

        boom_batches = [cls._discretize_boom(bm, frame=model.frame) for bm in model.booms.values()]

        # Reference wing area, span, MAC (use largest surface or total wing area)
        total_area = sum(float(np.sum(b.areas)) for b in batches)
        # Prefer primary horizontal surfaces for S_ref if available
        horiz_batches = [
            b for b in batches if abs(float(np.mean(b.e_up[:, 2]))) >= abs(float(np.mean(b.e_up[:, 1])))
        ]
        if horiz_batches:
            # Largest surface group as S_ref
            surf_areas: dict[str, float] = {}
            for b in horiz_batches:
                surf_areas[b.surface_name] = surf_areas.get(b.surface_name, 0.0) + float(np.sum(b.areas))
            main_surf = max(surf_areas, key=surf_areas.get)  # type: ignore[arg-type]
            ref_area = surf_areas[main_surf]
            main_batches = [b for b in horiz_batches if b.surface_name == main_surf]
            all_y = np.concatenate([b.centers_b[:, 1] for b in main_batches])
            ref_span = max(0.1, float(np.max(all_y) - np.min(all_y)))
            all_c = np.concatenate([b.chords for b in main_batches])
            all_a = np.concatenate([b.areas for b in main_batches])
            ref_mac = float(np.sum(all_c * all_a) / max(np.sum(all_a), 1e-6))
        else:
            ref_area = max(total_area, 1e-4)
            ref_span = max(validation.span_m, 0.1)
            ref_mac = ref_area / ref_span

        aero = cls(
            batches=batches,
            boom_batches=boom_batches,
            ref_area_m2=ref_area,
            ref_span_m=ref_span,
            ref_mac_m=ref_mac,
            cg_ref_m=model.cg_m,
            vlm_calibrated=False,
        )
        aero._pods = list(getattr(model, "pods", []) or [])
        if model.frame is not None:
            aero._build_influence()
        elif use_vlm:
            aero._calibrate_with_vlm(model)
        else:
            aero._calibrate_lifting_line_fallback(model)
        aero._build_flat_cache()
        return aero

    @staticmethod
    def _apply_tabs(batch: _StripBatch, design: Design, surface_name: str, side_model: SurfaceSideModel) -> None:
        """Give the strips of a tabbed v2 segment their tab increments and move their zero-lift angle."""
        spec = getattr(design, "surfaces", None)
        spec = spec.get(surface_name) if isinstance(spec, dict) else None
        if spec is None or not spec.tabs:
            return
        path = design.surface_path(surface_name)
        for tab in spec.tabs:
            if int(side_model.side) in design.tab_segments(path, tab):
                d_alpha, d_cm, d_cd = tab_increments(tab.chord_frac, tab.deflection_deg)
                n = len(batch.chords)
                batch.tab_d_alpha = np.full(n, d_alpha)
                batch.tab_d_cm = np.full(n, d_cm)
                batch.tab_d_cd = np.full(n, d_cd)
                batch.alpha0_rad = batch.alpha0_rad - d_alpha
                return

    @staticmethod
    def _discretize_side(
        side_model: SurfaceSideModel,
        section_polars: list[AirfoilPolar],
        min_strips: int = 4,
    ) -> _StripBatch:
        """Discretize one surface side into spanwise aerodynamic strips, at least `min_strips` to a panel."""
        le = side_model.station_le_m
        te = side_model.station_te_m
        n_sec = len(le)

        centers: list[NDArray[np.float64]] = []
        e_fwds: list[NDArray[np.float64]] = []
        e_spans: list[NDArray[np.float64]] = []
        e_ups: list[NDArray[np.float64]] = []
        chords: list[float] = []
        areas: list[float] = []
        polar_a: list[AirfoilPolar] = []
        polar_b: list[AirfoilPolar] = []
        blends: list[float] = []
        alpha0s: list[float] = []

        sec_alpha0 = [_estimate_zero_lift_alpha(p) for p in section_polars]
        edges = []

        for p in range(n_sec - 1):
            panel_span = float(np.linalg.norm(le[p + 1] - le[p]))
            n_sub = max(min_strips, min(12, int(math.ceil(panel_span / 0.045))))
            pa = section_polars[p]
            pb = section_polars[p + 1]
            a0_a = sec_alpha0[p]
            a0_b = sec_alpha0[p + 1]

            for k in range(n_sub):
                u0 = k / n_sub
                u1 = (k + 1) / n_sub
                um = 0.5 * (u0 + u1)

                le0 = (1.0 - u0) * le[p] + u0 * le[p + 1]
                te0 = (1.0 - u0) * te[p] + u0 * te[p + 1]
                le1 = (1.0 - u1) * le[p] + u1 * le[p + 1]
                te1 = (1.0 - u1) * te[p] + u1 * te[p + 1]

                le_m = 0.5 * (le0 + le1)
                te_m = 0.5 * (te0 + te1)
                qc0 = 0.75 * le0 + 0.25 * te0
                qc1 = 0.75 * le1 + 0.25 * te1
                center = 0.75 * le_m + 0.25 * te_m

                c_vec = te_m - le_m  # LE -> TE (aft)
                chord = max(float(np.linalg.norm(c_vec)), 1e-4)
                e_fwd = -c_vec / chord

                ds_vec = qc1 - qc0
                s_perp = ds_vec - float(np.dot(ds_vec, e_fwd)) * e_fwd
                ds_perp = float(np.linalg.norm(s_perp))
                if ds_perp < 1e-6:
                    continue
                e_span = s_perp / ds_perp

                if side_model.side != "left":
                    e_up = np.cross(e_span, e_fwd)
                else:
                    e_up = np.cross(e_fwd, e_span)
                up_norm = float(np.linalg.norm(e_up))
                if up_norm < 1e-8:
                    continue
                e_up /= up_norm

                centers.append(center)
                edges.append((qc0, qc1))
                e_fwds.append(e_fwd)
                e_spans.append(e_span)
                e_ups.append(e_up)
                chords.append(chord)
                areas.append(chord * ds_perp)
                polar_a.append(pa)
                polar_b.append(pb)
                blends.append(um)
                alpha0s.append((1.0 - um) * a0_a + um * a0_b)

        n_strips = len(centers)
        e_fwd_arr = np.asarray(e_fwds, dtype=np.float64)
        e_up_arr = np.asarray(e_ups, dtype=np.float64)
        areas_arr = np.asarray(areas, dtype=np.float64)

        by_polar: dict[int, tuple[AirfoilPolar, list[int]]] = {}
        mixed_indices: list[int] = []
        for idx in range(n_strips):
            pa = polar_a[idx]
            pb = polar_b[idx]
            if pa is pb:
                entry = by_polar.get(id(pa))
                if entry is None:
                    by_polar[id(pa)] = (pa, [idx])
                else:
                    entry[1].append(idx)
            else:
                mixed_indices.append(idx)
        polar_groups = [(pol, np.asarray(idxs, dtype=np.intp)) for pol, idxs in by_polar.values()]

        return _StripBatch(
            component_id=side_model.component_id,
            surface_name=side_model.surface_name,
            side=side_model.side,
            centers_b=np.asarray(centers, dtype=np.float64),
            e_fwd=e_fwd_arr,
            e_span=np.asarray(e_spans, dtype=np.float64),
            e_up=e_up_arr,
            e_pitch=_cross3_batch(e_fwd_arr, e_up_arr),
            chords=np.asarray(chords, dtype=np.float64),
            areas=areas_arr,
            total_area=float(np.sum(areas_arr)),
            polar_a=polar_a,
            polar_b=polar_b,
            polar_blend=np.asarray(blends, dtype=np.float64),
            polar_groups=polar_groups,
            mixed_indices=mixed_indices,
            eta_lift=np.ones(n_strips, dtype=np.float64),
            k_ind=0.04,
            alpha0_rad=np.asarray(alpha0s, dtype=np.float64),
            edges_b=np.asarray(edges),
        )

    @staticmethod
    def _discretize_boom(bm: BoomModel, n_seg: int = 4, *, frame=None) -> _BoomSegmentBatch:
        """Discretize a structural boom into slender-body aerodynamic segments."""
        centers = []
        for j in range(n_seg):
            frac = (j + 0.5) / n_seg
            centers.append(bm.start_m + frac * (bm.end_m - bm.start_m))

        w = bm.cs.c_width_m
        h = bm.cs.c_height_m
        if frame is not None:
            # CrossSectionProps stores extreme-fibre distances, half dimensions.
            w, h = 2*w, 2*h
        d_eq = math.sqrt(max(w * h, 1e-8))
        seg_len = bm.length_m / n_seg
        is_rect = abs(bm.cs.iyy_area_m4 - (math.pi / 64.0) * d_eq**4) > 1e-12
        end_factor = 1.
        if frame is not None:
            edge = frame.beams[bm.component_id]
            is_rect = not edge.circular
            # Subdividing a member at a mass or a joint creates no extra end caps.
            end_factor = 0.5 * sum(
                not any(other.member == edge.member and other is not edge and
                        point in (other.start, other.end) for other in frame.beams.values())
                for point in (edge.start, edge.end)
            )
        return _BoomSegmentBatch(
            component_id=bm.component_id,
            centers_b=np.asarray(centers, dtype=np.float64),
            axis=bm.axis.copy(),
            frontal_area=end_factor * (w * h if is_rect else 0.25 * math.pi * d_eq**2),
            axial_wetted_area=2.0 * (w + h) * seg_len if is_rect else math.pi * d_eq * seg_len,
            cross_area_seg=d_eq * seg_len,
            cd_cross=1.5 if is_rect else 1.05,
        )

    def _build_influence(self):
        """Weissinger lifting surface using the actual ordered 3D quarter-chord edges.

        Each strip is a horseshoe vortex: a bound segment along its quarter-chord edge and two semi-infinite
        trailing legs along -x. Opposite legs with equal circulation cancel at a shared edge, including a seam.
        A finite core regularizes near-coincident encounters.

        Two matrices come out of it, both per unit section lift coefficient (Gamma/V = c*Cl/2):

        * `_influence`, the lift influence. The flow condition is met at the 3/4-chord point of each strip, where the
          whole horseshoe (bound segment and legs) acts. The strip's own section already contains the flow of a
          two-dimensional bound vortex, whose value 1/(2 pi) per unit Cl at that point is taken out again, so what
          is left is the induced angle of the finite wing. At high aspect ratio it is the lifting-line angle; at low
          aspect ratio it is larger, so the lift slope is lower than Prandtl's.
        * `_influence_wake`, the downwash of the trailing legs alone at the quarter-chord point. That is the angle
          that tilts the lift into induced drag.
        """
        edges = np.vstack([b.edges_b for b in self._batches])
        wake_axis = np.array([-1., 0., 0.])
        chords = self._flat_chords
        core2 = (0.02 * chords[:, None])**2
        e_up = self._flat_e_up

        def legs(origin, point):
            r = point[:, None, :] - origin[None, :, :]
            cross = np.cross(wake_axis, r)
            distance = np.sqrt(np.sum(r*r, axis=2) + core2)
            strength = (1 - r[:, :, 0] / distance) / (4*np.pi*(np.sum(cross*cross, axis=2) + core2))
            return strength * np.einsum("ijk,ik->ij", cross, e_up)

        def bound(point):
            # Straight vortex segment from A to B (Katz and Plotkin), the direction `legs(B) - legs(A)` implies.
            r1 = point[:, None, :] - edges[None, :, 0, :]
            r2 = point[:, None, :] - edges[None, :, 1, :]
            r0 = (edges[:, 1] - edges[:, 0])[None, :, :]
            cross = np.cross(r1, r2)
            n1 = np.maximum(np.linalg.norm(r1, axis=2), 1e-9)
            n2 = np.maximum(np.linalg.norm(r2, axis=2), 1e-9)
            along = np.sum(r0 * (r1 / n1[:, :, None] - r2 / n2[:, :, None]), axis=2)
            strength = along / (4*np.pi * (np.sum(cross*cross, axis=2) + core2 * np.sum(r0*r0, axis=2)))
            return strength * np.einsum("ijk,ik->ij", cross, e_up)

        # Gamma/V = c*Cl/2. Solve all panels together, even at right-angle folds.
        half_chord = 0.5 * chords
        trailing = lambda point: legs(edges[:, 1], point) - legs(edges[:, 0], point)
        control = self._flat_centers - half_chord[:, None] * self._flat_e_fwd
        self._influence_wake = trailing(self._flat_centers) * half_chord
        self._influence = (trailing(control) + bound(control)) * half_chord + np.eye(self._n_strips) / (2*np.pi)
        self._update_coupling(set())

    def _update_coupling(self, removed):
        if self._influence is None or self._removed == removed:
            return
        active = np.ones(self._n_strips)
        for batch, start, end in self._batch_slices:
            if batch.component_id in removed:
                active[start:end] = 0
        eye = np.eye(self._n_strips)
        system = eye - 2*np.pi * self._influence * active
        # Limit gain for almost coincident wake lines.
        u, singular, vt = np.linalg.svd(system)
        self._coupling = (vt.T / np.maximum(singular, 0.5)) @ u.T - eye
        # The trailing wake's induced angle for the circulation that solve gives.
        self._drag_coupling = 2*np.pi * self._influence_wake * active @ (eye + self._coupling)
        self._removed = frozenset(removed)

    def _calibrate_lifting_line_fallback(self, model: StructuralModel) -> None:
        """Analytical Prandtl finite-span calibration fallback."""
        for s_name, s_batches in self._batches_by_surface.items():
            total_area = sum(float(np.sum(b.areas)) for b in s_batches)
            is_sym = any(b.side == "left" for b in s_batches)
            if is_sym:
                y_max = max(float(np.max(np.abs(b.centers_b[:, 1]))) for b in s_batches)
                span = 2.0 * max(y_max, 0.05)
            else:
                pts = np.vstack([b.centers_b for b in s_batches])
                span = max(float(np.linalg.norm(pts[-1] - pts[0])), 0.05)
            ar = max(1.0, span**2 / max(total_area, 1e-5))
            eta = ar / (ar + 2.0)
            k_ind = 1.0 / (math.pi * ar * 0.85)
            for b in s_batches:
                b.eta_lift[:] = eta
                b.k_ind = k_ind

    def _calibrate_with_vlm(self, model: StructuralModel) -> None:
        """Run one-time AeroSandbox 3D VLM pre-pass per surface to calibrate lift slope,
        induced drag, and inter-surface wake downwash/sidewash matrices.
        """
        try:
            import aerosandbox as asb
        except Exception:
            self._calibrate_lifting_line_fallback(model)
            return

        # Always compute analytical baseline first as safe per-surface fallback
        self._calibrate_lifting_line_fallback(model)

        v_ref = 10.0
        xyz_ref_asb = _frd_to_asb(model.cg_m).tolist()
        surface_names = list(self._batches_by_surface.keys())

        for s_name in surface_names:
            s_batches = self._batches_by_surface[s_name]
            has_mirrored = any(b.side == "right" for b in s_batches) and any(
                b.side == "left" for b in s_batches
            )
            if has_mirrored:
                side_key = (s_name, "right")
                asb_wing = _build_asb_wing(s_name, model.surface_sides[side_key], symmetric=True)
            else:
                # Single or unpaired side
                side_m = next(
                    m for (sn, _), m in model.surface_sides.items() if sn == s_name
                )
                asb_wing = _build_asb_wing(s_name, side_m, symmetric=False)

            mean_up = np.mean(np.vstack([b.e_up for b in s_batches]), axis=0)
            is_vertical = abs(float(mean_up[1])) > abs(float(mean_up[2]))
            surf_area = sum(float(np.sum(b.areas)) for b in s_batches)

            try:
                ap = asb.Airplane(
                    name=s_name,
                    xyz_ref=xyz_ref_asb,
                    s_ref=max(surf_area, 1e-4),
                    wings=[asb_wing],
                )
                if not is_vertical:
                    op0 = asb.OperatingPoint(velocity=v_ref, alpha=0.0, beta=0.0)
                    op1 = asb.OperatingPoint(velocity=v_ref, alpha=5.0, beta=0.0)
                    c_key = "CL"
                else:
                    op0 = asb.OperatingPoint(velocity=v_ref, alpha=0.0, beta=0.0)
                    op1 = asb.OperatingPoint(velocity=v_ref, alpha=0.0, beta=5.0)
                    c_key = "CY"

                vlm0 = asb.VortexLatticeMethod(
                    airplane=ap, op_point=op0, spanwise_resolution=6, chordwise_resolution=1
                )
                res0 = vlm0.run()
                vlm1 = asb.VortexLatticeMethod(
                    airplane=ap, op_point=op1, spanwise_resolution=6, chordwise_resolution=1
                )
                res1 = vlm1.run()

                d_ang = math.radians(5.0)
                c0 = float(res0[c_key])
                c1 = float(res1[c_key])
                dc_da_3d = abs(c1 - c0) / d_ang

                # Compute equivalent 2D thin-airfoil derivative for this surface's projection
                if not is_vertical:
                    proj_sq = sum(float(np.sum(b.areas * (b.e_up[:, 2] ** 2))) for b in s_batches)
                else:
                    proj_sq = sum(float(np.sum(b.areas * (b.e_up[:, 1] ** 2))) for b in s_batches)
                dc_da_2d = 2.0 * math.pi * max(proj_sq / max(surf_area, 1e-5), 0.15)

                eta = float(np.clip(dc_da_3d / max(dc_da_2d, 1e-4), 0.25, 0.99))
                for b in s_batches:
                    b.eta_lift[:] = eta

                # Calibrate 3D induced drag factor K_ind = d(CDi) / d(CL^2)
                if not is_vertical:
                    cd0 = float(res0["CD"])
                    cd1 = float(res1["CD"])
                    denom = c1**2 - c0**2
                    if denom > 0.015 and cd1 > cd0:
                        k_ind = float(np.clip((cd1 - cd0) / denom, 0.015, 0.35))
                        for b in s_batches:
                            b.k_ind = k_ind

                # Compute wake velocity influence onto all OTHER surfaces (B != s_name)
                if len(surface_names) > 1 and abs(c1 - c0) > 1e-3:
                    for tgt_name in surface_names:
                        if tgt_name == s_name:
                            continue
                        for tgt_b in self._batches_by_surface[tgt_name]:
                            pts_asb = _frd_to_asb(tgt_b.centers_b)
                            vi1_asb = vlm1.get_induced_velocity_at_points(pts_asb)
                            vi0_asb = vlm0.get_induced_velocity_at_points(pts_asb)
                            dvi_frd = _asb_to_frd(vi1_asb - vi0_asb)
                            w_mat = dvi_frd / (v_ref * (c1 - c0))
                            # Guard against Biot-Savart 1/r singularity right at wingtip joints (e.g. winglets)
                            w_norms = np.linalg.norm(w_mat, axis=1, keepdims=True)
                            scale = np.minimum(1.0, 0.20 / np.maximum(w_norms, 1e-9))
                            tgt_b.wake_from_surface[s_name] = w_mat * scale
            except Exception:
                # Keep analytical lifting-line calibration if VLM encounters degenerate surface
                continue

        self.vlm_calibrated = True

    def _eval_flat_strips(
        self,
        vel_body: NDArray[np.float64],
        omega_body: NDArray[np.float64],
        cg_body: NDArray[np.float64],
        w_strips: Optional[NDArray[np.float64]],
        wake_vel: Optional[NDArray[np.float64]],
        idx_mask: Optional[NDArray[np.intp]] = None,
        strip_alt_m: Optional[NDArray[np.float64]] = None,
    ) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
        """Evaluate vectorized strip forces/moments for all (or masked) strips."""
        if idx_mask is None:
            centers = self._flat_centers
            e_fwd = self._flat_e_fwd
            e_span = self._flat_e_span
            e_up = self._flat_e_up
            e_pitch = self._flat_e_pitch
            chords = self._flat_chords
            areas = self._flat_areas
            eta_l = self._flat_eta
            k_ind = self._flat_k_ind
            alpha0 = self._flat_alpha0
            rough = self._flat_rough
            tab = self._flat_tab
        else:
            centers = self._flat_centers[idx_mask]
            e_fwd = self._flat_e_fwd[idx_mask]
            e_span = self._flat_e_span[idx_mask]
            e_up = self._flat_e_up[idx_mask]
            e_pitch = self._flat_e_pitch[idx_mask]
            chords = self._flat_chords[idx_mask]
            areas = self._flat_areas[idx_mask]
            eta_l = self._flat_eta[idx_mask]
            k_ind = self._flat_k_ind[idx_mask]
            alpha0 = self._flat_alpha0[idx_mask]
            rough = self._flat_rough[idx_mask]
            tab = None if self._flat_tab is None else tuple(t[idx_mask] for t in self._flat_tab)

        r_cg = centers - cg_body[None, :]
        v_rel = vel_body[None, :] + _cross3_batch(omega_body[None, :], r_cg)
        if w_strips is not None:
            v_rel = v_rel - (w_strips if idx_mask is None else w_strips[idx_mask])
        if wake_vel is not None:
            v_rel = v_rel - (wake_vel if idx_mask is None else wake_vel[idx_mask])

        v_fwd = v_rel[:, 0] * e_fwd[:, 0] + v_rel[:, 1] * e_fwd[:, 1] + v_rel[:, 2] * e_fwd[:, 2]
        v_down = -(v_rel[:, 0] * e_up[:, 0] + v_rel[:, 1] * e_up[:, 1] + v_rel[:, 2] * e_up[:, 2])
        v_span = v_rel[:, 0] * e_span[:, 0] + v_rel[:, 1] * e_span[:, 1] + v_rel[:, 2] * e_span[:, 2]

        v2d_sq = v_fwd * v_fwd + v_down * v_down
        v2d = np.sqrt(v2d_sq)
        v_tot = np.sqrt(v2d_sq + v_span * v_span)

        alpha_geom = np.arctan2(v_down, v_fwd)
        blend_stall = ((np.abs(alpha_geom) - 0.244346095) / 0.13962634).clip(0.0, 1.0)
        eta_eff = eta_l * (1.0 - blend_stall) + blend_stall
        # A trim tab raises the angle the section polar is read at, not the geometric angle that fixes the
        # force directions. It fades out with the stall blend. `alpha0` already holds the tab's shift, so the
        # coupled solve below sees the tab's lift once, through the incidence.
        alpha_tab = alpha_geom if tab is None else alpha_geom + tab[0] * (1.0 - blend_stall)
        if tab is None:
            alpha_lookup = alpha0 + eta_eff * (alpha_geom - alpha0)
        else:
            alpha0_bare = alpha0 + tab[0]
            alpha_lookup = alpha0_bare + eta_eff * (alpha_tab - alpha0_bare)
        if self._coupling is not None:
            incidence = (alpha_geom - alpha0) * (1 - blend_stall)
            induced = self._coupling @ incidence
            induced_wake = self._drag_coupling @ incidence
            if strip_alt_m is not None:
                # The ground weakens the downwash of the trailing wake, not the lift's own flow condition.
                g = 16 * np.maximum(strip_alt_m, 0.02) / self.ref_span_m
                phi = g*g / (1 + g*g)
                induced = induced - (1 - phi) * induced_wake
                induced_wake = phi * induced_wake
            alpha_lookup = alpha_tab + induced * (1 - blend_stall)
        re = np.maximum(v2d * chords / AIR_KINEMATIC_VISCOSITY_M2_S, 1.5e4)

        n = len(chords)
        cl = np.empty(n, dtype=np.float64)
        cd_p = np.empty(n, dtype=np.float64)
        cm = np.empty(n, dtype=np.float64)

        if idx_mask is None:
            if len(self._flat_polar_groups) == 1 and not self._flat_mixed:
                cl, cd_p, cm = self._flat_polar_groups[0][0].lookup(alpha_lookup, re)
            else:
                for pol, g_idxs in self._flat_polar_groups:
                    c_l, c_d, c_m = pol.lookup(alpha_lookup[g_idxs], re[g_idxs])
                    cl[g_idxs] = c_l
                    cd_p[g_idxs] = c_d
                    cm[g_idxs] = c_m
                for pa, pb, idx, wb in self._mixed_groups:
                    cla, cda, cma = pa.lookup(alpha_lookup[idx], re[idx])
                    clb, cdb, cmb = pb.lookup(alpha_lookup[idx], re[idx])
                    cl[idx] = (1.0 - wb) * cla + wb * clb
                    cd_p[idx] = (1.0 - wb) * cda + wb * cdb
                    cm[idx] = (1.0 - wb) * cma + wb * cmb
        else:
            # Map masked subset back to polars via original batch lookup
            g_to_loc = {int(g): loc for loc, g in enumerate(idx_mask)}
            for pol, g_idxs in self._flat_polar_groups:
                locs = [g_to_loc[int(g)] for g in g_idxs if int(g) in g_to_loc]
                if locs:
                    loc_arr = np.asarray(locs, dtype=np.intp)
                    c_l, c_d, c_m = pol.lookup(alpha_lookup[loc_arr], re[loc_arr])
                    cl[loc_arr] = c_l
                    cd_p[loc_arr] = c_d
                    cm[loc_arr] = c_m
            for g_i, pa, pb, wb in self._flat_mixed:
                if g_i in g_to_loc:
                    li = g_to_loc[g_i]
                    cla, cda, cma = pa.lookup(alpha_lookup[li], re[li])
                    clb, cdb, cmb = pb.lookup(alpha_lookup[li], re[li])
                    cl[li] = (1.0 - wb) * cla + wb * clb
                    cd_p[li] = (1.0 - wb) * cda + wb * cdb
                    cm[li] = (1.0 - wb) * cma + wb * cmb

        # Apply each strip's build-method roughness factor to profile drag
        if np.any(rough != 1.0):
            cd_p = cd_p * rough
        if tab is not None:
            # The flap's moment fades with the stall blend like the attached-flow lift. Its drag does not.
            cm = cm + tab[1] * (1.0 - blend_stall)
            cd_p = cd_p + tab[2]

        # Ground-effect modeling (McCormick / Wieselsberger induced-drag reduction + slight lift boost for h < b/2)
        if strip_alt_m is not None:
            h_s = strip_alt_m if idx_mask is None else strip_alt_m[idx_mask]
            h_over_b = np.maximum(h_s, 0.02) / max(self.ref_span_m, 0.1)
            g16 = 16.0 * h_over_b
            phi_ge = (g16 * g16) / (1.0 + g16 * g16)
            # Subtle attached-flow lift boost near ground (vanishes cleanly for h > b/2)
            ge_lift_factor = 1.0 + 0.14 * (1.0 - phi_ge) * (1.0 - blend_stall)
            cl = cl * ge_lift_factor
            cd = cd_p + (1.0 - blend_stall) * phi_ge * k_ind * (cl * cl)
        else:
            cd = cd_p + (1.0 - blend_stall) * k_ind * (cl * cl)
        if self._coupling is not None:
            # Lift tilts aft by the downwash angle of the trailing wake. This replaces the isolated
            # aspect-ratio term, so induced drag is counted only once.
            cd = cd_p + np.maximum(0., -induced_wake * (1 - blend_stall) * cl)
        q_dyn = 0.5 * AIR_DENSITY_KG_M3 * v2d_sq
        lift_mag = q_dyn * areas * cl
        drag_mag = q_dyn * areas * cd

        safe_v2d = np.maximum(v2d, 1e-6)
        cos_a = v_fwd / safe_v2d
        sin_a = v_down / safe_v2d

        e_drag = -cos_a[:, None] * e_fwd + sin_a[:, None] * e_up
        e_lift = sin_a[:, None] * e_fwd + cos_a[:, None] * e_up

        f_span_drag = (
            -0.5 * AIR_DENSITY_KG_M3 * 0.012 * (areas * v_tot * v_span)[:, None] * e_span
        )
        strip_forces = lift_mag[:, None] * e_lift + drag_mag[:, None] * e_drag + f_span_drag

        if np.any(v_tot < 1e-5):
            strip_forces[v_tot < 1e-5] = 0.0

        moment_mag = q_dyn * areas * chords * cm
        strip_moments = _cross3_batch(r_cg, strip_forces) + moment_mag[:, None] * e_pitch
        return strip_forces, strip_moments, v2d, lift_mag

    def evaluate_forces_and_moments(
        self,
        vel_body: NDArray[np.float64],
        omega_body: NDArray[np.float64],
        rot_ned_from_body: NDArray[np.float64],
        pos_ned: NDArray[np.float64],
        cg_body: NDArray[np.float64],
        wind_field: Any = None,
        t: float = 0.0,
        detached_components: Optional[set[str]] = None,
    ) -> AeroEvaluation:
        """Evaluate total aerodynamic body force, moment about CG, and per-strip forces."""
        detached = detached_components or set()
        self._update_coupling(detached)
        other_forces, strip_moments = {}, {}

        # Single batched wind sample across all strips, booms, and CG
        w_strips_flat: Optional[NDArray[np.float64]] = None
        w_booms_flat: Optional[NDArray[np.float64]] = None
        has_wind = wind_field is not None and not getattr(wind_field, "is_zero", False)
        if has_wind:
            n_st = self._n_strips
            n_bm = len(self._flat_boom_centers)
            all_b = np.empty((n_st + n_bm + 1, 3), dtype=np.float64)
            if n_st > 0:
                all_b[:n_st] = self._flat_centers
            if n_bm > 0:
                all_b[n_st : n_st + n_bm] = self._flat_boom_centers
            all_b[-1] = cg_body

            r_cg_all = all_b - cg_body[None, :]
            p_ned_all = pos_ned[None, :] + r_cg_all @ rot_ned_from_body.T
            p_earth_all = np.empty_like(p_ned_all)
            p_earth_all[:, 0] = p_ned_all[:, 0]
            p_earth_all[:, 1] = -p_ned_all[:, 1]
            p_earth_all[:, 2] = -p_ned_all[:, 2]

            w_earth_all = np.asarray(wind_field.sample(p_earth_all, t), dtype=np.float64)
            w_ned_all = np.empty_like(w_earth_all)
            w_ned_all[:, 0] = w_earth_all[:, 0]
            w_ned_all[:, 1] = -w_earth_all[:, 1]
            w_ned_all[:, 2] = -w_earth_all[:, 2]
            w_body_all = w_ned_all @ rot_ned_from_body

            if n_st > 0:
                w_strips_flat = w_body_all[:n_st]
            if n_bm > 0:
                w_booms_flat = w_body_all[n_st : n_st + n_bm]
            v_air_cg = vel_body - w_body_all[-1]
        else:
            v_air_cg = vel_body

        # Compute per-strip altitude above ground (Earth Z-up = -NED_z) for ground-effect physics
        strip_alt_m: Optional[NDArray[np.float64]] = None
        if self._n_strips > 0:
            r_cg_st = self._flat_centers - cg_body[None, :]
            strip_alt_m = -pos_ned[2] - (r_cg_st @ rot_ned_from_body[2, :])

        # Pass 1: single vectorized evaluation over all strips
        f_all, m_all, v2d_all, lift_all = self._eval_flat_strips(
            vel_body, omega_body, cg_body, w_strips_flat, wake_vel=None, strip_alt_m=strip_alt_m
        )

        # Aggregate active surface mean (V, CL) for wake scaling
        surf_vc: dict[str, tuple[float, float]] = {}
        surf_weights: dict[str, float] = {}
        active_slices: list[tuple[_StripBatch, int, int]] = []

        for b, s0, s1 in self._batch_slices:
            if b.component_id in detached:
                continue
            active_slices.append((b, s0, s1))
            v_m = float(np.mean(v2d_all[s0:s1]))
            q_m = 0.5 * AIR_DENSITY_KG_M3 * max(v_m * v_m, 1e-4)
            cl_m = float(np.sum(lift_all[s0:s1]) / max(q_m * b.total_area, 1e-6))

            prev_v, prev_cl = surf_vc.get(b.surface_name, (0.0, 0.0))
            prev_w = surf_weights.get(b.surface_name, 0.0)
            new_w = prev_w + b.total_area
            surf_vc[b.surface_name] = (
                (prev_v * prev_w + v_m * b.total_area) / new_w,
                (prev_cl * prev_w + cl_m * b.total_area) / new_w,
            )
            surf_weights[b.surface_name] = new_w

        # Pass 2: recompute only strips that receive non-zero wake from active source surfaces
        wake_idx_parts: list[NDArray[np.intp]] = []
        wake_vel_full = np.zeros((self._n_strips, 3), dtype=np.float64)
        for b, s0, s1 in active_slices:
            if not b.wake_from_surface:
                continue
            has_wake = False
            for src_name, w_mat in b.wake_from_surface.items():
                if src_name in surf_vc:
                    v_src, cl_src = surf_vc[src_name]
                    wake_vel_full[s0:s1] += (v_src * cl_src) * w_mat
                    has_wake = True
            if has_wake:
                wake_idx_parts.append(np.arange(s0, s1, dtype=np.intp))

        if wake_idx_parts:
            wake_idxs = np.concatenate(wake_idx_parts)
            f_w, m_w, _, _ = self._eval_flat_strips(
                vel_body,
                omega_body,
                cg_body,
                w_strips_flat,
                wake_vel=wake_vel_full,
                idx_mask=wake_idxs,
                strip_alt_m=strip_alt_m,
            )
            f_all[wake_idxs] = f_w
            m_all[wake_idxs] = m_w

        total_force = np.zeros(3, dtype=np.float64)
        total_moment = np.zeros(3, dtype=np.float64)
        strip_force_map: dict[tuple[str, str], tuple[NDArray[np.float64], NDArray[np.float64]]] = {}

        for b, s0, s1 in active_slices:
            f_slice = f_all[s0:s1]
            m_slice = m_all[s0:s1]
            total_force += f_slice.sum(axis=0)
            total_moment += m_slice.sum(axis=0)
            strip_force_map[(b.surface_name, b.side)] = (b.centers_b, f_slice)
            if self._coupling is not None:
                strip_moments[b.surface_name, b.side] = m_slice - _cross3_batch(b.centers_b - cg_body, f_slice)

        # Slender-body fuselage / boom drag and crossflow damping
        for bm_b, b0, b1 in self._boom_slices:
            if bm_b.component_id in detached:
                continue
            r_cg = bm_b.centers_b - cg_body[None, :]
            v_rel = vel_body[None, :] + _cross3_batch(omega_body[None, :], r_cg)
            if w_booms_flat is not None:
                v_rel = v_rel - w_booms_flat[b0:b1]

            v_ax = np.sum(v_rel * bm_b.axis[None, :], axis=1, keepdims=True) * bm_b.axis[None, :]
            v_cross = v_rel - v_ax
            v_mag = np.linalg.norm(v_rel, axis=1, keepdims=True)
            v_cross_mag = np.linalg.norm(v_cross, axis=1, keepdims=True)

            n_seg = len(bm_b.centers_b)
            f_axial = (
                -0.5
                * AIR_DENSITY_KG_M3
                * (0.015 * bm_b.axial_wetted_area + 0.18 * bm_b.frontal_area / n_seg)
                * v_mag
                * v_ax
            )
            f_cross = (
                -0.5
                * AIR_DENSITY_KG_M3
                * bm_b.cd_cross
                * bm_b.cross_area_seg
                * v_cross_mag
                * v_cross
            )
            f_boom = f_axial + f_cross
            if self._coupling is not None:
                other_forces[bm_b.component_id] = bm_b.centers_b, f_boom
            total_force += f_boom.sum(axis=0)
            total_moment += _cross3_batch(r_cg, f_boom).sum(axis=0)

        # Streamlined fuselage pods (Hoerner wetted-area friction drag + form factor + crossflow damping)
        for pod in getattr(self, "_pods", ()):
            if pod.component_id in detached:
                continue
            r_p = pod.centroid_m - cg_body
            v_p = vel_body + np.cross(omega_body, r_p)
            if has_wind:
                # Approximate local wind at pod with CG wind
                v_p = v_p - (vel_body - v_air_cg)
            v_mag = float(np.linalg.norm(v_p))
            if v_mag < 1e-5:
                continue
            v_ax = float(np.dot(v_p, pod.axis)) * pod.axis
            v_cr = v_p - v_ax
            v_cr_mag = float(np.linalg.norm(v_cr))
            re_p = max(1.0e4, v_mag * pod.length_m / AIR_KINEMATIC_VISCOSITY_M2_S)
            # Laminar/turbulent transition skin friction coefficient (Schlichting-Blasius blend)
            cf = 0.074 / (re_p ** 0.2)
            fineness = max(1.5, pod.length_m / max(pod.max_diameter_m, 1e-4))
            # Hoerner 3D body-of-revolution form factor
            ff = 1.0 + 1.5 / (fineness ** 1.5) + 7.0 / (fineness ** 3)
            f_p_ax = -0.5 * AIR_DENSITY_KG_M3 * (cf * ff * pod.wetted_area_m2) * v_mag * v_ax
            s_side = 0.25 * math.pi * pod.length_m * pod.max_diameter_m
            f_p_cr = -0.5 * AIR_DENSITY_KG_M3 * (0.45 * s_side) * v_cr_mag * v_cr
            f_pod = f_p_ax + f_p_cr
            if self._coupling is not None:
                other_forces[pod.component_id] = pod.centroid_m[None, :], f_pod[None, :]
            total_force += f_pod
            total_moment += np.cross(r_p, f_pod)

        airspeed = float(np.linalg.norm(v_air_cg))
        alpha_rad = float(math.atan2(v_air_cg[2], v_air_cg[0])) if airspeed > 1e-6 else 0.0
        beta_rad = (
            float(math.asin(max(-1.0, min(1.0, v_air_cg[1] / airspeed))))
            if airspeed > 1e-6
            else 0.0
        )

        # Total CL/CD in wind axes
        q_ref = 0.5 * AIR_DENSITY_KG_M3 * max(airspeed**2, 1e-6) * self.ref_area_m2
        ca, sa = math.cos(alpha_rad), math.sin(alpha_rad)
        if airspeed > 1e-6:
            e_wind_fwd = v_air_cg / airspeed
            drag_total = float(-np.dot(total_force, e_wind_fwd))
            lift_vec = np.array([sa, 0.0, -ca], dtype=np.float64)
            lift_total = float(np.dot(total_force, lift_vec))
        else:
            drag_total = 0.0
            lift_total = 0.0

        return AeroEvaluation(
            force_body=total_force,
            moment_body=total_moment,
            surface_strip_forces=strip_force_map,
            airspeed=airspeed,
            alpha_rad=alpha_rad,
            beta_rad=beta_rad,
            cl_total=lift_total / q_ref,
            cd_total=drag_total / q_ref,
            other_forces=other_forces,
            strip_moments=strip_moments,
        )

    def evaluate_uniform(
        self,
        airspeed_mps: float,
        alpha_deg: float,
        beta_deg: float = 0.0,
        cg_body: Optional[NDArray[np.float64]] = None,
    ) -> AeroCoefficients:
        """Evaluate nondimensional aerodynamic coefficients in steady uniform flow."""
        a = math.radians(alpha_deg)
        b = math.radians(beta_deg)
        u = airspeed_mps * math.cos(a) * math.cos(b)
        v = airspeed_mps * math.sin(b)
        w = airspeed_mps * math.sin(a) * math.cos(b)
        vel_body = np.array([u, v, w], dtype=np.float64)
        omega = np.zeros(3, dtype=np.float64)
        rot = np.eye(3, dtype=np.float64)
        pos_ned = np.array([0.0, 0.0, -10.0], dtype=np.float64)
        cg = self.cg_ref_m if cg_body is None else cg_body

        ev = self.evaluate_forces_and_moments(vel_body, omega, rot, pos_ned, cg)
        q_s = 0.5 * AIR_DENSITY_KG_M3 * max(airspeed_mps**2, 1e-6) * self.ref_area_m2
        cy = float(ev.force_body[1] / q_s)
        cl_roll = float(ev.moment_body[0] / (q_s * self.ref_span_m))
        cm_pitch = float(ev.moment_body[1] / (q_s * self.ref_mac_m))
        cn_yaw = float(ev.moment_body[2] / (q_s * self.ref_span_m))
        return AeroCoefficients(
            CL=ev.cl_total,
            CD=ev.cd_total,
            CY=cy,
            Cl=cl_roll,
            Cm=cm_pitch,
            Cn=cn_yaw,
        )

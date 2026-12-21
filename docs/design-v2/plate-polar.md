# The plate polar

The section polar of a `plate` surface: a flat or circular-arc cambered sheet of constant
thickness. It fills the same 361 by 8 tables of lift, drag and moment as an airfoil polar
(alpha -180 to 180 degrees in 1 degree steps, the same Reynolds grid), so the strip model
needs no special case beyond choosing which polar a strip uses. The code is in
`src/soarsim/airfoils.py` (`plate_polar`, `balla_vad_plate`). A polar is cached on the camber
rounded to 0.001 and the thickness over chord rounded to 0.005. A strip between two stations
blends the two station polars, as it does for airfoils. The NeuralFoil confidence check does not
apply to plates.

## Model

With alpha in degrees, h the camber in percent of chord, t the thickness over chord and Re the
Reynolds number:

1. **Attached branch, alpha 0 to 8 degrees.** Balla and Vad (2022), Eqs. 10 to 14 and Tables 3
   to 6: `C = BP(alpha, h) - S(alpha, h) (1e5 - Re_c)` with `Re_c = clip(Re, 4e4, 1.4e5)`, each of
   the four functions a quadratic in alpha and in h. This gives lift and drag. A test reproduces
   the evaluated table in the research notes.
2. **Thickness.** The drag of the attached branch is multiplied by `1 + 4 (t - 0.03)`, floored at
   0.9. Lift is unchanged.
3. **Below zero angle.** Lift continues linearly with the fit's slope at 2 degrees (a central
   difference) down to the lower stall angle `alpha_ls = alpha0 - 6`, where `alpha0` is the root of
   that line. Drag is `CD(0) + 0.0007 alpha^2`. A flat plate (h = 0) is instead the mirror of its
   positive side, so lift is exactly antisymmetric and drag symmetric, with stall at -8 degrees, and
   its lift at zero angle is set to zero (the fit has 0.007 there).
4. **Post-stall.** The Viterna-Corrigan model the airfoil polars use, anchored at (8 degrees, CL, CD)
   above and at `alpha_ls` below, with the same deep-stall plateau `CD_max = 1.32`. The attached
   values blend into it with a cosine ramp over 8 to 14 degrees above and `alpha_ls` to
   `alpha_ls - 6` below. The attached values are held constant beyond 8 degrees (and below
   `alpha_ls`) inside the ramp.
5. **Pitching moment** about the quarter chord, nose-down negative: `-pi * 0.6 * h/100` in the
   attached range (zero for a flat plate), blended into the post-stall `-0.25 CN`.

## Sources and what they measured

- Balla and Vad, "Measurement-based models for estimation of lift and drag coefficients for
  low-Reynolds-number cambered plates", AIAA Journal 60(12), 6620 to 6632, 2022. Cold-formed steel
  sheet plates with rounded edges, thickness 3 % of chord, measured cambers 0.4, 4.7 and 7.1 %,
  aspect ratio 1.5 in an open-jet tunnel, corrected to infinite span. **Measured range: camber 0 to
  8 %, alpha 0 to 8 degrees, Re 4e4 to 1.4e5, thickness 3 %.** The coefficients were transcribed from
  the open repository copy of the resubmitted manuscript and should be checked against the final
  version. The paper's figure legend appears inverted, the tables do not.
- Schmitz, "Aerodynamics of the Model Airplane, Part I" (1942), NASA translation NTRS 19700029685,
  used for cross-checks only: a 6 % cambered plate has lift 0.4 at zero angle (the polar gives 0.40 at
  Re 4e4, tested), lift maximum 1.06 and a flat plate separates at 5.5 to 6.5 degrees from zero lift.

## Assumptions outside the measured range

Nothing below has a source.

- The thickness drag factor (step 2). The data are for 3 % thick plates with rounded edges. Sharp
  edges are not distinguished.
- The pitching moment (step 5). No source gave extractable numbers. Thin-airfoil theory gives
  `-pi h/100`, and Schmitz's chart reads roughly 60 % of it.
- Lift and drag below zero angle, and the lower stall angle (step 3). Balla's quadratic fit is not
  monotone there and was not measured below zero. The 6 degrees is by analogy with Schmitz's flat plate.
- Everything above 8 degrees and below `alpha_ls`: the held attached values, the blend ranges and the
  Viterna post-stall model with `CD_max = 1.32`.
- Reynolds numbers outside 4e4 to 1.4e5 hold the end values. Schmitz found plate polars nearly
  independent of Reynolds number.
- Camber above 8 % and thickness over chord outside 0.01 to 0.10 are rejected by the schema.

## Drag: Balla against Schmitz

The two sources disagree on drag. At the same lift of about 0.7 to 0.8 and 6 % camber, Balla's fit
gives a section drag of roughly 0.06 to 0.1 where Schmitz measured 0.027 at lift 0.7, so **Balla's drag
is about twice Schmitz's**. Candidate causes are the open-jet correction at aspect ratio 1.5, the
roughness of steel sheet and the turbulence level, and it is not known which is closer to a foam
plate. **The benchmark uses Balla.** Plate gliders are therefore draggier than Schmitz's data suggest.

## KFm stepped sections are not offered

The only wind-tunnel study that could be opened (Lumsdaine, Johnson, Fletcher and Peach, NASA
CR-141282, 1974, Re 60,000 to 135,000) gives its data as scanned plots without tables and finds a
lift-to-drag ratio below a flat plate. The favourable claims found are from CFD. A stepped section is
therefore not a separate polar. The honest fallback, if wanted later, is a flat plate with reduced lift.

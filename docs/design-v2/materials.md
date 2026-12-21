# Design v2 materials and coverings

Generated from `src/soarsim/materials.py` by `soarsim.materials.materials_markdown()`. A test fails if this
file is out of date. Do not edit it by hand.

Every value is a fixed nominal value for that material. There is no build-to-build variation. Each value's
source ends in a status: `[read]` the value was read in the source, `[derived]` arithmetic on read values
(the source says what), `[assumption]` no source. The failure stress is the value named in the strength
basis column.

## Stock materials

| Name | Kind | Description | Density (kg/m3) | E (GPa) | Failure stress (MPa) and basis | Shear strength (MPa) |
| :--- | :--- | :--- | ---: | ---: | :--- | ---: |
| `balsa_light` | wood | light (contest) balsa, 80-120 kg/m3 class | 100 | 1.15 | 8.3, modulus of rupture, static bending | 0.72 |
| `balsa` | wood | medium balsa, 120-180 kg/m3 class | 150 | 1.93 | 15.1, modulus of rupture | 1 |
| `balsa_hard` | wood | hard balsa, 180-220 kg/m3 class | 200 | 2.51 | 21.6, modulus of rupture | 1.72 |
| `basswood` | wood | American basswood | 414 | 10.1 | 60, modulus of rupture | 6.8 |
| `spruce` | wood | Sitka spruce | 448 | 10.8 | 70, modulus of rupture | 7.9 |
| `bamboo` | wood | Moso bamboo culm material | 630 | 10.56 | 130, modulus of rupture | 11.8 |
| `carbon` | composite | pultruded carbon fibre tube | 1500 | 127 | 1370, flexural strength, datasheet minimum | 41.3 |
| `xps` | foam | extruded polystyrene foam (insulation board, Depron-type sheet) | 33 | 0.02 | 0.3, compressive strength | 0.25 |
| `foamboard` | foam | 5 mm paper-faced foamboard | 115 | 0.35 | 3.5, assumed (see source) | 0.8 |
| `pla` | plastic | PLA, printed flat; loads across printed layers are not modelled | 1240 | 2.3 | 51, tensile yield, printed flat | 29.4 |
| `lw_pla` | plastic | lightweight foaming PLA, printed X-Y; loads across printed layers are not modelled | 900 | 1.69 | 24.4, tensile strength, printed X-Y | 14.1 |

### `balsa_light`

light (contest) balsa, 80-120 kg/m3 class. Strength basis: modulus of rupture, static bending.

- **density**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 80-120 kg/m3; midpoint of the class bounds, the paper gives the bounds and not the class mean [derived]
- **elastic modulus**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 80-120 kg/m3; modulus of elasticity [read]
- **failure stress**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 80-120 kg/m3; modulus of rupture [read]
- **shear strength**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 80-120 kg/m3; shear parallel to grain [read]

### `balsa`

medium balsa, 120-180 kg/m3 class. Strength basis: modulus of rupture.

- **density**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 120-180 kg/m3; midpoint of the class bounds, the paper gives the bounds and not the class mean [derived]
- **elastic modulus**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 120-180 kg/m3; modulus of elasticity [read]
- **failure stress**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 120-180 kg/m3; modulus of rupture [read]
- **shear strength**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 120-180 kg/m3; shear parallel to grain [read]

### `balsa_hard`

hard balsa, 180-220 kg/m3 class. Strength basis: modulus of rupture.

- **density**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 180-220 kg/m3; midpoint of the class bounds, the paper gives the bounds and not the class mean [derived]
- **elastic modulus**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 180-220 kg/m3; modulus of elasticity [read]
- **failure stress**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 180-220 kg/m3; modulus of rupture [read]
- **shear strength**: Moncayo, Narvaez-Munoz, Villacis, Melo, "Caracterizacion de las propiedades mecanicas de la madera de balsa (Ochroma pyramidale) Ecuatoriana", Univ. de las Fuerzas Armadas ESPE, Table I, ASTM D143 small clear specimens at about 12% moisture, https://journal.espe.edu.ec/ojs/index.php/cienciaytecnologia/article/view/788/602, density class 180-220 kg/m3; shear parallel to grain [read]

### `basswood`

American basswood. Strength basis: modulus of rupture.

- **density**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, American basswood; specific gravity 0.37 x 1.12 for 12% moisture [derived]
- **elastic modulus**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, American basswood; modulus of elasticity [read]
- **failure stress**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, American basswood; modulus of rupture [read]
- **shear strength**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, American basswood; shear parallel to grain [read]

### `spruce`

Sitka spruce. Strength basis: modulus of rupture.

- **density**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, Sitka spruce; specific gravity 0.4 x 1.12 for 12% moisture [derived]
- **elastic modulus**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, Sitka spruce; modulus of elasticity [read]
- **failure stress**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, Sitka spruce; modulus of rupture [read]
- **shear strength**: USDA Forest Products Laboratory, Wood Handbook FPL-GTR-190 (2010), ch. 5, Table 5-3a, 12% moisture rows, https://research.fs.usda.gov/treesearch/37427, Sitka spruce; shear parallel to grain [read]

### `bamboo`

Moso bamboo culm material. Strength basis: modulus of rupture.

- **density**: Dixon and Gibson, "The structure and mechanics of Moso bamboo material", J. R. Soc. Interface 2014, Table 2 averages, https://pmc.ncbi.nlm.nih.gov/articles/PMC4233722; density [read]
- **elastic modulus**: Dixon and Gibson, "The structure and mechanics of Moso bamboo material", J. R. Soc. Interface 2014, Table 2 averages, https://pmc.ncbi.nlm.nih.gov/articles/PMC4233722; flexural modulus [read]
- **failure stress**: Dixon and Gibson, "The structure and mechanics of Moso bamboo material", J. R. Soc. Interface 2014, Table 2 averages, https://pmc.ncbi.nlm.nih.gov/articles/PMC4233722; modulus of rupture [read]
- **shear strength**: Deng et al. 2016, BioResources, shear parallel to grain of Moso culm segments 11.8-15.4 MPa, lower value used [read]

### `carbon`

pultruded carbon fibre tube. Strength basis: flexural strength, datasheet minimum.

- **density**: Tap Plastics, "Pultruded Carbon Rods & Tubes" datasheet (2013), minimum properties for tube, https://www.tapplastics.com/image/pdf/Pultruded_Carbon_Rods__Tubes.pdf; density 1.5 g/cm3 [read]
- **elastic modulus**: Tap Plastics, "Pultruded Carbon Rods & Tubes" datasheet (2013), minimum properties for tube, https://www.tapplastics.com/image/pdf/Pultruded_Carbon_Rods__Tubes.pdf; flexural modulus 127 GPa [read]
- **failure stress**: Tap Plastics, "Pultruded Carbon Rods & Tubes" datasheet (2013), minimum properties for tube, https://www.tapplastics.com/image/pdf/Pultruded_Carbon_Rods__Tubes.pdf; flexural strength 1.37 GPa [read]
- **shear strength**: Tap Plastics, "Pultruded Carbon Rods & Tubes" datasheet (2013), minimum properties for tube, https://www.tapplastics.com/image/pdf/Pultruded_Carbon_Rods__Tubes.pdf; ultimate shear strength 41.3 MPa [read]

### `xps`

extruded polystyrene foam (insulation board, Depron-type sheet). Strength basis: compressive strength.

- **density**: Easy Composites, "XPS Extruded Polystyrene Foam" (Ravatherm XPS) product page, https://easycomposites.co.uk/xps-extruded-polystyrene-foam; density 33 kg/m3 [read]
- **elastic modulus**: Easy Composites, "XPS Extruded Polystyrene Foam" (Ravatherm XPS) product page, https://easycomposites.co.uk/xps-extruded-polystyrene-foam; elastic modulus 20 MPa [read]
- **failure stress**: Easy Composites, "XPS Extruded Polystyrene Foam" (Ravatherm XPS) product page, https://easycomposites.co.uk/xps-extruded-polystyrene-foam; compressive strength 0.3 MPa [read]
- **shear strength**: Easy Composites, "XPS Extruded Polystyrene Foam" (Ravatherm XPS) product page, https://easycomposites.co.uk/xps-extruded-polystyrene-foam; shear strength 250 kPa [read]

### `foamboard`

5 mm paper-faced foamboard. Strength basis: assumed (see source).

- **density**: Benchmark v1 value, no measured source. The mass (575 g/m2 at 5 mm) is in the range of heavy craft boards (Elmer's 620 g/m2, Flite Test 'Comparing Foam Board'); stiffness and strength await a bend test. [assumption]
- **elastic modulus**: Benchmark v1 value, no measured source. The mass (575 g/m2 at 5 mm) is in the range of heavy craft boards (Elmer's 620 g/m2, Flite Test 'Comparing Foam Board'); stiffness and strength await a bend test. [assumption]
- **failure stress**: Benchmark v1 value, no measured source. The mass (575 g/m2 at 5 mm) is in the range of heavy craft boards (Elmer's 620 g/m2, Flite Test 'Comparing Foam Board'); stiffness and strength await a bend test. [assumption]
- **shear strength**: Benchmark v1 value, no measured source. The mass (575 g/m2 at 5 mm) is in the range of heavy craft boards (Elmer's 620 g/m2, Flite Test 'Comparing Foam Board'); stiffness and strength await a bend test. [assumption]

### `pla`

PLA, printed flat; loads across printed layers are not modelled. Strength basis: tensile yield, printed flat.

- **density**: Prusa Polymers, "Technical datasheet, Prusament PLA" v1.1 (2022), printed specimens, horizontal orientation; density 1.24 g/cm3, ISO 1183 [read]
- **elastic modulus**: Prusa Polymers, "Technical datasheet, Prusament PLA" v1.1 (2022), printed specimens, horizontal orientation; tensile modulus 2.3 GPa, ISO 527 [read]
- **failure stress**: Prusa Polymers, "Technical datasheet, Prusament PLA" v1.1 (2022), printed specimens, horizontal orientation; tensile yield strength 51 MPa, ISO 527 [read]
- **shear strength**: Prusa Polymers, "Technical datasheet, Prusament PLA" v1.1 (2022), printed specimens, horizontal orientation; tensile yield / sqrt(3), von Mises [derived]

### `lw_pla`

lightweight foaming PLA, printed X-Y; loads across printed layers are not modelled. Strength basis: tensile strength, printed X-Y.

- **density**: Polymaker, "PolyLite LW-PLA" technical data sheet v7.0 (2026), https://polymaker.com/wp-content/uploads/TDS_PolyLite_LW-PLA_v7.0_2026-04-09.pdf; density 0.9 g/cm3 [read]
- **elastic modulus**: Polymaker, "PolyLite LW-PLA" technical data sheet v7.0 (2026), https://polymaker.com/wp-content/uploads/TDS_PolyLite_LW-PLA_v7.0_2026-04-09.pdf; Young's modulus X-Y 1688.5 MPa [read]
- **failure stress**: Polymaker, "PolyLite LW-PLA" technical data sheet v7.0 (2026), https://polymaker.com/wp-content/uploads/TDS_PolyLite_LW-PLA_v7.0_2026-04-09.pdf; tensile strength X-Y 24.4 MPa [read]
- **shear strength**: Polymaker, "PolyLite LW-PLA" technical data sheet v7.0 (2026), https://polymaker.com/wp-content/uploads/TDS_PolyLite_LW-PLA_v7.0_2026-04-09.pdf; tensile strength / sqrt(3) [derived]

## Coverings

The areal density is per side, as applied. A `balsa_rib` surface carries one layer on each
side. Without a `covering` it uses `film_light`.

| Name | Description | g/m2 per side |
| :--- | :--- | ---: |
| `tissue` | Japanese tissue with two thinned coats of nitrate dope | 23.6 |
| `mylar_12` | 12 um Mylar film, no adhesive | 17 |
| `mylar_23` | 23 um Mylar film, no adhesive | 32.7 |
| `film_light` | 12 um iron-on polyester film with adhesive (ORALIGHT) | 36 |
| `film_standard` | 23 um iron-on polyester film with adhesive (ORACOVER) | 64 |
| `paper` | 80 g/m2 office paper | 80 |
| `card` | 160 g/m2 card | 160 |
| `packing_tape` | clear polypropylene packing tape | 40 |

- **`tissue`**: Esaki Japanese tissue 12.8 g/m2 (Hummingbird Model Products vendor page) plus two thinned coats of nitrate dope 10.8 g/m2 (Fat Lion covering-weight chart, 1.0 g/ft2) [derived]
- **`mylar_12`**: Mylar A datasheet (Mylar Specialty Films, 2024), 48 gauge yield 41,300 in2/lb; film only, no adhesive [derived]
- **`mylar_23`**: Mylar A datasheet (Mylar Specialty Films, 2024), 92 gauge yield 21,500 in2/lb; film only [derived]
- **`film_light`**: Lanitz-Prena, "Technical Data" (2017), ORALIGHT, 12 um iron-on polyester film with adhesive [read]
- **`film_standard`**: Lanitz-Prena, "Technical Data" (2017), ORACOVER 23 um, 64-109 g/m2 depending on colour, lightest value [read]
- **`paper`**: 80 g/m2 office paper, grammage by definition (ISO 536) [read]
- **`card`**: 160 g/m2 card, grammage by definition [read]
- **`packing_tape`**: tesa 4280 datasheet: 25 um polypropylene film, 42 um total; mass from assumed densities 910 kg/m3 film and 1000 kg/m3 adhesive [assumption]

## Left out

Materials the roadmap names that have no row, and why.

- **`lite_ply`**: No datasheet for 3 mm light plywood was found, and no shear strength.
- **`eps`**: Sources give bending and compressive strength (BEWI datasheet, ASTM D6817) but no shear strength, and the modulus only as a compliance minimum.
- **`epp`**: No elastic modulus in the 20-45 kg/m3 range used for models, and no shear strength.
- **`depron`**: No manufacturer datasheet could be opened. It is extruded polystyrene, so use `xps`.
- **`balsa above 220 kg/m3`**: Outside the tested density range of the source.

## Still assumptions

Values with no source yet: `foamboard` density, `foamboard` elastic modulus, `foamboard` failure stress, `foamboard` shear strength, `packing_tape` areal density.

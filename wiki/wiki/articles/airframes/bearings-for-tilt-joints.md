# Bearings for Tilt Joints

The options for a small servo-driven tilt pivot, rolling and plain, how much friction each brings, how friction becomes servo dead band, and where to get the parts. The bicopter runs its printed 12 mm shaft in two 6701ZZ ball bearings, glued on.

## Overview

A plain bearing (bushing) is a sleeve the shaft turns in by sliding. It has no rolling elements. It is simpler, lighter and cheaper than a pair of ball bearings, and can be a bore in a printed part. Its cost is friction. Ball bearings run at a friction coefficient μ of about 0.002–0.005. A plain bearing runs at 0.04–0.4, depending on the materials, lubricant, pressure and surface finish.

On a position-controlled tilt axis, friction matters for control, not efficiency. A hobby servo pushes in proportion to its angle error, so it stops short of its target by however far it must be off to beat the joint's friction torque. That band, the dead band, is an angle error the controller cannot correct. On the [bicopter](../builds/bicopter-airframe.md), each pod's tilt sets yaw and fore-aft thrust, so dead band appears directly as drift. This article collects the data for choosing the pivot's bearing (airframe/9, 2026-12-19), but applies to any small servo-driven pivot.

## Friction Becomes Dead Band

The friction torque on a shaft of radius r carrying radial loads N₁ and N₂ at its two seats is:

```
T_f = μ · r · (N₁ + N₂)
dead band ≈ θ_stall · T_f / T_stall
```

- μ: sliding friction coefficient between shaft and bushing
- r: shaft radius at the seat (m)
- N₁, N₂: radial loads on the two seats (N)
- T_stall: the servo's stall torque (N·m)
- θ_stall: the angle error at which the servo reaches stall torque (its proportional band; an estimate, `servo-band` in `CAD/bicopter/estimates.json`)

**The product μ·r decides it, not μ alone.** Making a bushing slipperier helps only in proportion. A larger shaft costs the same amount. On the bicopter, the seat loads come from the pod's thrust moment (about 52 + 60 N at full thrust) and barely change with the joint's layout ([bicopter-airframe](../builds/bicopter-airframe.md#tilt-servo)), so μ·r is the only lever.

| Pivot | μ | r (mm) | μ·r (mm) | Dead band at full thrust |
|-------|---|--------|----------|--------------------------|
| Steel axle, ball bearings (tilt-joint/7) | 0.003 | 2.0 | 0.006 | 0.13° in total (servo's own 0.12° + 0.01°) |
| Steel axle in dry printed ABS bushings (tilt-joint/6 trial) | 0.35 | 2.0 | 0.70 | 0.77–1.2° |
| Printed ABS shaft in greased ABS boss (airframe/9 shaft trial) | 0.12 | 6.05 | 0.73 | 1.34° in total |
| Same shaft in an iglide J sleeve, dry, best case | 0.06 | 6.0 | 0.36 | about 0.6° (scaled) |
| Same shaft in PTFE at its best | 0.05 | 6.0 | 0.30 | about 0.5° (scaled) |
| Steel pin, r 2.5 mm, in iglide or PTFE | 0.06–0.10 | 2.5 | 0.15–0.25 | about 0.25–0.4° (scaled) |

The scaled rows are proportional to the modelled 0.12 case and have not been flown.

**Flight evidence (airframe/9 trials, 2026-12-19, simulated).** The shaft design, at a 1.34° modelled dead band, diverged in 4 of 15 simulated flights. Each time it was a different flight, with pitch reaching 70–85°. Its settled hold error was 0.06–0.09 m against a 0.10 m limit. The steel-axle design, at 0.13°, flew 12 of 12 cleanly at 0.03–0.05 m. Three flights of the same shaft geometry at bearing-level friction were all clean. The dead band at which flights become reliable was not found: a sweep at 0.3°, 0.6° and 0.9° was proposed, and the choice of ball bearings made it unnecessary for this craft.

Without that sweep, treat about 0.5° as the most a plain pivot can afford. That figure is an estimate, conditional on the servo model.

## Rolling Bearings

Ball bearings keep μ near 0.002–0.005 whatever the shaft size, so they free the design from the μ·r trade. Each bicopter seat carries about 60 N at full thrust, so a bearing's static rating C₀r should be well above that. Hard landings and the gyroscopic moment add peaks.

| Bearing | Bore × OD × width (mm) | C₀r static / Cr dynamic (N) | Mass (g) | Notes |
|---------|------------------------|-----------------------------|----------|-------|
| F684ZZ, flanged (the design up to tilt-joint/7) | 4 × 9 × 4, flange 10.3 | about 225 / 640 (684A data) | about 1 | On the 4 mm steel axle; ratings from the unflanged 684A |
| MR84ZZ | 4 × 8 × 3 | 139 / 435 | 0.56 | Smaller; margin about 2× over 60 N |
| MR104ZZ | 4 × 10 × 3–4 | 270 / 710–780 | about 1.0 | More margin at the same bore |
| **6701ZZ, thin (the design since airframe/9)** | 12 × 18 × 4 | about 510 / 910 | about 3 | Takes a 12 mm shaft directly |
| 6801ZZ | 12 × 21 × 5 | 1040 / 1920–2110 | about 6 | Heavier; more than needed |
| igus xiros, glass balls, polymer races | 8 × 16 (BB-688): 36 / 38; 10 × 26 (BB-6000): 102 / 107 | 36–102 / 38–112 | light | Metal-free and grease-free; the 8 mm part is below the 60 N load and the 10 mm part is large. Friction not published in these sources |
| Ceramic hybrid (steel races, ceramic balls) | Same sizes as steel | Same | Slightly lighter | Gains are speed and heat, neither needed here |
| Needle bearings | — | High | — | Need a hardened steel shaft; no gain over a ball bearing at these loads |

**Friction costs rotor power, not only precision (airframe/9 trials, 2026-12-19, simulated, without the balloon at about 600 g).** The flights now tally each rotor's shaft power (drag torque times speed, plus spin-up work) over the hold phases. The steel axle on ball bearings used 119.3 W for both rotors, with the servos travelling 89°/s. The greased printed shaft (1.34° dead band) used 144.7 W, 21 % more, and even its flights that held position used 19 % more. Its servos travelled 308°/s: the controller limit-cycles across the dead band, and the rotors keep modulating thrust to hold attitude. The servos' own work against the friction, 0.15 W, is negligible; the cost is in the rotors. The printed shaft on 6701 bearings used 118.4 W at 582 g, with all criteria passing.

**A 6701 on the printed shaft combines both concepts.** A thin 12 × 18 × 4 mm bearing pressed into the bulkhead's boss lets the pod's printed arm turn on rolling elements. That gives μ·r of about 0.003 × 6 = 0.018 mm, a dead band near the servo's own 0.12°, with no axle, coupling or block. The bearing's 18 mm OD needs a boss about 23.6 mm across.

**Glue replaces the slip fit when the shaft prints on support (owner, 2026-12-26).** The shaft lies on its side in the pod's print, so its underside is rougher than the slip fit's clearance. The bearings are glued on instead; see [Printability](../builds/bicopter-airframe.md#printability).

**Without glue, a printed shaft takes a slip fit in a steel race, not a press fit (airframe/9).** Pressing a solid ABS shaft into a rigid steel bore puts a contact pressure of about p ≈ E·(δ/d)/(1 − ν) on it. With E ≈ 2 GPa and ν ≈ 0.35, that is about 26 MPa for 0.1 mm of interference on 12 mm. That is past what ABS holds for long without creeping, so the fit would relax and loosen. The usual rolling-bearing fit rule says a ring needs an interference fit only where the load turns relative to it. In a tilt pivot the load stands still relative to the bulkhead and the shaft only swings through about ±60°, so the inner ring may be loose. airframe/9 prints the shaft at 11.97 mm in the 12.00 mm bore, a 0.03 mm clearance.

Criterion J6 keeps it within 0–0.05 mm; with the glue, that clearance is the room for the bond. Radial play does not add tilt dead band, which comes from friction. Over the 13 mm bearing spacing, 0.03 mm of play allows only about 0.1° of wobble. The bearings' stand-ins in the joint check are bored to the bearing's real bore, not to the shaft, so an interference shows as overlap (J1). The ratings are from distributor listings; the 6701's static and dynamic ratings come from McMaster's 115 lb and 205 lb.

**Polymer ball bearings (xiros) do not suit a precise, loaded pivot.** Their strengths are being metal-free, non-magnetic, grease-free and corrosion-proof. Those matter for washdown, chemical or metal-free requirements, which the bicopter does not have: its rules already allow small steel parts. Against it: the 8 mm part's 36 N static rating is below the 60 N seat load, and the 10 mm part gives only about 1.7× margin, against 4–8× for steel. Polymer races also add play and creep under steady load, and play in the tilt pivot becomes yaw error. Friction is unpublished in the sources found. Choose one only if a metal-free requirement appears, such as a compass needing no steel near the pivot (not checked).

**Availability.** Every steel bearing above is a standard catalogue part, made by NSK, NTN, SKF and generic makers, and stocked by McMaster, Misumi, RS, Motion and hobby suppliers. Ratings vary by maker by about 10 %, so take the figures from the chosen brand. The xiros bearings come from igus and RS.

## Options

| Option | μ (dynamic) | Against | Form | Availability | Fit with the design rules |
|--------|-------------|---------|------|--------------|---------------------------|
| Printed ABS bore, greased | 0.1–0.2 (estimate; no ABS-on-ABS data found) | Printed ABS | Part of the print | Grease only | Allowed: grease is a consumable |
| Printed ABS bore, dry | 0.3–0.5 (estimate) | Printed ABS or steel | Part of the print | — | Allowed, but worst for dead band |
| iglide J sleeve or flanged bushing | 0.06–0.18 dry, 0.09 greased | Steel shaft | Pressed sleeve, sizes from 2 mm bore (e.g. JFM-1214-09, 12 mm bore, 14 mm OD, 9 mm long) | Stock at igus, RS, AutomationDirect | New bought part; non-conductive polymer |
| iglide G300 | 0.08–0.15 dry, 0.09 greased | Steel | As above | As above | As above |
| iglide F2 | 0.16–0.22 dry, about 0.1 greased | Steel | As above (conductive grade) | As above | Conductive: avoid |
| Plain PTFE sleeve or tube | 0.04–0.10 at moderate pressure; up to 0.4 at 0.1 MPa | Steel | Tube by the metre, rod, sheet | Common; printer Bowden tube is too small (2 × 4 mm) | New material; soft, creeps under load |
| igus tribo-filament (iglide I150, I180) | 0.17 for I180 | Steel | Printed like any filament | igus, by the spool | New filament; the bushing becomes a separate printed insert |
| Sintered bronze (SAE 841, Oilite) | about 0.1 running, oil-impregnated; higher from rest | Steel | Sleeve, e.g. 12 mm bore × 16 mm OD × 12 mm long (AAM1216-12B) | Hardware suppliers, packs of 10 | Metal: conducts, and goes against the non-conductive structure rule |

**Every bought-bushing figure is measured against a steel shaft.** None of the sources gives friction for a bushing on a printed plastic shaft. A printed shaft is rougher than ground steel, and two plastics in contact tend to adhere, which raises friction and stick-slip. So putting an iglide sleeve round the airframe/9 printed shaft does not reliably earn its datasheet figure. The data applies cleanly only when the shaft is steel.

**Static against dynamic friction.** A tilt servo makes small reversing corrections and starts from rest each time, so the static coefficient governs. Stick-slip comes from a large gap between static and dynamic friction, and from surfaces that adhere (igus; MatWeb). PTFE and PTFE-filled polymers have a low static-to-dynamic gap, which is why they are used for stop-start motion. Oil-impregnated bronze starts from rest well above its running figure.

**Pressure and finish.** PTFE's friction rises at low contact pressure: 0.4 at 0.1 MPa against 0.04–0.10 at typical loads. The shaft design's bushing runs at about 1.2 MPa, inside the low range. Very smooth shafts raise friction and can cause stick-slip. igus recommends about 0.5 µm (20 µin) rms for iglide F. Machine Design suggests 0.4–0.8 µm Ra (16–32 µin), at the smooth end where stick-slip is a risk.

**Printed polymers.** Studies of fused-filament PLA, ABS and PETG mostly test against steel. Friction is largely unaffected by print orientation, but wear is not. The literature disagrees on whether PLA or ABS wears better. PETG tends to lower friction than PLA. No self-mated ABS figure was found, so the 0.12 used for greased ABS on ABS (`pivot-friction-shaft`) rests on general grease data and needs a wide range.

## What This Means for a Choice

1. **Ball bearings** remain the only option known to keep the dead band near the servo's own 0.12°. A thin 6701 bearing lets the printed shaft keep that. **This is what the bicopter uses:** airframe/9 flew it with a 0.03° pivot dead band and every criterion passing.
2. **A large printed shaft in any plain bushing** reaches about 0.5° at best, because its 6 mm radius multiplies whatever μ the bushing has. It is attractive only if flights show 0.5–0.6° is acceptable.
3. **A thin steel pin in a polymer bushing** is the plain-bearing option with the most margin, about 0.25–0.4°. It keeps the shaft concept's low part count (pin, two sleeves, horn) but brings back a steel pin.
4. **Bronze** is ruled out by the non-conductive structure rule unless the owner allows a small metal sleeve, as the rule already allows steel axles.

## Related Concepts

- [Bicopter Airframe](../builds/bicopter-airframe.md): the tilt servo, the plain-bushing trial of tilt-joint/6, and the shaft trial of airframe/9
- [Bicopter Design](bicopter-design.md): servo selection and gyroscopic joint loads
- [Design Iteration Store](../cad-tooling/design-iteration-store.md): how the trials were run

## Sources

- [igus, iglide J material data (PDF, AutomationDirect)](https://cdn.automationdirect.com/static/manuals/igus/iglide-j.pdf) — 2026-12-19
- [igus, iglide G300 material data (PDF)](https://cdn.automationdirect.com/static/manuals/igus/iglide-g300.pdf) — 2026-12-19
- [igus, coefficients of friction of iglide bushings](https://www.igus.com/info/plain-bearings-iglide-plastic-bushings-coefficients-of-friction-ca) — 2026-12-19
- [igus, plain-bearing wiki: friction coefficients](https://www.igus.eu/plain-bearing/wiki/friction-coefficients) — 2026-12-19
- [igus, shaft materials for plain bearings](https://igus.ca/info/plain-bearings-shaft-material-ca) — 2026-12-19
- [igus, iglide J flanged bearing JFM product page](https://igus.com/product/66) — 2026-12-19
- [RS, igus JFM-1214-09 12 mm bore plain bearing](https://uk.rs-online.com/web/p/plain-bearings/2724839) (dead link, 2026-12-23) — 2026-12-19
- [igus, tribo-filament for 3D printing](https://igus.com/3d-print-material/3d-druck-filament) — 2026-12-19
- [igus, iglidur i180 filament datasheet (RS)](https://docs.rs-online.com/a022/A700000015790034.pdf) — 2026-12-19
- [Friction (Springer), PTFE friction at low contact pressure](https://link.springer.com/content/pdf/10.1007/s40544-018-0224-8.pdf) — 2026-12-19
- [MatWeb, coefficient of friction reference](https://matweb.com/reference/coefficient-of-friction.aspx) — 2026-12-19
- [Machine Design, journal bearing stiction](https://www.machinedesign.com/technologies/journal-bearing-stiction) — 2026-12-19
- [Tribology Online, friction and wear of FFF PLA and ABS](https://www.jstage.jst.go.jp/article/trol/18/6/18_302/_article) — 2026-12-19
- [Tribology in Industry, static and kinetic friction of 3D-printed polymers](https://doaj.org/article/242cfe33f6014915803c9abbaa7f40c7) — 2026-12-19
- [Polymers (MDPI), tribology of printed polymers](https://www.mdpi.com/2073-4360/17/15/2159) — 2026-12-19
- [Applied Sciences, PETG coated with igus tribo-filament](https://doaj.org/article/955282e11b1344eea1b83f4fa5bcdab3) — 2026-12-19
- [NSK, MR84ZZ data](https://www.oss.nsk.com/mr84zzmc5-apn.html) — 2026-12-19
- [NSK, MR104B data](https://www.oss.nsk.com/mr104bmc3-apn.html) — 2026-12-19
- [Misumi, small-diameter bearings](https://my.misumi-ec.com/vona2/detail/221000531116/) — 2026-12-19
- [NSK, 6801ZZ series](https://www.oss.nsk.com/6801zz-dgbb-sr.html) — 2026-12-19
- [McMaster-Carr, 6701 bearings](https://www.mcmaster.com/products/bearings/bearing-trade-number~6701/) — 2026-12-19
- [igus, xiros polymer ball bearings](https://www.igus.com/xiros) — 2026-12-19
- [RS, igus BB-688-A500-70-GL](https://uk.rs-online.com/web/p/ball-bearings/2724479) (dead link, 2026-12-23) — 2026-12-19
- [RS, igus BB-6000-A500-70-GL](https://uk.rs-online.com/web/p/ball-bearings/2724323) (dead link, 2026-12-23) — 2026-12-19
- [Motion, 12 mm SAE 841 bronze sleeve bearing](https://www.motion.com/products/sku/04391667) — 2026-12-19
- [Zoro, Oilite AAM1216-12B 12 mm bore](https://zoro.com/oilite-sleeve-bearing-bronze-12-mm-bore-pk10-aam1216-12b/i/G503672763) — 2026-12-19
- Store iterations `bicopter/airframe/9` and `bicopter/tilt-pod/11` (local database, not in git) — 2026-12-26

<!-- linted: 2026-12-27 -->

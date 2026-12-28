# Changelog

## 2026-12-27 — A requirements document for each craft

- `cad-tooling/design-iteration-store.md`: new section on why requirements moved from `PLAN.md` into `requirements.json`, and what the move showed.
- `builds/bicopter-airframe.md`, `builds/bicopter-balloon-flight.md`: the owner's review: flight up to about 3 m, no required rotor span.
- `builds/bicopter-balloon-flight.md`: the ±40° tilt limit below 2 m tested against ±60° with the present landing controller; it helped only a craft that is moving, and the owner dropped it: such cases are now flight control requirements (R25).

## 2026-12-27 — `plan.json` is now `workflow.json`

- `cad-tooling/design-iteration-store.md`: why the file was renamed, and what happens to older iterations. The other store articles say "workflow" where they meant this file.

## 2026-12-27 — Lint after airframe/15

Read in full: the duct arm, airframe, frame, balloon flight, bearings, CFD, meshing, store, assemblies and lessons articles. Every article: links, orphans, structure and, for the first time, links to headings.

- `builds/duct-arm-studies.md`: new, split from `builds/duct-arm.md`, which had passed 6,000 words. The studies, 2D runs and first 3D arms are there; the arm in use, its wires and its effect on the jet stay.
- `builds/duct-arm.md`: the parts under the rotor take 0.028 of its thrust, not 0.033; the room between rim and blades no longer describes the old shaft height.
- `builds/bicopter-airframe.md`: the reach is 11.5 mm, not "about 30"; clearance, tip gap, mass and airflow figures of older craft are marked as such.
- `builds/bicopter-frame.md`: leads the pod and joint section with the present ABS figures; the wire feet are no longer bounded by the downwash.
- `builds/bicopter-balloon-flight.md`, `airframes/bearings-for-tilt-joints.md`: the tilt stops are gone.
- `cad-tooling/cfd-tooling.md`: the moving blade section was chosen, not "being evaluated"; the swirl solve is not a standard step.
- `cad-tooling/craft-assemblies.md`, `design-iteration-store.md`, `part-development-lessons.md`: finished "next" steps marked done. The printing check still lists a joint block that the craft no longer has.
- `glossary/glossary.md`: five links to headings that did not exist.
- Dead links: a working RotorPy address; working ArduPilot pages beside two dead ones.

Not covered: the general ArduPilot, Navio2, GNSS and propulsion articles were not read again, nor were `iteration-runs.md` and `iteration-web-view.md`, which were only searched for unfinished items.

## 2026-12-27 — Motor wires down through the tilt shaft

- `builds/duct-arm.md`: new section on the slot through the shaft, the shaft raised level with the rim, why it does not raise the pod's stress, why the wires must not be tied at the ESC's near edge, and how their loop was worked out. The route over the shaft is marked as replaced.
- `builds/bicopter-airframe.md`: the stop's tab and collar are removed, not only dropped as a requirement.
- `builds/bicopter-airframe.md`: the pod prints on its rim, lip up (owner).
- `builds/bicopter-airframe.md`: the current state is airframe/15, with its figures.
- `builds/duct-arm.md`: airflow with the raised shaft; swirl closed by the owner; corrected the bend of wires 4 mm shorter (4.7 mm, not about 3).
- `builds/duct-arm.md`: what the tie under the ESC is for, and that it is not drawn yet; the older arm's open question on slack is marked as answered.
- `cad-tooling/design-iteration-store.md`: why an open report jumped while a run wrote to it, and the fix.
- `cad-tooling/meshing.md`: a cylinder that nearly touches a plane; an end that just misses a leaning wall.

## 2026-12-27 — The arm inside the duct

- `builds/duct-arm.md`: leads with the 5.4 × 19 mm arm of tilt-pod/12, nothing below the rim; the size comparison, the wires over the shaft, where a shallow arm bends, the smaller jet lean, and wire heat by hand. Corrected: "26 mm is about as shallow as the wires allow" holds only for wires that leave below the shaft.
- `builds/bicopter-airframe.md`: the current state is airframe/14, with its figures.
- `builds/bicopter-airframe.md`: the tilt stops are dropped as a requirement; why their tab prints badly, and what the printing check does not see.
- `cad-tooling/meshing.md`: a fifth near-touching face, and how to find the place from the mesh.
- `cad-tooling/craft-assemblies.md`: joined bodies in an assembly's script.

## 2026-12-27 — Lint: 24 articles, 22 of them never linted

Read in full and stamped; structure, links and orphans checked by `scripts/wiki_check.py`. Statements that later work had overturned:

- `builds/duct-arm.md`: led with the 32 mm arm and three bores. It now leads with the 26 mm arm and single channel of airframe/13, and has the 26 mm arm's result behind moving blades.
- `builds/bicopter-airframe.md`: the current state is airframe/13 (609.3 g, limit 610 g), not airframe/12; the ESCs are on the bulkheads.
- `airframes/bearings-for-tilt-joints.md`: the 6701ZZ is the design, not a candidate; the F684ZZ is history. `airframes/bicopter-design.md`: says that this craft has no axle or coupling.
- `cad-tooling/fem-solvers.md`, `meshing.md`, `agent-design-loop.md`, `agentic-cad-landscape.md`, `fabrication-tooling.md`: said that FEM, SolidCraft's STEP output and material data were unused or untested. All three are in use.
- `flight-simulation/`: said that no step had been run and that the geometry comes from build123d. The bicopter flies in SITL through a JSON physics model built from SolidCraft parts; the build123d and Gazebo route is marked as not run.
- `builds/droneship-test-bench.md`: the ESC's model was recorded already. `builds/shroud-simulation.md`: points to the later 3D and moving-blade work.
- Two more dead links marked.

Not covered: articles stamped before today were not read again, apart from the duct arm and the airframe, and survey figures (versions, stars, prices) from November were not checked against their sources.

## 2026-12-26 — Ovonic battery and ESC clips in the CAD

- `builds/bicopter-airframe.md`: both parts now drawn; why the clip's bar bends within the print's layers.
- `builds/bicopter-airframe.md`, Printability: the slim-arm pod prints lip down; the tilt shaft's bearing seats lie on support, so the shaft wants to be a separate piece.
- `builds/duct-arm.md`: collisions are not designed for (owner's decision).
- `cad-tooling/design-iteration-store.md`: kept results that the report check calls out of date.
- `builds/bicopter-airframe.md`: airframe/13's results; the bearings are glued to the printed shaft.

## 2026-12-25 — The arm made shallower

- `builds/duct-arm.md`: 26 mm deep with a wider root: weight, strength, airflow, and the weak neck that a sideways knock finds; the loss split between spokes and seat.
- `builds/duct-arm.md`: the deep arm leans the jet towards the craft (seen by the owner); harmless in level hover, and what the single-pod solve and the downwash check miss.
- `flight-controller-hardware/navio2/barometer.md`: the bicopter's barometer sits in slow air in hover and needs no cover for it.

## 2026-12-23 — Lint: two overgrown articles split by topic

- `builds/duct-arm.md`, `cad-tooling/cfd-tooling.md`: the arm's air in 3D: it loses less than the beam but adds no thrust, against the 2D slices; a disk with swirl, and the mistakes made with it.
- `builds/duct-arm.md`: the arm drawn in 3D: mass, strength, natural frequencies and the wires' way out; the hand estimate of its frequency corrected.
- `builds/duct-arm.md`: curved sections tried behind the blades; none beats the untilted symmetric arm. `cad-tooling/cfd-tooling.md`: cleaning up saves while the solver runs.
- `builds/duct-arm.md`: corrected: the flow over the slim arm behind the blades is partly separated, not attached (`sim/backflow.py`).
- `builds/duct-arm.md`: opens with the leading shape and what overturned each earlier estimate; corrected two early claims (a tilt is needed; the 14° arm leads). `cad-tooling/cfd-tooling.md`: a streamlined arm behind moving blades, with the method's traps, cost and disk use.
- `builds/duct-arm.md`: the 6.5 × 32 mm arm without tilt, the best at both slices. `cad-tooling/iteration-web-view.md`: trials that carry their own write-up.
- `cad-tooling/design-iteration-store.md` had grown to 15,000 words in date order, a third of it below its Sources. It keeps the process and working rules; the rest moved unchanged to `part-development-lessons.md`, `iteration-web-view.md`, `iteration-runs.md` and `craft-assemblies.md`.
- `builds/bicopter-airframe.md` split the same way: `bicopter-balloon-flight.md` and `bicopter-frame.md`. It now opens with the craft's current state (airframe/12); it had given airframe/8's 599.8 g as the present mass.
- Corrected: the bulkhead's landing margin with the estimates worse (0.8 MPa, not 3.5); the two figures for what the pod's parts cost the jet, 0.15 N net and 0.28 N push, explained; the shedding runs' 17 m/s was too slow.
- `cad-tooling/cfd-tooling.md`: passing blades over a strut; a suspected lock-in refuted by changing the rotor speed.
- `cad-tooling/cfd-tooling.md`: options for modelling the blades better; the first runs with blade sections on a moving mesh, one with the D4-5's measured blade width.
- `builds/droneship-test-bench.md`: the D4-5's blade width measured from a photo. `builds/bicopter-airframe.md`: the owner's choice of battery and ESCs, checked against the motor and against what the design assumes.
- `builds/duct-arm.md`, `cad-tooling/cfd-tooling.md`: measured separation on a NACA 0025 at low speed contradicts the computed table behind the arm's shortlist; first check of `sim/section.py`.
- `builds/duct-arm.md`: four more studies, on passing wakes, trip strips, vanes behind a propeller and a thin symmetric section.
- `builds/duct-arm.md`: the 7 × 26 mm section solved in 2D in three kinds of air replaces the first drag estimates.
- `builds/duct-arm.md`: the motor's wires go through bores in the arm (owner's decision), and what that costs.
- `cad-tooling/iteration-runs.md`: why the Jobs page has peaks for memory and disk.
- `builds/duct-arm.md`: thinner sections compared, and three arms behind moving blades; the arm should be tilted a little less than the swirl.
- `builds/duct-arm.md`: tilt compared at two slices behind moving blades; a shallow tilt adds thrust at both, so the arm needs no twist.
- `builds/duct-arm.md`, `builds/bicopter-airframe.md`: the ESCs go on the bulkheads (owner's decision), and what the wires need at the tilt joint.
- New: `builds/duct-arm.md`, the estimates and shortlist for the arm across the duct.
- `scripts/wiki_check.py structure`: section order, text after Sources, repeated headings, articles over 6,000 words, long paragraphs. Ten dead links marked.

## 2026-12-21 — Bought parts listed, and a corner that depends on the mesh

- 2026-12-23 cfd-tooling: 2D vortex shedding with pimpleFoam: benchmark, pitfalls and cost (tilt-pod/9).
- 2026-12-23 bicopter-airframe: airframe/12 all pass, mass 586.9 g; a leg's root passes its limit first, at ~0.9 m/s, then the enclosure at ~1.1.
- 2026-12-23 design-iteration-store: an assembly's copied fault list goes stale; rebuilt from the parts' plans.
- 2026-12-22 bicopter-airframe: enclosure lightened to 11.8 g within its 12 g budget (tray/8); boss longer than its insert.
- 2026-12-22 design-iteration-store: newer-sibling warning skips a sibling built against this one; flow3d full domain for asymmetric bodies (pod CFD).
- 2026-12-22 design-iteration-store: jobs page shows cores only for core-holding jobs, measured memory, and a plans meter with its meaning; steps meter removed.
- 2026-12-22 design-iteration-store: categorised warnings, server-kept status, labelled badges; craft page 0.04 s cold.
- 2026-12-22 design-iteration-store: shelves of iterations on the craft page; null results skipped in history.
- 2026-12-22 design-iteration-store: assemblies opened first; parts made for them (made_for, child-open pins, attach).
- 2026-12-22 design-iteration-store: step cache kept workspace paths per iteration and so missed faults; paths now {iter}. Approval below the tree. A null check value is no result.
- `cad-tooling/design-iteration-store.md`: why pages were slow, the audit kept between views, and each of its parts computed once.
- `cad-tooling/design-iteration-store.md`: navigating the web view: where a report sits, a contents list, a page per craft, and why the catalogue tab waits.
- CLAUDE.md made project-neutral; the bicopter's decisions to keep moved to `CAD/bicopter/PLAN.md`, so each craft carries its own.
- `cad-tooling/design-iteration-store.md`: shared items in `CAD/common/library.py`, taken by each craft with `use()`; why estimates stay per project.
- `cad-tooling/design-iteration-store.md`: the step cache finds every project's `params.py` by name, first step toward several craft.
- `cad-tooling/design-iteration-store.md`: one catalogue of physical items and software (components.py) checked against the CAD bodies and git; the stale "joint block" print it found.
- 2026-12-21 design-iteration-store: the step cache holds steps to the parameter values they read; FEM unit-load solutions kept; record-keeping modules leave the cache current
- `cad-tooling/design-iteration-store.md`: open items read as questions and answers; the part page's completion pill; runs are out of date only by files their steps read; the airflow figure drawn from the mesh's walls.
- `cad-tooling/design-iteration-store.md`: a complete report is codified: every named view required, view patterns for the flight animations, required author blocks, face views and an OpenFOAM airflow figure in place of the keep-out pictures.
- `builds/bicopter-airframe.md`: battery, position sensor, wiring and capacitors by named parts (airframe/10); the enclosure's screw bosses, and why airframe/9's margin there was mesh scatter; the burst landing that fails when four joint-play estimates are at their worst together (flight-control/2).
- `builds/bicopter-airframe.md`: the landing case relaxed to 0.6 m/s down and 0.45 m/s sideways by the owner, why, and what it freed (airframe/11).
- `builds/bicopter-airframe.md`: airframe/11's result (all pass, landing now fails first at about 1.7 m/s, mass the only open doubt) and why sideways faults cannot test the welds.
- `cad-tooling/design-iteration-store.md`: stale masses from `try --only`, plain numbers for ranges, and checking near-limit passes on a second mesh.

## 2026-12-21 — A paused physics program spoiled flights

- `flight-controller-software/ardupilot/sitl.md`: new section on answering each JSON frame once; a second answer leaves every sensor reading a step late.
- `cad-tooling/design-iteration-store.md`: how that refuted flight-control/1, scoring a flight's margin by its wobble, and leaving `jobs.py` out of recorded inputs.
- `cad-tooling/design-iteration-store.md`: four faults of the range and block tools found and fixed: repeated corner steps, a group's joint effect hidden, criteria no range reached, and blocks that broke their page. Editing `params.py` during a direct run voids it (flight-control/2).
- `flight-controller-software/ardupilot/pid-tuning.md`: half the yaw gain lets one tune fly all 14 corners of the actuator estimates (flight-control/2). Corrected: lower *roll* gains do not fix slow rotors, but a lower yaw gain does, and the 0.3 called stock is SITL's, not the firmware's 0.18.

## 2026-12-20 — One scheduler for the machine's heavy work

- `cad-tooling/design-iteration-store.md`: the store server now schedules every CPU-heavy command (SITL lanes first, then solves and CAD, then batch cases) in one queue, each job in a systemd scope that dies with the server. Found on the way: Linux keeps children alive when their parent dies, and the death signal follows the forking thread; leases held for a whole pool block real-time lanes; a lane was first counted as 1.5 cores (corrected below).
- `cad-tooling/design-iteration-store.md`: plans and steps are scheduler jobs too. Steps take a pool of their own, never cores, since a step waiting on its own solves must not hold the cores they need. The server runs the `tool` process rather than plan code in its threads, so code edits apply without a restart.
- `cad-tooling/design-iteration-store.md`: a jobs view (`/jobs`, `tool jobs`, `tool cancel`). Each job's parent comes from the cgroup scope its owner runs in, so plans, steps and solves show as a tree without callers naming their parent.
- `design-iteration-store.md`: measured on flight-control/1, the chain took 119 min against 49 before; same verdict and no fault missed. The comparison did not control the cache. Timed alone, a cap of 12 with 0.5 core a SITL lane nearly halves a heavy mix against 7 and 1.5, with the flights unharmed; a lane uses about 0.5 core, not 1.5. Both are now the defaults (cap: three quarters of the logical CPUs).

## 2026-12-20 — The tune is a design value

- `flight-controller-software/ardupilot/pid-tuning.md`: new section, Rotor Lag and the D Window. Slow rotors need more roll D, not lower gains; the window that flies at both 0.02 and 0.08 s is narrow (0.008–0.009 here), and rotor power exposes D that is too high before position does (flight-control/1).
- `cad-tooling/design-iteration-store.md`: four more traps found while running flight-control/1. Two flight runs in one plan emptied each other's logs. A plan step that repeats a project step runs at the plan's position. Balloon flights beside SITL starved it into false failures (now niced). `ranges --full --only` still runs one end.
- `cad-tooling/design-iteration-store.md`: one CPU budget: every CPU-bound process (solves, SITL lanes, balloon workers) takes one of physical cores − 1 slots, 7 here; nested pools had run about 190 workers on 8 cores.
- `airframes/bicopter-design.md`: the landing controller puts each rotor's thrust along where its pod is reckoned to point, which stops a slow servo from pitching the craft over at a burst.
- `cad-tooling/design-iteration-store.md`: the flight controllers' gains moved into `params.py` (`TUNE_AP`, `TUNE_HOLD`, `TUNE_LAND`), so trials, faults and ranges vary them like dimensions. Stock values written out fly as before. Parallel SITL runs could take the same ports and lose flights, which may have faked earlier fault catches; instances are now locked per process. Holding under the balloon draws about 17 W of rotor shaft power, against 122 W in the SITL flights without a balloon.

## 2026-12-20 — airframe/9: the shaft on 6701 bearings; a machine-wide solve budget

- `builds/bicopter-airframe.md`: airframe/9's printed shaft on two 6701 bearings at 11.5 mm reach passes every criterion. It is lighter and stiffer than the axle and draws the same rotor power. The legs widen to 11 mm for root bending (G6, 37.7 → 14.5 MPa, +12 g). Mass, landing friction and flight tuning remain thin margins.
- `airframes/bearings-for-tilt-joints.md`: a printed shaft takes a slip fit in a steel race, since the load stands still on the inner ring and a press fit creeps (about 26 MPa per 0.1 mm).
- `cad-tooling/meshing.md`: near-coincident faces in SolidCraft Booleans break Gmsh; four cases, and the rule that fixes them.
- `cad-tooling/design-iteration-store.md`: nested parallelism (faults × steps × solves) ran the machine out of memory and froze it twice; heavy solves and real-time SITL lanes now share machine-wide slots, and CalculiX runs niced.

## 2026-12-19 — Friction costs rotor power; parallel FEM solves

- `airframes/bearings-for-tilt-joints.md`: simulated flights tally rotor power. The greased printed shaft's 1.34° dead band costs 21 % more rotor power than ball bearings, through a limit cycle (servos travel 3.5× as far). The printed shaft on 6701 bearings matches the axle.
- `cad-tooling/design-iteration-store.md`: ccx threads gain about 10 %; running a step's solves side by side gains 25 %. Plan steps run side by side by the step cache's records (a full trial 567 s → 258 s); import-path folder listings must count only their direct children. `FIGURES` keeps drawing-only changes from making results out of date; keep-out figures; trial pages lead with their question and what changed.

## 2026-12-19 — Bearings for tilt joints

- New `airframes/bearings-for-tilt-joints.md`: rolling bearings (MR84, MR104, F684, 6701, 6801, igus xiros glass-ball, ceramic hybrid, needle) with ratings, masses and suppliers; a thin 6701 lets the printed 12 mm shaft run on ball bearings. Also: dead band scales with μ·r, so a 12 mm printed shaft cannot get much below 0.5° in any plain bushing. Includes friction data for iglide J, G300 and F2, PTFE, igus tribo-filament, SAE 841 bronze and printed polymers, and where to get each. The bought-bushing data is all against steel shafts. The airframe/9 shaft trial at 1.34° diverged in 4 of 15 simulated flights; the axle at 0.13° flew 12 of 12 cleanly.
- `builds/bicopter-airframe.md`: links the new article from the plain-bushing paragraph.

## 2026-12-19 — Trial pages; a shorter reach

- `cad-tooling/design-iteration-store.md`: trials have their own web pages with their figures; exploded, labelled views; faults go stale when the design moves; flight results vary by about ±0.005 m run to run.
- `builds/bicopter-airframe.md`: moving the servo inboard shortens the reach by 10 mm with the same parts; bearing loads do not fall with the reach; the owner rules the wire feet's drag negligible.

## 2026-12-18 — Rotor span: layout on one datum

- `builds/bicopter-airframe.md`: Rotor Span section. The owner's span is the bulkhead-to-duct reach (a first body-narrowing trial misread it); R10 against the downwash; whole-craft 3D CFD shows the body takes no downwash load with pods level, and the pod's own parts cost about 4 % of thrust.
- `cad-tooling/design-iteration-store.md`: `--only` can leave a trial measuring stale geometry.

## 2026-12-18 — Trial and range fixes

- `cad-tooling/design-iteration-store.md`: trials take a snapshot first; estimates outside a plan are no longer counted as untested; stopped steps print their error; parallel fault stops not reproduced.

## 2026-12-18 — Simpler tilt joint (tilt-joint/6)

- `builds/bicopter-airframe.md`: Tilt Servo: fasteners were most of the joint's parts; two servo screws and thread-forming screws into the block cut it from 18 parts to 12; plain bushings lose to their friction's dead band.
- `cad-tooling/design-iteration-store.md`: trials made before a snapshot name no changes; judge effects with the criteria's own flights.

## 2026-12-18 — Measures in trials; joint free play in the flight model

- `cad-tooling/design-iteration-store.md`: trials compared only criteria; criteria now carry measures, compared and not judged, and parts report part and step counts.
- `builds/bicopter-airframe.md`: Tilt Servo: free play and dead band in the joint, large with ideal sensors and modest with the modelled ones (corrected the same day by tilt-joint/6's trials).

## 2026-12-18 — Printability check

- `builds/bicopter-airframe.md`: new Printability section, airframe/8's parts measured on a 220 mm bed: all fit and are one solid, four of five structural parts need support, and the design changes that would avoid it.
- `cad-tooling/design-iteration-store.md`: printability had been assumed; `report/printable.py` and `CAD/bicopter/prints.py` now measure it, and two lessons on measuring meshes.

## 2026-12-18 — Flight animations drawn from the evidence's logs

- `cad-tooling/design-iteration-store.md`: `balloon_flights.py` keeps the logs the plan names and `animate.py` draws them instead of flying again; the general drawing is `report/flightgif.py`.

## 2026-12-17 — Flight animation framing

- `cad-tooling/design-iteration-store.md`: the animation's box fits the track with true proportions instead of a cube; the margin is the drawn craft's reach plus 3 %. The image has a fixed width and a height measured from the 3D view, so labels are no longer hidden by the strips. A fixed 32-colour palette cuts the GIF to about a third of its size at 12 fps.

## 2026-12-17 — Changed checks run as locked; subassembly views

- `cad-tooling/design-iteration-store.md`: `tool impact` runs the plan with the checks as locked, to name the criteria a change after locking really moves. A reason note is required for each changed check file. Parts show two views of their own subassembly. The craft battery faults missed because they never reran `bay.py`.

## 2026-12-17 — Sculta noted as an unevaluated CAD candidate

- `cad-tooling/agentic-cad-landscape.md`: Sculta added with the maker's claims, marked unverified. It has an open follow-up to evaluate it as an alternative to SolidCraft by rebuilding the tray.





## 2026-12-17 — Assembly views lead each report

- `cad-tooling/design-iteration-store.md`: the craft's assembly views are shown automatically under each report's summary, and at least two are required.

## 2026-12-17 — Notes replace accept and reject

- `cad-tooling/design-iteration-store.md`: the reviewer decision is replaced by notes and an optional abandoned mark, with what each use of the decision became and why.

## 2026-12-17 — Before you decide holds decisions only

- `cad-tooling/design-iteration-store.md`: new section on grouping the report's warnings by cause, splitting off unfinished agent work, taking the newest part iterations, and the step cache's stale-result bug through `.pyc` files.

## 2026-12-17 — Enclosure, battery bay and the complete airframe

- `builds/bicopter-airframe.md`: new section on the enclosure and battery bay (tray/6, battery-rail/6), with the sideways-slide load case; mass now 599.8 g with every part designed (airframe/8), the stand-ins having been about 50% low; the frame's first mode with its real enclosure and bay (32 then 38 Hz, not 45); the gear's hand check of the leg root (G6) disagreeing with boom/7's FEM.

## 2026-12-17 — Short report with folded detail

- `design-iteration-store.md`: new section on leading the web report with the verdict and figures and folding the detail (boom/7: 32 pages to 7).

## 2026-12-17 — Faster faults and ranges; flight animations

- design-iteration-store: new section "Flight animations": the craft check draws a hold and a burst landing as GIFs; the logged tilt is a command, not an angle.
- design-iteration-store: new section "Faster faults and ranges", with boom/7's timings (44 min serial, 16.6 min with the changes), what helped, why the step cache kept nothing, and the record-keeping modules that made faults look stale.

## 2026-12-16 — Wiki lint fixes; bulkheads with the feet's loads

- bicopter-airframe: new subsection "Bulkheads with the wire feet (boom/7)": splayed feet load the flat bulkheads out of plane, and the battery floor tie plus legs reaching the enclosure's screw fix it. Reconciled the landing loads (boom/6's assumed 5 mm stop, replaced by gear/5's 23 N a foot) and the two prying figures (1.5 N·m at the hole, 0.85 N·m of it out of plane). Mass updated to 592 g (boom/7). Strength section now says it was checked in PETG. Added the tilt-sampling lesson (the tips come closest at about 30°). Marked μ as an estimate, and two unreachable sources. Cited boom/6, gear/5 and boom/7.
- openscad-vs-solidcraft: new section "Known Quirks", moved from bicopter-airframe.
- design-iteration-store: rounds 6–8 added to the table; dated sections moved above Related Concepts under "Later Rounds"; removed a fixed open question and a stale test time; the line about weighing parts now follows the virtual-first rule; sources updated.

## 2026-12-16 — Spring-wire landing gear

- bicopter-airframe: new section "Landing Gear: Spring-Wire Feet". It covers the elastica landing method; why the level landing is the worst case (effective mass of tilted landings); why floor friction rules out 2.0 mm wire; the 2.6 mm band left for the tips by R10 and the downwash keep-out; and a SolidCraft join fault. Source added for the music-wire bending limit (partly checked).
- design-iteration-store: `tool ranges` skips calc steps missing from a plan, and takes repeated `--only`. New sections "One owner for the database" and "Open items, labelled figures, parallel tests": every database statement goes through `tool serve`; the Nagle and delayed-ACK stall found on the way.

## 2026-12-16 — Relaxed requirements in the checks

- Bicopter Airframe: corrected the claim that ±40° of tilt holds an empty craft in an indoor draught; added that accuracy depends on the draught's side, and the rule of ±40° below 2 m with its reason.
- Bicopter Airframe: added a comparison of PETG and ABS from UltiMaker's data, with sources; the owner then chose ABS for all printed parts.
- Bicopter Airframe: added the bulkheads' design, the variants compared and why the truss was chosen.
- Design Iteration Store: added lessons from the first part made from start to finish with the tools.

## 2026-12-16 — Evidence rebuilt on a second machine

- Bicopter Airframe: added the pod's and joint's strength and stiffness, and that the tip gap, not stress, sizes the pod.
- Design Iteration Store: added lessons from rebuilding the pod, joint and airframe iterations where the store did not have them.

## 2026-12-16 — Balloon controller and sensor errors

- Bicopter Airframe: replaced the controller's results with those of the version that steers by a predicted speed, and added what the position sensor must do.
- Bicopter Design: added predicted speed and delay handling, and the correction for pitch.
- Bicopter Airframe and Bicopter Design: the balloon is now sized for the craft alone, by the owner's decision; added the buoyancy sweep.
- Bicopter Airframe and Bicopter Design: added noticing a balloon burst and landing after it, with the balance it needs and what is not covered.
- Bicopter Airframe: noted payload on a line as a suggestion for future investigation, not simulated.

## 2026-12-15 — Bicopter design knowledge

- Created airframes/bicopter-design.md (hover power and mass, tilt-axis height, joint loads, servo selection, balloon) and builds/bicopter-airframe.md (the project's choices, reasons and rejected options), from the bicopter plan, which is now a short specification.
- Bicopter Airframe: added the emergency landing as the sizing case, payload after balloon loss, and holding position indoors, from the owner's mission.
- Bicopter Airframe: recorded the relaxed tilt range and servo torque, and the dropped GPS, for indoor flight.
- Bicopter Airframe and Bicopter Design: added the simulated balloon loss, the thrust-to-weight it needs, the yaw gain that payload requires, and why ArduCopter fails near neutral buoyancy.
- Bicopter Airframe and Bicopter Design: added the balloon flight controller, its results, and what made it work.
- Design Iteration Store: added lessons from developing the controller.
- Linked from Rotor Configurations, Droneship Test-Bench Build, Fan Shroud Simulation Investigation and Design Iteration Store.

## 2026-12-16 — Design iteration store

- Created cad-tooling/design-iteration-store.md: the five rounds of changes to the bicopter's iteration tools (continuity, evidence, design quality, one craft definition with estimate ranges, fewer runs), the process for a part, what each tool caught, and a rough judgement of the effect on part development with its confidence and open questions.
- Design Iteration Reports and Agent Design Loop: linked the new article.
- Design Iteration Store: replaced the rule that preferred measurement with virtual-first development; measurement waits for a selected candidate airframe.
- Agentic CAD Tooling: corrected the SolidCraft entry, which listed x86_64 builds only; the v0.53.0 command-line tool also comes for aarch64.

## 2026-12-02 — Gmsh crash with wall layers

- Fan Shroud Simulation Investigation: added Fine-Mesh Crash with Wall Layers. The v3 duct config segfaults Gmsh at 45 cells per radius. The cause is the 2 mm `wall_layers` boundary layer added in 254cc3d: the layers intersect themselves and quad recombination crashes on the broken mesh. A thickness of 0.3 mm meshes. quad-0004's cached CFD results cannot be regenerated from the current configs. Added the fix as an open task.
- Meshing: added Boundary-Layer Fields (the failure in general, how it shows with and without recombination, and checks for an agent loop) and a step in the check sequence.

## 2026-12-02 — Wall-resolved Pereira diffuser

- Fan Shroud Simulation Investigation: reran the 10° Pereira diffuser with a wall-resolved mesh (first cell y+ ≈ 0.3, low-Reynolds wall conditions). The duct share stayed at 0.27 against 0.49 measured, and the straight-duct control was unchanged, so wall functions are ruled out. Turning off the k-omega SST shear-stress limiter raised the diffuser shares to 0.35 and 0.25 (measured 0.49 and 0.50) and kept the straight duct at 0.36 (measured 0.35); Spalart–Allmaras diverged. Diffuser results still understate the duct.
- Fan Shroud Simulation Investigation: made that setting the default for duct configs and reran the quad-0004 v3 comparison. The duct share rises from 0.19 to 0.22 and the saving at equal thrust from 3% to 5%; at hover with the duct's weight v3 still needs 12% more power than open props (was 14%).
- Fan Shroud Simulation Investigation: reran the duct-length sweep with the same setting. The runs are now steady and the trend monotonic (0.95, 0.96, 0.98 and 0.99 of open-prop power at 27, 40, 55 and 70 mm), but the wake still contracts inside the diffuser, so the trend reflects the model's limit.
- Fan Shroud Simulation Investigation: added a Why Ducted section (safety and tilt behaviour hold, throttle response comes from the small diameter, noise mostly does not hold, weight is the power lever) and updated statements made before validation. The runs are reproducible from `sim/validation/pereira_configs.py` and the new `sim/studies/v3_duct.py`.
- Fan Shroud Simulation Investigation and Design Iteration Reports: marked quad-0003's open-prop recommendation as superseded, reworded the page summary, and replaced the reports article's "not validated" limit with the Pereira result.

## 2026-12-01 — Blade-element rotor on the Pereira cases

- Fan Shroud Simulation Investigation: reran the Pereira shrouds with OpenFOAM's `rotorDisk` blade-element rotor. It works on the wedge mesh and matches the measured rotor thrust in the diffuser cases, but the duct share is unchanged (0.27 and 0.20 against 0.49 and 0.50). A smaller tip gap made no difference either. Swirl, radial loading and the gap ring are ruled out; wall functions are next.

## 2026-12-01 — Duct-length sweep and validation against Pereira (2008)

- Fan Shroud Simulation Investigation: added the duct-length sweep (extending the v3 wall to 70 mm below the rotor raised power, not lowered it) and the comparison with Pereira's shrouded-rotor tests. The model matches a straight duct but gives about half the measured duct thrust with a 10° diffuser, because its jet separates from the diffuser wall. Adding rotor-wake turbulence at the disk did not help; swirl and tip loading (`rotorDisk`) are next. quad-0004 and sweep results are flagged as understating the duct.

## 2026-12-01 — Longer arm and quad-0004

- Droneship Test-Bench Build: motor spacing is now worked out from the CAD, and the arm length (`mounting_arm_pin_to_motor_length`) goes from 58 to 67 mm (adjacent motors 205 mm apart, diagonal motors 290 mm).
- Fan Shroud Simulation Investigation: added the quad-0004 result (10 mm lip saves about 3% at equal thrust, but duct and spokes cost about 18% hover power in weight against an ideal open disk) and updated the open tasks. Corrected the same day: the open baseline is a bladeless disk, not the ducted-design D4-5 run open, so the duct stays the working design; cut its weight and settle the question on a thrust stand.
- Design Iteration Reports: added the quad-0004 sample result.

## 2026-12-01 — Ducted fluid model and quad-0003

- Fan Shroud Simulation Investigation: the pipeline now models duct walls; added the quad-0003 duct comparison (both ducts cost 17–21% more hover power than open props in this model, unvalidated) and updated the open tasks.
- Design Iteration Reports: added `measure`, `calc`, `cfd average`, ducted `cfd run` with target thrust, and the quad-0003 sample result.

## 2026-12-01 — SolidCraft and tetrahedral meshes

- Created cad-tooling/openscad-vs-solidcraft.md: agent-friendliness comparison from quad-0002, findings, and which tool to use for which parts.
- Design Iteration Reports: added the tetrahedral mesh route (SolidCraft STEP, Gmsh C3D10, high-order optimization), the `ratio` tool, SolidCraft renders, and the quad-0002 sample result.
- Agentic CAD Tooling: SolidCraft 0.53.0 tested; its STEP export meshed and solved.
- Agent Design Loop: updated the meshing gap.

## 2026-12-01 — Design iteration reports

- Created cad-tooling/design-iteration-reports.md: what the `report/tool` commands do, step-by-step instructions for an iteration (criteria, lock, load cases, FEM and CFD runs, metrics, figures, `report.json`, build, review), enforced rules, the voxel FEM method and its limits, caching and provenance, and the quad-0001 sample result.
- Agent Design Loop: the visual-report stage is now verified; updated Open Gaps.
- Visualization and Reporting: pointed to the working Matplotlib and headless-Chrome route.
- Linked from FEM Solvers and the Droneship Test-Bench Build.

## 2026-11-30 — Square body CAD merged

- Droneship Test Bench: the printed shroud is `CAD/parts/ducted_motor_mount_4in_prop.scad` (2207 seat, 16 mm M3 pattern), merged from the `square_body` branch. Same shroud geometry as v3. Closed the shroud-revision task. Noted that the CAD README's "Actual" section describes an earlier configuration.
- Fan Shroud Simulation: recorded the printed revision; v2 and v3 sources now point to git history.

## 2026-11-29 — Flight Simulation section

- Added a Flight Simulation category for testing the assembled craft in ArduPilot SITL, separate from part-level CAD Tooling.
- Created flight-simulation/flight-simulation.md, vehicle-modeling.md, actuator-power-models.md, aero-coefficients.md, simulators.md and validation.md.
- Verified against source: SITL frame JSON keys (the inertia key is `moment_inertia`), JSON interface keys and the compact-JSON parsing requirement, `ArduPilotPlugin` channel mapping, OpenCASCADE inertia about the centre of mass, build123d `matrix_of_inertia`, SystemID `SIDD`/`SIDS`, `RATE` and `CTUN.ThO` log fields, and `SIM_WIND_*` parameters.
- Linked from SITL, Gazebo SITL and Agent Design Loop. Added Builds, CAD Tooling and Flight Simulation to the category list in AGENTS.md.
- Research by subagents; unverified claims are marked.
- QuadPlane: added a Tiltrotors section (tilt types, tilt servo output functions, `Q_TILT_*` parameters with defaults from the Copter-4.7.3 tag, and the built-in SITL tiltrotor frames with their default parameters). The section was added after the article's last lint.

## 2026-11-29 — Agent design loop gap review

- Created cad-tooling/agent-design-loop.md: the full loop by stage, feedback design, metric-gaming safeguards, iteration logging, optimization frameworks (Optuna, pymoo, OpenMDAO, Dakota), and published agent-design work.
- Created cad-tooling/meshing.md, cfd-tooling.md, aero-design-tools.md, visualization-reporting.md and fabrication-tooling.md.
- Agentic CAD Tooling: added the five AI-native CAD applications (SolidCraft, vcad, OpenCAD Studio, CADCraft, MLightCAD) and the build123d-mcp and cadquery-mcp servers.
- FEM Solvers: CalculiX license (GPL-2) and upstream version; cantilever verification showing C3D8 shear locking and C3D8I at −0.68%; materials for carbon plate and FDM parts; preCICE coupling; Code_Aster, scikit-fem and SfePy.
- FreeCAD: corrected the spkane MCP row (repository exists, Apache-2.0 and MIT, 280 stars, no FEM). Reworded the stress-view claim to "documented, not run here".
- ParaView: noted that the apt build's dependencies suggest `pvbatch` needs `xvfb-run`.
- Split the workflow into an iterative development phase and a discrete manufacturing phase after a design-freeze review (agent-design-loop.md, fabrication-tooling.md). Development uses CAD mass properties, not slicer estimates. Clarified that CAD tools and solvers are complementary stages.
- Research by subagents; key licenses, versions, PyPI entries, arXiv titles and GitHub figures spot-checked. Unverified claims are marked.

## 2026-11-29 — ParaView and FreeCAD articles

- Created cad-tooling/paraview.md: license, install routes (apt 5.11.2 verified; conda-forge 6.1.1 reported), CalculiX conversion with ccx2paraview, headless rendering options, and the LLNL MCP server.
- Created cad-tooling/freecad.md: install routes (AppImage recommended; no usable Ubuntu 24.04 archive package), CalculiX FEM workbench with stress colour maps, scripting, STEP/STL, three MCP servers, and known problems.
- Linked both from the FEM Solvers and Agentic CAD Tooling articles and INDEX.md. Unverified claims are marked in each article.

## 2026-11-29 — Agentic CAD tooling survey

- Created cad-tooling/agentic-cad-landscape.md: awesome-cad-agent survey, categories, and candidates checked for license, Linux install, and STEP/STL export (text-to-cad, SimpleCADAPI, build123d, OpenSCAD MCP, mesh2cad).
- Created cad-tooling/fem-solvers.md: license, Linux packaging, community, and agent integrations for Elmer, FEniCSx, deal.II, MFEM, Code_Aster, OpenSees, Z88, and CalculiX. Open FEM Agent recorded as not found on GitHub.
- Corrected the FEniCSx install in fem-solvers.md: `fenics-dolfinx` is not in the Ubuntu 24.04 archive on the test machine; the install route is the FEniCS PPA (`fenicsx`), not yet verified here.
- Created cad-tooling/opencascade.md: kernel overview and the tools that use it.
- Added a CAD Tooling category to INDEX.md, and back-links from the shroud simulation investigation to the CAD tooling and FEM pages.
- Not yet linted: the three new articles lack the `<!-- linted -->` comment, since the full lint passes have not been run.

## 2026-11-29 — Fan shroud simulation investigation

- Created builds/shroud-simulation.md: shroud CAD analysis, `sim/` pipeline, bare-disk validation, Raspberry Pi performance, steps to resume on x86_64, and open tasks.
- Added back-links from the test-bench build, Propellers, and Propulsion System Design.

## 2026-11-29 — Droneship test-bench build

- Created builds/droneship-test-bench.md from the owner's build notes; added a Builds category to INDEX.md.
- Recorded Navio2, Quad X layout, Gemfan D4-5 props (retailer specs, with a mount-type conflict), printed fan shroud clearances from CAD, and open tasks including all-up weight.
- Added back-links from Propulsion System Design, Propellers, Rotor Configurations, and Navio2.

## 2026-11-28 — ArduPilot parameter-name correction pass

Checked every parameter name in the ArduPilot articles against the Copter-4.7.3 source. Corrected names, units, and defaults that did not match:

- Rangefinder: `RNGFND_MAX_CM` / `RNGFND_MIN_CM` (cm) → `RNGFND1_MAX` / `RNGFND1_MIN` (m, defaults 7.00 / 0.20). `RNGFND_TYPE` / `RNGFND_ORIENT` → `RNGFND1_*`. Removed `RNGFND_LANDING`, which does not exist in 4.7.3. Updated `sensors.md`, `optical-flow.md`, `surface-tracking.md`, `navio2/barometer.md`.
- EKF3: `EK3_POSNE_NOISE` / `EK3_VELNE_NOISE` → `EK3_POSNE_M_NSE` / `EK3_VELNE_M_NSE`. Copter velocity default corrected to 0.3 m/s; `EK3_ALT_M_NSE` default corrected to 2.0 m (`ekf-navigation.md`).
- Attitude acceleration limits: `ATC_ACCEL_*_MAX` (centi-°/s²) → `ATC_ACC_*_MAX` (°/s²) in `pid-tuning.md`.
- Compass: `COMPASS_EXTERN` → `COMPASS_EXTERNAL` (`sensors.md`).
- Barometer: `GND_ABS_PRESS` (not a parameter) → `BARO1_GND_PRESS`, internal only.
- IMU temperature calibration: `INS_TCAL_ENABLE` (does not exist) replaced by `INS_TCAL_OPTIONS` persistence bits.
- `first-flight.md`: `EKF_CHECK` is a code module, not a parameter; reworded.

Verified as correct, no change: `FOLL_*`, `PRX_*`, `FHLD_BRAKE_RATE`, `BATT_SUM_MASK`, `SRTL_ACCURACY`, `ARMING_MIS_ITEMS`, `COMPASS_USE2`, `ADSB_*`, `AVOID_*`, `OA_*`, and the `H_*` heli names used in the new articles.

Second pass, defaults and enum values, checked against Copter-4.7.3:

- `ekf-navigation.md`: `EK3_PRIMARY` 0 means the first IMU in `EK3_IMU_MASK` (was "auto"). `EK3_IMU_MASK` 3 is the generic default; boards override it. Source-selection enums now include Beacon (4), WheelEncoder (7), and None (0) for `POSZ`. `EK3_SRC1_VELZ` default is GPS (3), not None.
- `sensors.md`: `INS_USE3` default 1 (was 0). `COMPASS_EXTERNAL` default 0 with enum values. `GND_TEMP` → `BARO_GND_TEMP` (non-persistent). `RNGFND1_TYPE` enum values corrected (2 = Maxbotix I2C, 8 = LightWare serial).
- `surface-tracking.md`: the 1000 ms timeout reset behaviour is described.
- `arming-preflight.md`, `first-flight.md`, `optical-flow.md`, `ardupilot.md`: `ARMING_CHECK` was replaced by `ARMING_SKIPCHK` (4.7.0-beta1). It is a skip mask with default 0, so bits are inverted from the old text, and `-1` skips all non-mandatory checks. Bit 0 is unused and bit 9 is Airspeed (Plane). RC options: 153 is arm or disarm, 154 is arm or disarm with airmode (160 was wrong). `DISARM_DELAY` default is 10 s, not 15 s.
- `first-flight.md`: `FRAME_TYPE` V is 2 (was 5). `MOT_PWM_TYPE` values: Oneshot 1, Oneshot125 2, DShot150/300/600 4/5/6. Oneshot42 and Multishot rows removed (not in the enum). Y6 described as a six-motor coaxial frame, not a tricopter.
- `ekf-navigation.md`: a GPS glitch is reported through the `gps_glitching` EKF status flag, not an `ERR` event. `ERR` subsystem 6 is battery failsafe.
- `parameters.md`: `SYSID_MYGCS` default 255 (was 252).
- Checked, no change: `MOT_SPIN_*`, `MOT_THST_EXPO`, `MOT_THST_HOVER`, `FORMAT_VERSION`, `SYSID_THISMAV`, `BARO_PROBE_EXT`, `BARO_EXT_BUS`, `INS_LOG_BAT_MASK`, `FRAME_CLASS` values, and the `ARMING_RUDDER` enum.

The prose, enrichment, and cross-link passes on the remaining articles are still open.

## 2026-11-28 — ArduPilot upstream ingest (70fe7125 → 5b556d3f)

Scoped ingest of the ArduPilot master range (3,244 commits, mostly Rover/Blimp/Sub, Tools, CI, and refactors). Only changes that touch wiki-covered parameters or behavior were ingested. Verified by content against the Copter-4.7.3 tag.

- `flight-modes.md` (Loiter): corrected stale parameter names and units (`LOIT_SPEED` → `LOIT_SPEED_MS` m/s, `LOIT_ACC_MAX` → `LOIT_ACC_MAX_M` m/s²). Added coordinated-turn default change (`LOIT_OPTIONS` bit 0 off in 4.7.3; was on).
- `navio2/barometer.md`: `EK3_ALT_SOURCE` replaced by `EK3_SRC1_POSZ` (default 1 = baro). Conflict blockquote added.
- `sensors.md` (Rangefinder): added `SURFTRAK_GLDST` and `SURFTRAK_GLSAM` glitch-rejection parameters (master only, post-4.7.3).
- `ardupilot.md`: latest tagged release updated to Copter/Plane/Rover 4.7.3 (2026-11-14); timeline row and article map updated.

Part 2, the full 4.7.x release-notes pass (4.7.0 through 4.7.3, which the local tree predates):

- New articles: `ardupilot/adsb.md` (ADS-B In/Out, `ADSB_TYPE`), `ardupilot/follow.md` (Follow mode, `FOLL_*`; `FOLL_SYSID` auto-selection removed in 4.7.2), `ardupilot/quadplane.md` (VTOL stack, `Q_*`), `ardupilot/surface-tracking.md` (`SURFTRAK_*`).
- `sensors.md`: compass driver history (LIS2MDL duplicate removed in 4.7.0; IIS2MDC default in 4.7.2; QMC5883P on 1M boards in 4.7.2). Cross-links to ADS-B and Surface Tracking.
- `failsafes.md`: terrain failsafe triggers on unavailable mission terrain altitude (4.7.0).
- `logging.md`: `LOG_MAV_RATEMAX` default 10 (4.7.0).
- `lua-scripting.md`: `vehicle:is_crashed()` binding (4.7.0).
- `gps-gnss.md`: ZED-X20D dual-antenna heading (master only).
- `mission-planning.md`: in-flight mission edits that remove the flown command leave the return path (master only).
- Cross-links added to `companion-computers.md`, `flight-modes.md`, `optical-flow.md`, `airframes/rotor-configurations.md`.

Part 3, new articles for the two remaining gap topics:

- New: `ardupilot/helicopter.md` (TradHeli). Frame classes, `H_` motor and swashplate parameters, the `H_RSC_` governor, tail types, dual-rotor mode, `AROT_` autorotation, and the TradHeli arming change from 4.7.0-beta7. Master-only tail ramp parameter noted.
- New: `ardupilot/object-avoidance.md`. `AVOID_` limits, `OA_` path planners (BendyRuler, Dijkstra), `OA_DB_` database, `OA_BR_` BendyRuler parameters, `PRX` proximity backends. Scripted avoidance (`AP_OAScripting`), the Plane detect-and-avoid applet, and Dijkstra fence fixes marked master-only.
- Cross-links to both articles added in `airframes/rotor-configurations.md`, `motor-mixing.md`, `flight-modes.md`, `sensors.md`, `geofence.md`, `mission-planning.md`, `companion-computers.md`, `lua-scripting.md`, `adsb.md`.

Part 4, remaining gap topics:

- New: `ardupilot/camera.md` (Camera Control). `CAMx_` trigger types, distance and interval triggering, feedback pin, and zoom and focus rates (`CAMx_ZOM_RAT_MAX`, `CAMx_FOC_RAT_MAX`, in 4.7.3).
- `logging.md`: ESC telemetry logging section, `ESCX` message, and `ESC_TLM_LOG_RATE` (master only). Cross-link added in `propulsion/esc.md`.
- `power-monitoring.md`: `BATT_MONITOR` 32 (TIBQ76952-I2C, periph only).
- Cross-links to `camera.md` added in `mission-planning.md`; article map updated in `ardupilot.md`.

Upstream changes not ingested:
- Board and IMU support additions (4.7.x release notes). Omitted as hardware lists, not behavior.

Parameter renames and removals noted in the articles above:
- `PSC_JERK_NE` / `PSC_JERK_D` → `PSC_NE_JERK` / `PSC_D_JERK` (in 4.7.3).
- `Q_P_JERK_NE` / `Q_P_JERK_D` → `Q_P_NE_JERK` / `Q_P_D_JERK` (4.7.1).
- `LOIT_SPEED` / `LOIT_ACC_MAX` → `LOIT_SPEED_MS` / `LOIT_ACC_MAX_M` (4.7.3).
- Removed on master only: `ACC_TRIM` (SITL), `GND_EFFECT_COMP` (folded into `GNDEFF_ALT`), `EK3_ALT_SOURCE` conversion (migrated to `EK3_SRC1_POSZ` in 4.3).

Lint, this pass: structure, Sources, cross-links, and stale-reference checks on touched and new articles. Fixed broken relative links in `quadplane.md`. Not done: full prose and enrichment passes on all 69 articles. The ten dead external links (404, 401, 403 and rate-limited DeepWiki pages) are unchanged.

## 2026-05-24 — Compass sensor content lint & refine

Refined compass/magnetometer coverage using source detail from the ardupilot `AP_Compass` library (verified via code-rag).

- `sensors.md`: expanded the Compass section — added hard-iron vs. soft-iron distortion theory (`COMPASS_OFS_*` offsets vs. `COMPASS_DIA_*`/`COMPASS_ODI_*` elliptical correction), a CompassMot motor-compensation subsection, calibration fitness scoring, the ~200–800 mGauss field sanity band, and added `COMPASS_OFFS_MAX`/`COMPASS_MOTCT` parameter rows.
- `imu.md` (Navio2): clarified motor-compensation guidance (`COMPASS_MOTCT = 2`) and cross-linked the canonical Sensors compass procedure instead of duplicating it.
- `first-flight.md`: resolved a contradiction — corrected the stated `COMPASS_OFFS_MAX` default from 850 to the current 1800 and cross-linked the Sensors compass section.

## 2026-05-23 — Full wiki lint

All 65 articles linted across all 6 passes (Structure, Completeness, Contradictions, Enrichment, Cross-links, Prose).

**Key fixes:**
- `vibration-filtering-and-tuning.md`: removed erroneous `*(stub)*` label from ArduPilot link; merged duplicate ESC entry in Related Concepts into a single descriptive line.
- `power-system.md` (Navio2): corrected parameter name `BATT_CURR_MULT` → `BATT_AMP_PERVLT` throughout; added note that the parameter was renamed in ArduPilot 4.0.
- `navio2-python.md`: corrected code comment referencing old `BATT_CURR_MULT` parameter name.
- `sensors.md`: added Unit column to IMU, Compass, Barometer, and Rangefinder parameter tables.
- `motor-mixing.md`: added Unit column to Motor Spin parameters and Battery Voltage Compensation tables.
- `gps-gnss.md`: added Default and Unit columns to Key Parameters and Dual GPS Blending tables.
- `optical-flow.md`: added Default and Unit columns to FlowHold parameters table.
- `lua-scripting.md`: added Unit column to SCR_* parameters table.
- `airframes.md`: added cross-links on first mention of motors, ESC, battery; added Brushless Motors and Propellers to Related Concepts.
- Updated linted date from 2026-05-21/22 to 2026-05-23 on all 55 articles that had stale dates.

**Contradictions resolved:** None found beyond the `BATT_CURR_MULT` vs `BATT_AMP_PERVLT` naming issue already listed above.

**No new stubs created.** All referenced articles exist.

## 2026-05-23 (SITL — lint, enrich, cross-reference)
- Linted wiki/articles/flight-controller-software/ardupilot/sitl.md: cross-linked first occurrences of MAVLink, EKF, Lua, GCS, MAVProxy, parameters, build system, AP_HAL, Gazebo, ROS, logging, pymavlink.
- Enriched `sim_vehicle.py` flags table (`-L`, `-I`, `-D`, `--valgrind`); added Failure Injection section covering `SIM_GPS_DISABLE`, `SIM_GPS_GLITCH_*`, `SIM_RC_FAIL`, `SIM_BARO_DISABLE`, `SIM_MAG_FAIL`, `SIM_BATT_VOLTAGE`, `SIM_WIND_*`, `SIM_ENGINE_FAIL`, `SIM_VIB_FREQ_*`, `SIM_SPEEDUP`.
- Added Multi-Vehicle Simulation section; renamed/clarified Hardware-in-the-Loop section as Simulation on Hardware vs deprecated classic HITL.
- Added back-links from pymavlink, ekf-navigation, parameters, logging to sitl.

## 2026-05-23 (PID Tuning — added Tuning in SITL section)
- Added `## Tuning in SITL` section to wiki/articles/flight-controller-software/ardupilot/pid-tuning.md covering AutoTune-in-sim, `SIM_*` disturbance/plant-variation parameters, replay-based EKF/notch filter tuning, frequency-domain (FFT) workflow, and autotest-driven gain sweeps.
- Added FDM-transfer caveat: SITL gains are starting points/ratios, not final values.
- Cross-linked SITL in Related Concepts; added two ArduPilot dev-docs sources (SITL Simulator, Testing with Replay).


## 2026-05-23 (Glossary — new article)
- Created wiki/articles/glossary/glossary.md with ~70 terms spanning GNSS/RTK, propulsion, flight controller software, protocols (MAVLink, DSHOT, SBUS, RTCM3, NMEA, NTRIP), and sensor types.
- Source: Emlid RTK Modules Glossary plus wiki-internal terminology.
- Updated INDEX.md: Glossary section now populated.


## 2026-05-23 (Motors article — comprehensive BLDC type coverage)
- Rewrote motors.md with intricate coverage of all BLDC motor topologies: outrunner, inrunner, axial flux, coreless/slotless.
- Added star vs. delta winding configuration section with electrical characteristics, efficiency trade-offs, and selection criteria.
- Added pole–slot geometry section: NxPy notation, cogging torque mechanics, GCD rule, common configurations table.
- Added sensored vs. sensorless control section.
- Expanded construction details: lamination thickness grades, magnet temperature grades (N52/N52H/N52SH), winding strand types, slot fill factor, bearing types, shaft materials.
- Added motor internal resistance and no-load current parameters.
- Added motor type selection summary table mapping requirements to topology.
- Sources expanded from 5 to 12 authoritative references.

## 2026-05-23 (Wiki restructure: split flight-controllers into hardware and software categories)
- Renamed `wiki/articles/flight-controllers/` into two categories: `flight-controller-software/` (ArduPilot, vibration-filtering-and-tuning) and `flight-controller-hardware/` (Navio2).
- Updated all cross-links across 14 external articles and INDEX.md to reflect new paths.
- INDEX.md now has separate ## Flight Controller Software and ## Flight Controller Hardware sections.

## 2026-05-23 (Stubs filled and build-system enriched — sourced from Navio2 and emlid-docs repos)
- Filled mavproxy.md stub: full article covering installation, master/output connection strings, MAVLink routing, interactive commands, module system, scripting, SITL integration, daemon/systemd mode. Sourced from emlid-docs installation-and-running.md and MAVProxy docs.
- Filled gazebo-sitl.md stub: full article covering ardupilot_gazebo plugin, Gazebo Garden vs Classic, installation, dual-terminal launch, available worlds/models, sensor model table, ROS2 bridge, physics loop tuning, comparison table with built-in SITL.
- Updated build-system.md: added navio2 to board targets table; added "Building for Navio2" section with native on-Pi build and cross-compilation workflow (Raspberry Pi Foundation toolchain, waf --board=navio2, rsync transfer). Sourced from emlid-docs building-from-sources.md.
- Updated INDEX.md: removed *(stub)* markers from MAVProxy and Gazebo SITL entries.

## 2026-05-22 (Navio2 hardware gaps — sourced from Navio2 and emlid-docs repos)
- Created navio2/adc.md: 6-channel ADC channel map (board voltage, servo rail, power module V/I, 2 general-purpose), sysfs paths, conversion coefficients (×11.3 V, ×17.0 A), Python/C++ usage, ArduPilot BATT_VOLT_PIN/BATT_CURR_PIN parameters.
- Created navio2/led.md: RGB LED sysfs control (active-low, rgb_led0/1/2), 8-colour table, Python/C++ API, ArduPilot NTF status patterns.
- Created navio2/ahrs.md: Mahony complementary filter algorithm, quaternion state, supported sensors (MPU9250/LSM9DS1), gyro offset calibration, real-time priority with chrt, UDP quaternion streaming, Euler angle output, limitations vs EKF3.
- Updated imu.md, rcio.md, navio2-python.md: added cross-links to new articles.
- Updated INDEX.md: added AHRS, ADC, LED entries in Navio2 section.

## 2026-05-22 (RTK/PPK/GNSS — sourced from Navio2 and emlid-docs repos)
- Created new top-level GNSS category: wiki/articles/gnss/
- Created gnss/rtk-gps.md: RTK concepts (Fix/Float/Single statuses, AR ratio, age of differential), NTRIP vs local base, single-band vs multi-band baseline table, ArduPilot integration (UART/USB/Pixhawk wiring, ReachView config, GPS_TYPE2/SERIAL4/GPS_INJECT_TO parameters, GPS inject via telemetry radio), RS2 base RTCM3 message table, antenna placement.
- Created gnss/ppk.md: PPK vs RTK comparison table, camera hot-shoe sync with sub-microsecond time mark resolution, hardware setup (Reach M+/M2 + RS base), RTKLIB workflow (RTKCONV → RTKPOST → RTKPLOT → events.pos), RTKPOST settings table, baseline limits, accuracy expectations, DJI drone caveat.
- Created gnss/reach-m.md: Reach M+ and M2 full spec tables, baseline comparison, connector/interface map, radio wiring (3DR/RFD900/LoRa), antenna placement.
- Updated gps-gnss.md: expanded RTK section with parameter set and links to gnss/ articles.
- Updated navio2/gnss.md: RTK section links to gnss/rtk-gps.md; added reach-m.md to Related Concepts.
- Updated INDEX.md: added GNSS category with three articles; removed stray RTK/PPK entries from ArduPilot section.

## 2026-05-22 (Propulsion articles)
- Created motors.md: KV rating and stator naming convention, frame-to-motor mapping table (tiny whoop through agricultural), magnet/bearing/winding/lamination/shaft construction details, efficiency metrics, failure modes, selection workflow.
- Created propellers.md: notation system (diameter × pitch × blade count), diameter/pitch/blade-count tradeoffs, material types, mounting systems (prop nut / T-mount / press-fit), rotation layout, selection table by use case, failure modes.
- Created propulsion-system-design.md: core formulas (RPM, discharge current), TWR table by application, 7-step selection workflow, reference configurations table (5″ racing through agricultural heavy-lift), validation checklist, common mistakes.
- Updated INDEX.md: added all three articles under Propulsion.

## 2026-05-22 (Navio2 thin-coverage pass)
- gnss.md: Added External GPS / Dual GPS section (GPS_TYPE2, GPS_AUTO_SWITCH, blending caveats, dual-GPS log instances) and RTK section (NEO-M8N limitation, Reach/F9P external rover, RTCM injection via GPS_INJECT_TO, accuracy figures). Added GPS_INJECT_TO to parameter table.
- hardware-setup.md: Added Peripheral Bus Assignment table (SPI0/SPI1/I2C1 device paths, chip selects, addresses) with boot verification commands. Added RPi 5 unsupported note and RCIO/IMU cross-links.
- navio2-ros.md: Fixed fabricated `/sys/kernel/navio/imu/accel_x` sysfs path — replaced with accurate description of SPI device files and RCIO sysfs paths. Fixed stale `/etc/default/ardupilot` reference to vehicle-specific file.

## 2026-05-22 (Navio2 SITL + stubs)
- Created Navio2 SITL article: x86 vs. native RPi SITL workflows, GCS connection patterns, Navio2 parameter parity, MAVProxy essentials, Gazebo integration, RPi compile-time/speed benchmarks, SITL-to-hardware transition.
- Created MAVProxy stub and Gazebo SITL stub (both surfaced as cross-links from Navio2 SITL).
- Fixed stale `/etc/default/ardupilot` path in ardupilot-configuration.md Overview and navio2.md Getting Started (corrected to vehicle-specific file / emlidtool).
- Updated INDEX.md: Navio2 SITL entry, MAVProxy and Gazebo SITL stubs in ArduPilot section.

## 2026-05-22 (Navio2 enrichment round 2)
- Created 2 new articles from uningested Emlid docs: emlidtool (info/test/ardupilot/rcio subcommands, RCIO firmware update flags, connectivity check via sysfs); RCIO Co-Processor (rcio_core + rcio_spi kernel modules, full sysfs path map, ADC channel table, PWM watchdog, relay/GPIO formula, firmware update procedure, troubleshooting table).
- Enriched ardupilot-configuration.md: aux-channel-5–8 warning, relay/GPIO pin mapping table, compass configuration (AK8963 disabled by default, LSM9DS1 primary, external compass guidance, onboard calibration steps).
- Enriched imu.md: AK8963 magnetometer detail, LSM9DS1 as primary compass, Mahony AHRS example with 3D visualizer.
- Enriched pwm-output.md: GPIO mode section with sysfs commands and formula.
- Enriched barometer.md: Raspberry Pi heat conduction effect on temperature readings.
- Added emlidtool and RCIO to INDEX.md; removed all stale *(stub)* markers from INDEX.md.

## 2026-05-22 (Navio2 full expansion)
- Expanded all 12 Navio2 stubs to full articles. Coverage: Navio2 hub (comparison table vs. Pixhawk, software architecture, getting-started sequence), Hardware Setup (mechanical stack, connector pinout, BEC rules, vibration isolation), Dual IMU (MPU9250+LSM9DS1 specs, AUX SPI architecture, ArduPilot INS params, calibration), GNSS Receiver (NEO-M8N specs, constellation table, ArduPilot GPS params, antenna placement), Barometer (MS5611 specs, I2C isolation rationale, UV sensitivity mitigation, ground effect), PWM Output (channel specs, SERVO_FUNCTION mapping, sysfs interface, watchdog behavior), RC Input (PPM/SBUS wiring, protocol comparison table, sysfs readback, failsafe config), Power System (ideal diode arbitration, power module specs, BATT_ param calibration, power budget table), ArduPilot Configuration (systemd service, serial flag mapping, Navio2-specific params, calibration sequence, cross-compilation), Emlid Raspbian OS (kernel drivers, flashing procedure, WiFi config, update paths, RPi 5 caveat), Navio2 ROS/MAVROS (architecture diagram, launch commands, MAVROS topic table, GUIDED mode Python example, ROS 2 DDS path), Navio2 Python/C++ (repository layout, IMU/baro/GPS/PWM/ADC code examples, SCHED_FIFO real-time scheduling).
- Fixed two broken internal links (battery.md and esc.md relative paths).

## 2026-05-22 (Navio2 stubs)
- Created 11 Navio2 stub articles: Navio2 overview, Hardware Setup, Dual IMU (MPU9250+LSM9DS1), GNSS Receiver, Barometer (MS5611), PWM Output, RC Input (PPM/SBUS), Power System, ArduPilot Configuration, Emlid Raspbian OS, Navio2 ROS/MAVROS, Navio2 Python/C++ Programming.
- Updated INDEX.md with Navio2 section under Flight Controllers and two new Programming entries.

## 2026-05-22
- Enriched all 27 remaining stubs to full articles — wiki is now stub-free at 38 articles. New full articles: EKF Navigation, Ground Control Stations, Companion Computers, Optical Flow/Non-GPS Navigation, MAVLink Protocol, Parameter System, GPS/GNSS, Sensors, Lua Scripting, SITL Simulation, Power Monitoring, RC Systems/RCMAP, CAN Bus/DroneCAN, Telemetry Radios, Mission Planning, Geofencing, Hardware, Architecture, AP_HAL, Build System, Custom Firmware, Battery (power-systems), ESC (propulsion), DroneKit, MAVSDK, PyMAVLink, ROS/ROS2 Integration.
- Enriched PID Tuning stub: cascaded controller architecture (angle P → rate PID+FF), full ATC_RAT_* parameter reference, AutoTune procedure and parameters, QuikTune Lua script workflow, manual tuning sequence (D→P→I→FF), oscillation diagnosis table, filter interaction (FLTD = INS_GYRO_FILTER/2), log review workflow.
- Enriched Motor Mixing stub: FRAME_CLASS/TYPE tables, Quad-X motor numbering and mixing matrix, MOT_SPIN_ARM/MIN/MAX calibration procedure, ESC protocol table (PWM→DShot600) with IOMCU output group restrictions, MOT_THST_EXPO by prop size, battery voltage compensation parameters, motor redundancy on 6+ motor frames.
- Enriched Logging stub: LOG_BITMASK bit table, key message types reference (ATT, RATE, CTUN, GPS, XKF1/4, BAT, VIBE, RCOU, EV, ERR, ARM, MODE), log download methods, analysis tools (UAV Log Viewer, Mission Planner, MAVExplorer), common workflows (vibration check with thresholds, PID review, EKF health, battery trends, motor imbalance).

## 2026-05-21
- Initialized wiki structure and CLAUDE.md ruleset.
- Added Airframes article: frame classes, materials, construction types, resonance.
- Added Rotor Configurations article: motor count tradeoffs, quadcopter geometry (True X, Stretched X, Wide X, Deadcat, Plus, H), coaxial variants, spin direction conventions.
- Added Vibration, Filtering, and Tuning article: noise frequency bands, motor noise formulas (mechanical RPM, harmonics, blade pass frequency), frame resonance, filter types (LPF, notch, dynamic notch, RPM filter), filter stack architecture, spectral analysis workflow, firmware parameter tables for Betaflight/ArduPilot/PX4.
- Enriched Airframes article: expanded resonance section with damage effects and cross-link to Vibration article.
- Added 22 ArduPilot sub-topic stubs: architecture, AP_HAL, hardware, build system, custom firmware, first flight, arming/pre-flight, flight modes, motor mixing, PID tuning, parameters, logging, sensors, GPS/GNSS, EKF/navigation, optical flow, CAN/DroneCAN, RC systems, MAVLink, GCS, telemetry radios, companion computers, Lua scripting, mission planning, failsafes, geofencing, power monitoring, SITL.
- Added 4 Programming stubs: DroneKit, MAVSDK, PyMAVLink, ROS/ROS2 integration.
- Iteration store: browsing by the assembly tree (`ASSEMBLY` in components.py), and why a part never shows the craft's view.
- Iteration store: exploded, labelled views for each part with several items, and the airframe's with one label per part; how the groups are moved.
- Iteration store: the craft's pictures and flight animations show only on the assembly tree's root; parts link up to it.
- Iteration store: the craft page follows the parts the assembly was built from; contains links down the tree; the bicopter's tree made flat.
- Iteration store: an assembly built from other designs of its parts than it records is caught (airframe/11: all six parts).
- Iteration store: the tree from the plans' children; pins at iter new; runs refused while a pinned part differs; flights only on the whole craft; aero parts need OpenFOAM.

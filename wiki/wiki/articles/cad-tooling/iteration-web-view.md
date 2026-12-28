# Iteration Reports and Web View

How the store's reports and web pages were shaped around what a reviewer needs to see first.

## Overview

The web view is the principal report and the PDF an export of it. A person reviews at whatever depth suits them, so each page leads with the verdict, the pictures and the decisions, and folds the rest.

Each change below followed a complaint about a real report. The sections give the problem, the change and the lesson. Commands are in the [README](../../../../report/README.md).

## What a Report Holds

### A short report, with the detail folded (2026-12-17)

The boom/7 report printed to 32 pages. Its four figures, which are what a reviewer looks at most, did not start until page 10. Measured page by page, 21 pages were material that is useful to an agent or an audit but rarely to a reviewer:

- provenance hashes, 6 pages;
- every changed layout rule, 4 pages;
- all 24 estimate ranges, 4 pages;
- the criteria, shown twice, 5 pages;
- the fault table, 2 pages.

The web view, not the PDF, is the principal report; the PDF is an export of it.

The page now leads with:
1. the summary and the author's blocks: verdict, figures, method, what wasn't checked, and open items;
2. one results table;
3. the warnings;
4. a few lines on faults caught and on estimates that use at least half a criterion's margin;
5. the reviewer decision.

Everything else is in folded `<details>` sections, which print closed (`report build --full` prints them open). "The checks differ from…" warnings went into the detail, because they are audit lines, not decisions.

The boom/7 report went from 32 pages to 7, with the figures on pages 2 and 3; the full print is 31. The results table, at 18 criteria, is now the largest single item.

### Open items

**Why.** Reports were long, and their prose had no reader but a person: no tool read it, and `iter new` showed the next agent only the parent's reviews, failed criteria and open estimates. The parts that drive later work were lost that way: what was not checked, the next step, and work found for another part. gear/5's finding that the bulkhead now takes the wire's prying moment would have reached boom/7 only if its agent happened to read gear/5's prose or this wiki.

**What.** An `open` block holds those items as data. `iter new` and `show` print the items left for an iteration: its parent's, and those owed to its part by any other part. `report check` refuses to build until each is answered as checked, carried or dropped, with how. That works the way parent estimates already did, which had kept guesses from being silently lost. Figures take labels that quote result values, and the trials table shades each value by the margin it leaves. Reasoning and methods go in the wiki, and the report links to it.

**How to judge it.** Nothing proves it yet. Planned measures:

- **Replay:** a fresh agent opens a known successor (boom/7 is the first) with and without the items shown. Do the owed loads get checked; how many trials are repeated; how many tokens and how long?
- **Escapes:** a problem found late that an earlier iteration had already noted.
- **Long carries:** items carried for many iterations, which point at an estimate or requirement that nobody settles.
- **The owner's review time.**

**Still to do.** The report still opens with its tables (gear/5's first figure is on page 10). A lean report should lead with the verdict and the labelled figures.

### Before you decide, for decisions only (2026-12-17)

**Problem.** In `bicopter/airframe/8` the "Before you decide" list ran to about 60 lines, and its useful content was about four. One edit to a check after locking (the joint's fit check, repaired to use the designed bulkhead) was written once per criterion it might reach, about 40 near-identical lines. Lines asking the person to decide sat beside lines that only meant the agent had not run faults and ranges yet. The parts it said the iteration depended on were the parent's, a generation old, because a new iteration copied its parent's dependencies unchanged.

**Change.**

- Warnings are grouped by cause, one line each, naming the criteria it reaches. At most five are shown and the rest folded.
- A warning that names a command the agent can run (`tool ranges`, `tool faults`, `tool dep add`, `tool criteria drop`, a rerun, a snapshot) is listed under "Not finished", and `report check` refuses it as a problem. A person is not asked to decide on unfinished work.
- A new iteration uses the newest iteration of each part its parent used.

**Not done.** A changed check still marks every criterion whose result file a changed script could reach; following each step's traced reads to the results it actually feeds would name only those (here J1–J3, not 36). A check edited after locking should carry a recorded reason.

### Notes replace accept and reject (2026-12-17)

**Problem.** Each iteration had a reviewer decision: accept, revise, reject or more data. It did not fit how this project iterates. Each part is a lineage: the person goes on by asking for the next iteration, which already says the parent was good enough to build on, and also that it was not final. In practice no bicopter iteration had a decision recorded. Every report still showed a decision form with "pending", every iteration's dependencies were flagged "no person has reviewed", and the page said the loop could not continue without a decision, which was not true.

**What the decision drove, and what replaced it:**

| Used for | Now |
|---|---|
| Fixing an iteration's record as history | Only being followed or used by another iteration (or marked abandoned) |
| The default parent: newest not rejected | Newest not marked abandoned |
| Warnings: part used not reviewed, newer accepted | Removed; a part used that has a newer iteration, or was abandoned, is flagged |
| Comments and requested changes, read by the next iteration | A free-text note, `tool note add` |
| Agent's advice | An agent's note |

`--abandoned` is for a person only and marks a dead end. Old decisions in the store were kept: their word is folded into the note text, and "reject" counts as abandoned.

**Lesson.** A sign-off step costs effort every iteration and adds noise wherever it is missing. Keep it only if something downstream reads it. Here, asking for the next iteration already said everything the approval would have.

### A complete report is codified (2026-12-21)

**Problem.** The owner found airframe/11's report both incomplete and redundant. The minimum of two views let a report pass with the craft seen only from iso and end-on: no top, bottom or side view. Two of the six listed views were downwash keep-out pictures that showed little the end-on view did not. The flight animations had been drawn in every run since they were added, but no list named them, so no report showed them. The keep-out drawing stood in for the airflow without showing any.

**Change.** Every view the project names is now required, not two of them. A view's path may be a pattern (`results/anim/*.gif`, with a `min`), so every flight's animation is shown. `report.blocks` in `requirements.json` names the author blocks every report must have (verdict, a figure, assumptions, open items), and `report check` refuses a report without them. The craft's views are now iso, side, end-on, top and bottom with the pods level, and iso and side at 45°. An OpenFOAM solve of the half craft in hover (`sim/bicopter/flow.py`) replaces the keep-out pictures with air-speed slices. It is cached by a hash of the craft's surfaces, so its two hours run only when the shape changes, and its solver runs go through the machine's scheduler. The keep-out pictures are still drawn as the check's evidence.

**The part's page shows completion, not the verdict.** Its pill had said supported, refuted or inconclusive, which only says whether the criteria pass: an iteration with no report at all showed supported. It now shows the elements of a complete report done over their total (for example 61/68), with what is missing on hover.

**Open items read as questions and answers.** An answer row showed only its reply and an id such as `airframe/10#4`. For an item carried twice, the question lay two iterations back, and `tool show` printed it as "None: None". So airframe/9's bearing-retention item was carried through two iterations as "Not touched" without anyone seeing what it was. The section now splits into Answered here and Still open. Each row shows the original question, the iteration that raised it, and how many times it has been carried.

**Lesson.** A minimum count lets a report pass that lacks what a reviewer needs. Name what a complete report holds, in the project's files, and let the check refuse anything less. A figure that exists but is not listed is as good as missing.

## Pictures

### Views of the assembly (2026-12-17)

**Problem.** The owner expects a composite part's report, the airframe above all, to show the assembly from at least two directions. The craft checks had drawn four views of the whole craft in every iteration since the layout check began (`results/layout/`), but none reached a report: figures appeared only when the author added a block for each, and airframe/8 was first published with none.

**Change.** The project's requirements file names the views (`views`), every iteration that has them shows them first, under the summary, and `report check` refuses fewer than two. Because the craft checks run in every part's iteration, each part's report now also shows the craft it belongs to.

**Lesson.** What a reviewer always wants to see should come from the tools, not depend on the author remembering it. The pictures already existed; only the step that shows them was missing.

**Subassemblies (same day).** A part's own report showed the whole craft but its own subassembly from one angle at most: the tray, the bay and the frame each drew a single iso figure. A part's `workflow.json` can now name `views` of its subassembly. They are shown before the craft's, and held to the same minimum of two. The tray, battery-rail, boom and gear workflows name two each; the tray, bay and frame scripts gained an end-on view for it.

### Labels, trials and keep-outs

- **Exploded, labelled views (2026-12-19).** The joint's whole and section views showed a tangle of sub-parts that a reader could not name. `cadcheck.exploded` moves bodies apart along an axis and `cadcheck.labelled` names them in the margins, each line ending on its body. The end is found from a second render with every body painted its own colour: SolidCraft's shading keeps the hue, so each pixel's chromaticity says whose it is, and the line ends at the visible point deepest inside that body's outline (a bounding-box centre can fall in the hollow of a coupling or block). Labels sit over their parts and are pushed apart only where they would collide, so the lines run nearly straight and do not cross. Changing `cadcheck.py` marks every locked result out of date, since the checks import it: `tool impact` and a note are needed even for a figure helper.
- **Trials get their own pages (2026-12-19).** A trial's figures were kept but never shown: the report showed a trial only as a row of the trials table, so the inboard-servo variant of tilt-joint/7 could not be seen beside the design until it was run as the design. Each trial now has a web page with what it changed, its criteria and measures, and every figure grouped by folder, linked from the trials table and a list at the report's top. The PDF keeps the table alone, since a printed report cannot follow links.
- **A trial's page carries its reading (2026-12-23).** The duct arm's runs were made outside the store, because `tool try` seemed to be only for changed design values, and the owner had no page to review. A small script with its settings in one table (`sim/arm_trial.py`, `ARM`) makes any tool run a trial. The page now shows the question, what the trial showed, its measures beside the design's and the values it set, also those in a tool's file. The iteration's own page then needs only the answer, one table that links to the trials, and what is open.

### Layout figures draw the downwash keep-out (2026-12-19)

Each duct's keep-out is drawn see-through blue, parts inside red and excused ones orange, pods level and at the worst tilt, end-on and along the tilt axis. A trial about the keep-out now shows what it is about. Trial pages lead with their note, as the trial's question, and a table of the criteria that differ from the design's own results.

### Every part shows itself (2026-12-22)

Phase 2 of the assembly browsing. Each part with several items now draws an exploded, labelled view in its figures step: battery-rail (floor, web, battery, sensor), tray (enclosure, computer, wiring, receiver), boom (both bulkheads, tie tube, tilt joint) and tilt-pod (pod, motor, propeller, ESC), and the airframe the whole craft with one label per part. Tilt-pod also names its existing assembly and section pictures, which it drew but never showed. The views go in each part's folder `workflow.json`, so they become required from that part's next iteration; nothing already in the store changes. `components.py` now checks that a part with two or more drawn items, or with parts under it, names an exploded view.

Lessons: one general rule moves the groups (`report/exploded.py`, used by `CAD/bicopter/exploded_views.py`): each group goes along an axis, inner groups first, until it clears every box already placed, so groups sent the same way stack instead of meeting. The author still picks each direction; the axis farthest from the centre, the default, put a battery sideways out of its bay. Seen from above, a propeller disc hides the motor raised under it, so the pod is drawn from the side. Where the drawing code lives mattered more than how it draws. Added first to each part script's `figures`, it put 57 results of airframe/11 out of date, every criterion from layout to flights, because those scripts are recorded inputs and only `pod.py` and `joint.py` declared `figures` as drawing only (`FIGURES`).

Declaring it afterwards did not help: the comparison is with the file as it was, where the declaration is itself a change. Letting a late declaration excuse earlier edits was rejected, as it could hide a real change. So the views live in a file no result was made from, `CAD/bicopter/exploded_views.py`, with `figures` as its first word so trials skip it, and the general code in `report/exploded.py`, not `cadcheck.py`, which every CAD step reads. A part script that will ever draw should declare `FIGURES` from its first version. The whole craft is drawn from the parts' scripts in one script, which needed named sketches prefixed per placement as well as bodies.

Left: where a label sits is still `cadcheck.labelled`'s choice, so a leader line can cross another part (the bay's sensor line crosses the battery).

### Craft pictures belong to the craft (2026-12-22)

The owner then saw battery-rail/6 lead with flight animations, though a battery rail does not fly. Every part's workflow flies the craft, rightly: the craft-wide criteria (hold, landing) are measured on the whole craft built with the part's new iteration, so a heavier rail can fail them. But the pictures of that, like the layout views, came from the craft-wide `views` list, which every part inherited. Two patches were proposed (a scope flag per view, or folding the pictures away) and set aside for a rule that follows from the tree: every picture belongs to a node of it, and a report shows its own node's. The craft-wide views are the root's, so only the airframe's reports show and need them; a part's report keeps the craft criteria's values and links up to the newest airframe.

The cost, accepted by the owner: part iterations, old ones too, no longer need the craft pictures to pass `report check` (pictures only; no criterion or limit changed), so battery-rail/6 shows no picture until its next iteration draws its own. Part workflows still draw the animations; dropping that step from them is a separate cleanup.

### Flight animations

From 2026-12-17 the craft's check ends with `sim/bicopter/animate.py figures`, which draws a 125 g hold in a draught and a burst at 10 m as a GIF each: fixed axes over the whole flight, a trail, the craft enlarged and posed by its attitude and each duct's servo angle, ghost poses along the path, and strips of tilt, throttle and (for the burst) sink rate against its limit. The web view animates it; the PDF shows its first frame. Faults and ranges leave it out by the `figures` convention.

- **The logs kept the tilt command, not the angle** (until 2026-12-18). Both flight scripts logged the controller's output, -1 to 1. The servo angle is that times the flight's own `max_deg` (60° holding, 40° below 2 m) at no more than its rate, which the tool copied from `model.py`. Since 2026-12-18 the logs also hold the model's servo angles. An early prototype read the column as radians, which mis-scales every tilt: check a log column's meaning in the code that writes it.
- **Draw the evidence's own flights; keep the drawing general (2026-12-18).** The first version flew its flights again, after the balloon check had flown them, by building the flight scripts' private job tuples by hand and copying the model's servo motion. The GIF was then a second flight, equal to the criterion's only because the simulation is deterministic, and a change to a job's format would have drawn something else without an error. Now `balloon_flights.py --log` keeps the logs of the flights the workflow names, with the model's servo angles, and `animate.py` only draws logs: the copies went, and the step went from about 80 s to 34 s. The drawing (framing, layout, palette, trail, ghosts, strips) moved to `report/flightgif.py`, with the craft supplied as a function that returns its lines and a list of strips; `sim/bicopter/animate.py` keeps only the two-duct shape and the bicopter's strips, so another craft needs only those. The strips are drawn once and only their time cursor moves. A 290 s hold's log is 1.8 MB at 50 Hz, kept with the iteration's results.
- **It illustrates; it is not evidence.** The criteria remain the numbers. The balloon is not drawn, as no log has it.
- **Fit the box to the track, not a cube (2026-12-17).** The first version stretched every axis to the longest one for a single scale, and rounded the craft's drawing scale to a whole number; the pad was the drawn craft's reach plus 0.2 m, about 17 % of the track per end. A flat flight then filled a thin streak of an empty cube. Now each axis keeps its own length with `set_box_aspect` at the same scale, the pad is the drawn craft's reach (a full-throttle thrust arrow) plus 3 % of the track, the scale is fractional so the margin grows smoothly, and the up axis starts at the floor. Proportions stay true; only empty space went. The figure is laid out in inches with a fixed width: the 3D view's ink, ticks and labels included, is measured and its rectangle grown until it spans the width, then the image is cropped to it, so the height follows the flight's shape (a tall burst 858 px, a broad hold 746 px) and the 3D labels never fall under the strips, as they did with fixed fractions.

  The GIF is written with one fixed 32-colour palette and no dithering, at 12 frames a second: 0.41 MB for the burst against 1.16 MB at 256 colours, looking the same. Halving the frame rate saved about as much but looked choppy. A palette fitted only to the frames lost rare colours (the one-pixel green nose went grey, faded ghosts lost their tint, grey edges snapped to pale green), so the palette holds every drawn colour, each colour's ghost tint and an 8-step grey ramp exactly, and fits only the few slots left. Lossy WebP was larger than the GIF: thin lines compress badly. A video would be smaller still but needs ffmpeg and a player in the report.

## Finding the Way

### Navigating the web view (2026-12-21)

A review of the store's pages found the reports good and the way between them poor: the only link was back to the parent, the assembly's links to its part iterations sat in section 5, and the list of trials wrapped above the title, the first thing read. The store already held what was missing (dependencies, children), so the change is presentation only, and kept to the web view: the PDF is the same HTML printed, and chrome added by `web.py` around it never reaches the print. Each report now opens with where it sits: the iteration it came from, all that came from it ("next" was rejected, since iterations branch), and its parts used marked current or stale. A contents list follows the reader. Proposed and set aside for now: a catalogue tab, since `components.py` is the working copy while the store freezes each iteration's files, so it would show today's parts beside past results; and a requirements tab, which needs criteria indexed by requirement first.

The store's front page now has a card per craft, and each craft a page (`/bicopter`) that leads with its assembly's newest iteration: picture, verdict, and what waits on the person. The assembly is found, not named: the part whose newest iteration uses the most other parts, so a new craft needs no setting. Two details mattered. A part's card first showed the whole craft, because every part that runs the craft checks draws the craft's views; it now prefers the part's own workflow view, then its first figure. And a part that depends on its own earlier iteration (the quad's mount) is not an assembly.

### Browsing by the assembly tree (2026-12-22)

The owner found that battery-rail/6's page led with the whole airframe, a superset of the part, and asked to browse the craft as its part and subassembly hierarchy. Two causes. Every part inherits the craft's views from `requirements.json`, and battery-rail/6 was opened before its workflow named views of its own (its bay pictures were added to the folder later, so its next iteration leads with them); and the craft page's cards fell back to the craft's view when a part had none. The hierarchy was only part to items (`components.py`); which part sits in which was guessed from the dependencies. Now `ASSEMBLY` in `components.py` declares the nesting (every part directly under the airframe; see below), checked against the catalogue.

The craft page shows it as indented cards, every report's breadcrumb walks down it, and a part card never shows the craft's view: it says there is no picture of the part yet, or shows an earlier iteration's own view marked as older. The tree lives in `components.py`, not `requirements.json` (criteria) or a workflow (one part), and is read from the working copy as navigation. A review cut a store rule, gated by date, that would have required part views: views named in each part's folder `workflow.json` are already required from that part's next iteration through the per-iteration copy, with nothing old newly flagged. Next (phase 2): own and exploded, labelled views for each part with several items, and for the airframe one label per part.

### The tree shows one buildable craft (2026-12-22)

The first craft page put each part's newest iteration under the assembly, which mixes iterations never built together: airframe/N may have used tray/5 while tray/6 exists. It now shows the parts the assembly's newest iteration recorded using (its dependencies), marks a newer iteration of each instead of swapping it in, and shows a part the assembly records no use of dimmed, as its newest (flight-control, which no airframe iteration depends on yet). Each report's "contains" chips lead down the tree the same way, so the craft can be walked both ways. The first tree also nested tilt-joint and tilt-pod under boom, by where they sit; the owner corrected it: each is its own part in the store and the airframe uses each directly, so all are siblings under it. Nest a part under another only when that part's iterations record using it.

### Shelves of iterations (2026-12-22)

The craft page could show only the set one assembly recorded, so a part's other iterations were out of reach. Each part now has a horizontal shelf of its iterations, newest first (the oldest scroll off), with the chosen assembly's set outlined and tagged. A plan review rejected aligning the set as a column by scrolling: card widths and short shelves break the alignment, so the set is tied by outline and tag, and the set's tree stays above. Drawing every iteration found a second place where a null result crashed the store (the run history), and made the first view audit every iteration: about a minute cold against 16 s, under a second warm.

Profiling the cold page (156 s under the profiler) put 82 % in the audit's warnings (faults re-judged 54 s, estimate effects 48 s, check changes 34 s) and 28 s in completion; about a third of all of it was `ast.parse` and `compile` of the same source files, some 18,000 times. So the shelf cards became light (database only, no audit) and each shelf loads after the page: shelves 0.06 s each, the page 19 s cold. Caching parsed sources by their text is the next saving, for every page.

The owner then pointed out that the tree of the set's parts above the shelves repeated them and paid a full audit per card; it was removed, its "built differently" marks moved onto the shelf cards, and the page's first view fell to about 5 s (warm 0.04 s).

### Status kept, badges labelled (2026-12-22)

The banner's bare `52/84` was report completeness, read as a score, and most of airframe/11's gaps had come after its hand-over (newer part iterations, checks changed, results out of date). Each warning now carries a category at its source, with an audience and a terse clause, and the server keeps each shown iteration's status in a file it refreshes a few seconds after the store goes quiet; pages read it, so the craft page renders in 0.04 s cold. A review of the plan stopped two mistakes: keeping the status in the database would have moved the change counter and invalidated the audit it summarises, and having `tool` commands write it would have repeated the audit outside the server's cache. A status older than the store is shown greyed as updating, never as current.

### Jobs page read as it counts (2026-12-22)

Every row showed 1 core while the header counted fewer: workflows and steps carry a placeholder 1 in pools of their own (4 workflows, 12 steps), which a reader took for cores. Rows now show cores only for jobs that hold them, the steps and workflows meters are gone, and the memory gauge measures use from each job's systemd scope instead of summing declared reservations, which only FEM and CFD solves make, so it had read 0 almost always.

## Page Speed

### Slow pages and the audit's cache (2026-12-22)

Pages took 6 to 35 s (the report 10 s, the craft page 35 s) because each drew the iteration's whole audit anew: the warnings re-check all 514 fault and trial runs, re-read old design files for each estimate and re-parse the check rules, and the completion pill on every list row repeats much of it, over about 6,700 round trips to the database. Nothing it reads changes between two views, so it is now kept per iteration while the database's change count and the working copy's file times are as they were. Second views: report 0.9 s, craft page 0.1 s, lists 0.05 s. Keying on one count for the whole database, not on what each audit reads, was chosen because the audit reads other iterations (parts used, parents, trials) and a narrower key would be easy to get wrong; the cost is that any write renews every entry. A count moved only by changes would serve a stale audit to a reader who computed between another session's write and its commit, so the count moves again when a transaction ends.

The craft page made the problem plain: it was first handed over without being timed. The first view was then made cheaper too, since `report check` and `tool show` run the same audit outside the server. A profile showed repetition, not real work: one audit computed the faults 4 times, the criteria results 11 times, and resolved the workspace's path 14,060 times (3.4 s for a string operation), and re-read the same stored file texts for each of about 500 past trials. Each part is now computed once per audit and shared with the rest of it. `warnings` for airframe/11 went from 9.4 s to 4.5 s, and the whole audit of six iterations from 91 s to 35 s, with output identical byte for byte.

What is left is mostly real: parsing each version of the check files (`sources.rules`, about 100 distinct texts) and reading old design files for the estimates' values.

## Related Concepts

- [Design Iteration Store](design-iteration-store.md) — the process and its working rules
- [Iteration Runs](iteration-runs.md) — evidence, caching, faults, ranges and the scheduler
- [Assemblies and Catalogue](craft-assemblies.md) — how parts, pins and assemblies fit together
- [Design Iteration Reports](design-iteration-reports.md) — the first, folder-based reports
- [Visualization and Reporting](visualization-reporting.md) — rendering stress and flow

## Sources

- [Report tooling README](../../../../report/README.md) — 2026-12-16
- Project tools `report/store.py`, `trials.py`, `estimates.py`, `evidence.py` and `cadcheck.py` — 2026-12-16

<!-- linted: 2026-12-23 -->

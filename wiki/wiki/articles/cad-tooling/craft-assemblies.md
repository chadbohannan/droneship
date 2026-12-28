# Assemblies and Catalogue

How the store ties a craft's parts to the assembly built from them, and lists every physical item once.

## Overview

A craft is an assembly of subassemblies, and each subassembly is a set of single items: bought, made or written. In the store the parts with iterations are the subassemblies, and the items in `components.py` are the single parts.

The rules below came from airframe/11, which recorded different versions of its parts from those it was built with. Each closed one way for a craft's record to drift from the craft.

## Parts and the Assembly

### An assembly can record parts it was not built with (2026-12-22)

The owner saw that tilt-joint/7's picture was not the joint in airframe/11. The airframe's workflow regenerates every part from the working copy, and a commit between them (4b20504, 2026-12-20) redesigned the joint; airframe/11 still recorded tilt-joint/7. Comparing each part's folder JSON between the snapshots showed the same for all six parts airframe/11 records: geometry changed in each (the joint block from 53 commands to 25, boom holes 3.8 → 4.5 mm radius, battery size, foot positions, pod and tray dimensions). Parts were being redesigned inside airframe iterations, so the part iterations no longer describe the craft. The store had only warned that the checks differed, which reads as a tooling note, not as "a different part". It now compares the design files and makes a mismatch a `report check` problem and a red mark in the web view.

The generated JSON is the design to compare, since it holds the result of `params.py` too; workflows are left out, as are `.py` files, which also hold checks. Lesson: when an assembly iteration changes a part, the change belongs in a new iteration of that part, recorded as used, or the hierarchy lies.

### Parts are changed in their own iterations (2026-12-22)

Phase 1 of composing the craft from pinned parts, after airframe/11 turned out to be built from other designs of all six parts it recorded. The owner's model: an operable craft is composed of subassemblies and parts; subassemblies of parts and subassemblies; parts are single items, purchased, fabricated or authored. In the store, the parts with iterations are the subassemblies and the items in `components.py` are the parts.

What changed: each part folder's workflow names its `children`, which gives the tree (one root, the whole craft); `tool iter new` pins the children, and below the root the siblings, at their newest iterations; and `tool run`, faults, ranges and impact refuse while a pinned part's folder differs from its pin, naming the next step (open that part's iteration, or `tool pins --checkout`). Rejected after review: building an assembly from its pins in a scratch copy. `tool run` works in the repository, so the snapshot, sync and evidence would all need a second root, and the generators import `params.py` directly, so pinning the generated JSON alone would not pin a part; refusing on a mismatch gives the same guarantee with none of that. Comparisons ignore comments, layout and drawing-only functions (`sources.meaning`), so a figure edit is not a design change.

Known gap: a `params.py` value a pinned part reads is caught only after a run regenerates the part's JSON. **Levels.** The owner reserved flights for the whole craft, to see the practical consequences: the flights, balloon flights, their animations and the craft's airflow are marked `"level": "assembly"` in `requirements.json` and apply only to the root; layout (overlaps, clearances, mass, CG) stays in every part, cheap and the way a part sees that it fits its siblings at their pins. Aerodynamic parts (`"aero": true`, the tilt-pod) must run their own OpenFOAM analysis with a criterion on it; the tilt-pod's workflow had none at the time and has had one, made from the pod's own geometry, since tilt-pod/8. To watch: a part change whose effect on flight only the next airframe iteration finds.

The six part iterations that hold airframe/11's designs followed, and airframe/12 pinned them. Not done: carried criteria, so that the airframe cites its parts' fit and strength results instead of re-running them. The owner then saw tilt-pod/7's picture of the pod on its tilt joint, a sibling part, drawn from the working copy's `joint.py`: a part's pictures now show only what it holds (`pod.png`, `pod_section.png`; boom's frame without the joint, drawn in `exploded_views.py`, since editing `bulkhead.py` would put results made from it out of date). How parts meet is the whole craft's picture.

### The assembly is opened first (2026-12-22)

airframe/11 recorded older iterations of all six of its parts than it was built with, and the six iterations opened to correct it were made bottom-up, joined to nothing until an airframe/12 would pin them. Now an assembly iteration is opened first and each part iteration is opened for it (`made_for`); the assembly's pin follows the child until the assembly locks, so the graph is connected from the start and an assembly cannot record parts it was not built with. A review of the plan caught that a pin from an open assembly would freeze the child (any non-sibling pin counted as a use), so these pins have their own role, `child-open`, that becomes an ordinary pin only when the assembly locks; that a grandchild is pinned by its parent part's iteration, not by the root; and that siblings opened later must be re-pinned into earlier ones. Siblings pin the assembly's set rather than the newest iteration, which could belong to another assembly.

### Reopening a sibling against a locked one (2026-12-22)

Lightening the enclosure for airframe/12 (tray/8) changed what the locked boom/8, battery-rail/7 and gear/6 were built against, so their runs refused and each was reopened (boom/9, battery-rail/8, gear/7). Those pin tray/8, and tray/8 could not pin them back (a cycle), which left tray/8 with "a part has a newer iteration" warnings it could never clear. The warning now passes over a sibling whose newest iteration is itself built against this one. Lesson: within one assembly's set, a pin only needs to go one way.

### A joined body keeps its name in the script (2026-12-27)

tilt-pod/12's arm is the first in an assembly's script to be built from bodies that are then joined or cut away (`solid.combine`). The layout check, the exploded view, the whole craft's surfaces and both pod airflow scripts each listed bodies as every `body_name` ever made, so they asked the CAD for ones that no longer existed, and stopped. They now use `cadcheck.names`, which leaves out a combine's tools, and `check.py renamed` prefixes `target` and `tools` too. `tilt-joint/joint.py` followed in tilt-joint/10.

## One Catalogue of Physical Items (2026-12-21)

**Problem.** The owner wants a bill of materials that holds both the files to print and the hardware, electrical and electronic parts to buy. The store's parts are subassemblies, not items. What a BOM needs was spread over five places in five shapes: `PRINTS` (printed pieces, nearly a fabrication list), `STANDINS` (bought items as name, mass and box), `estimates.json` (the supplier behind each mass), the `bought()` geometry of each part, and comments (`power_wiring` as 45.8 g of module, leads and regulator; `hardware_r` as about 16 M2 to M2.5 bolts). Nothing gave one physical item one name.

**Change.** `CAD/bicopter/components.py` lists every item once, with its kind, part number (`None` while not chosen) and estimate. It also says which CAD bodies draw the item, or which bodies' mass already includes it. A check (`report/catalogue.py`) refuses any body of the craft that no item accounts for, an item that names a body, estimate or print that does not exist, and a print entry that no item makes. The bodies were not renamed after items. One printed pod is three bodies split to weigh it, and one body (`pi_navio`, `power_wiring`) can hold several bought items.

So the catalogue maps items to bodies, not names to names. It is a Python dict, so a later step that reads it can be held to the values it reads, not the whole file.

### Shared items (2026-12-21)

To let several craft share a few components and nothing else, what an item is (kind, title, part number) moved to `CAD/common/library.py`. A craft's catalogue takes an item with `use(id, ...)` and adds only where it sits in that craft. A string reference such as `"use": "common:motor"` resolved by the checker was rejected: the catalogue is Python, so an import does the same work, and a wrong id fails at once. `use()` refuses to set the identity keys, so one craft cannot quietly change a part number the others rely on; the checker repeats that test for entries edited by hand. Estimates were not shared.

Each names the design values it sets (`sets`, in the project's `params.py`), so an estimate belongs to a project even when the item is shared. The craft's frame class moved from the firmware item's title to its parameters item, because the firmware is shared and the frame is not.

**What the first run found.** `PRINTS` still lists a "joint block", two to a craft. Since the joint went to the shaft drive, no block is in the craft: `block.json` is only the FEM's housing with a disc of bulkhead. So the printability check has been judging a part that is not built. It was to be left until airframe/12, because changing `PRINTS` would have made airframe/11's print results out of date, and **it is still there in airframe/15** (found 2026-12-27): the block's row can be dropped from that check at the next airframe iteration. Bought items without a part number, then nine: the capacitor, the Pi, the receiver, the leads and every fastener. The ESC has one since airframe/13.

**Software is an item (owner, 2026-12-21).** The craft's software had no entry, though the simulator flies one exact firmware and parameter file. Outside software starts as a name and version string (ArduCopter 4.7.3; the ESC firmware is not chosen). The project's own files are named by repository path, must be tracked by git, and are listed with the commit that last changed each, so the reference comes from git rather than being typed. The balloon controller has no hardware to run on yet (Lua on the flight controller or a program on the Pi is not decided), and the catalogue shows that as `runs_on: None`.

**Two questions per item, not a case per kind.** The first version added software as a special case beside the physical items, with its own keys, and gave git references only to software. A review against the owner's rule (project files need git references) showed that printed parts' generators and scripts are project files too. Every item answers the same two questions: what it is (`ref` made outside, or `files` made here) and where it sits (`bodies`, `within` a body, or `runs_on` an item). A table says which answers each kind allows. The check became one loop with no branch per kind, printed parts gained git references, and software counts by its host (two ESCs, two firmware loads). The lesson: when a new kind needs its own branch, look for the question the existing kinds already answer.

**Lesson.** A list that a check compares with the model stays complete. A comment beside a mass goes stale without anyone seeing.

## Related Concepts

- [Design Iteration Store](design-iteration-store.md) — the process and its working rules
- [Lessons from Developing Parts](part-development-lessons.md) — what each round of design work taught
- [Iteration Reports and Web View](iteration-web-view.md) — what a reviewer sees and why
- [Bicopter Airframe](../builds/bicopter-airframe.md) — the assembly these rules serve

## Sources

- `CAD/bicopter/components.py`, `CAD/common/library.py` and `report/store.py` — 2026-12-23
- [Report tooling README](../../../../report/README.md) — 2026-12-16

<!-- linted: 2026-12-27 -->

# Droneship

Design of small ducted-rotor craft, done mostly by agents and reviewed by a person. The active project is the **bicopter**: two 4 in ducted rotors, each on a servo-driven tilt axis, flying indoors under a helium balloon that carries most of its weight. The quad (`CAD/quad/`, `CAD/parts/`) is the earlier craft.

## Purpose

The goal is a viable airframe that meets all its requirements and constraints. The tools and process in this repository exist to reach it efficiently: each iteration should settle a design question with the least work that still gives a result a reviewer can trust.

**The person** requests iterations, reviews them at whatever depth suits them, and decides on requirements and constraints.

**The agent** designs, analyses, runs the tools and maintains the documentation. In every task, lean toward two things:

- **A viable airframe.** Judge a part by what it does for the whole craft. When a design fails, say why and propose the change most likely to make it pass; a well-documented failure is not the end point. Point out the biggest obstacle to a viable craft even when the request was about something else.
- **Realistic requirements.** Question a requirement or constraint that looks unachievable, conflicts with another, rests on a weak basis, or costs more than it is worth. Show the evidence: what it conflicts with, the best value the design can reach, and what relaxing it would gain. Propose a new value, but keep designing to the current one until the person changes it.

Because review depth varies, start every report and hand-over with what matters most: whether the craft is closer to viable, what failed or is marginal, which requirements look wrong, and what decision is needed. Say plainly what was not checked; do not assume the reviewer will find it.

## Development is virtual

Airframes are developed in CAD and simulation until a person selects a complete candidate airframe to build. Printing, buying, weighing and bench tests belong to the phase after that.

- Do not propose a print, purchase or physical test as the next step, and do not hold up an iteration for one.
- When an estimate decides a result, work on it virtually: find a better source (datasheet, published test, finer model), narrow its range, or change the design so that it passes across the whole range. If it still decides the result, record that and carry on.
- A virtual result is conditional on its estimates. Say which ones, and never call it measured or validated by hardware.
- `CAD/bicopter/BUILD.md` and the `settle` entries in `estimates.json` are for the build phase, not work to ask for now.

## Knowledge: always check the wiki, always update it

| Place | Holds |
|-------|-------|
| **Wiki** (`wiki/`) | Engineering and aerospace knowledge: design rationale, principles, methods, component and material data, tool behaviour, lessons that apply beyond one iteration |
| **Design library** (iteration store, `CAD/PROJECT/`) | The detail of each part: its iterations, variants, parameters, criteria, test results and reports |

- **Check first.** When something seems unknown, search the wiki before saying so, assuming a value, or researching elsewhere. Start at `wiki/INDEX.md`, then search the article text.
- **Update always.** Before finishing any task, ask what was learned: why a design choice was made and what was rejected, what a failure showed, a formula or figure found, a tool's limit. Put it in the wiki in the same task. If nothing new was learned, add nothing.
- **Put each thing in one place.** State the lesson and its reason in the wiki and cite the iteration it came from; leave the full results in the design library. The store is not in git, so a lesson kept only there can be lost.
- **Correct what is wrong.** When a result contradicts an article, fix the article and say what changed. Give sources, and mark what is estimated or unverified.
- Follow `wiki/AGENTS.md` for format, and update `INDEX.md` and `CHANGELOG.md`.

## Where things are

| Path | Contents |
|------|----------|
| `CAD/bicopter/PLAN.md` | **The input:** the airframe specification. What is given, requirements (R0–R16), acceptance checks, and what is not specified yet |
| `CAD/bicopter/BUILD.md` | Deferred build phase: wiring, bought parts, bench tests |
| `CAD/bicopter/params.py` | Every shared dimension, mass and flight figure. Change numbers here, not in generated files |
| `CAD/bicopter/PART/` | One folder per part: generator and checks (`pod.py`), generated SolidCraft scripts (`*.json`) |
| `CAD/bicopter/requirements.json` | Craft-wide criteria that every part iteration inherits, and the commands that measure them |
| `CAD/bicopter/components.py` | Every physical item (printed, stock, bought) and the software, with the CAD bodies or git files behind each; `python3 CAD/bicopter/components.py` checks that every body is accounted for |
| `CAD/bicopter/estimates.json` | Every estimate, its range, and how to settle it in the build phase |
| `CAD/bicopter/craft.py` | Writes `craft.json`, the simulator's craft, from the CAD parts |
| `report/tool` | Runs iterations: criteria, analyses, trials, faults, ranges, reports. Commands: `report/README.md` |
| `report/store/` | Iteration database and files. **Local to this machine, not in git** |
| `sim/`, `sim/bicopter/` | Duct CFD; ArduPilot SITL flight model |
| `wiki/` | Engineering and aerospace knowledge (see above) |

When sources disagree: `params.py` is the current design, `PLAN.md` what it must achieve, the wiki the knowledge behind it. Report the disagreement; do not silently pick one.

## Before designing

1. `cd report && ./tool show bicopter/PART/N` for the part's latest iteration, or `./tool serve` to browse them all.
2. Read `PLAN.md` and the part's entries in `params.py`. Keep `PLAN.md` a high-level specification: put solutions in `params.py` and the part folder, and reasons in the wiki.
3. Read what the wiki says about the part's function, loads, materials and analysis methods.
4. State the one question this iteration answers.

## Developing a part

Run from `report/`, with `R=bicopter/PART/N`. Follow this order.

| Step | Command | Done when |
|------|---------|-----------|
| 1. Open | `./tool iter new CAD/bicopter/PART` | You have read what it prints: the parent's notes, failed criteria and open estimates, and the items left open for this part (by the parent, or owed by other parts) |
| 2. Set criteria | `./tool criteria get $R > FILE`, edit, `./tool criteria set $R < FILE` | Intent, hypothesis and limits are written, each limit with its `basis`. Each item left open is either checked by a criterion or planned to be carried or dropped |
| 3. Write the plan | `CAD/bicopter/PART/plan.json`, copied to `cases/` in `$(./tool iter path $R)` | It lists the steps that make every result, and a deliberate fault for each new check. Its scripts are in the part's folder, so git has them |
| 4. Compare concepts | `./tool try $R NAME --set POD.wall=0.8`, then `./tool trials $R` | At least two real alternatives are compared, or you have said why there is only one |
| 5. Baseline and lock | `./tool run $R --project`, then `./tool criteria lock $R` | Criteria are locked. They cannot change afterwards |
| 6. Run the design | `./tool run $R` | Every criterion has a current result |
| 7. Test the checks | `./tool faults $R` | Every fault is caught |
| 8. Test the estimates | `./tool ranges $R` | You know which estimates could overturn a pass |
| 9. Report | `./tool block add`, `./tool report check $R`, `./tool report build $R` | The check lists no problems, including every view and author block that `requirements.json` names (`views`, `report.blocks`): when a report is found to lack something, add it there, not to memory. Nothing is left under Not finished: Before you decide holds only what the person must judge. The report is for a person: figures with labels carry it, text is the verdict, risks and what was not checked, and reasoning links to the wiki. What a later iteration needs goes in an `open` block: answers to the items left, and new ones (not checked, next, owed to another part) |
| 10. Capture | Update the wiki with the rationale and what was learned | Someone could learn it without opening the iteration |
| 11. Hand over | Start with the decisions from Before you decide, then summarise the result and recommend the next iteration | **Stop.** The person requests the next iteration |

The plan's format is at the top of `report/trials.py`, and the estimates' format at the top of `report/estimates.py`. A new part's script follows `CAD/bicopter/tilt-pod/pod.py` and uses the shared checks in `report/cadcheck.py`.

### Keeping it fast

- Run the cheapest check that could reject the design first: arithmetic, then geometry and overlaps, then FEM, then flights.
- While exploring, limit runs with `--only STEP`. Run the full plan once the design has settled.
- Let the caches work. Use `--again` and `--full` only before a review or when a kept result is in doubt.
- Calculate what adds up, such as mass and centre of mass. Do not fly the simulator to learn a sum.
- Run long commands in the background and write the report's text meanwhile.
- Stop refining an analysis once its error is small beside the range of the estimates it rests on.

### Keeping it honest

- A trial is not evidence; only `tool run` on the real design is.
- Never loosen a limit, edit a check or widen an allowance to turn a failure into a pass. If the check is wrong, fix it and say so in the report.
- After changing a check of a locked iteration, run `./tool impact $R` to see which criteria it moved, and give the reason with `./tool note add $R --agent --check FILE <<< WHY`.
- Cite numbers as `{{file:key}}` references, never typed by hand.
- Mark every assumption `estimate` or `measured`. New guesses go in `estimates.json` with a range.
- Size faults just past the limit, so that they show the check would notice a small error.
- Test a fix on its own before crediting it.
- Never record a note as a person's, or mark an iteration abandoned yourself. Your own note takes `./tool note add --agent`. A person goes on by asking for the next iteration; there is no accept or reject.

## Improving the process

Tooling is part of the job, but it follows from part work.

- When a step is repeated by hand, fails confusingly or costs far more time than it informs, note it in the report and propose a fix at hand-over.
- Change `report/` in its own task, not in the middle of an iteration, because a changed check can make results out of date.
- Add a test to `report/test_store.py` or `report/test_cadcheck.py` with each tool change, and update `report/README.md`.
- Record what changed and whether it helped in the wiki's `design-iteration-store.md`. Commands belong in the README, reasons and findings in the wiki, rules for agents here.

```
cd report
python3 test_all.py                                        # both suites in parallel, about 5 s; the CAD tests skip without SolidCraft
cd ../wiki && python3 scripts/wiki_check.py broken
```

## Environment

- CAD and layout checks need SolidCraft 0.53.0: set `SOLIDCRAFT_CLI` or put `solidcraft-cli` on `PATH`. Before saying it is missing, look in `~/tools/`. Structural checks need `ccx` and Gmsh, flights an ArduPilot SITL build (`sim/bicopter/README.md`), and PDFs Google Chrome.
- If a tool is missing, say which checks could not run. Never report them as passed.
- The store's database has one owner, the `tool serve` server, which the first `tool` command starts. Reach the store only through `./tool`, never by opening `report/store/droneship.db`, not even to read it. Commands on different iterations may run at once. If one waits on another's transaction, `report/README.md` (One owner) says how to see which.
- Each machine has its own store, so the same address can be a different iteration elsewhere. Check an iteration's title and date before relying on it. If a part's newest iteration is on another machine, rebuild its evidence here from the part's folder: open an iteration, then run its plan, faults and ranges.

## Design decisions to keep

- The props stay ducted (Gemfan D4-5). Do not recommend open props as the default.
- The balloon carries about 90% of the craft's own weight, as a working target, not a requirement. Thrust lifts the payload: never size the balloon for it. Without the balloon the craft only has to make a controlled emergency landing; that landing, with payload, sizes thrust and mass.
- The structure is non-conductive: printed ABS parts and a glass-fibre tie tube (ABS replaced PETG on 2026-12-16, by the owner's decision). Small steel parts such as the axles and wire feet are allowed.

## Git

Never commit report output (`report/iterations/`, `report/store/`). When and how much of it to keep is undecided.

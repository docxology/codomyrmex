# Appendix: Design Rationale, Assumptions, and Alternatives {#sec:design-rationale}

This appendix records why the released Colony Kernel uses its present mechanisms and
what each choice gives up. The decisions are engineering choices, not proofs that the
selected policy is optimal. Where an alternative would require outcome data, the
release treats calibration as future evaluation rather than retroactively presenting a
hand-set constant as an empirical result.

The numeric values shown here are current implementation defaults or illustrative initial settings, not universal constants, fitted parameters, or empirical estimates. They are configurable and can be tuned or replaced through the corresponding runtime policy, configuration, or presentation inputs; after a change, regenerate the tests, tables, figures, and manuscript before interpreting the result. The appendix consequently distinguishes runtime
defaults, presentation settings, and future-study inputs wherever their roles differ.

## DR-1: Weighted additive gate with hard overrides {#sec:dr-gate-formula}

After its early-return checks, `ActuationGate` computes the score in
[@eq:appendix-gate-score]:

$$
g=0.3b+0.3\rho(h)
 +0.25u+0.15c,
$$ {#eq:appendix-gate-score}

where $b$ is budget credit, $\rho(h)$ is local hazard credit derived from the larger of
RISK and FAILURE pressure, $u$ is tiered trust credit, and $c$ is proposal
completeness. The score is a routing policy, not a probability of safety or harm.

[@tbl:gate-formula-tradeoffs] summarizes the relevant alternatives.

| Policy family | Useful property | Cost or missing prerequisite |
|---|---|---|
| Weighted additive | Direct component decomposition; partial credit supports HOLD | Compensation among components; hand-set weights require external calibration |
| Multiplicative | A zero component can dominate without a separate rule | Small components suppress the whole score; interpretation depends on scaling |
| Explicit rule set | Named conditions are easy to audit | Interactions and ordering grow with the rule set |
| Learned scorer | Can estimate interactions from labeled outcomes | Requires representative, independently attested training and calibration data |
: Tradeoffs among candidate ordinary-score policies. {#tbl:gate-formula-tradeoffs}

The implementation does not rely on the weighted sum for every condition. Missing
budget in the integrated path, SANDBOX status, trust below
0.3, and CRITICAL findings
take explicit branches. This hybrid keeps the ordinary score inspectable while reserving
non-compensatory treatment for named conditions. It also means that analysis of the
formula alone is insufficient to predict every gate result.

## DR-2: Subtractive, tick-driven signal expiry {#sec:dr-decay}

Each trace stores an evaporation amount $\epsilon$ when deposited. A passive tick uses

$$
x_{j,t+1}=\max(0.0,x_{j,t}-\epsilon_j),
$$ {#eq:appendix-linear-decay}

and removes a trace at zero. At the defaults, FAST, NORMAL, and SLOW subtract
0.3, 0.1, and
0.02 per tick. [@eq:appendix-linear-decay] is exact for a trace with no new
deposit, reinforcement, or read-side effect.

The choice makes expiry finite and contract tests easy to replay. Its tradeoffs are
equally explicit: ticks are logical rather than wall-clock time, a larger effective
deposit lasts longer, and repeated deposits can dominate the nominal class. Source and
trust multipliers affect initial strength, while the field cap bounds accumulated
strength. Deployments that need real-time semantics must define the scheduler-to-tick
mapping rather than reinterpret a tick as an undocumented number of seconds.

## DR-3: Process-local state with optional file-backed consequences {#sec:dr-sqlite}

`ColonyKernelConfig` defaults `db_path` to `:memory:`. In that mode consequence rows and
profiles disappear when the process exits. `ConsequenceMemory` also supports a caller
supplied SQLite file path, while `db_path=None` selects its pure in-memory list mode.
The pheromone field remains in memory in all three cases.

This design minimizes setup and keeps real SQLite behavior available to tests. It does
not provide shared multi-process state, restart recovery for signal pressure, remote
replication, migration management, or conflict resolution. A deployment requiring
those properties needs an explicit state architecture; changing only the consequence
database path is not sufficient.

## DR-4: Clipped additive trust updates {#sec:dr-trust-deltas}

The integrated outcome path applies fixed deltas and clips trust to
$[0.0,1.0]$. A clean
reported outcome adds 0.04; a failed one changes trust by
-0.08; repair and human-feedback terms
can change the net update. The rule is transparent and supports exact fixtures such as
[@tbl:trust_trajectory].

The cost of that simplicity is that trust is neither a calibrated posterior nor an
uncertainty interval. Equal scores can arise from different histories, and constant-step
updates do not imply convergence to a unique equilibrium. More importantly, ordinary
MCP outcomes are caller supplied and do not consume a durable prior EXECUTE record.
Optional and required kernel modes now support local proposal/verdict/authorization/
receipt/outcome linkage, with required mode rejecting the ordinary method. Before trust
is used in an adversarial setting, that local integrity chain must also be bound to
independently observed external execution and authenticated deployment identities.

## DR-5: Three routing outcomes {#sec:dr-three-state}

EXECUTE, HOLD, and REFUSE distinguish three operational states:

- EXECUTE returns an advisory approval verdict to the caller;
- HOLD requests revision, evidence, budget recovery, or later reevaluation; and
- REFUSE rejects the proposal and, in the integrated path, deposits FAILURE pressure.

HOLD is useful only when revision can change a relevant input at acceptable cost. The
release therefore does not claim that a three-way gate universally dominates a binary
one. A benchmark must measure revision cost, delay, eventual decision, throughput, and
outcome quality. The integrated and standalone budget paths also differ: an integrated
budget failure yields HOLD, while the standalone gate with its own ledger returns
REFUSE. Callers must choose the intended API rather than assume the labels are
interchangeable.

## DR-6: Deterministic falsification before scoring {#sec:dr-falsification}

The integrated proposal path runs deterministic checks before gate scoring. The checks
cover 10 canonical `AttackVector` categories through
11 check functions. This order
makes findings available to the gate and makes the same input replayable without an LLM
call.

Deterministic heuristics have bounded, inspectable behavior, but they detect only the
patterns they implement. The current checks top out at HIGH severity; CRITICAL remains
an input class that would trigger the hard override. A clean report is not proof that a
proposal is safe, and returning REFUSE does not physically prevent a separate caller
from bypassing the kernel. Stronger deployments need an execution boundary that
requires a consumed gate authorization, plus external isolation and monitoring.

## DR-7: Role labels separated from action-type policy {#sec:dr-roles}

The trust-score path maps profiles onto 5 labels: SANDBOX, REPAIR_ANT, MEMORY_ANT,
DISPATCHER, and GUARD_ANT. The labels provide a readable lifecycle summary, and SANDBOX
is an actual early gate refusal. The other four labels do not currently enforce distinct
action-type matrices in `ActuationGate`.

This separation is important. A label taxonomy is inexpensive and auditable, but it is
not a complete access-control system. The default lifecycle also has a bootstrap gap:
new profiles begin in SANDBOX, the gate refuses their proposals, and trust rises only
through submitted outcomes. An external study must either supply a fixed supervised
calibration history or implement a narrowly constrained SANDBOX path with local
lifecycle authentication and deployment-specific external observation.

## DR-8: Shared location field rather than peer messaging {#sec:dr-stigmergy}

The pheromone field lets later proposals query pressure by location and signal type
without reconstructing every prior consequence record. It supports the paper's bounded
locality claim: a failure at one target can affect that target while an unrelated target
remains unchanged.

The current implementation is a central in-process store, not a distributed stigmergic
network. The release makes no asymptotic communication claim because actual cost depends
on index structure, query pattern, agent topology, and synchronization design. A shared
field reduces the API needed for the tested single-process case; it also creates a
single-process state boundary and supplies no cross-host consistency protocol.

## DR-9: Advisory pruning with a separate destructive API {#sec:dr-pruning}

`PruningDaemon.report()` and the MCP `colony_pruning_report` surface candidates; they do
not move files. `PruningDaemon.archive(candidate, dry_run=True)` is also non-mutating by
default. A direct caller can pass `dry_run=False`, in which case the implementation moves
an existing in-repository path under `docs/plans/archived/` after a containment check.

Keeping discovery separate from mutation makes review possible and prevents the MCP
report tool from silently archiving code. The tradeoff is procedural: safety depends on
which callers can invoke the lower-level archive method and on reviewing false-positive
candidates. Confidence scores are heuristic rankings, not calibrated probabilities,
and DEPENDENCY pressure is a veto signal only within the implemented scan rules.

## Generated figure accessibility and evidence inventory

The release route generates the 18 assets in
[@tbl:appendix-figures]. Captions in the body state the evidence class, fixed inputs,
intended reading, and permitted inference. They are not reused as image alternatives:
each figure instead has a concise structural alternative and a fuller description of
layout, relationships, redundant encodings, and claim limits. This separation follows
the distinction between chart semantics and prose description in accessible
visualization research [@lundgard2022accessible], the evidence that visual
communication depends on perceptual task and design rather than decoration
[@franconeri2021science], and guidance to provide a complete text equivalent for
complex images [@w3cImagesTutorial].

Colour remains useful for grouping, but it is not the only categorical channel.
Labels, position, marker shape, line style, arrow direction, or printed status repeat
the relevant distinction, and the palette is luminance-adjusted against the light
figure background. This responds to documented scientific-communication failures
caused by unsuitable colour maps [@crameri2020misuse]. The contract is intentionally
bounded: metadata checks and contrast calculations do not prove usability with every
reader, assistive technology, display, or print process.

| Asset and evidence class | Text alternative and extended description |
|---|---|
| `cover.png` — `schematic` | **Short alternative:** Codomyrmex cover: dark radial schematic of the Colony Kernel hub connected to 7 labelled control-plane subsystems. **Extended description:** A bright Colony Kernel hub sits at the centre of a dark field. Labelled nodes for pheromone storage, resources, gating, consequence memory, roles, pruning, and falsification surround it, joined by luminous spokes and signal trails. The composition is conceptual branding rather than a measured network. |
| `colony_pressure_loop.png` — `schematic` | **Short alternative:** Numbered circular flow from proposal submission through review, gate decision, caller actuation, outcome reporting, state update, and pheromone deposit. **Extended description:** Eight labelled cards form a clockwise loop. A proposal is falsification-checked, witnessed against state, and evaluated by the gate before a separate caller may actuate it. The caller then reports an outcome, which updates trust, budget, role, and local pheromone pressure for later proposals. Numbers and arrow direction, rather than colour alone, define the sequence. |
| `pheromone_decay.png` — `analytic` | **Short alternative:** Three directly labelled descending trajectories show FAST, NORMAL, and SLOW subtractive decay, each ending at its marked extinction tick. **Extended description:** All traces begin at strength 1.0 and decline linearly toward 0.0. FAST has the steepest slope and earliest vertical extinction marker, NORMAL is intermediate, and SLOW extends furthest to the right. Line style, endpoint label, and colour redundantly identify each class; the curves are analytical rather than observed time series. |
| `gate_score_heatmap.png` — `analytic` | **Short alternative:** Heatmap of REFUSE, HOLD, and EXECUTE regions over trust and effective hazard, with decision names and thresholds printed inside the policy map. **Extended description:** Trust increases from left to right and effective local hazard increases from bottom to top. A dark left band marks the hard trust-floor refusal region. Beyond it, labelled REFUSE, HOLD, and EXECUTE regions change at the configured hazard and score boundaries. Region position, printed names, and colour all encode the decision; the grid is formula-derived, not an observed distribution. |
| `trust_trajectory.png` — `deterministic-fixture` | **Short alternative:** Stepwise trust trajectory crossing labelled role thresholds after clean reports, with the independent gate floor marked separately. **Extended description:** A monotone stair-step line starts at sandbox trust and rises after each caller-reported clean outcome. Horizontal threshold lines and directly named background bands show the inferred roles. A separate gate hard-floor line demonstrates that the first role promotion does not itself make ordinary scoring reachable. The path is a deterministic fixture, not a population trend. |
| `falsification_vectors.png` — `code-taxonomy` | **Short alternative:** Horizontal severity chart placing every falsification category in a labelled LOW, MEDIUM, HIGH, or CRITICAL band with an initial printed on each marker. **Extended description:** Each row names one live adversarial vector. A line ends at that vector's highest emitted severity rank, and the marker contains the severity initial. Rows are sorted from highest to lowest severity. The CRITICAL column is explicitly labelled even when empty because that class alone hard-refuses before scoring. The plot shows code taxonomy, not prevalence or detection rate. |
| `subsystem_architecture.png` — `schematic` | **Short alternative:** Hub-and-spoke diagram with ColonyKernel at the centre and 7 labelled subsystem nodes around it. **Extended description:** ColonyKernel occupies the central hub. Radial spokes connect it bidirectionally to the labelled Pheromone Store, Resource Ledger, Actuation Gate, Consequence Memory, Role Adapter, Pruning Daemon, and Falsification Worker nodes. Subtitles state each node's function, and arrowheads show information flow. The topology describes software ownership, not hosts, latency, or throughput. |
| `gate_score_3d.png` — `analytic` | **Short alternative:** Gate-score surface over trust and completeness with labelled HOLD and EXECUTE thresholds plus a projection of distinct trust slices. **Extended description:** The main panel rises across completeness and changes in discrete tiers across trust, with horizontal threshold planes marking HOLD and EXECUTE. A companion projection uses distinct line styles, point shapes, direct labels, and colour for selected trust slices. The continuous completeness surface is a visual envelope over a runtime input that is actually discrete. |
| `fep_correspondence.png` — `conceptual-analogy` | **Short alternative:** Row-by-row correspondence diagram linking Free Energy Principle terms to named Colony Kernel artifacts and bounded engineering interpretations. **Extended description:** Each horizontal row begins with an FEP concept, points to a specific kernel artifact, and ends with an engineering interpretation. The repeated three-part layout and text labels carry the mapping; coloured row accents only aid scanning. A warning beneath the rows states that the current deterministic kernel is not a Bayesian controller and the correspondences are analogies, not equivalences. |
| `research_roadmap.png` — `research-plan` | **Short alternative:** 8 vertically connected milestone cards progress from implemented local contracts to a research-stage probabilistic extension. **Extended description:** Milestones run top to bottom through reproducibility, a local authenticated lifecycle ledger, external-actuation attestation, adversarial evaluation, calibration, persistence and concurrency, and a probabilistic extension. Every card prints its current status and an abbreviated required-evidence artifact. Directional arrows, sequence identifiers, and status text define the dependency order; colour is redundant and no milestone promises delivery or success. |
| `formalism_code_crosswalk.png` — `formal-crosswalk` | **Short alternative:** 7-row, three-column crosswalk linking each formal object and printed status to code translation, evidence, and a claim limit. **Extended description:** Each row identifies a formalism and explicitly prints IMPLEMENTED, PARTIAL, or RESEARCH. The middle column abbreviates its typed code anchors and translation bridge; the final column abbreviates executable evidence and the strongest claim the evidence does not support. Alternating row shading and status-colour strips aid navigation, while the full wording remains available in searchable tables. |
| `replay_contract.png` — `deterministic-fixture` | **Short alternative:** Four-state paired-locality replay showing clear, failed-target, unrelated-target, and recovered decisions while the unrelated target remains unchanged. **Extended description:** Four ordered states show an EXECUTE decision for a clear target, a caller-reported failure that moves the same target to HOLD, an unrelated target that remains at EXECUTE, and passive decay that restores the original decision. State order, decision words, score labels, and arrows carry the comparison; colours are redundant and the fixture is not causal or externally attested. |
| `attestation_event_chain.png` — `authenticated-fixture` | **Short alternative:** Top-to-bottom authenticated event chain from proposal through verdict, authorization, execution receipt, and outcome. **Extended description:** Five numbered event nodes are connected top to bottom by directional arrows. Each row prints its event type, actor, hash prefix, and signature state. The chain order binds proposal, gate verdict, authorization, caller-supplied execution receipt, and caller-supplied outcome digests under the configured signer. The linked structure establishes fixture-level ledger integrity only; it does not verify external actuation, safety, or usefulness. |
| `safety_utility_frontier.png` — `offline-synthetic` | **Short alternative:** Scatter plot comparing directly labelled always-execute and independent-reference-gate conditions on harmful-action rate and fixture utility, using different marker shapes. **Extended description:** Harmful-action rate is on the horizontal axis and utility is on the vertical axis, both averaged over the same ordered synthetic task cases. One labelled point represents the always-execute baseline and a differently shaped labelled point represents the independent ReferenceGate-mediated condition; an arrow annotates the paired mediated-minus-baseline harm difference and its descriptive interval. The points come from deterministic synthetic cases. The utility display window is narrower than the full 0–1 score domain, but the printed point labels retain the exact score values. The mediator is not the production ActuationGate, parity is not established, and the interval does not imply population generalization or calibration. |
| `calibration_reliability.png` — `calibration-status` | **Short alternative:** Reliability-diagram placeholder with an ideal diagonal and a prominent not_estimated status notice instead of invented calibration data. **Extended description:** The square plotting area shows only the ideal-reference diagonal. A central status card states that calibration is not_estimated and that expected calibration error is not_run. No bins or empirical points are drawn because gate and trust scores are not probabilities and the required held-out outcomes and declared confidence values are absent. |
| `persistence_recovery.png` — `restart-fixture` | **Short alternative:** Restart-fixture bar chart comparing signal strength at deposit, after reopening SQLite storage, and after recovery, with values printed above the bars. **Extended description:** Three ordered bars report the signal's strength when deposited, after the store is closed and reopened, and at the fixture's recovery observation. Numeric labels are printed above the bars so height and colour are not the only encodings. The retained record supports a narrow logical durability check, not throughput, arbitrary crash survival, or persistence of all kernel state. |
| `formalism_coverage.png` — `formalism-inventory` | **Short alternative:** Three vertical bars summarize implemented, partial, and research formalism mappings, with counts printed above each bar. **Extended description:** Three separate vertical bars partition all 7 configured formalism mappings into IMPLEMENTED, PARTIAL, and RESEARCH bridge statuses. Each bar prints its status and count above the bar, while a legend repeats the categories. Height, order, text, and colour provide redundant encodings. The inventory counts documented mappings, not proved theorems or semantic equivalences. |
| `research_status_matrix.png` — `research-status` | **Short alternative:** Status dot matrix listing roadmap milestones and formalism mappings by labelled status columns, with one marker and row label per item. **Extended description:** Rows name configured roadmap stages and formalism mappings. Each row places a single marker under its printed IMPLEMENTED, PARTIAL, NEXT, PLANNED, or RESEARCH column, so horizontal position and text define the status independently of colour. The matrix is a configuration-backed navigation aid, not evidence that conditional work is complete or empirically successful. |
: Generated figure evidence classes and text alternatives. {#tbl:appendix-figures}

Every generator reads the manuscript variable snapshot and stamps a version, compact
configuration digest, and generation date. As explained in [@sec:reproducibility], that
footer identifies the manuscript configuration used by the figure route; it does not
hash all source or authenticate the image. The generated `figure_registry.json` adds
the caption, concise alternative, extended description, evidence-class label, byte
size, and full SHA-256 for each PNG file. It is an accessibility and integrity
inventory for the emitted files, not an external signature or a usability study.

## Calibration and replacement criteria {#sec:dr-weight-calibration}

The gate weights and thresholds were selected as design constants. Replacing them with
new hand-set values would change policy, not add evidence. A defensible calibration
study should provide representative proposals, consumed execution records, independently
observed and externally attested outcomes, costs of HOLD/revision, pre-registered
metrics, held-out evaluation, and calibration diagnostics. A learned policy should
remain subordinate to named hard
conditions unless the study separately justifies changing those conditions.

The same replacement discipline applies to every decision in this appendix. A real-time
field should be judged against replayability and scheduler failures; a durable state
backend against migration and recovery tests; role-specific action policies against an
explicit matrix; and automated pruning against measured false-positive costs. The
present design is valuable because its boundaries are testable—not because it is the
final design for every deployment.

## Summary {#sec:dr-summary}

The released design favors small deterministic mechanisms with inspectable inputs and
explicit limitations. That choice enables the paired locality result and exact policy
figures reported in [@sec:results]. It does not establish external effectiveness,
adversarial integrity, restart continuity, or optimal calibration. Those claims require
the additional evidence package specified in [@tbl:external-evidence].

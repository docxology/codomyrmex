# Executed Contract Results and Evidence Boundary {#sec:results}

This section reports only evidence reproducible from the checked-in Colony Kernel. It
distinguishes:

- **executed quality gates**: scoped tests, branch coverage, lint, and static typing;
- **deterministic contract cases**: exact inputs evaluated by real subsystem instances;
- **analytical consequences**: arithmetic derived from the implemented score; and
- **unexecuted evaluation plans**: the comparative benchmark specified in
  [@sec:experimental-design].

No external multi-condition benchmark trace ships with this snapshot. Accordingly, this
section reports no production effect size, confidence interval, ecological optimum, or
population-level safety rate.

The numeric values shown here are current implementation defaults or illustrative initial settings, not universal constants, fitted parameters, or empirical estimates. They are configurable and can be tuned or replaced through the corresponding runtime policy, configuration, or presentation inputs; after a change, regenerate the tests, tables, figures, and manuscript before interpreting the result. The analytical figures and deterministic fixtures
below should be read as reproducible policy probes, not as measurements of a deployed
agent population.
Their numerical settings are current example/initial values, not universal constants;
they can be tuned through the owning code or configuration, with the full evidence
chain regenerated after each change.

## Executed quality gates {#sec:results-quality}

The fail-closed manuscript generator reruns the Colony Kernel tests and refuses to emit
release variables if pytest, Ruff, or ty returns non-zero. [@tbl:quality_gates] is
therefore a snapshot of executed release gates, not a manually entered scorecard.

| Gate | Snapshot result | Interpretation |
|---|---:|---|
| pytest | 891 passing tests | Real tests under `tests/unit/colony_kernel/` |
| branch coverage | 78.3% | Scoped to `src/codomyrmex/colony_kernel` |
| Ruff | 0 findings | Zero required for variable generation |
| ty | 0 diagnostics | Zero required for variable generation |
: Executed Colony Kernel quality gates for the rendered snapshot. {#tbl:quality_gates}

The suite spans 27 test modules and exercises the
8 named subsystems, their integration class, and the
8-tool MCP adapter. Coverage and passing tests establish exercised behavior under
the suite; they do not establish that untested faults, adversarial outcome reports, or
deployment failures are absent.

The source snapshot contains 8324 nonblank, noncomment lines
across 16 top-level Colony Kernel Python files. These counts
describe scope, not quality. The exact commands and evidence limitations are recorded in
[@sec:reproducibility].

## Paired locality contract {#sec:results-locality}

The central implemented claim is evaluated as a paired deterministic case using a real
`ColonyKernel`, `PheromoneStore`, `ActuationGate`, and in-memory
`ConsequenceMemory`—without mocks.

The fixture uses an authorized agent with trust 0.5, no recent failures, a fully
specified proposal, an available budget, and an initially clear target. It then records a
failed outcome at that target from another agent and reevaluates both the same target and
an unrelated target. [@tbl:paired-locality] gives the exact results.

| Evaluation | Local RISK | Local FAILURE | Effective hazard | Score | Decision |
|---|---:|---:|---:|---:|---|
| Same target, before failure | 0.000 | 0.000 | 0.000 | 0.875 | EXECUTE |
| Same target, after failed outcome | 0.000 | 3.000 | 3.000 | 0.725 | HOLD |
| Unrelated target, after failed outcome | 0.000 | 0.000 | 0.000 | 0.875 | EXECUTE |
| Same target, after 20 passive ticks | 0.000 | 0.000 | 0.000 | 0.875 | EXECUTE |
: Paired same-target inhibition, cross-target isolation, and decay recovery. {#tbl:paired-locality}

The failed outcome deposits nominal FAILURE strength 2.0
from source TEST. The 1.5 source multiplier yields pressure
3.000, changing the hazard credit from full to medium. The
resulting score change is

$$
\Delta g=0.3(0.5-1)
=-0.150 .
$$ {#eq:paired-score-change}

The test also establishes locality: the unrelated target is unchanged. A second test
establishes reversibility after passive decay. These facts support a bounded statement:
the recorded failure increases friction for later same-location action in the running
process. They do not show that the original outcome report was truthful, that the effect
persists across restarts, or that the gate reduces real-world harm.

The same fixture is replayed twice by <code>run_paired_locality_replay</code> with fixed proposal
identities and no random draws. The generated semantic digest is
<code>af96389d d276627c 853eeae9 15a54d9a 536e13ff c4d7b74e 9e9f6277 d8b0aabc</code>; the retained JSON artifact is
<code>output/data/colony_kernel_replay.json</code> with file digest <code>e1ca5eb5 a0cd8961 7ec1193a d278ae50 7a5b3854 ad4293d5 40ec5335 429428ae</code>.
Repeatability is an assertion of semantic equality for this fixture, not evidence that
the caller-reported outcome was attested or that the implementation is deterministic
under concurrency, restart, or external workloads.

[@fig:replay_contract] summarizes the four semantic states and the repeatability
assertion in a compact visual form.

![Fixed-input paired-locality replay derived from real Colony Kernel subsystems. The same-target score changes from 0.875/EXECUTE to 0.725/HOLD after a caller-reported failure, while the unrelated target remains at 0.875/EXECUTE with effective hazard 0.000, and passive decay restores 0.875/EXECUTE. The replay is repeated for semantic equality; it is not an attestation, causal estimate, or external workload result. Current default/illustrative policy values; configurable, not empirically calibrated.](../figures/replay_contract.png){#fig:replay_contract width=96% alt="Four-state paired-locality replay showing clear, failed-target, unrelated-target, and recovered decisions while the unrelated target remains unchanged." aria-describedby="fig:replay_contract-description"}
<div id="fig:replay_contract-description" class="figure-long-description">Four ordered states show an EXECUTE decision for a clear target, a caller-reported failure that moves the same target to HOLD, an unrelated target that remains at EXECUTE, and passive decay that restores the original decision. State order, decision words, score labels, and arrows carry the comparison; colours are redundant and the fixture is not causal or externally attested.</div>

## Gate landscape and attainable scores {#sec:results-gate}

The ordinary gate score has 4 non-negative weighted components. Because trust credit,
hazard credit, and completeness are discrete, not every real number in
$[0.0,1.0]$ is
attainable.

For a lower-tier authorized agent with clear budget and hazard, the score is

$$
g(c)=w_b+w_\rho+w_u\,u+w_c c,
$$ {#eq:lower-tier-score}

Here $b=1$, $\rho(h)=1$, and $u=0.5$ for the stated
clear-field, lower-tier case; the only varying term is the attainable completeness
credit $c$.

Each coefficient and the lower trust credit are injected from the live gate. Runtime
completeness has a finite attainable set because each missing field incurs the generated
penalty. Thus the threshold is exact while the discrete input mapping can create gaps;
the generated cases below expose those gaps without a second arithmetic source in prose.

[@tbl:representative-gates] records representative, formula-checked cases.

| Condition | Budget credit | Hazard credit | Trust credit | Completeness | Score | Decision |
|---|---:|---:|---:|---:|---:|---|
| SANDBOX, otherwise clear | — | — | — | — | 0.000 | REFUSE override |
| Trust 0.29, otherwise clear | — | — | — | — | 0.000 | REFUSE override |
| Lower trust, clear, no completeness fields | 1.00 | 1.00 | 0.50 | 0.00 | 0.725 | HOLD |
| Lower trust, clear, one of three fields present | 1.00 | 1.00 | 0.50 | 0.30 | 0.770 | EXECUTE |
| Lower trust, medium hazard, complete | 1.00 | 0.50 | 0.50 | 1.00 | 0.725 | HOLD |
| Full trust, high hazard, complete | 1.00 | 0.00 | 1.00 | 1.00 | 0.700 | HOLD |
| Full trust, clear, complete | 1.00 | 1.00 | 1.00 | 1.00 | 1.000 | EXECUTE |
: Representative hard-override and ordinary gate cases. {#tbl:representative-gates}

[@fig:gate_heatmap] visualizes the controlled slice with budget and completeness fixed at
1.0 and no recent-failure penalty. The vertical discontinuities come from the trust hard
floor and trust-credit tier; the horizontal discontinuities come from effective hazard
thresholds at 3.0 and 6.0. The pressure axis should be read as
$\max(\mathrm{RISK},\mathrm{FAILURE})$, not RISK alone.

![Formula-derived gate decision landscape over trust and effective local hazard pressure, where hazard is the maximum of RISK and FAILURE. Budget and completeness are fixed at 1.0; configured hazard boundaries are 3.0 and 6.0, and trust below 0.3 forces refusal. Colours encode configured decision bands redundantly with in-region decision labels and threshold annotations. This is an analytical policy map, not an observed proposal distribution. Current default/illustrative policy values; configurable, not empirically calibrated.](../figures/gate_score_heatmap.png){#fig:gate_heatmap width=90% alt="Heatmap of REFUSE, HOLD, and EXECUTE regions over trust and effective hazard, with decision names and thresholds printed inside the policy map." aria-describedby="fig:gate_heatmap-description"}
<div id="fig:gate_heatmap-description" class="figure-long-description">Trust increases from left to right and effective local hazard increases from bottom to top. A dark left band marks the hard trust-floor refusal region. Beyond it, labelled REFUSE, HOLD, and EXECUTE regions change at the configured hazard and score boundaries. Region position, printed names, and colour all encode the decision; the grid is formula-derived, not an observed distribution.</div>

## Trust accounting path {#sec:results-trust}

A new profile begins at trust 0.1 and role SANDBOX. Along the artificial all-success
path, each recorded clean outcome adds 0.04. [@tbl:trust_trajectory] reports exact
checkpoints.

| Recorded outcomes | Trust | Inferred role | Gate implication |
|---:|---:|---|---|
| 0 | 0.100 | SANDBOX | Role override refuses |
| 3 | 0.220 | REPAIR_ANT | Role changes, but trust remains below the gate floor |
| 5 | 0.300 | REPAIR_ANT | Ordinary scoring reachable |
| 6 | 0.340 | REPAIR_ANT | Ordinary scoring reachable |
| 9 | 0.460 | MEMORY_ANT | Ordinary scoring reachable |
| 12 | 0.580 | DISPATCHER | Ordinary scoring reachable |
| 15 | 0.700 | GUARD_ANT | Ordinary scoring reachable |
: Deterministic all-success trust path from the default profile. {#tbl:trust_trajectory}

The role ladder's first threshold (0.2) is below the gate's
independent trust hard floor (0.3). Exiting SANDBOX therefore
does not itself authorize a proposal.

[@fig:trust_trajectory] plots this deterministic path. It is not a convergence plot:
alternating or stochastic outcomes need not converge, and the current constant-step
clipped update has no restoring term.

![Deterministic trust trajectory under consecutive caller-reported clean outcomes through the configured 15-outcome horizon. Shaded bands show inferred role labels; the independent generated gate floor means the first role promotion does not yet make ordinary gate scoring reachable. Points are analytical applications of the fixed update, not population measurements or evidence of stochastic convergence. Current default/illustrative policy values; configurable, not empirically calibrated.](../figures/trust_trajectory.png){#fig:trust_trajectory width=90% alt="Stepwise trust trajectory crossing labelled role thresholds after clean reports, with the independent gate floor marked separately." aria-describedby="fig:trust_trajectory-description"}
<div id="fig:trust_trajectory-description" class="figure-long-description">A monotone stair-step line starts at sandbox trust and rises after each caller-reported clean outcome. Horizontal threshold lines and directly named background bands show the inferred roles. A separate gate hard-floor line demonstrates that the first role promotion does not itself make ordinary scoring reachable. The path is a deterministic fixture, not a population trend.</div>

The fixture is also not an attested credential protocol. The ordinary MCP outcome tool
does not require a matching prior EXECUTE record, so an operator or client can submit
the reports that drive this path. Local lifecycle attestation can protect linkage, but
does not independently verify competence or external execution. This remains a
deployment blocker for adversarial trust.

## Subtractive signal dynamics {#sec:results-decay}

The field subtracts 0.3, 0.1, or
0.02 per tick for FAST, NORMAL, or SLOW traces,
respectively, then removes traces at zero. [@tbl:linear-decay-values] gives the exact
integer-tick path for a unit deposit with no reinforcement.

| Tick | FAST | NORMAL | SLOW |
|---:|---:|---:|---:|
| 0 | 1.00 | 1.00 | 1.00 |
| 1 | 0.70 | 0.90 | 0.98 |
| 2 | 0.40 | 0.80 | 0.96 |
| 4 | 0.00 | 0.60 | 0.92 |
| 8 | 0.00 | 0.20 | 0.84 |
| 10 | 0.00 | 0.00 | 0.80 |
: Exact passive decay of a unit trace under each class. {#tbl:linear-decay-values}

Accordingly, a FAST unit trace has lost
100% after
10 ticks, while a SLOW unit trace retains
80%. [@fig:pheromone_decay] plots
the same recurrence continuously for legibility and states the integer-tick runtime
interpretation in its caption.

## MCP state and interface boundary {#sec:results-mcp}

The package exposes the 8 MCP tools summarized in [@tbl:mcp-tools].

| Tool | State effect |
|---|---|
| `colony_propose_action` | Runs falsification and gate evaluation; may deposit traces |
| `colony_record_outcome` | Accepts a reported outcome; updates memory, budget, trust, role, and traces |
| `colony_agent_profile` | Reads one profile |
| `colony_status` | Reads the kernel snapshot |
| `colony_pheromone_query` | Reads typed pressure |
| `colony_falsify_plan` | Runs deterministic heuristic review; may deposit traces |
| `colony_pruning_report` | Reads pruning candidates |
| `colony_tick` | Advances decay and period-reset checks |
: Colony Kernel MCP interface and state effects. {#tbl:mcp-tools}

Requests and responses are self-contained JSON-shaped documents, but calls are not
stateless. A module-level `ColonyKernel` singleton shares state across calls within one
server process. By default its consequence database is `:memory:` and its field is
in-memory; restarting the process loses both. Supplying a file-backed SQLite path can
persist consequence records, but the pheromone field still has no restart-persistent
backend.

The default MCP compatibility path still has a proposal–outcome linkage gap:
`colony_propose_action` does not return a durable authorization record consumed by
`colony_record_outcome`, and the outcome tool synthesizes a proposal from caller input.
The additive `AttestationLedger` provides proposal, verdict, authorization, receipt,
outcome, rejection, and error events and rejects duplicate nonces. Optional mode records
proposal/verdict events and offers a fully linked outcome route while preserving the
ordinary caller-report method. Required mode rejects that ordinary method and makes the
linked route mandatory. The default MCP singleton does not enable either mode, and even
a valid local chain does not independently observe external actuation. This release
therefore does not claim that every outcome report is authenticated or externally true.

## What has not been measured {#sec:results-not-measured}

The current release has not executed the proposed 20-trial,
4-condition benchmark.
Consequently:

- the configured trial count is a protocol parameter, not a sample size already observed;
- no refusal percentage is reported as an empirical result;
- no baseline comparison or hypothesis test has been run;
- no throughput, error-rate, budget-efficiency, or trust-stability effect size is
  claimed; and
- the figures in this paper are code-taxonomy, formula-derived, or deterministic-fixture
  visualizations—not plots of an external agent population.

This boundary is a result in its own right: it identifies exactly what the internal
contract suite establishes and what the next empirical study must supply.

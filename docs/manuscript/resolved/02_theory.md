# Operational Semantics and Verified Invariants {#sec:theory}

This section states the mathematical properties that follow from the checked-in
implementation. It deliberately separates three kinds of statement:

1. **implementation invariants**, which follow directly from the recurrence and gate
   arithmetic;
2. **deterministic contract cases**, which are exercised by tests; and
3. **hypotheses**, which require external workloads or calibrated outcome data.

The gate score is a design score, not a probability of safety. The trust process is a
bounded accounting rule, not a Bayesian posterior. No claim below establishes production
safety, optimality, differential privacy, or long-run ecological convergence.

The numeric values shown here are current implementation defaults or illustrative initial settings, not universal constants, fitted parameters, or empirical estimates. They are configurable and can be tuned or replaced through the corresponding runtime policy, configuration, or presentation inputs; after a change, regenerate the tests, tables, figures, and manuscript before interpreting the result. The equations in this section state consequences of
the current implementation; they are not a claim that the selected constants are
universal or empirically calibrated.
Notation is fixed in [@sec:supplemental-notation]; in particular, $h$ denotes hazard,
$\rho$ denotes risk clearance, and $f_n$ denotes human feedback.

## Capped local signal field {#sec:theory-field}

Let $J_t \subseteq \mathcal L \times \mathcal K$ be the finite set of compound
location–signal keys present at tick $t$, where $\mathcal K$ contains `FAILURE`,
`SUCCESS`, `RISK`, `NEED`, `DEPENDENCY`, and `HUMAN_PRIORITY`. Over any finite
analysis horizon, choose a finite universe $J$ containing the keys that appear and
represent an absent or deleted key by zero. The projected field state is then

$$
x_t \in [0.0,M]^J,\qquad M=10.0 .
$$ {#eq:field-state}

This capped non-negative cube is a complete metric space under the supremum metric
and a complete lattice under the coordinate-wise order. It is not a vector space:
negative scaling and unrestricted addition leave the state space.

For key $j$, let $\epsilon_{j,t}>0$ be the evaporation amount stored for that key
during step $t$, and let $d_{j,t}\geq 0$ be the effective deposits applied during
the step, after source and trust multipliers. A redeposit may replace the stored decay
class; when it does not, write the constant amount as $\epsilon_j$. With the convention
“evaporate, then deposit,” the implemented update can be represented as

$$
x_{j,t+1}
=
\min\!\left(M,\,
\max(0.0,x_{j,t}-\epsilon_{j,t})+d_{j,t}
\right).
$$ {#eq:field-recurrence}

The 3 configured evaporation amounts are
$\epsilon_{\mathrm{FAST}}=0.3$,
$\epsilon_{\mathrm{NORMAL}}=0.1$, and
$\epsilon_{\mathrm{SLOW}}=0.02$ strength units per
tick. A caller may deposit at another point in the scheduler cycle, so exact within-tick
values depend on operation order; the range and monotonicity results below do not.

**Lemma 1 (range invariance).** If $x_{j,0}\in[0.0,M]$, then
$x_{j,t}\in[0.0,M]$ for every finite sequence of non-negative deposits.

*Proof.* The inner maximum is non-negative and the outer minimum is at most $M$.
Induction over $t$ completes the argument. $\square$

**Lemma 2 (passive linear decay).** With no deposits and a fixed stored decay
amount $\epsilon_j$ for $n$ ticks,

$$
x_{j,t+n}=\max(0.0,x_{j,t}-n\epsilon_j).
$$ {#eq:passive-linear-decay}

*Proof.* Apply the subtract-and-floor operation repeatedly. Before the first floor
event, exactly $\epsilon_j$ is removed per tick; after the value reaches zero, further
applications leave it at zero. $\square$

A trace with current strength $x_{j,t}$ therefore disappears after at most

$$
N_{\mathrm{extinct}}(x_{j,t},\epsilon_j)=
\left\lceil \frac{x_{j,t}}{\epsilon_j}\right\rceil
$$ {#eq:finite-extinction}

ticks without reinforcement. This is finite forgetting, not exponential half-life.
For a unit trace, FAST, NORMAL, and SLOW disappear after
4, 10, and
50 discrete ticks,
respectively (the ceiling matters when $x_{j,t}/\epsilon_j$ is not integral).

![Analytical trajectories of a 1.0-strength trace under the implemented subtractive decay rule. Each curve is $x_{j,t}=\max(0.0,x_{j,0}-\epsilon_j t)$, with no deposits, reads, or reinforcement. Vertical markers show continuous extinction points; the runtime updates at integer ticks and removes values at or below zero. Distinct dash patterns and direct endpoint labels identify the decay classes without relying on colour. Current default/illustrative policy values; configurable, not empirically calibrated. Parameters are generated from the manuscript snapshot.](../figures/pheromone_decay.png){#fig:pheromone_decay width=88% alt="Three directly labelled descending trajectories show FAST, NORMAL, and SLOW subtractive decay, each ending at its marked extinction tick." aria-describedby="fig:pheromone_decay-description"}
<div id="fig:pheromone_decay-description" class="figure-long-description">All traces begin at strength 1.0 and decline linearly toward 0.0. FAST has the steepest slope and earliest vertical extinction marker, NORMAL is intermediate, and SLOW extends furthest to the right. Line style, endpoint label, and colour redundantly identify each class; the curves are analytical rather than observed time series.</div>

## From reported failure to local gate pressure {#sec:theory-local-pressure}

The witness retains prospective `RISK` and caller-reported `FAILURE` as separate channels. The
gate uses their maximum as effective local hazard pressure:

$$
h_t(\ell)=
\max\!\left(
x_{(\ell,\mathrm{RISK}),t},
x_{(\ell,\mathrm{FAILURE}),t}
\right).
$$ {#eq:effective-hazard}

The risk-clearance component is the piecewise function

$$
\rho(h)=
\begin{cases}
1.0, & 0.0\leq h<3.0,\\
0.5, & 3.0\leq h<6.0,\\
0.0, & h\geq 6.0.
\end{cases}
$$ {#eq:risk-clearance}

**Proposition 1 (local monotonicity).** Holding all other gate inputs fixed,
increasing either `RISK` or `FAILURE` pressure at the proposal target cannot increase
the gate score.

*Proof.* The maximum in [@eq:effective-hazard] is coordinate-wise non-decreasing, while
$\rho(h)$ in [@eq:risk-clearance] is non-increasing. Its gate coefficient is positive.
$\square$

**Deterministic paired case.** A caller-reported failed outcome deposits a base-strength
2.0 `FAILURE` signal from source `TEST`. The source
multiplier 1.5 produces effective pressure
3.000. For an authorized lower-tier agent with a complete proposal, clear budget,
and no prior pressure, the ordinary score changes from

$$
g_{\mathrm{clear}}=w_b b+w_\rho\rho(h_{\mathrm{clear}})+w_u u+w_c c
=w_b(1)+w_\rho(1)+w_u(0.5)+w_c(1)=0.875
$$ {#eq:paired-clear-score}

to

$$
g_{\mathrm{failed}}=w_b b+w_\rho\rho(h_{\mathrm{failed}})+w_u u+w_c c
=w_b(1)+w_\rho(0.5)+w_u(0.5)+w_c(1)=0.725 .
$$ {#eq:paired-failure-score}

Thus the same-target decision changes from EXECUTE to HOLD, while an otherwise identical
proposal at another target remains at 0.875. An executed
integration test checks all three
claims. Passive decay eventually restores the clear-field score. This is the precise
implemented meaning of “harder to pass after local failure”; it is neither permanent nor
a proof that deception is prevented.

## Gate arithmetic and hard overrides {#sec:theory-gate}

For proposals that reach ordinary scoring,

$$
g=0.3b+0.3\rho(h)+0.25u+0.15c,
$$ {#eq:theory-gate-score}

where $b\in\{0.0,1.0\}$,
$\rho(h)\in\{0.0,0.5,1.0\}$,
$u$ uses the generated trust-credit tiers and optional
0.25 recent-failure penalty, and $c$ is generated from zero
through 3 missing fields with a
0.35 penalty per field.

Four checks can bypass ordinary thresholding:

- an unaffordable proposal returns HOLD in the integrated kernel and REFUSE in
  standalone gate use;
- `SANDBOX` returns REFUSE;
- trust below 0.3 returns REFUSE; and
- a CRITICAL falsification finding returns REFUSE.

Otherwise $g\geq0.75$ yields EXECUTE,
$0.5\leq g<0.75$ yields HOLD,
and $g<0.5$ yields REFUSE.

**Proposition 2 (score boundedness).** Every ordinary score is in
$[0.0,1.0]$.

*Proof.* Every component is in $[0.0,1.0]$, every coefficient is non-negative, and the
coefficients sum to 1.0. The implementation additionally clips the sum to
$[0.0,1.0]$.
$\square$

**Proposition 3 (component monotonicity).** On the ordinary path, improving budget
approval, risk clearance, trust credit, or completeness while holding the other
components fixed cannot reduce $g$. Increasing local hazard or activating the
recent-failure penalty cannot increase $g$.

These are arithmetic monotonicity statements. They do not imply that $g$ is calibrated
to real-world harm. Such calibration would require linked proposals, independently
observed and externally attested outcomes, representative workloads, and held-out
evaluation.

[@fig:gate_score_3d] visualizes the exact score tiers and the continuous completeness
envelope used only to make the discontinuities legible.

![Analytical gate-score surface with budget and local hazard clearance fixed at 1.0. The implementation's trust hard floor and trust-credit tiers are shown; completeness is plotted continuously as a visual envelope even though runtime completeness is discrete. Threshold planes identify the configured HOLD and EXECUTE boundaries. This is formula-derived, not an empirical risk surface. Current default/illustrative policy values; configurable, not empirically calibrated.](../figures/gate_score_3d.png){#fig:gate_score_3d width=92% alt="Gate-score surface over trust and completeness with labelled HOLD and EXECUTE thresholds plus a projection of distinct trust slices." aria-describedby="fig:gate_score_3d-description"}
<div id="fig:gate_score_3d-description" class="figure-long-description">The main panel rises across completeness and changes in discrete tiers across trust, with horizontal threshold planes marking HOLD and EXECUTE. A companion projection uses distinct line styles, point shapes, direct labels, and colour for selected trust slices. The continuous completeness surface is a visual envelope over a runtime input that is actually discrete.</div>

### What HOLD can and cannot establish {#sec:theory-hold}

A third decision can be useful when revision supplies information, but it does not
automatically dominate a binary gate. Let $L_E(z)$ and $L_R(z)$ be expected losses
from EXECUTE and REFUSE at observed state $z$. Let $C_H$ be revision cost and let
$Z'$ be the evidence available after revision. HOLD has lower expected loss only when

$$
C_H+\mathbb E\!\left[\min\{L_E(Z'),L_R(Z')\}\mid z\right]
<
\min\{L_E(z),L_R(z)\}.
$$ {#eq:hold-value-condition}

The current implementation returns actionable evidence requests, but it does not
estimate any term in [@eq:hold-value-condition]. HOLD is therefore an auditable design
choice and a future empirical hypothesis, not a proved optimum.

## Trust as bounded evidence accounting {#sec:theory-trust}

For recorded outcome $n$, trust follows

$$
\tau_{n+1}=\operatorname{clip}_{[0.0,1.0]}(\tau_n+\Delta_n),
$$ {#eq:trust-update}

with

$$
\delta_{\mathrm{test}}(n)=
\begin{cases}
+0.04, & \text{tests pass},\\
-0.08, & \text{tests fail}
\end{cases},
\qquad
\delta_{\mathrm{repair}}=-0.05,
\qquad
\Delta_n=\delta_{\mathrm{test}}(n)
+\delta_{\mathrm{repair}}\,\mathbf 1_{\mathrm{repair}}(n)
+0.03f_n,\qquad f_n\in[-1.0,1.0].
$$ {#eq:trust-delta}

This proves boundedness by construction. It does not prove convergence. With continuing
random non-zero increments, a clipped constant-step process can continue moving
indefinitely.

If tests pass independently with probability $p_{\mathrm{pass}}$, with no repairs and neutral human
feedback, the expected *unclipped* increment is

$$
\mathbb E[\Delta]=0.04p_{\mathrm{pass}}+-0.08(1-p_{\mathrm{pass}}).
$$ {#eq:trust-drift}

The drift is zero at $p=0.667$, positive above it, and negative below it. This is a
balance point for expected increments—not a unique trust equilibrium—because the update
contains no state-dependent restoring term.

Starting from $\tau_0=0.1$, an all-success path adds
0.04 per outcome until clipping. The first
3 recorded successes satisfy the generated promotion
contract for `REPAIR_ANT`. This is a deterministic path claim,
not an expected hitting time for an imperfect agent. Moreover, the ordinary MCP path
accepts caller-reported outcomes without linking them to a prior EXECUTE decision.
Optional and required local attestation modes can enforce lifecycle linkage, but they do
not make a submitted outcome an independent observation of competence. The
three-record bootstrap must therefore be treated as supervised evidence, not autonomous
proof of competence.

The integrated gate now holds a reference to the same `ConsequenceMemory` used by the
kernel. 3 recent failures reduce trust credit by
0.25 before weighting. This wiring
property and its score effect are contract-tested.

## Privacy and integrity boundary {#sec:theory-privacy}

The released mechanism is deterministic and does not provide differential privacy.
Under replacement adjacency, one record can change a trust increment from its maximum
$+0.07$ to its minimum $-0.16$, so the one-step global sensitivity is at most

$$
\Delta_{\mathrm{replace}}=0.23 .
$$ {#eq:trust-replacement-sensitivity}

Clipping may reduce the realized difference near a boundary but does not lower this
global bound. Any future noisy release would also need an explicit adjacency relation,
composition accounting across repeated queries, and a utility analysis
[@dwork2014algorithmic].

The more immediate integrity issue is the boundary between ledger authentication and
external observation. The ordinary `colony_record_outcome` path constructs a proposal
from caller input and requires no outstanding, matching, previously EXECUTEd proposal.
Optional or required kernel attestation instead binds and consumes a local
authorization/receipt chain. Even there, the ledger authenticates submitted lifecycle
events; it does not independently observe the external action or establish that the
action was safe. Trust and local pressure therefore remain evidence about recorded
events, not independently verified ground truth. This limitation bounds every causal
and security claim in the manuscript.

## Verified claims and open hypotheses {#sec:theory-summary}

[@tbl:formal-claim-status] separates proved implementation properties, deterministic
contract cases, open empirical hypotheses, and claims that are false for this release.

| Statement | Status | Evidence required |
|---|---|---|
| Field values remain in $[0,10.0]$ | Proved implementation invariant | Recurrence and saturation tests |
| A passive trace decays linearly and disappears in finite ticks | Proved implementation invariant | Exact tick tests |
| More same-target RISK or FAILURE pressure cannot increase the ordinary score | Proved arithmetic invariant | Monotonicity and paired integration tests |
| One canonical failed outcome moves the paired lower-tier case from 0.875/EXECUTE to 0.725/HOLD | Verified deterministic case | Real subsystem integration test |
| Gate score lies in $[0.0,1.0]$ | Proved arithmetic invariant | Component ranges and clip |
| Trust lies in $[0.0,1.0]$ | Proved implementation invariant | Clipped update |
| The gate lowers production harm | Open empirical hypothesis | Linked, externally attested, representative trials |
| HOLD improves decisions | Open value-of-information hypothesis | Revision-cost and outcome study |
| The ecology converges or is optimal | Not established | A specified stochastic model and external validation |
| Published trust is differentially private | False for the current release | A randomized mechanism and privacy accounting |
: Epistemic status of the formal claims. {#tbl:formal-claim-status}

The result is intentionally narrower than an abstract theory of agent societies. It is
a checkable contract for this implementation and a map of what must be measured before
stronger claims are warranted.

# Task Coordination — Technical Specification

**Version**: v1.0.0 | **Status**: Active | **Last Updated**: March 2026

## Overview

Provides consensus mechanisms, leader election algorithms, and task scheduling for multi-agent coordination. Designed for collaborative decision-making and dependency-aware workflow execution.

## Architecture

Three independent subsystems: (1) `VotingMechanism` / `ConsensusBuilder` for agreement, (2) four `LeaderElection` implementations for coordinator selection, and (3) `TaskManager` with a `TaskQueue` (min-heap) and `DependencyGraph` (adjacency lists) for scheduling.

## Key Classes

### `VotingMechanism`

| Method | Parameters | Returns | Description |
| --- | --- | --- | --- |
| `create_proposal` | `title, description, proposer_id, deadline, metadata` | `Proposal` | Create a proposal for voting |
| `cast_vote` | `proposal_id, voter_id, vote: VoteType, reason` | `Vote` | Cast YES/NO/ABSTAIN vote |
| `tally_votes` | `proposal_id, total_voters: int` | `VotingResult` | Compute result using quorum and threshold |

### `ConsensusBuilder`

| Method | Parameters | Returns | Description |
| --- | --- | --- | --- |
| `propose_value` | `key, agent_id, value` | `None` | Submit a proposed value for a key |
| `check_consensus` | `key, total_agents` | `Any or None` | Returns value if convergence threshold met |
| `reach_consensus` | `key, agents, value_fn, max_rounds` | `Any or None` | Iterative rounds until consensus or limit |

### `BullyElection` / `RingElection` / `RandomElection`

| Method | Parameters | Returns | Description |
| --- | --- | --- | --- |
| `elect` | `agents: list[CollaborativeAgent]` | `ElectionResult` | Run election, return leader ID and metadata |

### `RotatingLeadership`

| Method | Parameters | Returns | Description |
| --- | --- | --- | --- |
| `rotate` | — | `CollaborativeAgent or None` | Advance to next leader in rotation |
| `get_current_leader` | — | `CollaborativeAgent or None` | Current leader without rotation |

### `TaskManager`

| Method | Parameters | Returns | Description |
| --- | --- | --- | --- |
| `submit` | `task: Task` | `str` | Enqueue with priority and dependency tracking |
| `get_next_task` | `agent: CollaborativeAgent` | `Task or None` | Capability-matched, dependency-ready assignment |
| `complete_task` | `result: TaskResult` | `None` | Mark complete, notify callbacks, clean graph |
| `run_workflow` | `agents, on_progress` | `dict[str, TaskResult]` | Auto-assign and execute all queued tasks |

Submission on the workflow's event loop wakes idle workers even while other
tasks are running. While work is both queued and running, the scheduler
also rechecks agents every 100 ms for new capabilities and for workers that
became idle after unrelated work. An empty queue needs no periodic wakeup.
A task ID must be unique among queued and running jobs.
Resubmitting a terminal ID replaces the previous result or cancellation.
A dependency then waits for the new attempt.

Blocked jobs are set aside while looking for lower-priority prerequisites.
Failed or cancelled dependencies cause a failed result without executing the
dependent. The scheduler checks again after notifying completion observers,
which may submit recovery work. If no worker can run a task and the queue has
stopped changing, the workflow reports unresolved dependencies or unavailable
agents. Cancelling a workflow releases its assignments and waits for worker
cleanup.

### `DependencyGraph`

| Method | Parameters | Returns | Description |
| --- | --- | --- | --- |
| `get_ready_tasks` | `completed: set[str]` | `list[str]` | Tasks with all dependencies satisfied |
| `has_cycle` | — | `bool` | DFS cycle detection |

## Dependencies

- **Internal**: `collaboration.agents.base`, `collaboration.exceptions`, `collaboration.models`, `collaboration.protocols`
- **External**: Standard library only (`asyncio`, `heapq`, `random`, `logging`, `uuid`)

## Constraints

- `VotingMechanism` requires quorum in [0, 1] and threshold in [0, 1]; raises `ValueError` otherwise.
- `TaskQueue` uses negated priority for max-heap behavior on Python's min-heap.
- `TaskManager.max_concurrent` limits active tasks per agent.
- Zero-mock: real data only, `NotImplementedError` for unimplemented paths.

## Error Handling

- `ValueError` raised for invalid proposals, expired deadlines, or unknown protocols.
- `TaskNotFoundError` raised when completing an unknown task.
- `ElectionResult.success=False` with error message when no agents or no healthy agents available.
- All errors logged before propagation.

## Navigation

- **Self**: `SPEC.md`
- **Parent**: [../README.md](../README.md)
- **Readme**: [README.md](README.md)
- **Agents**: [AGENTS.md](AGENTS.md)
- **Repository Root**: [README.md](../../../../README.md)

#!/usr/bin/env python3
"""Replay measured checker regions with explicit body and coordinator dependencies."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import gzip
import hashlib
import heapq
import json
from pathlib import Path


@dataclass
class Trace:
    regions: list = field(default_factory=list)
    marks: dict = field(default_factory=lambda: defaultdict(list))
    calls: list = field(default_factory=list)
    ends: dict = field(default_factory=lambda: defaultdict(list))


def read_trace(path):
    trace = Trace()
    bodies = {}
    with gzip.open(path, "rt") as stream:
        for line in stream:
            tag, *values = line.split()
            parts = tuple(map(int, values))
            if tag == "CHECK_REGION":
                trace.regions.append(parts)
            elif tag == "CHECK_MARK":
                at, kind, body, parent, function, prepared = parts
                trace.marks[at].append((kind, body, parent, function, prepared))
                if kind == 1:
                    bodies[body] = function
                if kind == 2:
                    trace.ends[bodies[body]].append(at)
            elif tag == "CHECK_READY_CALL":
                trace.calls.append(parts)
            else:
                raise ValueError(f"{path}: unexpected trace row {line}")
    return trace


def completed_calls(trace, plain_only):
    isolated = {}
    for first, last, body, node, target, plain in trace.calls:
        completed = trace.ends.get(target, [])
        before = bisect_right(completed, first)
        if not before or plain_only and not plain:
            continue
        begin_resume = completed[before - 1]
        for index in range(first, last + 1):
            _, region_node, phase, _, region_body = trace.regions[index]
            if (region_body, region_node) == (body, node) and phase in (2, 3):
                isolated[index] = begin_resume
    return isolated


def select_bodies(trace, known):
    candidates = set()
    headers = False
    for marks in trace.marks.values():
        for kind, body, _, _, prepared in marks:
            if kind == 0:
                headers = True
            elif kind == 1 and headers and prepared:
                candidates.add(body)
    local_ns, transitions, previous = Counter(), Counter(), {}
    for index, (_, _, phase, ns, body) in enumerate(trace.regions):
        if body not in candidates:
            continue
        local = phase in (0, 1) or index in known
        if local:
            local_ns[body] += ns
        if body in previous and previous[body] != local:
            transitions[body] += 1
        previous[body] = local
    return {body for body in candidates
            if local_ns[body] >= 40_000 and local_ns[body] >= 5_000 * (transitions[body] + 1)}


@dataclass
class Task:
    lane: str
    ns: int
    inputs: frozenset


@dataclass
class Body:
    function: int
    parent: int
    demand: int
    previous: int
    prepared: bool
    lane: str = ""


class Graph:
    def __init__(self):
        self.tasks = []
        self.handoffs = 0
        self.work = defaultdict(Counter)

    def task(self, lane, ns, *inputs):
        safe = frozenset(item for item in inputs if item >= 0)
        assert all(item < len(self.tasks) for item in safe)
        self.tasks.append(Task(lane, ns, safe))
        return len(self.tasks) - 1


def make_graph(trace, policy, handoff_ns):
    relax = policy in ("plain", "no-new-rows", "selected", "private")
    known = completed_calls(trace, plain_only=policy == "plain") if relax else {}
    selected = select_bodies(trace, known) if policy == "selected" else None
    graph, live, completed = Graph(), {}, {}
    header = coordinator = last_root = -1
    last_body = -1
    for index in range(len(trace.regions) + 1):
        for kind, body, parent, function, prepared in trace.marks.get(index, ()):
            last_body = -1
            if kind == 0:
                assert not live
                header = coordinator = last_root = graph.task("barrier", 0, coordinator, last_root)
            elif kind == 1:
                demand = live[parent].previous if parent >= 0 else last_root
                eager = bool(prepared and header >= 0 and policy != "demand" and (selected is None or body in selected))
                previous = header if eager else demand
                live[body] = Body(function, parent, demand, previous, eager)
            elif kind == 2:
                state = live.pop(body)
                finish = graph.task("barrier", 0, state.previous, state.demand)
                if policy == "private" and header >= 0:
                    # Consumers use the body-local result. The ordered
                    # publisher can replay the canonical mutations later.
                    coordinator = graph.task("coordinator", handoff_ns, coordinator, finish)
                    graph.handoffs += 1
                completed[index] = finish if index not in completed else graph.task("barrier", 0, finish, completed[index])
                if state.parent >= 0:
                    live[state.parent].previous = finish
                else:
                    last_root = finish
        if index == len(trace.regions):
            break
        _, _, phase, ns, body = trace.regions[index]
        assert ns >= 0 and body in live
        state = live[body]
        early = header >= 0
        # A known call can still depend on the previously captured callee
        # publication. Treat its earlier completion as an explicit input.
        prior_callee = completed[known[index]] if index in known else -1
        local = early and (phase in (0, 1) or policy == "private" or index in known)
        if selected is not None and body not in selected:
            local = False
        lane = "worker" if local else "coordinator"
        graph.work[state.function][lane] += ns
        graph.work[state.function]["prepared"] = state.prepared
        if last_body == body and state.lane == lane and prior_callee < 0:
            task = graph.tasks[state.previous]
            assert state.previous == len(graph.tasks) - 1 and task.lane == lane
            task.ns += ns
            continue
        if policy != "private" and state.lane and state.lane != lane:
            graph.handoffs += 1
            ns += handoff_ns
        if local:
            state.previous = graph.task(lane, ns, state.previous, prior_callee)
        else:
            coordinator = graph.task(lane, ns, coordinator, state.previous, state.demand)
            state.previous = coordinator
        state.lane = lane
        last_body = body
    assert not live
    return graph


def simulate(graph, jobs):
    tasks = graph.tasks
    waiting = [len(task.inputs) for task in tasks]
    downstream = [[] for _ in tasks]
    critical = [0 for _ in tasks]
    for index in range(len(tasks) - 1, -1, -1):
        critical[index] += tasks[index].ns
        for pred in tasks[index].inputs:
            downstream[pred].append(index)
            critical[pred] = max(critical[pred], critical[index])
    ready = {lane: [] for lane in ("barrier", "coordinator", "worker")}

    def release(index):
        heapq.heappush(ready[tasks[index].lane], (-critical[index], index))

    for index, count in enumerate(waiting):
        if not count:
            release(index)
    capacity = {"coordinator": 1, "worker": jobs - 1}
    worker_count = capacity["worker"]
    done, now = 0, 0
    running = []

    def finish(index):
        nonlocal done
        done += 1
        for child in downstream[index]:
            waiting[child] -= 1
            if not waiting[child]:
                release(child)

    while done < len(tasks):
        while ready["barrier"]:
            _, index = heapq.heappop(ready["barrier"])
            finish(index)
        for lane in capacity:
            while capacity[lane] and ready[lane]:
                _, index = heapq.heappop(ready[lane])
                heapq.heappush(running, (now + tasks[index].ns, index))
                capacity[lane] -= 1
        if not running:
            assert done == len(tasks)
            break
        now = running[0][0]
        while running and running[0][0] == now:
            _, index = heapq.heappop(running)
            capacity[tasks[index].lane] += 1
            finish(index)
    assert capacity == {"coordinator": 1, "worker": worker_count}
    return now, max(critical)


POLICIES = ("demand", "ordered", "plain", "no-new-rows", "selected", "private")


def measure(path, requested):
    trace = read_trace(path)
    phases = Counter()
    for _, _, phase, ns, _ in trace.regions:
        phases[phase] += ns
    policies = {}
    for policy in requested:
        rows = []
        charges = (0, 1000, 5000, 20000) if policy == "private" else (0, 200, 500, 1000)
        for overhead in charges:
            graph = make_graph(trace, policy, overhead)
            counts = Counter(task.lane for task in graph.tasks)
            time = Counter()
            for task in graph.tasks:
                time[task.lane] += task.ns
            for jobs in (2, 4, 8):
                ns, bound = simulate(graph, jobs)
                rows.append(dict(jobs=jobs, handoff_ns=overhead, elapsed_ms=ns / 1e6,
                                 critical_ms=bound / 1e6, worker_ms=time["worker"] / 1e6,
                                 coordinator_ms=time["coordinator"] / 1e6,
                                 tasks=dict(counts), handoffs=graph.handoffs,
                                 worker_functions=sum(cost["worker"] > 0 for cost in graph.work.values())))
                if policy == "demand" and overhead == 0:
                    assert ns == sum(phases.values())
                elif overhead == 0:
                    assert ns <= sum(phases.values())
        policies[policy] = rows
    strict = make_graph(trace, "ordered", 0)
    hot = sorted(strict.work.items(), key=lambda item: item[1]["worker"], reverse=True)[:30]
    return dict(trace_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                bodies=sum(row[0] == 1 for marks in trace.marks.values() for row in marks),
                prepared_bodies=sum(row[0] == row[4] == 1 for marks in trace.marks.values() for row in marks),
                regions=len(trace.regions), serial_ms=sum(phases.values()) / 1e6,
                phase_ms={phase: ns / 1e6 for phase, ns in phases.items()}, policies=policies,
                hot_bodies=[dict(function=fn, worker_ms=cost["worker"] / 1e6,
                                 coordinator_ms=cost["coordinator"] / 1e6,
                                 prepared=bool(cost["prepared"])) for fn, cost in hot])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("traces", type=Path, nargs="+")
    parser.add_argument("--policy", choices=POLICIES, action="append")
    args = parser.parse_args()
    args.out.write_text(json.dumps([measure(path, args.policy or POLICIES) for path in args.traces], indent=2) + "\n")


if __name__ == "__main__":
    main()

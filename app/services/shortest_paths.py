"""Recognize and repair a heap-based Dijkstra relaxation and parent walk.

Match the structure of statements, with consistent variable renaming. Leave
unrecognized blocks alone. Submitted programs are never evaluated.
"""

import ast
from dataclasses import dataclass, field


@dataclass
class Plan:
    findings: list = field(default_factory=list)
    edits: list = field(default_factory=list)
    proofs: list = field(default_factory=list)

    def add(self, node, title, reason, action, severity="High"):
        self.findings.append(
            dict(
                line=node.lineno,
                title=title,
                severity=severity,
                category="algorithm",
                explanation=reason,
                why_problem=reason,
                suggested_improvement=action,
            )
        )

    def apply(self, source):
        lines = source.split("\n")
        for start, end, replacement in sorted(self.edits, reverse=True):
            lines[start:end] = replacement
        return "\n".join(lines)


def match(pattern, actual, names):
    """Bind template identifiers to simple names, never arbitrary expressions."""
    if isinstance(pattern, ast.Name) and pattern.id.startswith("_"):
        if not isinstance(actual, ast.Name):
            return False
        if pattern.id not in names and actual.id in names.values():
            return False
        return names.setdefault(pattern.id, actual.id) == actual.id
    if type(pattern) is not type(actual):
        return False
    if isinstance(pattern, ast.AST):
        return all(
            match(v, getattr(actual, k), names) for k, v in ast.iter_fields(pattern)
        )
    if isinstance(pattern, list):
        return len(pattern) == len(actual) and all(
            match(a, b, names) for a, b in zip(pattern, actual)
        )
    return pattern == actual


LOOP = ast.parse("""
while _pq:
    _d, _u = heapq.heappop(_pq)
    for _v, _weight in _graph[_u]:
        _new = _d + _weight
        if _new <= _dist[_v]:
            _dist[_v] = _new
            _parent[_v] = _u
            _ways[_v] = (_ways[_v] + 1) % _mod
            heapq.heappush(_pq, (_new, _v))
""").body[0]

WALK = ast.parse("""
for _i in range(_n):
    _path = []
    _node = _i
    while _node != -1:
        _path.append(_node)
        _node = _parent[_node]
    _paths.append(_path)
""").body[0]


def indent(lines, node):
    line = lines[node.lineno - 1]
    return line[: len(line) - len(line.lstrip())]


def plan_repairs(source):
    plan = Plan()
    lines = source.split("\n")
    for fn in ast.parse(source).body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        for index, loop in enumerate(fn.body):
            names = {}
            if not isinstance(loop, ast.While) or not match(LOOP, loop, names):
                continue
            before = fn.body[:index]

            # Require the source and path-count initializations in this scope.
            def find(template):
                pattern = ast.parse(template).body[0]
                for stmt in before:
                    trial = names.copy()
                    if match(pattern, stmt, trial):
                        names.update(trial)
                        return stmt
                return None

            if not (
                find("_ways = [0] * _n")
                and find("_ways[_source] = 1")
                and find("_dist[_source] = 0")
                and find("_parent = [-1] * _n")
            ):
                continue
            pop, neighbors = loop.body
            cond = neighbors.body[1]
            count = cond.body[2]
            push = cond.body[3]
            if (
                len({x.lineno for x in cond.body}) != 4
                or cond.lineno == cond.body[0].lineno
            ):
                continue
            # Keep exact user spelling, whitespace and comments outside changed lines.
            d, u, v, dist, ways, mod, new = (
                names[k] for k in ("_d", "_u", "_v", "_dist", "_ways", "_mod", "_new")
            )
            inner = indent(lines, count)
            outer = indent(lines, cond)
            plan.add(
                count,
                "Incorrect shortest-path count",
                "A shorter route replaces all longer routes. Adding one keeps obsolete counts and loses multiple shortest prefixes.",
                f"On improvement set {ways}[{v}] = {ways}[{u}]. On ties add {ways}[{u}] modulo {mod}.",
                "Critical",
            )
            plan.add(
                cond,
                "Equal distances requeue the vertex",
                "Processing a tied vertex again can propagate the same routes repeatedly.",
                "Push and update the parent only for a strict improvement.",
            )
            plan.add(
                pop,
                "Stale heap entries are processed",
                "A queued distance may have been superseded by a shorter one.",
                f"Skip the entry when {d} != {dist}[{u}].",
                "Medium",
            )
            plan.edits.extend(
                [
                    (
                        pop.end_lineno,
                        pop.end_lineno,
                        [
                            indent(lines, pop) + f"if {d} != {dist}[{u}]:",
                            outer + "continue",
                        ],
                    ),
                    (
                        cond.lineno - 1,
                        cond.lineno,
                        [outer + f"if {new} < {dist}[{v}]:"],
                    ),
                    (
                        count.lineno - 1,
                        count.end_lineno,
                        [inner + f"{ways}[{v}] = {ways}[{u}]"],
                    ),
                    (
                        push.end_lineno,
                        push.end_lineno,
                        [
                            outer + f"elif {new} == {dist}[{v}]:",
                            inner
                            + f"{ways}[{v}] = ({ways}[{v}] + {ways}[{u}]) % {mod}",
                        ],
                    ),
                ]
            )
            plan.proofs.append(
                "Counterexample: edges s→v (10), s→u (4), u→v (5). "
                "Assume the original count is correct. It records two routes to v, but only 4 + 5 = 9 is minimal. "
                "Contradiction. With positive weights, every shortest predecessor has smaller distance. "
                "Each shortest route has exactly one final edge, so replace counts on improvement and sum tied contributions modulo the configured modulus."
            )
            graph = find("_graph = [[] for _ in range(_n + 1)]")
            if graph:
                plan.add(
                    graph,
                    "Inconsistent vertex array sizes",
                    "Only the graph allocates a slot for vertex n. All other arrays stop at n − 1.",
                    "Allocate n adjacency lists for zero-based vertices.",
                    "Low",
                )
                plan.edits.append(
                    (
                        graph.lineno - 1,
                        graph.end_lineno,
                        [
                            indent(lines, graph)
                            + f"{names['_graph']} = [[] for _ in range({names['_n']})]"
                        ],
                    )
                )
            build = find("for _u, _v, _w in _edges:\n    _graph[_u].append((_v, _w))")
            if build and build.lineno != build.body[0].lineno:
                pad = indent(lines, build.body[0])
                unit = pad[len(indent(lines, build)) :]
                n = names["_n"]
                plan.add(
                    build,
                    "Missing graph precondition checks",
                    "Negative indices alias other vertices. Zero or negative weights invalidate the one-pass counting argument.",
                    "Require zero-based endpoints and positive weights for this counting variant.",
                    "Medium",
                )
                plan.edits.append(
                    (
                        build.lineno,
                        build.lineno,
                        [
                            pad + f"if not (0 <= {u} < {n} and 0 <= {v} < {n}):",
                            pad + unit + 'raise ValueError("Vertex outside the graph")',
                            pad + f"if {names['_w']} <= 0:",
                            pad
                            + unit
                            + 'raise ValueError("Counting requires positive weights")',
                        ],
                    )
                )
                plan.edits.append(
                    (
                        build.lineno - 1,
                        build.lineno - 1,
                        [
                            indent(lines, build)
                            + f"if not 0 <= {names['_source']} < {n}:",
                            pad + 'raise ValueError("Invalid source")',
                        ],
                    )
                )
            for stmt in fn.body[index + 1 :]:
                walk = names.copy()
                if not match(WALK, stmt, walk):
                    continue
                last = stmt.body[-1]
                path, paths = walk["_path"], walk["_paths"]
                plan.add(
                    last,
                    "Reversed paths and unreachable vertices",
                    "Following parents starts at the destination. An unreachable vertex incorrectly gets a singleton path.",
                    "Reverse each reachable path and use an empty list for an unreachable vertex.",
                )
                plan.edits.append(
                    (
                        last.lineno - 1,
                        last.end_lineno,
                        [
                            indent(lines, last)
                            + f"{paths}.append({path}[::-1] if {path}[-1] == {names['_source']} else [])"
                        ],
                    )
                )
                plan.proofs.append(
                    "For a single edge s→v, assume the original output starts at s. "
                    "The parent walk appends v first, contradicting that order. Reversing a chain ending at s restores source-first order."
                )
    return plan

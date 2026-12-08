"""Deterministic graph algorithms used by the roadmap planner.

For V vertices and E directed edges, traversals and Kahn sorting take O(V+E)
time and O(V+E) space. Priority sorting takes O((V+E) log V) time.
"""
from __future__ import annotations

import heapq
from collections import deque
from typing import Callable, Hashable, Iterable, Mapping


def _adjacency(graph, edge_filter: Callable[[dict], bool] | None = None) -> dict[Hashable, tuple[Hashable, ...]]:
    nodes = list(graph.nodes) if hasattr(graph, "nodes") else list(graph)
    result = {node: [] for node in nodes}
    if hasattr(graph, "edges"):
        for left, right, attrs in graph.edges(data=True):
            if edge_filter is None or edge_filter(attrs):
                result.setdefault(left, []).append(right)
                result.setdefault(right, [])
    else:
        for left, targets in graph.items():
            for target in targets:
                result.setdefault(left, []).append(target)
                result.setdefault(target, [])
    return {node: tuple(sorted(set(targets), key=str)) for node, targets in result.items()}


def kahn_topological_sort(graph, edge_filter=None) -> list[Hashable]:
    adjacency = _adjacency(graph, edge_filter)
    indegree = dict.fromkeys(adjacency, 0)
    for targets in adjacency.values():
        for target in targets:
            indegree[target] += 1
    ready = [node for node, degree in indegree.items() if degree == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        node = heapq.heappop(ready)
        order.append(node)
        for target in adjacency[node]:
            indegree[target] -= 1
            if indegree[target] == 0:
                heapq.heappush(ready, target)
    if len(order) != len(adjacency):
        raise ValueError("cycle detected; topological ordering is undefined")
    return order


def detect_cycle_dfs(graph, edge_filter=None) -> list[Hashable] | None:
    adjacency = _adjacency(graph, edge_filter)
    state: dict[Hashable, int] = {}
    stack: list[Hashable] = []
    def visit(node):
        state[node] = 1
        stack.append(node)
        for child in adjacency[node]:
            if state.get(child) == 1:
                return stack[stack.index(child):] + [child]
            if state.get(child, 0) == 0:
                found = visit(child)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None
    for node in sorted(adjacency, key=str):
        if state.get(node, 0) == 0:
            cycle = visit(node)
            if cycle:
                return cycle
    return None


def breadth_first_prerequisites(graph, skill, edge_filter=None) -> list[Hashable]:
    reverse = {node: [] for node in (graph.nodes if hasattr(graph, "nodes") else graph)}
    if hasattr(graph, "edges"):
        for source, target, attrs in graph.edges(data=True):
            if edge_filter is None or edge_filter(attrs):
                reverse.setdefault(target, []).append(source)
    else:
        for source, targets in graph.items():
            for target in targets:
                reverse.setdefault(target, []).append(source)
    if skill not in reverse:
        raise ValueError(f"unknown skill node: {skill}")
    queue = deque(sorted(reverse[skill], key=str))
    seen = set()
    output = []
    while queue:
        item = queue.popleft()
        if item in seen:
            continue
        seen.add(item)
        output.append(item)
        queue.extend(sorted(reverse.get(item, ()), key=str))
    return output


def transitive_dependencies(graph, skill, edge_filter=None) -> list[Hashable]:
    return breadth_first_prerequisites(graph, skill, edge_filter)


def priority_topological_sort(graph, priorities: Mapping[Hashable, float], edge_filter=None) -> list[Hashable]:
    adjacency = _adjacency(graph, edge_filter)
    indegree = dict.fromkeys(adjacency, 0)
    for targets in adjacency.values():
        for target in targets:
            indegree[target] += 1
    def key(node):
        return (-float(priorities.get(node, 0.0)), str(node))
    ready = [(key(node), node) for node, degree in indegree.items() if degree == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        _, node = heapq.heappop(ready)
        order.append(node)
        for target in adjacency[node]:
            indegree[target] -= 1
            if indegree[target] == 0:
                heapq.heappush(ready, (key(target), target))
    if len(order) != len(adjacency):
        raise ValueError("cycle detected; priority topological ordering is undefined")
    return order

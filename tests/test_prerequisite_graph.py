import copy
import json

import networkx as nx
import pytest

from src.skillgap.graph_algorithms import breadth_first_prerequisites, detect_cycle_dfs, kahn_topological_sort, priority_topological_sort
from src.skillgap.prerequisite_graph import (DEFAULT_PREREQUISITES_PATH, PrerequisiteGraphError,
    build_prerequisite_graph, direct_prerequisites, load_prerequisite_graph, serialize_graph, transitive_prerequisites)


def test_config_graph_and_queries_match_networkx():
    graph = load_prerequisite_graph()
    assert len(graph) == 10
    assert list(graph.edges("python"))
    assert "python" in transitive_prerequisites(graph, "deep_learning", mandatory_only=True)
    assert direct_prerequisites(graph, "machine_learning")
    assert "machine_learning" in graph.successors("python")
    order = kahn_topological_sort(graph, lambda edge: edge["type"] == "mandatory")
    assert set(order) == set(graph.nodes)
    positions = {node: order.index(node) for node in order}
    assert all(positions[u] < positions[v] for u, v, a in graph.edges(data=True) if a["type"] == "mandatory")
    nx_order = list(nx.topological_sort(graph.subgraph(graph.nodes).edge_subgraph(
        [(u, v) for u, v, a in graph.edges(data=True) if a["type"] == "mandatory"])))
    nx_rank = {node: i for i, node in enumerate(nx_order)}
    assert all(nx_rank[u] < nx_rank[v] for u, v, a in graph.edges(data=True) if a["type"] == "mandatory")
    assert set(transitive_prerequisites(graph, "deep_learning", mandatory_only=True)) == nx.ancestors(
        graph.edge_subgraph([(u, v) for u, v, a in graph.edges(data=True) if a["type"] == "mandatory"]), "deep_learning")
    assert set(serialize_graph(graph)["nodes"]) == set(graph)


def test_graph_rejects_cycle_self_loop_duplicate_and_unknown_node():
    config = json.loads(DEFAULT_PREREQUISITES_PATH.read_text(encoding="utf-8"))
    cyclic = copy.deepcopy(config)
    cyclic["skills"]["python"]["prerequisites"].append({"skill": "machine_learning", "minimum_proficiency": 50, "type": "mandatory"})
    with pytest.raises(PrerequisiteGraphError, match="cyclic mandatory"):
        build_prerequisite_graph(cyclic)
    self_loop = copy.deepcopy(config)
    self_loop["skills"]["python"]["prerequisites"].append({"skill": "python", "minimum_proficiency": 10, "type": "mandatory"})
    with pytest.raises(PrerequisiteGraphError, match="self-loop"):
        build_prerequisite_graph(self_loop)
    duplicate = copy.deepcopy(config)
    duplicate["skills"]["machine_learning"]["prerequisites"].append(copy.deepcopy(duplicate["skills"]["machine_learning"]["prerequisites"][0]))
    with pytest.raises(PrerequisiteGraphError, match="duplicate"):
        build_prerequisite_graph(duplicate)
    unknown = copy.deepcopy(config)
    unknown["skills"]["python"]["prerequisites"].append({"skill": "unknown", "minimum_proficiency": 1, "type": "mandatory"})
    with pytest.raises(PrerequisiteGraphError, match="unknown prerequisite"):
        build_prerequisite_graph(unknown)


def test_recommended_cycle_is_valid_and_not_used_by_mandatory_sort():
    config = json.loads(DEFAULT_PREREQUISITES_PATH.read_text(encoding="utf-8"))
    config["skills"]["statistics"]["prerequisites"].append({"skill": "machine_learning", "minimum_proficiency": 20, "type": "recommended"})
    graph = build_prerequisite_graph(config)
    order = kahn_topological_sort(graph, lambda edge: edge["type"] == "mandatory")
    rank = {node: order.index(node) for node in order}
    assert all(rank[u] < rank[v] for u, v, attrs in graph.edges(data=True) if attrs["type"] == "mandatory")


def test_manual_algorithms_handle_empty_disconnected_and_ties():
    graph = nx.DiGraph()
    assert kahn_topological_sort(graph) == []
    assert detect_cycle_dfs(graph) is None
    graph.add_edges_from([("a", "c"), ("b", "c"), ("x", "y")])
    first = kahn_topological_sort(graph)
    second = priority_topological_sort(graph, {"a": 1, "b": 1, "x": 1, "y": 1})
    for order in (first, second):
        rank = {node: order.index(node) for node in order}
        assert all(rank[u] < rank[v] for u, v in graph.edges)
    assert first == kahn_topological_sort(graph)
    assert set(breadth_first_prerequisites(graph, "c")) == {"a", "b"}
    graph.add_edge("c", "a")
    assert detect_cycle_dfs(graph)
    with pytest.raises(ValueError, match="cycle"):
        kahn_topological_sort(graph)

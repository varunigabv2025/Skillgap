"""Load, validate, and query the configured skill prerequisite graph."""
from __future__ import annotations

import json
import argparse
from pathlib import Path
from typing import Any

import networkx as nx

from .data_validation import SKILLS
from .graph_algorithms import breadth_first_prerequisites, detect_cycle_dfs

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PREREQUISITES_PATH = ROOT / "data/config/skill_prerequisites.json"
MANDATORY = "mandatory"
RECOMMENDED = "recommended"


class PrerequisiteGraphError(ValueError):
    """Invalid prerequisite data with an actionable diagnostic."""


def build_prerequisite_graph(config: dict[str, Any]) -> nx.DiGraph:
    if not isinstance(config, dict) or not isinstance(config.get("skills"), dict):
        raise PrerequisiteGraphError("configuration must contain a skills object")
    definitions = config["skills"]
    unknown = sorted(set(definitions) - set(SKILLS))
    missing = sorted(set(SKILLS) - set(definitions))
    if unknown or missing:
        raise PrerequisiteGraphError(f"skill identifiers must match the canonical catalog; unknown={unknown}, missing={missing}")
    graph = nx.DiGraph(version=str(config.get("version", "")))
    graph.add_nodes_from(SKILLS)
    seen = set()
    for dependent, definition in definitions.items():
        if not isinstance(definition, dict) or not isinstance(definition.get("prerequisites", []), list):
            raise PrerequisiteGraphError(f"{dependent}: prerequisites must be a list")
        for dependency in definition.get("prerequisites", []):
            if not isinstance(dependency, dict):
                raise PrerequisiteGraphError(f"{dependent}: each prerequisite must be an object")
            prerequisite = dependency.get("skill")
            if prerequisite not in SKILLS:
                raise PrerequisiteGraphError(f"{dependent}: unknown prerequisite skill '{prerequisite}'")
            if prerequisite == dependent:
                raise PrerequisiteGraphError(f"self-loop detected for skill '{dependent}'")
            pair = (prerequisite, dependent)
            if pair in seen:
                raise PrerequisiteGraphError(f"duplicate dependency detected: {prerequisite} -> {dependent}")
            seen.add(pair)
            kind = dependency.get("type")
            if kind not in {MANDATORY, RECOMMENDED}:
                raise PrerequisiteGraphError(f"{prerequisite} -> {dependent}: type must be mandatory or recommended")
            threshold = dependency.get("minimum_proficiency")
            if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 <= threshold <= 100:
                raise PrerequisiteGraphError(f"{prerequisite} -> {dependent}: minimum_proficiency must be in [0, 100]")
            desc, source = dependency.get("description", ""), dependency.get("source", "")
            if not isinstance(desc, str) or not isinstance(source, str):
                raise PrerequisiteGraphError(f"{prerequisite} -> {dependent}: description and source must be strings")
            graph.add_edge(prerequisite, dependent, minimum_proficiency=float(threshold), type=kind,
                           description=desc, source=source)
    mandatory_cycle = detect_cycle_dfs(graph, lambda edge: edge["type"] == MANDATORY)
    if mandatory_cycle:
        raise PrerequisiteGraphError("cyclic mandatory dependency: " + " -> ".join(mandatory_cycle))
    return graph


def load_prerequisite_graph(path: str | Path = DEFAULT_PREREQUISITES_PATH) -> nx.DiGraph:
    source = Path(path)
    try:
        config = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PrerequisiteGraphError(f"cannot load prerequisite configuration '{source}': {exc}") from exc
    return build_prerequisite_graph(config)


def validate_prerequisite_graph(graph: nx.DiGraph) -> None:
    if not isinstance(graph, nx.DiGraph) or graph.is_multigraph():
        raise PrerequisiteGraphError("graph must be a NetworkX DiGraph")
    if set(graph.nodes) - set(SKILLS):
        raise PrerequisiteGraphError(f"unknown skill node(s): {sorted(set(graph.nodes) - set(SKILLS))}")
    if set(SKILLS) - set(graph.nodes):
        raise PrerequisiteGraphError(f"missing skill node(s): {sorted(set(SKILLS) - set(graph.nodes))}")
    if nx.number_of_selfloops(graph):
        raise PrerequisiteGraphError("self-loop detected in prerequisite graph")
    for source, target, attrs in graph.edges(data=True):
        if source not in SKILLS or target not in SKILLS:
            raise PrerequisiteGraphError(f"invalid edge node: {source} -> {target}")
        if attrs.get("type") not in {MANDATORY, RECOMMENDED}:
            raise PrerequisiteGraphError(f"invalid dependency type: {source} -> {target}")
        if not isinstance(attrs.get("minimum_proficiency"), (int, float)) or not 0 <= attrs["minimum_proficiency"] <= 100:
            raise PrerequisiteGraphError(f"invalid proficiency threshold: {source} -> {target}")
    cycle = detect_cycle_dfs(graph, lambda edge: edge["type"] == MANDATORY)
    if cycle:
        raise PrerequisiteGraphError("cyclic mandatory dependency: " + " -> ".join(cycle))


def direct_prerequisites(graph: nx.DiGraph, skill: str, *, mandatory_only: bool = False) -> list[dict[str, Any]]:
    if skill not in graph:
        raise PrerequisiteGraphError(f"unknown skill node: {skill}")
    items = []
    for source in graph.predecessors(skill):
        attrs = graph.edges[source, skill]
        if not mandatory_only or attrs["type"] == MANDATORY:
            items.append({"skill": source, **attrs})
    return sorted(items, key=lambda item: (item["type"], item["skill"]))


def transitive_prerequisites(graph: nx.DiGraph, skill: str, *, mandatory_only: bool = False) -> list[str]:
    if skill not in graph:
        raise PrerequisiteGraphError(f"unknown skill node: {skill}")
    edge_filter = (lambda edge: edge["type"] == MANDATORY) if mandatory_only else None
    return breadth_first_prerequisites(graph, skill, edge_filter)


def dependent_skills(graph: nx.DiGraph, skill: str) -> list[str]:
    if skill not in graph:
        raise PrerequisiteGraphError(f"unknown skill node: {skill}")
    return sorted(graph.successors(skill))


def ancestor_skills(graph: nx.DiGraph, skill: str, *, mandatory_only: bool = False) -> list[str]:
    return transitive_prerequisites(graph, skill, mandatory_only=mandatory_only)


def descendant_skills(graph: nx.DiGraph, skill: str) -> list[str]:
    if skill not in graph:
        raise PrerequisiteGraphError(f"unknown skill node: {skill}")
    return sorted(nx.descendants(graph, skill))


def serialize_graph(graph: nx.DiGraph) -> dict[str, Any]:
    return {"version": graph.graph.get("version"), "nodes": sorted(graph.nodes),
            "edges": [{"prerequisite": u, "dependent": v, **a} for u, v, a in sorted(graph.edges(data=True))]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", nargs="?", const=DEFAULT_PREREQUISITES_PATH, type=Path, default=DEFAULT_PREREQUISITES_PATH)
    args = parser.parse_args(argv)
    graph = load_prerequisite_graph(args.validate)
    print(json.dumps({"valid": True, "skills": graph.number_of_nodes(), "dependencies": graph.number_of_edges(),
        "mandatory_dependencies": sum(a["type"] == MANDATORY for _, _, a in graph.edges(data=True)),
        "recommended_dependencies": sum(a["type"] == RECOMMENDED for _, _, a in graph.edges(data=True))}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

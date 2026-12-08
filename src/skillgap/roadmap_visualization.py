"""Static roadmap reports using NetworkX, Matplotlib, and Seaborn."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import seaborn as sns

from .prerequisite_graph import MANDATORY, RECOMMENDED

sns.set_theme(style="whitegrid")


def generate_roadmap_visualizations(roadmap, graph, output_dir, *, previous=None) -> list[Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = []
    def save(fig, name):
        path = output / name
        fig.tight_layout()
        fig.savefig(path, dpi=140, bbox_inches="tight")
        plt.close(fig)
        paths.append(path)
    pos = nx.spring_layout(graph, seed=42)
    fig, ax = plt.subplots(figsize=(12, 8))
    nx.draw_networkx_nodes(graph, pos, node_color="#b7d9f2", node_size=1600, ax=ax)
    nx.draw_networkx_labels(graph, pos, font_size=8, ax=ax)
    mandatory = [(u, v) for u, v, a in graph.edges(data=True) if a.get("type") == MANDATORY]
    recommended = [(u, v) for u, v, a in graph.edges(data=True) if a.get("type") == RECOMMENDED]
    nx.draw_networkx_edges(graph, pos, edgelist=mandatory, edge_color="#145da0", arrows=True, ax=ax)
    nx.draw_networkx_edges(graph, pos, edgelist=recommended, edge_color="#e18b22", style="dashed", arrows=True, ax=ax)
    ax.set_title("Skill prerequisites: solid mandatory, dashed recommended")
    ax.axis("off")
    save(fig, "01_complete_prerequisite_graph.png")

    career_skills = {task.skill for task in roadmap.tasks}
    sub = graph.subgraph(career_skills).copy()
    fig, ax = plt.subplots(figsize=(10, 6))
    sub_pos = nx.spring_layout(sub, seed=42)
    nx.draw_networkx(sub, sub_pos, with_labels=True, node_color="#c6e7c2", font_size=8, ax=ax, arrows=True)
    ax.set_title(f"Career-specific prerequisites: {roadmap.target_career}")
    ax.axis("off")
    save(fig, "02_career_prerequisite_graph.png")

    task_graph = nx.DiGraph()
    task_graph.add_nodes_from((task.task_id, {"status": task.status, "title": task.skill}) for task in roadmap.tasks)
    for task in roadmap.tasks:
        task_graph.add_edges_from((dep, task.task_id) for dep in task.prerequisite_task_ids)
    fig, ax = plt.subplots(figsize=(12, 7))
    task_pos = nx.spring_layout(task_graph, seed=42)
    colors = [{"completed": "#55a868", "available": "#4c9f70", "blocked": "#999999", "assessment_required": "#dd8452", "in_progress": "#4c72b0", "reassessment_required": "#c44e52"}.get(task_graph.nodes[node]["status"], "#999999") for node in task_graph]
    nx.draw_networkx(task_graph, task_pos, labels={node: task_graph.nodes[node]["title"] for node in task_graph}, node_color=colors, font_size=7, ax=ax, arrows=True)
    ax.set_title("Personalized task dependencies (status encoded by color)")
    ax.axis("off")
    save(fig, "03_personalized_dependency_graph.png")

    sessions = roadmap.weekly_schedule.get("sessions", [])
    weekly = {}
    for item in sessions:
        weekly[item["week"]] = weekly.get(item["week"], 0) + item["hours"]
    fig, ax = plt.subplots(figsize=(10, 4))
    if weekly:
        ax.bar(list(weekly), list(weekly.values()), color="#4c72b0")
    ax.axhline(roadmap.weekly_schedule.get("weekly_capacity_hours", 0), color="#c44e52", linestyle="--", label="weekly capacity")
    ax.set(xlabel="Week", ylabel="Scheduled hours", title="Weekly learning timeline")
    ax.legend()
    save(fig, "04_weekly_learning_timeline.png")

    milestones = roadmap.milestones
    fig, ax = plt.subplots(figsize=(10, max(3, len(milestones) * .35)))
    if milestones:
        sns.barplot(x=[m["progress_pct"] for m in milestones], y=[m["title"] for m in milestones], ax=ax, color="#55a868")
    ax.set(xlim=(0, 100), xlabel="Completion (%)", title="Milestone progress")
    save(fig, "05_milestone_progress.png")

    tasks = [task for task in roadmap.tasks if task.task_type == "learning"]
    fig, ax = plt.subplots(figsize=(10, 5))
    if tasks:
        order = {skill: i for i, skill in enumerate([t.skill for t in tasks])}
        ax.scatter([t.priority_score for t in tasks], [order[t.skill] for t in tasks], s=60)
        ax.set_yticks(list(order.values()), list(order))
    ax.set(xlabel="Weighted gap priority score", ylabel="Prerequisite-aware order", title="Priority and learning order")
    save(fig, "06_priority_vs_learning_order.png")

    fig, ax = plt.subplots(figsize=(10, 5))
    if tasks:
        sns.barplot(x=[t.estimated_learning_hours or 0 for t in tasks], y=[t.skill for t in tasks], ax=ax, color="#8172b3")
    ax.set(xlabel="Estimated hours (illustrative)", title="Estimated learning hours by skill")
    save(fig, "07_estimated_hours_by_skill.png")

    fig, ax = plt.subplots(figsize=(5, 4))
    ax.bar(["Completed", "Remaining"], [roadmap.progress_summary.get("completion_pct", 0), 100-roadmap.progress_summary.get("completion_pct", 0)], color=["#55a868", "#c7c7c7"])
    ax.set(ylabel="Tasks (%)", ylim=(0, 100), title="Roadmap progress")
    save(fig, "08_roadmap_progress.png")

    fig, ax = plt.subplots(figsize=(9, 4))
    old = {t.task_id: i for i, t in enumerate(previous.tasks)} if previous else {}
    new = {t.task_id: i for i, t in enumerate(roadmap.tasks)}
    ids = sorted(set(old) | set(new))
    if ids:
        ax.scatter([old.get(i, -1) for i in ids], [new.get(i, -1) for i in ids], c=["#55a868" if i in old and i in new else "#c44e52" if i in old else "#4c72b0" for i in ids])
    ax.set(xlabel="Before order index (-1 means absent)", ylabel="After order index (-1 means absent)", title="Roadmap adaptation comparison")
    save(fig, "09_adaptation_before_after.png")
    return paths

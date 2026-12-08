from src.skillgap.prerequisite_graph import load_prerequisite_graph
from src.skillgap.roadmap_service import create_roadmap, export_roadmap
from src.skillgap.roadmap_visualization import generate_roadmap_visualizations


def test_service_export_and_nine_visualizations(tmp_path):
    graph = load_prerequisite_graph()
    roadmap = create_roadmap({"python": 20, "machine_learning": 10}, "Machine Learning Engineer",
                             graph=graph, weekly_hours=5, student_id="sample")
    assert export_roadmap(roadmap, tmp_path / "roadmap.json").is_file()
    charts = generate_roadmap_visualizations(roadmap, graph, tmp_path / "charts")
    assert len(charts) == 9
    assert all(path.stat().st_size > 0 for path in charts)

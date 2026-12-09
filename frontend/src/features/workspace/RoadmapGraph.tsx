import { useMemo } from 'react';
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from '@xyflow/react';
import '@xyflow/react/dist/style.css';

type Task = { task_id?: string; title?: string; skill?: string; status?: string; prerequisite_task_ids?: string[]; estimated_learning_hours?: number };
export function RoadmapGraph({ tasks, onUpdate }: { tasks: Record<string, unknown>[]; onUpdate: (taskId: string, status: string) => void }) {
  const { nodes, edges, rows } = useMemo(() => {
    const list = tasks as Task[];
    const ids = new Set(list.map((task, i) => task.task_id ?? String(i)));
    const nextNodes: Node[] = list.map((task, i) => ({ id: task.task_id ?? String(i), position: { x: (i % 3) * 280, y: Math.floor(i / 3) * 140 }, data: { label: `${task.title ?? task.skill ?? 'Learning task'} · ${task.status ?? 'pending'}` }, style: { background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 14, padding: 14, width: 240, color: 'var(--text)', boxShadow: 'var(--shadow)' } }));
    const nextEdges: Edge[] = list.flatMap((task) => (task.prerequisite_task_ids ?? []).filter((before) => ids.has(before) && task.task_id).map((before) => ({ id: `${before}-${task.task_id}`, source: before, target: task.task_id! })));
    return { nodes: nextNodes, edges: nextEdges, rows: list };
  }, [tasks]);
  if (!nodes.length) return <p className="empty muted">This roadmap has no tasks yet.</p>;
  return <><div className="roadmap-canvas" aria-label="Interactive roadmap prerequisite graph"><ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.3} maxZoom={1.5}><Background color="var(--border)"/><Controls/><MiniMap nodeColor="var(--accent)"/></ReactFlow></div>
    <details className="task-list"><summary>Accessible task list ({rows.length})</summary><ol>{rows.map((task, i) => <li key={task.task_id ?? i}><strong>{task.title ?? task.skill ?? 'Learning task'}</strong> · {task.status ?? 'pending'}{typeof task.estimated_learning_hours === 'number' ? ` · ${task.estimated_learning_hours} hours` : ''}{task.task_id && (task.status === 'available' || task.status === 'assessment_required') && <button className="text-button" onClick={() => onUpdate(task.task_id!, 'in_progress')}>Start task</button>}{task.task_id && task.status === 'in_progress' && <button className="text-button" onClick={() => onUpdate(task.task_id!, 'completed')}>Mark complete</button>}</li>)}</ol></details></>;
}

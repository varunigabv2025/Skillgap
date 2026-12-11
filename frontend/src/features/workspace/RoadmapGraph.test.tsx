import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import type { ReactNode } from 'react';
import { RoadmapGraph } from './RoadmapGraph';

vi.mock('@xyflow/react', () => ({
  ReactFlow: ({ nodes, children }: { nodes: { id: string; data: { label: string } }[]; children: ReactNode }) =>
    <div aria-label="Graph rendering"><ul>{nodes.map((node) => <li key={node.id}>{node.data.label}</li>)}</ul>{children}</div>,
  Background: () => null, Controls: () => null, MiniMap: () => null,
}));

describe('roadmap graph alternatives and controls', () => {
  it('provides a keyboard-accessible task list and forwards start actions', () => {
    const onUpdate = vi.fn();
    render(<RoadmapGraph tasks={[{ task_id: 'task-a', title: 'Synthetic Python practice', status: 'available',
      prerequisite_task_ids: [], estimated_learning_hours: 2 }]} onUpdate={onUpdate}/>);
    const accessibleList = screen.getByText(/accessible task list/i).closest('details');
    expect(accessibleList).not.toBeNull();
    fireEvent.click(screen.getByText(/accessible task list/i));
    expect(within(accessibleList as HTMLElement).getByRole('listitem')).toHaveTextContent(/synthetic python practice · available · 2 hours/i);
    fireEvent.click(screen.getByRole('button', { name: /start task/i }));
    expect(onUpdate).toHaveBeenCalledWith('task-a', 'in_progress');
  });

  it('renders an explicit empty state for roadmaps without tasks', () => {
    render(<RoadmapGraph tasks={[]} onUpdate={vi.fn()}/>);
    expect(screen.getByText(/this roadmap has no tasks yet/i)).toBeInTheDocument();
  });
});

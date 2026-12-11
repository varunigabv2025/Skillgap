import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { SkillGapChart } from './SkillGapChart';

describe('skill gap chart alternatives', () => {
  it('provides a text alternative for assessed values', () => {
    render(<SkillGapChart rows={[{ skill: 'python', current_proficiency: 0, required_proficiency: 60,
      importance_weight: 1, assessment_status: 'below_requirement' }]} />);
    expect(screen.getByRole('img', { name: /compares current and required proficiency for 1 assessed skills/i })).toBeInTheDocument();
    expect(screen.getByText(/python: current 0, requirement 60/i)).toBeInTheDocument();
  });

  it('reports an empty state when no assessed values can be charted', () => {
    render(<SkillGapChart rows={[{ skill: 'python', current_proficiency: null, required_proficiency: 60,
      importance_weight: 1, assessment_status: 'unassessed' }]} />);
    expect(screen.getByText(/no assessed skills have requirements to chart/i)).toBeInTheDocument();
  });
});

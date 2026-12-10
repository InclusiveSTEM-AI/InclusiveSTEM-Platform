import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { BarList, TrendChart } from './Charts.jsx'

describe('charts always have a text alternative', () => {
  it('BarList shows numbers, and n/a for missing values', () => {
    render(<BarList title="Scores" rows={[{ label: 'Text', value: 90 }, { label: 'OCR', value: null }]} />)
    expect(screen.getByText('90')).toBeInTheDocument(); expect(screen.getByText('n/a')).toBeInTheDocument()
  })
  it('TrendChart offers a data table and handles no data without inventing any', () => {
    const { rerender } = render(<TrendChart title="Accuracy" points={[{ date: '2026-10-01', accuracy: 0.5, answered: 4 }]} />)
    expect(screen.getByText('Show values as a table')).toBeInTheDocument(); expect(screen.getByText('50%')).toBeInTheDocument()
    rerender(<TrendChart title="Accuracy" points={[]} />)
    expect(screen.getByText(/no accuracy trend to show/)).toBeInTheDocument()
  })
})

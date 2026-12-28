import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { KeyboardShortcuts } from '@/components/layout/keyboard-shortcuts'

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>
}
const setup = () =>
  render(
    <MemoryRouter>
      <KeyboardShortcuts />
      <input aria-label="field" />
      <Where />
    </MemoryRouter>,
  )

describe('Keyboard shortcuts', () => {
  it('g then a letter navigates, and "?" opens the list', async () => {
    const user = userEvent.setup()
    setup()
    await user.keyboard('gp')
    expect(screen.getByTestId('where')).toHaveTextContent('/projects')
    await user.keyboard('gd')
    expect(screen.getByTestId('where')).toHaveTextContent('/dashboards')
    await user.keyboard('?')
    expect(await screen.findByText('Keyboard shortcuts')).toBeInTheDocument()
  })

  it('does nothing while typing in a field or with a letter that is not a shortcut', async () => {
    const user = userEvent.setup()
    setup()
    await user.click(screen.getByLabelText('field'))
    await user.keyboard('gp')
    expect(screen.getByTestId('where')).toHaveTextContent('/')
    expect(screen.getByTestId('where')).not.toHaveTextContent('/projects')
    ;(document.activeElement as HTMLElement).blur()
    await user.keyboard('gz')
    expect(screen.getByTestId('where')).toHaveTextContent(/^\/$/)
  })
})

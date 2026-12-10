import { describe, expect, it } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AuthProvider } from '../auth/AuthContext.jsx'
import Shell from './Shell.jsx'
import { setToken } from '../../lib/api.js'
import { mockFetch } from '../../test/setup.js'

const app = () => render(<AuthProvider><Shell /></AuthProvider>)
const common = {
  'GET /api/accessibility/profile': () => [200, { needs: [], preferences: {}, share_with_teachers: false, config: null }],
  'GET /api/accessibility/catalog': () => [200, { categories: [], note: '' }],
}

describe('sign-in and role routing', () => {
  it('shows the sign-in form when signed out and reports server errors accessibly', async () => {
    mockFetch({ ...common, 'POST /api/auth/login': () => [401, { detail: 'Email or password is incorrect.' }] })
    app()
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Email'), 'a@b.co'); await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.')
  })
  it('students cannot register as another role: signup form has no role field', async () => {
    mockFetch(common); app()
    await userEvent.click(screen.getByRole('button', { name: /create a student account/i }))
    expect(screen.queryByLabelText(/role/i)).toBeNull()
  })
  it('a signed-in teacher is routed to the teacher dashboard, even if the URL asks for admin', async () => {
    setToken('tok'); window.location.hash = '#/admin/users'
    mockFetch({ ...common, 'GET /api/auth/me': () => [200, { id: 2, email: 't@x.co', display_name: 'Tess', role: 'teacher' }],
      'GET /api/teacher/courses': () => [200, []], 'POST /api/auth/logout': () => [200, {}] })
    app()
    expect(await screen.findByRole('heading', { name: 'Teacher dashboard' })).toBeInTheDocument()
    await waitFor(() => expect(window.location.hash.startsWith('#/teacher')).toBe(true))
    expect(screen.queryByText('Users and roles')).toBeNull()
  })
  it('signing out returns to the sign-in form', async () => {
    setToken('tok')
    mockFetch({ ...common, 'GET /api/auth/me': () => [200, { id: 3, email: 'r@x.co', display_name: 'Rey', role: 'reviewer' }],
      'GET /api/review/queue': () => [200, []], 'GET /api/review/stats': () => [200, { by_status: {}, human_correction_rate: null, definition: 'd' }], 'POST /api/auth/logout': () => [200, {}] })
    app()
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
})

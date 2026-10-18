import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import App from './App.tsx'

test('첫 화면이 그려진다', async () => {
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'konnect' })).toBeTruthy()
})

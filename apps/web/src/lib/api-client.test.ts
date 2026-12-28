import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiClient } from '@/lib/api-client'

afterEach(() => vi.unstubAllGlobals())

describe('apiClient', () => {
  it('parses a JSON response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('[1]', { status: 200 })))
    await expect(apiClient.get('/x')).resolves.toEqual([1])
  })

  it('returns undefined for 204', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    await expect(apiClient.delete('/x')).resolves.toBeUndefined()
  })

  it('maps backend error bodies to ApiError', async () => {
    const body = JSON.stringify({ error: { code: 'not_found', message: 'Nope' } })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(body, { status: 404 })))
    await expect(apiClient.get('/x')).rejects.toMatchObject({
      status: 404,
      code: 'not_found',
      message: 'Nope',
    })
  })

  it('reports an unreachable backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
    const err = await apiClient.get('/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).code).toBe('network_error')
  })
})

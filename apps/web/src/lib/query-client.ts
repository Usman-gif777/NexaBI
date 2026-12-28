import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'
import { ApiError } from '@/lib/api-client'

export function createQueryClient(): QueryClient {
  // An expired or revoked session anywhere sends the user back to sign in.
  const onUnauthorized = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401 && error.code !== 'invalid_credentials')
      client.setQueryData(['auth', 'me'], null)
  }
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError: onUnauthorized }),
    mutationCache: new MutationCache({ onError: onUnauthorized }),
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: false,
        // Do not hammer the API for client errors or an unreachable backend.
        retry: (failureCount, error) =>
          !(error instanceof ApiError && (error.status === 0 || error.status < 500)) &&
          failureCount < 2,
      },
    },
  })
  return client
}

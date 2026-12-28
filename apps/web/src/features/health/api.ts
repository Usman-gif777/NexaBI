import { useQuery } from '@tanstack/react-query'
import { apiClient } from '@/lib/api-client'

export interface HealthResponse {
  status: string
  app_name: string
  version: string
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: () => apiClient.get<HealthResponse>('/health'),
    retry: false,
  })
}

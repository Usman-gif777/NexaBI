import { z } from 'zod'

export const PROJECT_STATUSES = ['active', 'archived'] as const
export type ProjectStatus = (typeof PROJECT_STATUSES)[number]

export interface Project {
  id: string
  organization_id?: string | null
  name: string
  description: string
  status: ProjectStatus
  created_at: string
  updated_at: string
  data_source_count: number
  total_file_size: number
}

export const projectFormSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Project name is required.')
    .max(120, 'Project name must be 120 characters or fewer.'),
  description: z.string().trim().max(2000, 'Description must be 2000 characters or fewer.'),
  status: z.enum(PROJECT_STATUSES),
  // chosen once when creating; empty means a standalone project
  organization_id: z.string().optional(),
})

export type ProjectFormValues = z.infer<typeof projectFormSchema>

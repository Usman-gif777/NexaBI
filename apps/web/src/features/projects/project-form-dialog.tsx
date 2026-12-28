import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useMoveProject, useMyOrganizations } from '@/features/organizations/api'
import { useCreateProject, useUpdateProject } from '@/features/projects/api'
import { type Project, type ProjectFormValues, projectFormSchema } from '@/features/projects/types'

interface ProjectFormDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** When provided the dialog edits this project, otherwise it creates one. */
  project?: Project
  onSaved?: (project: Project) => void
}

const EMPTY: ProjectFormValues = { name: '', description: '', status: 'active' }

export function ProjectFormDialog({
  open,
  onOpenChange,
  project,
  onSaved,
}: ProjectFormDialogProps) {
  const create = useCreateProject()
  const update = useUpdateProject()
  const mutation = project ? update : create
  const move = useMoveProject()
  const orgs = useMyOrganizations(open)

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProjectFormValues>({
    resolver: zodResolver(projectFormSchema),
    defaultValues: EMPTY,
  })

  useEffect(() => {
    if (open) {
      reset(
        project
          ? {
              name: project.name,
              description: project.description,
              status: project.status,
              organization_id: project.organization_id ?? '',
            }
          : EMPTY,
      )
      mutation.reset()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, project, reset])

  const onSubmit = async (values: ProjectFormValues) => {
    let saved = project
      ? await update.mutateAsync({ id: project.id, values })
      : await create.mutateAsync(values)
    if (project && (values.organization_id ?? '') !== (project.organization_id ?? '')) {
      const moved = await move.mutateAsync({
        project: project.id,
        organization_id: values.organization_id || null,
      })
      saved = { ...saved, organization_id: moved.organization_id }
    }
    onOpenChange(false)
    onSaved?.(saved)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{project ? 'Edit project' : 'Create project'}</DialogTitle>
          <DialogDescription>
            {project
              ? 'Update the details of this project.'
              : 'Projects group the data sources and dashboards for one business question.'}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4" noValidate>
          <div className="grid gap-2">
            <Label htmlFor="project-name">Name</Label>
            <Input
              id="project-name"
              autoFocus
              aria-invalid={Boolean(errors.name)}
              placeholder="e.g. Q4 Sales Performance"
              {...register('name')}
            />
            {errors.name && <p className="text-xs text-destructive">{errors.name.message}</p>}
          </div>

          <div className="grid gap-2">
            <Label htmlFor="project-description">Description</Label>
            <Textarea
              id="project-description"
              aria-invalid={Boolean(errors.description)}
              placeholder="What is this project about? (optional)"
              {...register('description')}
            />
            {errors.description && (
              <p className="text-xs text-destructive">{errors.description.message}</p>
            )}
          </div>

          <div className="grid gap-2">
            <Label htmlFor="project-status">Status</Label>
            <Select id="project-status" {...register('status')}>
              <option value="active">Active</option>
              <option value="archived">Archived</option>
            </Select>
          </div>

          {orgs.data && (orgs.data.length > 0 || project?.organization_id) && (
            <div className="grid gap-2">
              <Label htmlFor="project-org">Organization</Label>
              <Select id="project-org" {...register('organization_id')}>
                <option value="">Personal (not in an organization)</option>
                {orgs.data.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </Select>
              <p className="text-xs text-muted-foreground">
                Organization projects can only be shared with that organization&apos;s members.{' '}
                {project
                  ? 'Moving a project into an organization removes shares held by people outside it.'
                  : 'You can move it later from the edit dialog.'}
              </p>
            </div>
          )}

          {mutation.isError && (
            <p role="alert" className="text-sm text-destructive">
              {mutation.error.message}
            </p>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending ? 'Saving…' : project ? 'Save changes' : 'Create project'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

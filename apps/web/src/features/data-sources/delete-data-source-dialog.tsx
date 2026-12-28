import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { useDeleteDataSource } from '@/features/data-sources/api'
import type { DataSource } from '@/features/data-sources/types'
import { toast } from '@/lib/toast-store'

export function DeleteDataSourceDialog({
  dataSource,
  onOpenChange,
}: {
  dataSource: DataSource | null
  onOpenChange: (open: boolean) => void
}) {
  const remove = useDeleteDataSource()

  return (
    <AlertDialog
      open={dataSource !== null}
      onOpenChange={(open) => {
        if (!open) remove.reset()
        onOpenChange(open)
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete data source?</AlertDialogTitle>
          <AlertDialogDescription>
            “{dataSource?.original_filename}” and its stored file will be permanently deleted. This
            cannot be undone.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {remove.isError && (
          <p role="alert" className="text-sm text-destructive">
            {remove.error.message}
          </p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            disabled={remove.isPending}
            onClick={(event) => {
              event.preventDefault()
              if (!dataSource) return
              remove.mutate(dataSource.id, {
                onSuccess: () => {
                  toast.success('Data source deleted')
                  onOpenChange(false)
                },
              })
            }}
          >
            {remove.isPending ? 'Deleting…' : 'Delete file'}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

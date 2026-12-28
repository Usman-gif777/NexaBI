import { useCallback, useId, useRef, useState } from 'react'
import { CheckCircle2, FileSpreadsheet, Loader2, UploadCloud, XCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ACCEPTED_EXTENSIONS, MAX_UPLOAD_SIZE_MB } from '@/lib/config'
import { toast } from '@/lib/toast-store'
import { cn } from '@/lib/utils'
import { formatBytes } from '@/lib/format'
import { useUploadDataSource } from '@/features/data-sources/api'
import { validateFileForUpload } from '@/features/data-sources/utils'

type ItemStatus = 'uploading' | 'done' | 'error'

interface QueueItem {
  id: number
  name: string
  size: number
  status: ItemStatus
  progress: number
  error?: string
}

interface UploadDropzoneProps {
  /** Target project. Without one, the dropzone is disabled and explains why. */
  projectId: string | undefined
  disabledReason?: string
  className?: string
}

let counter = 0

export function UploadDropzone({ projectId, disabledReason, className }: UploadDropzoneProps) {
  const inputId = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [queue, setQueue] = useState<QueueItem[]>([])
  const upload = useUploadDataSource()
  const disabled = !projectId

  const patch = useCallback((id: number, changes: Partial<QueueItem>) => {
    setQueue((q) => q.map((item) => (item.id === id ? { ...item, ...changes } : item)))
  }, [])

  const handleFiles = useCallback(
    async (fileList: FileList | File[]) => {
      if (!projectId) return
      const files = Array.from(fileList)
      if (files.length === 0) return
      const items: QueueItem[] = files.map((file) => {
        const problem = validateFileForUpload(file)
        return {
          id: ++counter,
          name: file.name,
          size: file.size,
          status: problem ? 'error' : 'uploading',
          progress: 0,
          error: problem ?? undefined,
        }
      })
      setQueue((q) => [...items, ...q].slice(0, 20))

      let succeeded = 0
      let failed = items.filter((i) => i.status === 'error').length
      // Sequential uploads keep progress readable and avoid hammering a local backend.
      for (const [index, file] of files.entries()) {
        const item = items[index]!
        if (item.status === 'error') continue
        try {
          await upload.mutateAsync({
            projectId,
            file,
            onProgress: (fraction) => patch(item.id, { progress: fraction }),
          })
          patch(item.id, { status: 'done', progress: 1 })
          succeeded++
        } catch (error) {
          failed++
          patch(item.id, {
            status: 'error',
            error: error instanceof Error ? error.message : 'Upload failed.',
          })
        }
      }
      if (succeeded > 0) {
        toast.success(succeeded === 1 ? 'File uploaded' : `${succeeded} files uploaded`, {
          description: 'Open it in the Data Explorer to inspect its worksheets.',
        })
      }
      if (failed > 0) {
        toast.error(
          failed === 1 ? '1 file was not uploaded' : `${failed} files were not uploaded`,
          {
            description: 'See the upload list for details.',
          },
        )
      }
    },
    [projectId, upload, patch],
  )

  return (
    <div className={cn('space-y-3', className)}>
      <div
        data-testid="dropzone"
        aria-disabled={disabled}
        onDragOver={(e) => {
          e.preventDefault()
          if (!disabled) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          if (!disabled) void handleFiles(e.dataTransfer.files)
        }}
        className={cn(
          'flex flex-col items-center rounded-xl border-2 border-dashed bg-card px-6 py-10 text-center transition-colors',
          dragging && 'border-primary bg-accent',
          disabled && 'opacity-70',
        )}
      >
        <div className="mb-3 flex size-12 items-center justify-center rounded-full bg-accent text-accent-foreground">
          <UploadCloud className="size-6" />
        </div>
        <p className="text-base font-semibold">Drag and drop your files here</p>
        <p className="mt-1 text-sm text-muted-foreground">
          {disabled ? (disabledReason ?? 'Select a project to enable uploads.') : 'or'}
        </p>
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          multiple
          accept={ACCEPTED_EXTENSIONS.map((e) => `.${e}`).join(',')}
          aria-label="Choose files to upload"
          className="sr-only"
          disabled={disabled}
          onChange={(e) => {
            if (e.target.files) void handleFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <Button
          type="button"
          className="mt-3"
          disabled={disabled}
          onClick={() => inputRef.current?.click()}
        >
          Browse files
        </Button>
        <p className="mt-4 text-xs text-muted-foreground">
          Supported: {ACCEPTED_EXTENSIONS.map((e) => `.${e}`).join(', ')} · Max {MAX_UPLOAD_SIZE_MB}{' '}
          MB per file · Duplicate files in the same project are rejected
        </p>
      </div>

      {queue.length > 0 && (
        <ul aria-label="Upload progress" className="divide-y rounded-xl border bg-card">
          {queue.map((item) => (
            <li key={item.id} className="flex items-center gap-3 px-4 py-3 text-sm">
              <FileSpreadsheet className="size-4 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{item.name}</p>
                {item.status === 'uploading' && (
                  <div
                    role="progressbar"
                    aria-label={`Uploading ${item.name}`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Math.round(item.progress * 100)}
                    className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted"
                  >
                    <div
                      className="h-full bg-primary transition-[width]"
                      style={{ width: `${Math.round(item.progress * 100)}%` }}
                    />
                  </div>
                )}
                {item.status === 'error' && (
                  <p className="mt-0.5 text-xs text-destructive">{item.error}</p>
                )}
                {item.status === 'done' && (
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    Uploaded · {formatBytes(item.size)}
                  </p>
                )}
              </div>
              {item.status === 'uploading' && (
                <Loader2 className="size-4 animate-spin text-primary" aria-label="Uploading" />
              )}
              {item.status === 'done' && <CheckCircle2 className="size-4 text-success" />}
              {item.status === 'error' && <XCircle className="size-4 text-destructive" />}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

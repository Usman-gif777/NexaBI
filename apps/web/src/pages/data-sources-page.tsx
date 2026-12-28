import { useState } from 'react'
import { Link } from 'react-router-dom'
import { FolderPlus } from 'lucide-react'
import { PageHeader } from '@/components/common/page-header'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Select } from '@/components/ui/select'
import { DataSourceList } from '@/features/data-sources/data-source-list'
import { UploadDropzone } from '@/features/data-sources/upload-dropzone'
import { useProjects } from '@/features/projects/api'

export function DataSourcesPage() {
  const { data: projects = [], isPending } = useProjects()
  const [projectId, setProjectId] = useState('')
  const noProjects = !isPending && projects.length === 0

  return (
    <>
      <PageHeader
        title="Data Sources"
        description="Upload Excel and CSV files into a project. Files are stored locally and analysed automatically: open one to explore its worksheets, columns and profile."
      />

      <div className="space-y-4">
        <div className="max-w-sm space-y-2">
          <Label htmlFor="upload-project">Upload to project</Label>
          <Select
            id="upload-project"
            value={projectId}
            onChange={(e) => setProjectId(e.target.value)}
            disabled={noProjects}
          >
            <option value="">Select a project…</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        </div>

        {noProjects ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border-2 border-dashed bg-card px-6 py-10 text-center">
            <p className="text-sm font-medium">Create a project before uploading data.</p>
            <Button asChild>
              <Link to="/projects?new=1">
                <FolderPlus /> Create project
              </Link>
            </Button>
          </div>
        ) : (
          <UploadDropzone
            projectId={projectId || undefined}
            disabledReason="Select a project above to enable uploads."
          />
        )}
      </div>

      <DataSourceList projects={projects} />
    </>
  )
}

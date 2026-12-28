import { create } from 'zustand'

export type ToastVariant = 'success' | 'error' | 'info'

export interface Toast {
  id: number
  variant: ToastVariant
  title: string
  description?: string
  action?: { label: string; to: string }
}

interface ToastState {
  toasts: Toast[]
  push: (toast: Omit<Toast, 'id'>, durationMs?: number) => number
  dismiss: (id: number) => void
}

let nextId = 1

export const useToastStore = create<ToastState>()((set, get) => ({
  toasts: [],
  push: (toast, durationMs = 6000) => {
    const id = nextId++
    set((s) => ({ toasts: [...s.toasts, { ...toast, id }] }))
    if (durationMs > 0) setTimeout(() => get().dismiss(id), durationMs)
    return id
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}))

export const toast = {
  success: (title: string, opts?: Pick<Toast, 'description' | 'action'>) =>
    useToastStore.getState().push({ variant: 'success', title, ...opts }),
  error: (title: string, opts?: Pick<Toast, 'description'>) =>
    useToastStore.getState().push({ variant: 'error', title, ...opts }, 9000),
  info: (title: string, opts?: Pick<Toast, 'description'>) =>
    useToastStore.getState().push({ variant: 'info', title, ...opts }),
}

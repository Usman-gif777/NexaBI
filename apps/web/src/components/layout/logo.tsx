import { cn } from '@/lib/utils'

/** The NexaBI emblem (supplied brand artwork), shown on a black tile so its glow reads on any theme. */
export function LogoMark({ className = 'size-8' }: { className?: string }) {
  return (
    <img
      src="/logo-mark.png"
      alt=""
      aria-hidden="true"
      className={cn('inline-block shrink-0 rounded-lg bg-black object-cover', className)}
    />
  )
}

/** Typographic wordmark: "Nexa" in the foreground colour, "BI" in the brand accent. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn('text-lg font-semibold tracking-tight', className)}>
      Nexa<span className="font-bold text-sidebar-primary">BI</span>
    </span>
  )
}

/** The complete logo with tagline, for sign-in and other brand surfaces. */
export function FullLogo({ className }: { className?: string }) {
  return (
    <img
      src="/logo.png"
      alt="NexaBI - Turn Data Into Decisions"
      className={cn('mx-auto w-full rounded-xl bg-black', className)}
    />
  )
}

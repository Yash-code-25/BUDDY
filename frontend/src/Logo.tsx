import mark from './assets/compass-mark.png'

/** The COMPASS mark and name. */
export default function Logo({ subtitle = true }: { subtitle?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <img src={mark} alt="" className="h-9 w-9 shrink-0" />
      <span className="leading-tight">
        <span className="block text-[15px] font-bold tracking-[0.12em] text-ink">COMPASS</span>
        {subtitle && (
          <span className="block text-xs text-slate-500">United Group buddy program</span>
        )}
      </span>
    </span>
  )
}

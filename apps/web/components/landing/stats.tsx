import { stats } from "./content";

export function Stats() {
  return (
    <dl className="relative grid w-full max-w-[920px] shrink-0 animate-appear grid-cols-2 gap-x-4 gap-y-6 motion-reduce:animate-none nav:grid-cols-4 [@media(max-height:700px)]:gap-y-4">
      {stats.map((stat) => (
        <div
          key={stat.label}
          className="flex flex-col items-center gap-1.5 text-center"
        >
          <span
            aria-hidden="true"
            className="font-display text-[clamp(22px,3vw,33px)] leading-none text-white"
          >
            {stat.glyph}
          </span>
          <dt className="order-last text-[clamp(11px,1.2vw,12.5px)] text-stat-label">
            {stat.label}
          </dt>
          <dd className="text-[clamp(18px,2.2vw,26px)] font-medium tracking-[-0.025em] text-white tabular-nums">
            {stat.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

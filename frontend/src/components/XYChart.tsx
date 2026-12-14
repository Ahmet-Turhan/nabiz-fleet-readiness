// Tek esnek çizgi/bant grafiği (visx). Renkler CSS sınıflarıyla, tokenlardan gelir.
// Grafik standardı (Faz 6): eksen birimleri yazılı, üzerine gelince en yakın noktanın kesin değerleri görünür.
import { useState } from 'react'
import { AxisBottom, AxisLeft } from '@visx/axis'
import { Group } from '@visx/group'
import { useParentSize } from '@visx/responsive'
import { scaleLinear } from '@visx/scale'
import { Area, LinePath } from '@visx/shape'

export interface Pt { x: number; y: number }
interface Props {
  height?: number
  label: string                                   // ekran okuyucu için açıklama
  lines?: { data: Pt[]; className?: string; name?: string }[]
  bands?: { data: { x: number; lo: number; hi: number }[]; className?: string; name?: string }[]
  points?: (Pt & { label?: string; className?: string })[]
  hRules?: { y: number; label?: string; className?: string }[]
  vRules?: { x: number; label?: string; className?: string }[]
  xDomain?: [number, number]
  yDomain?: [number, number]
  xFormat?: (v: number) => string
  yFormat?: (v: number) => string
  xTicks?: number
  yTicks?: number
  xLabel?: string                                 // eksen başlığı (birimiyle)
  yLabel?: string
  tipX?: (v: number) => string                    // ipucu başlığı; yoksa xFormat
}

const M = { top: 12, right: 40, bottom: 28, left: 60 }
const near = <T extends { x: number }>(data: T[], x: number) => data.find((d) => d.x === x)
const tick = { fill: 'var(--color-muted)', fontSize: 11, fontFamily: 'var(--font-outlier)' }

export default function XYChart(p: Props) {
  const { parentRef, width } = useParentSize({ debounceTime: 50 })
  const [hx, setHx] = useState<number | null>(null)
  const height = p.height ?? 200
  const lines = p.lines ?? []
  const bands = p.bands ?? []
  const xs = [...lines.flatMap((l) => l.data.map((d) => d.x)), ...bands.flatMap((b) => b.data.map((d) => d.x)),
    ...(p.points ?? []).map((d) => d.x)]
  const ys = [...lines.flatMap((l) => l.data.map((d) => d.y)), ...bands.flatMap((b) => b.data.flatMap((d) => [d.lo, d.hi])),
    ...(p.points ?? []).map((d) => d.y), ...(p.hRules ?? []).map((r) => r.y)]
  const xDom = p.xDomain ?? [Math.min(...xs), Math.max(...xs)]
  // verinin aralığı + %8 pay (0'a zorlanmaz; küçük farklar görünür kalır)
  const [yMin, yMax] = [Math.min(...ys), Math.max(...ys)]
  const pad = (yMax - yMin) * 0.08 || Math.abs(yMax) * 0.05 || 1
  const yDom = p.yDomain ?? [yMin - pad, yMax + pad]
  const w = Math.max(0, width - M.left - M.right)
  const h = height - M.top - M.bottom
  const x = scaleLinear({ domain: xDom, range: [0, w] })
  const y = scaleLinear({ domain: yDom, range: [h, 0], nice: true })
  const fy = p.yFormat ?? String
  const named = [...lines.filter((l) => l.name), ...bands.filter((b) => b.name)]
  const xsSorted = [...new Set(xs)].sort((a, b) => a - b)

  // imlecin x konumuna en yakın veri noktası (adlı seri yoksa ipucu yok)
  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    if (!named.length) return
    const v = x.invert(e.clientX - e.currentTarget.getBoundingClientRect().left)
    let best = xsSorted[0]
    for (const c of xsSorted) if (Math.abs(c - v) < Math.abs(best - v)) best = c
    setHx(best)
  }
  const tipRows = hx == null ? [] : [
    ...lines.filter((l) => l.name).map((l) => { const d = near(l.data, hx); return d ? { name: l.name!, value: fy(d.y), y: d.y, cls: l.className ?? 'line' } : null }),
    ...bands.filter((b) => b.name).map((b) => { const d = near(b.data, hx); return d ? { name: b.name!, value: `${fy(d.lo)} – ${fy(d.hi)}`, y: null, cls: '' } : null }),
  ].filter((r) => r != null)
  const tipLeft = hx == null ? 0 : M.left + x(hx)

  return (
    <div ref={parentRef} className="xychart">
      {p.yLabel && <p className="axis-title axis-title--y">{p.yLabel}</p>}
      {width > 0 && xs.length > 0 && (
        <svg width={width} height={height} role="img" aria-label={p.label}>
          <Group left={M.left} top={M.top}>
            {y.ticks(p.yTicks ?? 4).map((t) => <line key={t} className="grid" x1={0} x2={w} y1={y(t)} y2={y(t)} />)}
            {bands.map((b, i) => (
              <Area key={i} className={b.className ?? 'band-area'} data={b.data}
                x={(d) => x(d.x)} y0={(d) => y(d.lo)} y1={(d) => y(d.hi)} />
            ))}
            {(p.hRules ?? []).map((r, i) => (
              <g key={i}>
                <line className={r.className ?? 'rule'} x1={0} x2={w} y1={y(r.y)} y2={y(r.y)} />
                {r.label && <text className="rule-label" x={w} y={y(r.y) - 4} textAnchor="end">{r.label}</text>}
              </g>
            ))}
            {lines.map((l, i) => (
              <LinePath key={i} className={l.className ?? 'line'} data={l.data} x={(d) => x(d.x)} y={(d) => y(d.y)} />
            ))}
            {(p.vRules ?? []).map((r, i) => (
              <g key={i}>
                <line className={r.className ?? 'now'} x1={x(r.x)} x2={x(r.x)} y1={0} y2={h} />
                {r.label && <text className="rule-label" x={x(r.x) - 4} y={10} textAnchor="end">{r.label}</text>}
              </g>
            ))}
            {(p.points ?? []).map((d, i) => (
              <g key={i} className={d.className ?? 'pt'}>
                <circle cx={x(d.x)} cy={y(d.y)} r={4} />
                {d.label && <text x={x(d.x) + 7} y={y(d.y) + 4}>{d.label}</text>}
              </g>
            ))}
            <AxisLeft scale={y} numTicks={p.yTicks ?? 4} tickFormat={(v) => (p.yFormat ?? String)(Number(v))}
              stroke="var(--color-rule-2)" tickStroke="var(--color-rule-2)"
              tickLabelProps={() => ({ ...tick, textAnchor: 'end', dx: -4, dy: 3 })} />
            <AxisBottom top={h} scale={x} numTicks={p.xTicks ?? Math.max(2, Math.floor(w / 90))}
              tickFormat={(v) => (p.xFormat ?? String)(Number(v))}
              stroke="var(--color-rule-2)" tickStroke="var(--color-rule-2)"
              tickLabelProps={() => ({ ...tick, textAnchor: 'middle' })} />
            {hx != null && tipRows.length > 0 && (
              <g className="hover" aria-hidden="true">
                <line x1={x(hx)} x2={x(hx)} y1={0} y2={h} />
                {tipRows.map((r, i) => r.y != null && <circle key={i} className={r.cls} cx={x(hx)} cy={y(r.y)} r={3.5} />)}
              </g>
            )}
            {named.length > 0 && (
              <rect className="hover-capture" x={0} y={0} width={w} height={h} onPointerMove={onMove} onPointerLeave={() => setHx(null)} />
            )}
          </Group>
        </svg>
      )}
      {hx != null && tipRows.length > 0 && (
        <div className={`chart-tip${tipLeft > width / 2 ? ' chart-tip--left' : ''}`} style={{ left: tipLeft, top: M.top }} aria-hidden="true">
          <b>{(p.tipX ?? p.xFormat ?? String)(hx)}</b>
          {tipRows.map((r, i) => <span key={i}>{r.name} <em>{r.value}</em></span>)}
        </div>
      )}
      {p.xLabel && <p className="axis-title axis-title--x">{p.xLabel}</p>}
    </div>
  )
}

/** Küçük çizgi (tablo içi stok geçmişi gibi). */
export function Sparkline({ values, label, max }: { values: number[]; label: string; max?: number }) {
  const W = 120, H = 28
  const top = max ?? Math.max(1, ...values)
  const x = scaleLinear({ domain: [0, Math.max(1, values.length - 1)], range: [1, W - 1] })
  const y = scaleLinear({ domain: [0, top], range: [H - 2, 2] })
  return (
    <svg className="spark" width={W} height={H} role="img" aria-label={label}>
      <line className="grid" x1={0} x2={W} y1={y(0)} y2={y(0)} />
      <LinePath className="line" data={values.map((v, i) => ({ x: i, y: v }))} x={(d) => x(d.x)} y={(d) => y(d.y)} />
    </svg>
  )
}

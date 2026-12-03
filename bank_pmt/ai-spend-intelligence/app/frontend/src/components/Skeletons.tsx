export function Sk({ w, h, r, mt }: { w?: string; h?: number; r?: number; mt?: number }) {
  return <div className="sk" style={{ width: w ?? "100%", height: h ?? 14, borderRadius: r ?? 8, marginTop: mt }} />
}

export function DashboardSkeleton() {
  return (
    <div>
      <div className="kpis">
        {Array.from({ length: 6 }).map((_, i) => (
          <div className="kpi" key={i}>
            <Sk w="70%" h={12} />
            <Sk w="60%" h={30} mt={12} />
            <Sk w="80%" h={11} mt={10} />
          </div>
        ))}
      </div>
      {Array.from({ length: 3 }).map((_, i) => (
        <div className="sec" key={i}>
          <Sk w="180px" h={12} />
          <Sk w="320px" h={22} mt={8} />
          <div className="card" style={{ marginTop: 14 }}>
            <Sk w="40%" h={16} />
            <Sk h={220} mt={16} />
          </div>
        </div>
      ))}
    </div>
  )
}

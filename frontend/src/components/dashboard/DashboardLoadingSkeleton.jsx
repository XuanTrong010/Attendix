import { memo } from 'react'
import { SkeletonCard, SkeletonStatCard } from '../ui/index.js'

export const DashboardLoadingSkeleton = memo(function DashboardLoadingSkeleton() {
  return (
    <div className="cc-dashboard-stack" aria-busy="true" aria-label="Đang tải dữ liệu tổng quan">
      <div className="cc-kpi-grid">
        {Array.from({ length: 5 }).map((_, idx) => (
          <SkeletonStatCard key={idx} />
        ))}
      </div>
      <div className="cc-analytics-row-1">
        <SkeletonCard lines={6} />
        <SkeletonCard lines={6} />
      </div>
      <div className="cc-analytics-row-2">
        <SkeletonCard lines={5} />
        <SkeletonCard lines={5} />
        <SkeletonCard lines={5} />
      </div>
    </div>
  )
})

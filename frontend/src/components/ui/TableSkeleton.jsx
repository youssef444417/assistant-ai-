export default function TableSkeleton({ rows = 6 }) {
  return (
    <div className="skeleton-table" aria-hidden="true">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="skeleton-block skeleton-table-row" />
      ))}
    </div>
  )
}

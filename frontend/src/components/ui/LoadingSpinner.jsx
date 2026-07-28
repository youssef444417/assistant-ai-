export default function LoadingSpinner({ size = 'sm', label }) {
  return (
    <span className={`loading-inline${label ? '' : ''}`} role="status" aria-live="polite">
      <span className={`ui-spinner${size === 'lg' ? ' lg' : ''}`} aria-hidden="true" />
      {label && <span>{label}</span>}
    </span>
  )
}

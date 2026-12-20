export function BrandMark({ className = "h-5 w-5" }: { className?: string }) {
  const rays = Array.from({ length: 12 }, (_, idx) => idx * 30);
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      {rays.map((deg) => (
        <line
          key={deg}
          x1="12"
          y1="2.4"
          x2="12"
          y2="6.6"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          transform={`rotate(${deg} 12 12)`}
        />
      ))}
      <circle cx="12" cy="12" r="2.1" fill="currentColor" />
    </svg>
  );
}

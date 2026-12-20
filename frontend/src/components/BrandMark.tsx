export function BrandMark({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <img
      src="/logo.png"
      alt=""
      aria-hidden="true"
      className={`${className} object-contain`}
    />
  );
}

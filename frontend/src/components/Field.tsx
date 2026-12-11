// One label and value in a two-column `<dl>`.
export function Field({
  label,
  children,
  className,
}: {
  label: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className={className}>{children}</dd>
    </>
  );
}

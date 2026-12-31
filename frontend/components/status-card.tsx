type Props = { label: string; value: string; detail?: string };

export function StatusCard({ label, value, detail }: Props) {
  return <section className="panel p-5">
    <p className="muted text-sm">{label}</p>
    <p className="mt-3 text-xl font-semibold">{value}</p>
    {detail ? <p className="muted mt-2 text-xs">{detail}</p> : null}
  </section>;
}

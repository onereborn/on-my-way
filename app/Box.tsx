export default function Box({
  title,
  className,
  children,
}: {
  title: string;
  className: string;
  children?: React.ReactNode;
}) {
  return (
    <section className={`overflow-auto p-4 ${className}`}>
      <h2 className="text-2xl/6">{title}</h2>
      {children}
    </section>
  );
}

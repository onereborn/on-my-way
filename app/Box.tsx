export default function Box({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <section className="border-b border-line px-4 py-6 md:pr-8 md:pl-10">
      <h2 className="text-xl">{title}</h2>
      {children}
    </section>
  );
}

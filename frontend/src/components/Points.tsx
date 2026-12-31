export function Points({ liste }: { liste: string[] }) {
  if (liste.length === 1) return <>{liste[0]}</>;
  return (
    <ul className="points">
      {liste.map((x) => (
        <li key={x}>{x}</li>
      ))}
    </ul>
  );
}

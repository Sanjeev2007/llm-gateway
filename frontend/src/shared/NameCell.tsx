import "./tables.css";

// v5's two-line cell: round initial, the name, and a quieter second line.
export function NameCell({ name, detail }: { name: string; detail: string }) {
  const [initial] = name; // the first whole character, also when it takes two code units
  return (
    <div className="name">
      <span className="ini" aria-hidden="true">
        {initial.toUpperCase()}
      </span>
      <div>
        <b>{name}</b>
        <span className="sub">{detail}</span>
      </div>
    </div>
  );
}

import type { ReactNode } from "react";

/** Une partie de la page Réglages. Son titre reçoit le focus quand le sommaire y mène. */
export function Rubrique({ id, titre, children }: { id: string; titre: string; children: ReactNode }) {
  return (
    <section className="rubrique" id={id} aria-labelledby={`${id}-titre`}>
      <h2 id={`${id}-titre`} tabIndex={-1}>
        {titre}
      </h2>
      {children}
    </section>
  );
}

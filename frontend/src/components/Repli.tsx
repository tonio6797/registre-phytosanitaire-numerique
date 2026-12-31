import { useLayoutEffect, useRef, type ReactNode } from "react";

/**
 * Bloc repliable qui s'ouvre seul quand son contenu l'exige, mais que seule la personne referme :
 * vider un champ ne doit pas faire disparaître ceux d'à côté.
 */
export function Repli({ titre, ouvrir, children }: { titre: string; ouvrir: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useLayoutEffect(() => {
    if (ouvrir) ref.current!.open = true;
  }, [ouvrir]);
  return (
    <details className="repli" ref={ref}>
      <summary>{titre}</summary>
      {children}
    </details>
  );
}

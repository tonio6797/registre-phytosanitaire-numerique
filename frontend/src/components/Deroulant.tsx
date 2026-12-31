import { useEffect, useRef, useState, type ReactNode } from "react";

interface Props {
  /** Annoncé à la place du contenu du bouton, s'il n'a pas de texte. */
  nom?: string;
  bouton: ReactNode;
  children: (fermer: () => void) => ReactNode;
}

/** Bouton de l'en-tête et ce qu'il ouvre. Se ferme par Échap, en touchant ailleurs ou en sortant au clavier. */
export function Deroulant({ nom, bouton, children }: Props) {
  const [ouvert, setOuvert] = useState(false);
  const cadre = useRef<HTMLDivElement>(null);
  const declencheur = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!ouvert) return;
    const ailleurs = (e: Event) => {
      if (!cadre.current?.contains(e.target as Node)) setOuvert(false);
    };
    const echap = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOuvert(false);
      declencheur.current?.focus();
    };
    document.addEventListener("pointerdown", ailleurs);
    document.addEventListener("focusin", ailleurs);
    document.addEventListener("keydown", echap);
    return () => {
      document.removeEventListener("pointerdown", ailleurs);
      document.removeEventListener("focusin", ailleurs);
      document.removeEventListener("keydown", echap);
    };
  }, [ouvert]);
  return (
    <div className="deroulant" ref={cadre}>
      <button
        ref={declencheur}
        className="bouton"
        type="button"
        aria-label={nom}
        title={nom}
        aria-expanded={ouvert}
        onClick={() => setOuvert(!ouvert)}
      >
        {bouton}
      </button>
      {ouvert && (
        <div className="deroulant-contenu">
          {children(() => {
            setOuvert(false);
            declencheur.current?.focus();
          })}
        </div>
      )}
    </div>
  );
}

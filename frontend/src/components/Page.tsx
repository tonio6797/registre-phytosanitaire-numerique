import { useEffect, useRef, type ReactNode } from "react";
import { Link } from "react-router";

interface Props {
  titre: string;
  retour?: { vers: string; nom: string };
  /** Pour une carte et une liste côte à côte. */
  large?: boolean;
  children: ReactNode;
}

export function Page({ titre, retour, large, children }: Props) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    document.title = `${titre} · Registre phytosanitaire`;
    // Un lecteur d'écran annonce ainsi la nouvelle page.
    ref.current?.focus();
  }, [titre]);
  return (
    <main className={large ? "page page-large" : "page"}>
      {retour && (
        <Link className="retour" to={retour.vers}>
          <span aria-hidden="true">←</span> {retour.nom}
        </Link>
      )}
      <h1 ref={ref} tabIndex={-1}>
        {titre}
      </h1>
      {children}
    </main>
  );
}

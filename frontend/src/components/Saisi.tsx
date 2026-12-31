import { createContext, useContext, useId, type ReactNode } from "react";

/** Champs dont la valeur vit dans la page, pour être gardée à chaque frappe (INT-10). */
export const ErreurSaisie = createContext<{ champ: string | null; message: string } | null>(null);

export function Refus({ champ, id }: { champ: string; id?: string }) {
  const erreur = useContext(ErreurSaisie);
  if (erreur?.champ !== champ) return null;
  return (
    <p id={id} className="erreur-champ" role="alert">
      <span aria-hidden="true">×</span> {erreur.message}
    </p>
  );
}

interface Props {
  nom: string;
  libelle: string;
  valeur: string;
  changer: (valeur: string) => void;
  type?: "text" | "date" | "time" | "datetime-local";
  /** Clavier décimal. */
  nombre?: boolean;
  chiffres?: boolean;
  unite?: string;
  aide?: ReactNode;
  max?: string;
  long?: boolean;
}

export function Saisi({ nom, libelle, valeur, changer, type = "text", nombre, chiffres, unite, aide, max, long }: Props) {
  const id = useId();
  const enErreur = useContext(ErreurSaisie)?.champ === nom;
  const communs = {
    id,
    name: nom,
    value: valeur,
    autoComplete: "off",
    "aria-invalid": enErreur,
    "aria-describedby": [aide && `${id}-aide`, enErreur && `${id}-erreur`].filter(Boolean).join(" ") || undefined,
  };
  return (
    <div className="champ">
      <label htmlFor={id}>{libelle}</label>
      {long ? (
        <textarea {...communs} rows={3} onChange={(e) => changer(e.target.value)} />
      ) : (
        <div className="avec-unite">
          <input
            {...communs}
            type={type}
            max={max}
            className={chiffres ? "mono" : undefined}
            inputMode={nombre ? "decimal" : chiffres ? "numeric" : undefined}
            onChange={(e) => changer(e.target.value)}
          />
          {unite && <span aria-hidden="true">{unite}</span>}
        </div>
      )}
      {aide && (
        <p id={`${id}-aide`} className="aide">
          {aide}
        </p>
      )}
      <Refus champ={nom} id={`${id}-erreur`} />
    </div>
  );
}

interface ListeProps {
  nom: string;
  libelle: string;
  valeur: string;
  changer: (valeur: string) => void;
  aide?: ReactNode;
  children: ReactNode;
}

export function Liste({ nom, libelle, valeur, changer, aide, children }: ListeProps) {
  const id = useId();
  const enErreur = useContext(ErreurSaisie)?.champ === nom;
  return (
    <div className="champ">
      <label htmlFor={id}>{libelle}</label>
      <select
        id={id}
        name={nom}
        value={valeur}
        aria-invalid={enErreur}
        aria-describedby={aide ? `${id}-aide` : undefined}
        onChange={(e) => changer(e.target.value)}
      >
        {children}
      </select>
      {aide && (
        <p id={`${id}-aide`} className="aide">
          {aide}
        </p>
      )}
      <Refus champ={nom} />
    </div>
  );
}

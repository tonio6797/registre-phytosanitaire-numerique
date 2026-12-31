import { createContext, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ErreurApi } from "../lib/api";
import { Message } from "./Message";

interface ErreurChamp {
  champ: string | null;
  message: string;
}

const Erreur = createContext<ErreurChamp | null>(null);

/** Erreur du serveur pour ce champ, s'il y en a une. */
export function useErreur(nom: string): string | null {
  const erreur = useContext(Erreur);
  return erreur?.champ === nom ? erreur.message : null;
}

type Valeurs = (nom: string) => string;

interface Props {
  action: string;
  enCours?: string;
  succes?: string;
  envoyer: (valeur: Valeurs) => Promise<unknown>;
  children: ReactNode;
}

/** Affiche l'erreur du serveur près du champ concerné, sans vider la saisie. */
export function Formulaire({ action, enCours = "Enregistrement…", succes, envoyer, children }: Props) {
  const [erreur, setErreur] = useState<ErreurChamp | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [fait, setFait] = useState(false);
  const ref = useRef<HTMLFormElement>(null);

  // Après l'affichage du message : le champ et son erreur doivent être visibles ensemble.
  useEffect(() => {
    const cible = erreur?.champ && ref.current?.elements.namedItem(erreur.champ);
    if (!(cible instanceof HTMLElement)) return;
    // Un champ replié ne peut pas recevoir le focus.
    const repli = cible.closest("details");
    if (repli) repli.open = true;
    cible.focus({ preventScroll: true });
    cible.closest(".champ")?.scrollIntoView({ block: "nearest" });
  }, [erreur]);

  async function soumettre() {
    const formulaire = ref.current;
    if (!formulaire || envoi) return;
    const donnees = new FormData(formulaire);
    setErreur(null);
    setFait(false);
    setEnvoi(true);
    try {
      await envoyer((nom) => String(donnees.get(nom) ?? ""));
      setFait(true);
      if (succes) formulaire.reset();
    } catch (e) {
      if (!(e instanceof ErreurApi)) throw e;
      const cible = e.champ ? formulaire.elements.namedItem(e.champ) : null;
      setErreur({ champ: cible ? e.champ : null, message: e.message });
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <form
      ref={ref}
      className="formulaire"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void soumettre();
      }}
    >
      <Erreur value={erreur}>{children}</Erreur>
      {erreur && !erreur.champ && <Message niveau="erreur">{erreur.message}</Message>}
      {fait && succes && <Message niveau="succes">{succes}</Message>}
      <div className="barre-action">
        <button className="bouton bouton-principal" type="submit" aria-disabled={envoi}>
          {/* Les deux textes occupent la même case : le bouton garde sa largeur. */}
          <span className={envoi ? "invisible" : ""}>{action}</span>
          <span className={envoi ? "" : "invisible"}>{enCours}</span>
        </button>
      </div>
    </form>
  );
}

interface ChampProps {
  nom: string;
  libelle: string;
  aide?: string;
  valeur?: string | null;
  type?: "text" | "password" | "email" | "tel" | "date";
  chiffres?: boolean;
  autoComplete?: string;
}

export function Champ({ nom, libelle, aide, valeur, type = "text", chiffres, autoComplete }: ChampProps) {
  const id = useId();
  const erreur = useContext(Erreur);
  const enErreur = erreur?.champ === nom;
  const descriptions = [aide && `${id}-aide`, enErreur && `${id}-erreur`].filter(Boolean).join(" ");
  return (
    <div className="champ">
      <label htmlFor={id}>{libelle}</label>
      <input
        id={id}
        name={nom}
        type={type}
        defaultValue={valeur ?? undefined}
        className={chiffres ? "mono" : undefined}
        inputMode={chiffres ? "numeric" : undefined}
        autoComplete={autoComplete ?? "off"}
        autoCapitalize={type === "password" || type === "email" || nom === "identifiant" ? "none" : undefined}
        spellCheck={false}
        aria-invalid={enErreur}
        aria-describedby={descriptions || undefined}
      />
      {aide && (
        <p id={`${id}-aide`} className="aide">
          {aide}
        </p>
      )}
      {enErreur && (
        <p id={`${id}-erreur`} className="erreur-champ" role="alert">
          <span aria-hidden="true">×</span> {erreur.message}
        </p>
      )}
    </div>
  );
}

interface ChoixProps {
  nom: string;
  libelle: string;
  options: Record<string, { nom: string; aide?: string }>;
  valeur: string;
}

export function Choix({ nom, libelle, options, valeur }: ChoixProps) {
  const erreur = useContext(Erreur);
  return (
    <fieldset className="choix">
      <legend>{libelle}</legend>
      {Object.entries(options).map(([cle, option]) => (
        <label key={cle}>
          <input type="radio" name={nom} value={cle} defaultChecked={cle === valeur} />
          <span>
            <strong>{option.nom}</strong>
            {option.aide && <span className="aide">{option.aide}</span>}
          </span>
        </label>
      ))}
      {erreur?.champ === nom && (
        <p className="erreur-champ" role="alert">
          {erreur.message}
        </p>
      )}
    </fieldset>
  );
}

export function Case({ nom, libelle, aide, coche }: { nom: string; libelle: string; aide?: string; coche: boolean }) {
  return (
    <label className="case">
      <input type="checkbox" name={nom} defaultChecked={coche} />
      <span>
        <strong>{libelle}</strong>
        {aide && <span className="aide">{aide}</span>}
      </span>
    </label>
  );
}

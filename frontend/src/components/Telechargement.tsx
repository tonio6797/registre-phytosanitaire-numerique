import { useRef, useState } from "react";
import { telecharger } from "../lib/api";
import { Message } from "./Message";

interface Props {
  /** Sous `/api`. */
  chemin: string;
  texte?: string;
  /** Pour distinguer plusieurs boutons « Télécharger ». */
  nom?: string;
  principal?: boolean;
}

/** Un petit NAS met du temps à préparer un PDF : le dire, et ne pas le demander deux fois. */
export function Telechargement({ chemin, texte = "Télécharger", nom, principal }: Props) {
  const [etat, setEtat] = useState<"" | "attente" | "pret">("");
  const [erreur, setErreur] = useState<string | null>(null);
  // L'état n'est à jour qu'au rendu suivant : deux appuis très rapprochés passeraient.
  const occupe = useRef(false);

  async function lancer() {
    if (occupe.current) return;
    occupe.current = true;
    setErreur(null);
    setEtat("attente");
    try {
      await telecharger(chemin);
      setEtat("pret");
    } catch (e) {
      setEtat("");
      setErreur((e as Error).message);
    } finally {
      occupe.current = false;
    }
  }

  const attente = etat === "attente";
  return (
    <div className="telechargement">
      {/* Pas `disabled` : le bouton garderait mal le focus. */}
      <button
        className={`bouton${principal ? " bouton-principal" : ""}`}
        type="button"
        aria-disabled={attente}
        aria-label={nom && `${attente ? "Préparation" : texte} : ${nom}`}
        onClick={() => void lancer()}
      >
        {attente ? "Préparation…" : texte}
      </button>
      <p className="aide" role="status">
        {attente && "Le fichier se prépare. Cela peut prendre un moment, inutile d'appuyer à nouveau."}
        {etat === "pret" && "Fichier prêt, remis à votre navigateur."}
      </p>
      {erreur && <Message niveau="erreur">{erreur}</Message>}
    </div>
  );
}

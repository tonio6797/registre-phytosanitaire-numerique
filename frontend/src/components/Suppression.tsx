import { useState } from "react";
import { Message } from "./Message";

/** En deux temps, sans fenêtre : la question remplace le bouton. */
export function Suppression({ objet, question, supprimer }: { objet: string; question: string; supprimer: () => Promise<void> }) {
  const [demande, setDemande] = useState(false);
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);
  async function confirmer() {
    setEnvoi(true);
    try {
      await supprimer();
    } catch (e) {
      setErreur((e as Error).message);
      setDemande(false);
      setEnvoi(false);
    }
  }
  return (
    <>
      <div className="rangee">
        {demande ? (
          <>
            <span>{question}</span>
            <button className="bouton" type="button" disabled={envoi} onClick={() => void confirmer()}>
              Supprimer
            </button>
            <button className="bouton" type="button" disabled={envoi} onClick={() => setDemande(false)}>
              Garder
            </button>
          </>
        ) : (
          <button
            className="bouton"
            type="button"
            onClick={() => {
              setErreur(null);
              setDemande(true);
            }}
          >
            Supprimer {objet}
          </button>
        )}
      </div>
      {erreur && <Message niveau="erreur">{erreur}</Message>}
    </>
  );
}

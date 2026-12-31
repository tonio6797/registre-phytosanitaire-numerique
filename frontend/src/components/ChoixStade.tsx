import { useState } from "react";
import type { Stade } from "../lib/api";
import { DESSINES, ETAPES, etapeDe, libelleStade } from "../lib/stades";
import { DessinBbch } from "./DessinBbch";

interface Props {
  stades: Stade[];
  valeur: string | null;
  /** Dernier stade enregistré : il ouvre la bonne étape, sans répondre à la place de l'utilisateur. */
  dernier: string | null;
  changer: (code: string | null) => void;
}

/** Stade de la vigne en images (INT-3). */
export function ChoixStade({ stades, valeur, dernier, changer }: Props) {
  const [ouverte, setOuverte] = useState<string | null>(null);
  const etape = ouverte ?? etapeDe(valeur) ?? etapeDe(dernier);
  const principal = `Stade ${etape}`;
  const deLEtape = stades.filter((s) => !s.code.startsWith("Stade") && s.code.startsWith(etape ?? "-"));
  const dessines = deLEtape.filter((s) => DESSINES[s.code]);
  const autres = deLEtape.filter((s) => !DESSINES[s.code]);
  const bouton = (code: string) => (
    <input type="radio" name="stade" value={code} checked={valeur === code} onChange={() => changer(code)} />
  );
  return (
    <div className="stades">
      <fieldset className="etapes-vigne">
        <legend className="aide">Où en est la vigne ?</legend>
        {ETAPES.map((e) => (
          <label key={e.chiffre} className="bouton pastille">
            <input
              type="radio"
              name="etape"
              checked={etape === e.chiffre}
              onChange={() => setOuverte(e.chiffre)}
            />
            {e.nom}
          </label>
        ))}
      </fieldset>
      {etape && (
        <fieldset className="choix-stade">
          <legend className="aide">Touchez le dessin le plus proche.</legend>
          <div className="vignettes">
            {dessines.map((s) => (
              <label key={s.code} className="vignette">
                {bouton(s.code)}
                <DessinBbch code={s.code} />
                <span className="mono">{s.code}</span>
                <span>{DESSINES[s.code]}</span>
                <span className="lecteur-seul">, {s.libelle}</span>
              </label>
            ))}
          </div>
          <label className="case">
            {bouton(principal)}
            <span>
              Je connais seulement l'étape
              <span className="aide">{libelleStade(principal, stades)}</span>
            </span>
          </label>
          {autres.length > 0 && (
            <details className="repli" open={autres.some((s) => s.code === valeur) || undefined}>
              <summary>Autres stades de cette étape ({autres.length})</summary>
              <div className="autres-stades">
                {autres.map((s) => (
                  <label key={s.code} className="case">
                    {bouton(s.code)}
                    <span>
                      <span className="mono">{s.code}</span> {s.libelle}
                    </span>
                  </label>
                ))}
              </div>
            </details>
          )}
        </fieldset>
      )}
      <div className="rangee" role="status">
        {valeur && (
          <>
            <p>
              Stade choisi : <strong>{libelleStade(valeur, stades)}</strong>
            </p>
            <button className="bouton" type="button" onClick={() => changer(null)}>
              Effacer le stade
            </button>
          </>
        )}
      </div>
    </div>
  );
}

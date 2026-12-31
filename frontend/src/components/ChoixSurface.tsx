import { useId, useState } from "react";
import type { Parcelle } from "../lib/api";
import { ares, aresSaisis } from "../lib/format";
import { Champ, useErreur } from "./Formulaire";

type Source = "declaree" | "casier" | "autre";

/** Reste celle du casier tant que les deux sont égales : la base ne garde que la valeur (PAR-16). */
function sourceDe(p: Parcelle): Source {
  if (!p.surface_saisie) return "declaree";
  return p.surface_m2 === p.surface_cvi_m2 ? "casier" : "autre";
}

function ecartAvec(contour: number | null, casier: number): string {
  if (contour === null || contour === casier) return "Surface plantée";
  return `Surface plantée, ${ares(Math.abs(casier - contour))} de ${casier > contour ? "plus" : "moins"} que le contour`;
}

/**
 * Toutes les surfaces d'une parcelle, et celle qui sert (PAR-3, PAR-16). Le champ `surface` part
 * vide pour revenir à la déclaration.
 */
export function ChoixSurface({ parcelle: p }: { parcelle?: Parcelle }) {
  const id = useId();
  const erreur = useErreur("surface");
  const [choisie, setChoisie] = useState<Source>(p ? sourceDe(p) : "autre");
  const admissible = p?.surface_admissible_ares != null ? p.surface_admissible_ares * 100 : null;
  const contour = p?.surface_contour_m2 ?? null;
  const casier = p?.surface_cvi_m2 ?? null;
  const declaree = p?.ilot != null ? (contour ?? admissible) : null;
  const tapee = p && sourceDe(p) === "autre" ? aresSaisis(p.surface_m2) : "";

  if (declaree === null && casier === null)
    return (
      <Champ
        nom="surface"
        libelle="Surface plantée, en ares"
        aide="Exemple : 35,5. Un hectare fait 100 ares."
        valeur={tapee}
      />
    );

  const option = (source: Source, nom: string, aide: string, m2: number | null) => (
    <label>
      <input
        type="radio"
        name="source_surface"
        value={source}
        checked={choisie === source}
        onChange={() => setChoisie(source)}
      />
      <span>
        <span className="option-mesuree">
          <strong>{nom}</strong>
          {m2 !== null && <strong>{ares(m2)}</strong>}
        </span>
        <span className="aide">{aide}</span>
      </span>
    </label>
  );
  return (
    <fieldset className="choix">
      <legend>Surface utilisée pour les traitements et l'IFT</legend>
      {declaree !== null &&
        (contour !== null
          ? option("declaree", "Contour Telepac", "Tout ce qui est dans le tracé", contour)
          : option("declaree", "Surface admissible PAC", "Retenue pour les aides", admissible))}
      {casier !== null && option("casier", "Casier viticole", ecartAvec(contour, casier), casier)}
      {choisie === "casier" && <input type="hidden" name="surface" value={aresSaisis(casier)} />}
      {option("autre", "Autre surface", "Celle que vous avez mesurée, par exemple", null)}
      {choisie === "autre" && (
        <div className="champ">
          <label htmlFor={id}>Surface plantée, en ares</label>
          <input
            id={id}
            name="surface"
            autoComplete="off"
            defaultValue={tapee}
            aria-invalid={erreur !== null}
            aria-describedby={erreur ? `${id}-erreur` : `${id}-aide`}
          />
          <p id={`${id}-aide`} className="aide">
            Exemple : 35,5.
          </p>
        </div>
      )}
      {choisie === "autre" && erreur && (
        <p id={`${id}-erreur`} className="erreur-champ" role="alert">
          <span aria-hidden="true">×</span> {erreur}
        </p>
      )}
      <p className="aide">
        {contour !== null && admissible !== null && `Pour information, la PAC retient ${ares(admissible)} pour les aides. `}
        {declaree !== null && choisie !== "declaree" && "Votre choix est gardé tant que le contour ne change pas."}
      </p>
    </fieldset>
  );
}

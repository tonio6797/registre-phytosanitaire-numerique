import { useId } from "react";
import type { Parcelle } from "../lib/api";
import { actifs, choixRestants, enM2, type Filtres, type Membres } from "../lib/filtres";

interface Props {
  parcelles: Parcelle[];
  filtres: Filtres;
  /** Parcelles des groupes choisis : les autres ne comptent plus dans les choix proposés. */
  membres?: Membres;
  changer: (filtres: Filtres) => void;
}

/** Filtre la liste et la carte sur ce que les imports Telepac et CVI ont fourni (PAR-11, PAR-14). */
export function FiltresParcelles({ parcelles, filtres, membres, changer }: Props) {
  const id = useId();
  const enCours = actifs(parcelles, filtres);
  const nombre = Object.keys(enCours).length;
  const poser = (cle: string, valeur: string) => changer({ ...filtres, [cle]: valeur });
  const surface = (cle: "min" | "max", libelle: string) => {
    const faux = enM2(filtres[cle] ?? "") === undefined;
    return (
      <div className="champ">
        <label htmlFor={`${id}-${cle}`}>{libelle}</label>
        <input
          id={`${id}-${cle}`}
          inputMode="decimal"
          autoComplete="off"
          value={filtres[cle] ?? ""}
          aria-invalid={faux}
          aria-describedby={faux ? `${id}-${cle}-erreur` : undefined}
          onChange={(e) => poser(cle, e.target.value)}
        />
        {faux && (
          <p id={`${id}-${cle}-erreur`} className="erreur-champ">
            Exemple : 25,5
          </p>
        )}
      </div>
    );
  };
  return (
    <details className="repli">
      <summary>Filtrer les parcelles{nombre > 0 && ` (${nombre} filtre${nombre > 1 ? "s" : ""})`}</summary>
      <div className="filtres" role="search">
        <div className="champ filtre-texte">
          <label htmlFor={`${id}-texte`}>Nom, îlot, commune ou lieu-dit</label>
          <input
            id={`${id}-texte`}
            type="search"
            autoComplete="off"
            value={filtres.texte ?? ""}
            onChange={(e) => poser("texte", e.target.value)}
          />
        </div>
        {choixRestants(parcelles, filtres, membres).map(({ cle, libelle, options, total }) => (
          <div className="champ" key={cle}>
            <label htmlFor={`${id}-${cle}`}>{libelle}</label>
            <select id={`${id}-${cle}`} value={enCours[cle] ?? ""} onChange={(e) => poser(cle, e.target.value)}>
              <option value="">Toutes ({total})</option>
              {options.map((o) => (
                <option key={o.valeur} value={o.valeur}>
                  {o.nom} ({o.nombre})
                </option>
              ))}
            </select>
          </div>
        ))}
        {surface("min", "Surface minimale, en ares")}
        {surface("max", "Surface maximale, en ares")}
      </div>
    </details>
  );
}

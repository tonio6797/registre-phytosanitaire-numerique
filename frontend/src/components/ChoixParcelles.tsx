import { useMemo, useState, type ReactNode } from "react";
import type { Groupe, Parcelle } from "../lib/api";
import { ares } from "../lib/format";
import { actifs, filtrer, type Filtres, type Membres } from "../lib/filtres";
import { basculer, bilan, etiquette, nomsCepages, situer, trier } from "../lib/parcelles";
import { CarteDifferee } from "./CarteDifferee";
import { FiltresParcelles } from "./FiltresParcelles";

interface Props {
  parcelles: Parcelle[];
  groupes: Groupe[];
  selection: ReadonlySet<number>;
  changer: (selection: Set<number>) => void;
  /** Action propre à une parcelle, au bout de sa ligne. */
  action?: (parcelle: Parcelle) => ReactNode;
  children?: ReactNode;
}

/** Les parcelles des groupes choisis, ou rien si aucun ne l'est. */
function reunir(groupes: Groupe[], choisis: ReadonlySet<number>): Membres {
  const retenus = groupes.filter((g) => choisis.has(g.id));
  return retenus.length > 0 ? new Set(retenus.flatMap((g) => g.parcelles)) : undefined;
}

/**
 * Choix par la carte, par groupe ou par la liste (PAR-4, PAR-9). Les trois restent d'accord.
 * Filtrer ne vide pas la sélection : on peut cumuler plusieurs filtres. Ce qui est caché est compté.
 * Un groupe fait les deux : il sélectionne ses parcelles et limite la liste, la carte et les filtres
 * à elles. Plusieurs groupes s'ajoutent.
 */
export function ChoixParcelles({ parcelles, groupes, selection, changer, action, children }: Props) {
  const [filtres, setFiltres] = useState<Filtres>({});
  const [choisis, setChoisis] = useState<ReadonlySet<number>>(new Set());
  const enCours = actifs(parcelles, filtres);
  const membres = useMemo(() => reunir(groupes, choisis), [groupes, choisis]);
  const filtre = Object.keys(enCours).length > 0 || membres !== undefined;
  const visibles = useMemo(() => trier(filtrer(parcelles, filtres, membres)), [parcelles, filtres, membres]);
  // Sans tenir compte des groupes choisis, pour pouvoir en ajouter un autre.
  const trouvees = new Set(filtrer(parcelles, filtres).map((p) => p.id));
  const reperes = useMemo(() => visibles.map((p) => ({ ...p, cle: String(p.id), libelle: etiquette(p) })), [visibles]);
  const cles = useMemo(() => new Set([...selection].map(String)), [selection]);
  const choisies = parcelles.filter((p) => selection.has(p.id));
  const presentes = new Set(visibles.map((p) => p.id));
  const cachees = choisies.filter((p) => !presentes.has(p.id)).length;

  function choisirGroupe(groupe: Groupe) {
    const suivants = basculer(choisis, [groupe.id]);
    const suivante = new Set(selection);
    if (suivants.has(groupe.id)) {
      for (const id of groupe.parcelles) if (trouvees.has(id)) suivante.add(id);
    } else {
      // Une parcelle qui est aussi dans un autre groupe choisi reste sélectionnée.
      const gardees = reunir(groupes, suivants);
      for (const id of groupe.parcelles) if (!gardees?.has(id)) suivante.delete(id);
    }
    setChoisis(suivants);
    changer(suivante);
  }
  function toutLiberer() {
    setChoisis(new Set());
    changer(new Set());
  }
  function toutAfficher() {
    setChoisis(new Set());
    setFiltres({});
  }

  return (
    <div className="duo">
      <div>
        <CarteDifferee
          reperes={reperes}
          selection={cles}
          filtre={filtre ? JSON.stringify([enCours, [...(membres ?? [])]]) : ""}
          toucher={(cle) => changer(basculer(selection, [Number(cle)]))}
        />
        {/* Reste visible avec la carte pendant que la liste défile. */}
        <div className="rangee">
          <p className="compteur" role="status">
            {choisies.length > 0 ? `Sélection : ${bilan(choisies)}` : bilan(visibles)}
            {choisies.length === 0 && filtre && ` sur ${parcelles.length}`}
            {cachees > 0 && `, dont ${cachees} hors du filtre`}
          </p>
          {children}
        </div>
      </div>
      <div>
        <div className="rangee" role="group" aria-label="Sélection rapide">
          {visibles.some((p) => !selection.has(p.id)) && (
            <button className="bouton" type="button" onClick={() => changer(new Set([...selection, ...presentes]))}>
              Tout sélectionner{filtre && ` (${visibles.length})`}
            </button>
          )}
          {choisies.length > 0 && (
            <button className="bouton" type="button" onClick={toutLiberer}>
              Tout désélectionner
            </button>
          )}
          {groupes.map((g) => {
            const nombre = g.parcelles.filter((p) => trouvees.has(p)).length;
            return (
              (nombre > 0 || choisis.has(g.id)) && (
                <button
                  key={g.id}
                  className="bouton pastille"
                  type="button"
                  aria-pressed={choisis.has(g.id)}
                  onClick={() => choisirGroupe(g)}
                >
                  {g.nom} ({nombre})
                </button>
              )
            );
          })}
        </div>
        {parcelles.length > 1 && (
          <FiltresParcelles parcelles={parcelles} filtres={filtres} membres={membres} changer={setFiltres} />
        )}
        {filtre && (
          <div className="rangee">
            {visibles.length === 0 && <p>Aucune parcelle ne correspond.</p>}
            <button className="bouton" type="button" onClick={toutAfficher}>
              Effacer les filtres
            </button>
          </div>
        )}
        <ul className="parcelles">
          {visibles.map((p) => (
            <li key={p.id}>
              <label className="case">
                <input
                  type="checkbox"
                  checked={selection.has(p.id)}
                  onChange={() => changer(basculer(selection, [p.id]))}
                />
                <span>
                  <strong>{p.libelle}</strong>
                  <span className="aide">
                    {[
                      situer(p),
                      p.surface_m2 !== null && ares(p.surface_m2),
                      nomsCepages(p).join(", "),
                      p.bio && "Agriculture biologique",
                    ].map((texte, rang) => texte && <span className="ligne" key={rang}>{texte}</span>)}
                  </span>
                </span>
              </label>
              {action?.(p)}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

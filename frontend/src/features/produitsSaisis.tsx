import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { ConditionsRepliees, MILIEUX, PERSONNES } from "../components/Conditions";
import { Liste, Refus, Saisi } from "../components/Saisi";
import { api, type Favori, type Produit, type ProduitApplique, type ProduitUtilise, type Resultats, type Usage } from "../lib/api";
import { pluriel, quantite } from "../lib/format";
import { MODES, zones } from "../lib/libelles";
import { useApresPause } from "../lib/pause";
import { EtatProduit } from "./produits";

const PROPOSES = 8;

/** Une ligne par nom commercial : c'est le nom choisi qui entre au registre. */
function compter({ total, approches, produits }: Resultats): string {
  if (total === 0) return "Aucun produit trouvé au catalogue.";
  if (approches) return "Aucun nom exact. Noms ressemblants, vérifiez l'AMM :";
  if (total > PROPOSES) return `${pluriel(total, "produit")}, les ${PROPOSES} premiers sont affichés.`;
  const noms = produits.reduce((n, p) => n + 1 + p.autres_noms.length, 0);
  return `${pluriel(total, "produit")}${noms > total ? `, sous ${noms} noms commerciaux` : ""}.`;
}

const RETRAIT = "Retrait";
const enCours = (u: Usage, date: string) =>
  u.etat !== RETRAIT || (u.fin_utilisation !== null && u.fin_utilisation >= date);

function nommer(u: Usage, date: string): string {
  const mode = u.mode && u.mode !== u.cible && u.mode !== "Trt Part.Aer." ? (MODES[u.mode] ?? u.mode) : null;
  const dose = u.dose && `${quantite(u.dose, u.unite)} au plus`;
  return [u.cible, mode, dose, !enCours(u, date) && "usage retiré"].filter(Boolean).join(", ");
}

/** Conditions de l'usage, à lire avant de noter la dose (PRO-7). */
function conditions(u: Usage): string[] {
  return [
    u.dose ? `Dose autorisée : ${quantite(u.dose, u.unite)}.` : "",
    u.applications_max ? `${u.applications_max} application${u.applications_max > 1 ? "s" : ""} au plus.` : "",
    u.delai_recolte_jours !== null ? `${u.delai_recolte_jours} jours avant la récolte.` : "",
    ...zones(u).map((z) => `${z}.`),
    u.condition?.trim() ?? "",
  ].filter(Boolean);
}

interface LigneProps {
  rang: number;
  produit: ProduitApplique;
  date: string;
  unites: string[];
  dernier: ProduitUtilise | undefined;
  changer: (valeurs: Partial<ProduitApplique>) => void;
  retirer: () => void;
}

function Ligne({ rang, produit: p, date, unites, dernier, changer, retirer }: LigneProps) {
  const [libre, setLibre] = useState(false);
  const champ = (nom: string) => `produit.${rang}.${nom}`;
  // Un produit absent du catalogue se décrit à la main.
  const requete = useQuery({
    queryKey: ["produit", p.amm],
    queryFn: () => api<Produit>("GET", `/produits/${encodeURIComponent(p.amm!)}`),
    enabled: p.amm !== null && /^\d{7}$/.test(p.amm),
  });
  const usages = [...(requete.data?.usages ?? [])]
    .filter((u) => u.cible)
    .sort((a, b) => Number(enCours(b, date)) - Number(enCours(a, date)));
  const memes = (u: Usage) => u.cible === p.cible && u.mode === p.mode;
  const choisi = usages.findIndex((u) => memes(u) && u.unite === p.unite);
  const rangUsage = choisi >= 0 ? choisi : usages.findIndex(memes);
  const usage = usages[rangUsage];
  const prendre = (u: Usage) => changer({ cible: u.cible, mode: u.mode, unite: u.unite ?? p.unite });

  // PRO-4 : un seul usage, rien à choisir.
  const seul = usages.length === 1 && !p.cible && !p.unite && !libre ? usages[0] : undefined;
  useEffect(() => {
    if (seul) prendre(seul);
  });

  const horsListe = !requete.isPending && (usages.length === 0 || libre || (p.cible !== null && !usage));
  const manuel = p.amm === null || !/^\d{7}$/.test(p.amm) || requete.isError;
  return (
    <li className="produit-saisi">
      <div className="produit-titre">
        <div>
          <strong>{p.nom || "Produit hors catalogue"}</strong>
          {p.amm && !manuel && (
            <span className="aide">
              AMM <span className="mono">{p.amm}</span>
            </span>
          )}
        </div>
        <button className="bouton" type="button" onClick={retirer} aria-label={`Retirer ${p.nom || "ce produit"}`}>
          Retirer
        </button>
      </div>
      <Refus champ={`produit.${rang}`} />
      {manuel && (
        <>
          <Saisi nom={champ("nom")} libelle="Nom du produit" valeur={p.nom} changer={(nom) => changer({ nom })} />
          <Saisi
            nom={champ("amm")}
            libelle="Numéro d'AMM"
            aide="7 chiffres, sur l'étiquette. Laissez vide si le produit n'en a pas."
            valeur={p.amm ?? ""}
            chiffres
            changer={(amm) => changer({ amm: amm.trim() || null })}
          />
        </>
      )}
      {usages.length > 0 && (
        <Liste
          nom={champ("usage")}
          libelle="Contre quoi ?"
          valeur={libre || (p.cible !== null && !usage) ? "autre" : usage ? String(rangUsage) : ""}
          changer={(v) => {
            setLibre(v === "autre");
            const u = usages[Number(v)];
            if (v === "autre") changer({ cible: null, mode: null });
            else if (u) prendre(u);
          }}
          aide="Si vous visiez plusieurs cibles, prenez celle qui a fixé la dose."
        >
          <option value="" disabled>
            Choisissez
          </option>
          {usages.map((u, i) => (
            <option key={u.id} value={i}>
              {nommer(u, date)}
            </option>
          ))}
          <option value="autre">Autre cible…</option>
        </Liste>
      )}
      {(manuel || horsListe) && (
        <>
          <Saisi
            nom={champ("cible")}
            libelle="Cible visée"
            aide="Exemple : Mildiou(s)."
            valeur={p.cible ?? ""}
            changer={(cible) => changer({ cible: cible || null })}
          />
          <Saisi
            nom={champ("mode")}
            libelle="Mode d'application (facultatif)"
            valeur={p.mode ?? ""}
            changer={(mode) => changer({ mode: mode || null })}
          />
        </>
      )}
      <div className="deux-champs">
        <Saisi
          nom={champ("dose")}
          libelle="Dose appliquée"
          valeur={p.dose}
          nombre
          changer={(dose) => changer({ dose })}
        />
        <Liste nom={champ("unite")} libelle="Unité" valeur={p.unite} changer={(unite) => changer({ unite })}
          aide={usage?.unite && usage.unite === p.unite ? "Unité de l'AMM" : undefined}>
          <option value="" disabled>
            Choisissez
          </option>
          {[...new Set([...usages.flatMap((u) => u.unite ?? []), ...unites, ...(p.unite ? [p.unite] : [])])].map((u) => (
            <option key={u}>{u}</option>
          ))}
        </Liste>
      </div>
      {dernier && p.dose === "" && (
        <button
          className="bouton"
          type="button"
          onClick={() => changer({ dose: dernier.dose.replace(".", ","), unite: dernier.unite })}
        >
          Même dose que la dernière fois : {quantite(dernier.dose, dernier.unite)}
        </button>
      )}
      {usage && conditions(usage).length > 0 && <p className="aide">{conditions(usage).join(" ")}</p>}
      {requete.data && (
        <>
          <ConditionsRepliees
            titre="Équipements de protection et emploi"
            groupe={PERSONNES}
            conditions={requete.data.conditions}
          />
          <ConditionsRepliees
            titre="Distances et protection des milieux"
            groupe={MILIEUX}
            conditions={requete.data.conditions}
          />
        </>
      )}
    </li>
  );
}

interface Props {
  produits: ProduitApplique[];
  date: string;
  unites: string[];
  derniers: ProduitUtilise[];
  changer: (produits: ProduitApplique[]) => void;
}

const PRODUIT_VIDE: ProduitApplique = { ligne: null, amm: null, nom: "", dose: "", unite: "", cible: null, mode: null };

/** Favoris, puis derniers produits, puis recherche (PRO-8). */
export function ProduitsSaisis({ produits, date, unites, derniers, changer }: Props) {
  const [ajout, setAjout] = useState(false);
  const favoris = useQuery({ queryKey: ["favoris"], queryFn: () => api<Favori[]>("GET", "/produits/favoris") });
  const memoire = new Map(derniers.map((d) => [d.amm ?? d.produit, d]));
  const pris = new Set(produits.map((p) => p.amm ?? p.nom));

  function ajouter(amm: string | null, nom: string) {
    const avant = amm ? memoire.get(amm) : undefined;
    changer([
      ...produits,
      {
        ...PRODUIT_VIDE,
        amm,
        nom,
        // Même usage que la dernière fois, affiché et modifiable. La dose, elle, se redonne.
        ...(avant && { cible: avant.cible, mode: avant.mode, unite: avant.unite }),
      },
    ]);
    setAjout(false);
  }

  const raccourcis = new Map<string, { amm: string | null; nom: string }>();
  for (const f of favoris.data ?? []) raccourcis.set(f.amm, { amm: f.amm, nom: f.nom });
  for (const d of derniers) {
    const cle = d.amm ?? d.produit;
    if (!raccourcis.has(cle)) raccourcis.set(cle, { amm: d.amm, nom: d.produit });
  }
  const proposes = [...raccourcis].filter(([cle]) => !pris.has(cle)).slice(0, 12);

  return (
    <>
      {produits.length > 0 && (
        <ul className="produits-saisis">
          {produits.map((p, rang) => (
            <Ligne
              // Une ligne se reconnaît à son produit ; deux lignes identiques, à leur rang.
              key={`${p.amm ?? "libre"}-${rang}`}
              rang={rang}
              produit={p}
              date={date}
              unites={unites}
              dernier={memoire.get(p.amm ?? p.nom)}
              changer={(valeurs) => changer(produits.map((x, i) => (i === rang ? { ...x, ...valeurs } : x)))}
              retirer={() => changer(produits.filter((_, i) => i !== rang))}
            />
          ))}
        </ul>
      )}
      {produits.length > 0 && !ajout ? (
        <button className="bouton" type="button" onClick={() => setAjout(true)}>
          Ajouter un produit à la cuve
        </button>
      ) : (
        <div className="ajout-produit">
          {proposes.length > 0 && (
            <div className="rangee" role="group" aria-label="Mes produits et derniers utilisés">
              {proposes.map(([cle, r]) => (
                <button key={cle} className="bouton pastille" type="button" onClick={() => ajouter(r.amm, r.nom)}>
                  {r.nom}
                </button>
              ))}
            </div>
          )}
          <Recherche ajouter={ajouter} />
        </div>
      )}
    </>
  );
}

function Recherche({ ajouter }: { ajouter: (amm: string | null, nom: string) => void }) {
  const id = useId();
  const [texte, setTexte] = useState("");
  const demande = useApresPause(texte.trim(), 200);
  const requete = useQuery({
    queryKey: ["produits", demande],
    queryFn: ({ signal }) =>
      api<Resultats>("GET", `/produits?${new URLSearchParams({ q: demande })}`, undefined, signal),
    enabled: demande.length > 1,
  });
  // Des résultats en retard sur la frappe ne doivent pas rester cliquables.
  const resultats = texte.trim() === demande && demande.length > 1 ? requete.data : undefined;
  return (
    <>
      <div className="champ">
        <label htmlFor={id}>Chercher un produit</label>
        <input
          id={id}
          name="produits"
          type="search"
          value={texte}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => setTexte(e.target.value)}
          // Entrée lance la recherche du navigateur : elle ne doit pas envoyer le traitement.
          onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
          aria-describedby={`${id}-aide`}
        />
        <p id={`${id}-aide`} className="aide">
          Nom commercial ou numéro d'AMM.
        </p>
      </div>
      <Refus champ="produits" />
      {resultats && (
        <>
          <p role="status">{compter(resultats)}</p>
          <ul className="propositions">
            {resultats.produits.slice(0, PROPOSES).map((p) => (
              <li key={p.amm}>
                {[p.nom, ...p.autres_noms].map((nom) => (
                  <button key={nom} className="bouton" type="button" onClick={() => ajouter(p.amm, nom)}>
                    <span>
                      <strong>{nom}</strong>
                      {nom !== p.nom && <span className="aide">Autre nom de {p.nom}</span>}
                      <span className="aide">
                        AMM <span className="mono">{p.amm}</span>
                        {p.fonctions && `, ${p.fonctions.replaceAll(" | ", ", ").toLowerCase()}`}
                      </span>
                      <EtatProduit produit={p} />
                    </span>
                  </button>
                ))}
              </li>
            ))}
          </ul>
        </>
      )}
      <button className="lien" type="button" onClick={() => ajouter(null, texte.trim())}>
        Il n'est pas au catalogue : le décrire à la main
      </button>
    </>
  );
}

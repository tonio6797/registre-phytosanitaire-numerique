import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type ReactNode } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { Conditions, ConditionsRepliees, MILIEUX, PERSONNES } from "../components/Conditions";
import {
  api,
  type DoseReference,
  type Etablissement,
  type Favori,
  type Produit,
  type ProduitTrouve,
  type Resultats,
  type Usage,
  type UsageFait,
  type Utilisation,
} from "../lib/api";
import { entier, jour, pluriel, quantite } from "../lib/format";
import { SEGMENTS, zones } from "../lib/libelles";
import { useApresPause } from "../lib/pause";
import { AvecCampagne } from "./campagne";
import { AvecExploitation } from "./exploitation";

const LONGUEUR_MIN = 2;
const ARRETE_2017 =
  "https://aida.ineris.fr/reglementation/arrete-040517-relatif-a-mise-marche-a-lutilisation-produits-phytopharmaceutiques";
/** « Mes produits », propres à chaque compte (PRO-8). */
export const useFavoris = () =>
  useQuery({ queryKey: ["favoris"], queryFn: () => api<Favori[]>("GET", "/produits/favoris") });

/** `complet` : hors d'une liste, le bouton dit où le produit va. */
function BoutonFavori({ amm, nom, complet }: { amm: string; nom: string; complet?: boolean }) {
  const cache = useQueryClient();
  const favoris = useFavoris();
  const dedans = favoris.data?.some((f) => f.amm === amm) ?? false;
  const basculer = useMutation({
    mutationFn: () => api(dedans ? "DELETE" : "PUT", `/produits/${encodeURIComponent(amm)}/favori`),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["favoris"] }),
  });
  if (!favoris.data) return null;
  return (
    <div className="favori">
      <button
        className="bouton"
        type="button"
        aria-label={dedans ? `Retirer ${nom} de mes produits` : `Ajouter ${nom} à mes produits`}
        aria-disabled={basculer.isPending}
        onClick={() => !basculer.isPending && basculer.mutate()}
      >
        {dedans ? "Retirer" : "Ajouter"}
        {complet && (dedans ? " de mes produits" : " à mes produits")}
      </button>
      {basculer.error && <Message niveau="erreur">{basculer.error.message}</Message>}
    </div>
  );
}

function MesProduits() {
  const etablissements = useQuery({
    queryKey: ["etablissements"],
    queryFn: () => api<Etablissement[]>("GET", "/etablissements"),
  });
  const exploitation = etablissements.data?.some((e) => e.type === "exploitation" && e.actif);
  return (
    <>
      <h2>Mes produits</h2>
      {exploitation ? (
        <AvecExploitation>
          {(e) => (
            <AvecCampagne exploitation={e}>{(annee) => <Utilises key={e.id} exploitation={e} annee={annee} />}</AvecCampagne>
          )}
        </AvecExploitation>
      ) : (
        !etablissements.isPending && <Favoris />
      )}
    </>
  );
}

/** Produits de la campagne, puis ceux que le compte a gardés et n'a pas encore utilisés (PRO-9). */
function Utilises({ exploitation, annee }: { exploitation: Etablissement; annee: number }) {
  const requete = useQuery({
    // « registre » : une saisie ou une correction refait le compte.
    queryKey: ["registre", exploitation.id, "produits", annee],
    queryFn: () => api<Utilisation>("GET", `/produits/utilises?etablissement_id=${exploitation.id}&annee=${annee}`),
  });
  const u = requete.data;
  if (u?.produits.length === 0)
    return (
      <>
        <p>Aucun produit utilisé pendant la campagne {annee}.</p>
        <Favoris />
      </>
    );
  return (
    <>
      <Chargement requete={requete}>
        {(u) => (
          <>
            <h3>
              Utilisés pendant la campagne {u.annee}
            </h3>
            <p className="aide">
              Le nombre d'applications autorisé vaut par parcelle et par cible. Il est comparé à la parcelle la plus
              traitée. L'étiquette fait foi.
            </p>
            <ul className="resultats">
              {u.produits.map((x) => (
                <li key={x.amm ?? x.nom}>
                  <LigneProduit amm={x.amm} nom={x.nom} produit={x.produit} absence="Absent du catalogue">
                    <span>
                      {pluriel(x.passages, "passage")}, {x.passages > 1 ? "le dernier " : ""}le {jour(x.dernier)}
                    </span>
                    {x.usages.map((f) => (
                      <Applications
                        key={`${f.cible} ${f.mode}`}
                        usage={f}
                        mode={x.usages.filter((g) => g.cible === f.cible).length > 1}
                      />
                    ))}
                  </LigneProduit>
                  {x.produit && <BoutonFavori amm={x.produit.amm} nom={x.nom} />}
                </li>
              ))}
            </ul>
          </>
        )}
      </Chargement>
      {!requete.isPending && <Favoris sauf={new Set(u?.produits.map((x) => x.amm))} />}
    </>
  );
}

/** « 2 applications sur 2 autorisées ». Le mode n'est écrit que s'il distingue deux lignes. */
function Applications({ usage: f, mode }: { usage: UsageFait; mode: boolean }) {
  const { applications: n, maximum } = f;
  const cible = [f.cible ?? "Cible non notée", mode && (f.mode ?? "mode non noté")].filter(Boolean).join(", ");
  const autres = f.parcelles.length - 3;
  const lieux = f.parcelles.slice(0, 3).join(", ") + (autres > 0 ? ` et ${autres} autre${autres > 1 ? "s" : ""}` : "");
  return (
    <span>
      {cible} : {pluriel(n, "application")}
      {maximum === null ? ". Maximum non précisé au catalogue." : ` sur ${maximum} autorisée${maximum > 1 ? "s" : ""}`}
      {maximum !== null && n >= maximum && (
        <span className={`situation situation-${n > maximum ? "fermee" : "limitee"}`}>
          {n > maximum ? "Maximum dépassé" : "Maximum atteint"} : {lieux}
        </span>
      )}
    </span>
  );
}

/** Un produit du catalogue mène à sa fiche. Les autres gardent leur nom. */
function LigneProduit({
  amm,
  nom,
  produit,
  absence,
  children,
}: {
  amm: string | null;
  nom: string;
  produit: ProduitTrouve | null;
  absence: string;
  children?: ReactNode;
}) {
  if (produit) return <LienProduit produit={produit}>{children}</LienProduit>;
  return (
    <div className="absent">
      <strong>{nom}</strong>
      {amm && (
        <span>
          <span className="aide">AMM</span> <span className="mono">{amm}</span>
        </span>
      )}
      <span className="situation situation-fermee">{absence}</span>
      {children}
    </div>
  );
}

/** `sauf` : produits déjà montrés parmi ceux de la campagne. */
function Favoris({ sauf }: { sauf?: Set<string | null> }) {
  const favoris = useFavoris();
  return (
    <Chargement requete={favoris}>
      {(tous) => {
        const liste = tous.filter((f) => !sauf?.has(f.amm));
        if (liste.length === 0)
          return sauf?.size ? null : (
            <p className="vide">Cherchez un produit, puis touchez « Ajouter » pour le retrouver ici.</p>
          );
        return (
          <>
            {sauf && sauf.size > 0 && <h3>Gardés, pas encore utilisés</h3>}
            <ul className="resultats">
              {liste.map(({ amm, nom, produit }) => (
                <li key={amm}>
                  <LigneProduit amm={amm} nom={nom} produit={produit} absence="N'est plus dans le catalogue" />
                  <BoutonFavori amm={amm} nom={nom} />
                </li>
              ))}
            </ul>
          </>
        );
      }}
    </Chargement>
  );
}

export function Produits() {
  return (
    <Page titre="Produits">
      <RechercheProduits />
    </Page>
  );
}

/** Recherche et « Mes produits », aussi dans la configuration pas à pas (ADM-9). */
export function RechercheProduits() {
  const id = useId();
  const [adresse, setAdresse] = useSearchParams();
  // La recherche reste dans l'adresse : revenir d'une fiche la retrouve.
  const [texte, setTexte] = useState(adresse.get("q") ?? "");
  const demande = useApresPause(texte.trim(), 200);
  const requete = useQuery({
    queryKey: ["produits", demande],
    queryFn: ({ signal }) =>
      api<Resultats>("GET", `/produits?${new URLSearchParams({ q: demande })}`, undefined, signal),
    placeholderData: (precedent) => precedent,
    // Juste après l'installation, le catalogue est encore en route.
    refetchInterval: (q) => (q.state.data?.catalogue_du === null ? 5000 : false),
  });
  // Des résultats qui ne correspondent plus à la saisie ne doivent pas rester cliquables.
  const enAttente = requete.isPlaceholderData || texte.trim() !== demande;

  return (
    <>
      <div className="champ" role="search">
        <label htmlFor={id}>Rechercher un produit</label>
        <input
          id={id}
          type="search"
          value={texte}
          autoComplete="off"
          spellCheck={false}
          aria-describedby={`${id}-aide`}
          onChange={(e) => {
            setTexte(e.target.value);
            setAdresse(e.target.value ? { q: e.target.value } : {}, { replace: true });
          }}
        />
        <p id={`${id}-aide`} className="aide">
          Nom commercial ou numéro d'AMM (autorisation de mise sur le marché).
        </p>
      </div>
      <Chargement requete={requete}>
        {(r) =>
          r.catalogue_du === null ? (
            <Message niveau="information">
              Le catalogue des produits n'est pas encore chargé. Il se télécharge seul si l'application a
              accès à Internet. L'exploitant peut suivre son état dans Réglages, « Données officielles ».
            </Message>
          ) : (
            <>
              {texte.trim().length < LONGUEUR_MIN && <MesProduits />}
              <Liste resultats={r} saisie={demande} enAttente={enAttente} />
              <Source date={r.catalogue_du} />
            </>
          )
        }
      </Chargement>
    </>
  );
}

function resume(r: Resultats, saisie: string): string {
  if (saisie.length < LONGUEUR_MIN) {
    return `${entier(r.autorises)} produits professionnels autorisés sur vigne, adjuvants compris.`;
  }
  if (r.total === 0) {
    return "Aucun produit trouvé. Vérifiez le nom ou le numéro d'AMM sur l'étiquette.";
  }
  const nombre = r.total === 1 ? "1 produit" : `${entier(r.total)} produits`;
  const suite = r.total > r.produits.length ? `, les ${r.produits.length} premiers sont affichés` : "";
  return r.approches
    ? `Aucun nom exact. Noms ressemblants : ${nombre}${suite}. Vérifiez l'AMM.`
    : `${nombre}${suite}.`;
}

function Liste({
  resultats,
  saisie,
  enAttente,
}: {
  resultats: Resultats;
  saisie: string;
  enAttente: boolean;
}) {
  return (
    <>
      <p role="status">{enAttente ? "Recherche…" : resume(resultats, saisie)}</p>
      {!enAttente && resultats.produits.length > 0 && (
        <ul className="resultats">
          {resultats.produits.map((p) => (
            <li key={p.amm}>
              <LienProduit produit={p} />
              <BoutonFavori amm={p.amm} nom={p.nom} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function LienProduit({ produit: p, children }: { produit: ProduitTrouve; children?: ReactNode }) {
  const { pathname, search } = useLocation();
  return (
    <Link to={`/produits/${p.amm}`} state={{ retour: pathname + search }}>
      <strong>{p.nom}</strong>
      {p.autres_noms.length > 0 && <span className="aide">Ou {p.autres_noms.join(", ")}</span>}
      <span>
        <span className="aide">AMM</span> <span className="mono">{p.amm}</span>
        {p.fonctions && `, ${p.fonctions.replaceAll(" | ", ", ").toLowerCase()}`}
      </span>
      <EtatProduit produit={p} />
      {children}
    </Link>
  );
}

export function EtatProduit({ produit: p }: { produit: ProduitTrouve }) {
  const mots = {
    autorise: "Autorisé",
    sans_usage_vigne: "Autorisé, mais sans usage sur la vigne",
    usage_retire: "Usages sur vigne retirés",
    retire: p.retire_le ? `Retiré le ${jour(p.retire_le)}` : "Retiré",
  };
  const limite = p.situation === "retire" || p.situation === "usage_retire";
  const delai = limite && p.fin_utilisation;
  const ton = p.situation === "autorise" ? "ouverte" : p.utilisable ? "limitee" : "fermee";
  return (
    <span className={`situation situation-${ton}`}>
      {mots[p.situation]}
      {delai && `, ${p.utilisable ? "utilisable jusqu'au" : "fin d'utilisation le"} ${jour(delai)}`}
      {p.amateur && ", gamme jardin"}
    </span>
  );
}

function Source({ date }: { date: string }) {
  return (
    <p className="aide">
      Données E-Phy - Anses du {jour(date)}. Elles n'ont pas de valeur juridique : vérifiez l'étiquette
      du produit.
    </p>
  );
}

/** Page d'où l'on a ouvert la fiche, avec sa recherche. À défaut, par exemple un signet : Produits. */
function useRetour() {
  const etat = useLocation().state as { retour?: string } | null;
  const vers = etat?.retour ?? "/produits";
  const nom = vers === "/" ? "Accueil" : vers.startsWith("/demarrer") ? "Configuration pas à pas" : "Produits";
  return { vers, nom };
}

export function FicheProduit() {
  const { amm } = useParams();
  const retour = useRetour();
  const requete = useQuery({
    queryKey: ["produit", amm],
    queryFn: () => api<Produit>("GET", `/produits/${encodeURIComponent(amm!)}`),
  });
  return (
    <Page titre={requete.data?.nom ?? "Produit"} retour={retour}>
      <Chargement requete={requete}>{(p) => <Fiche produit={p} />}</Chargement>
    </Page>
  );
}

function Fiche({ produit: p }: { produit: Produit }) {
  const { state } = useLocation();
  const lignes: [string, string | null][] = [
    ["Autres noms", p.autres_noms.join(", ") || null],
    ["Fonctions", p.fonctions?.replaceAll(" | ", ", ") ?? null],
    ["Substances actives", p.substances?.replaceAll(" | ", ", ") ?? null],
    ["Titulaire", p.titulaire],
  ];
  return (
    <>
      <EtatProduit produit={p} />
      <BoutonFavori amm={p.amm} nom={p.nom} complet />
      <dl className="donnees">
        <dt>Numéro d'AMM</dt>
        <dd className="mono">{p.amm}</dd>
        {lignes.map(
          ([nom, valeur]) =>
            valeur && (
              <div key={nom} className="donnee">
                <dt>{nom}</dt>
                <dd>{valeur}</dd>
              </div>
            ),
        )}
      </dl>
      {p.amm_reference && (
        <Message niveau="information">
          Permis de commerce parallèle. Les usages et les doses affichés sont ceux du produit français de
          référence, <Link to={`/produits/${p.amm_reference}`} state={state}>AMM {p.amm_reference}</Link>.
        </Message>
      )}
      <h2>{p.type === "ADJUVANT" ? "Usages" : "Usages sur vigne"}</h2>
      {p.usages.length === 0 ? (
        <p className="vide">Le catalogue n'indique aucun usage sur la vigne.</p>
      ) : (
        <ul className="fiches fiches-simples">
          {p.usages.map((u) => (
            <li key={u.id}>
              <LigneUsage usage={u} />
            </li>
          ))}
        </ul>
      )}
      <Protection produit={p} />
      {p.doses_reference.length > 0 && <DosesReference doses={p.doses_reference} />}
      {p.catalogue_du && <Source date={p.catalogue_du} />}
    </>
  );
}

/** Délai de rentrée, riverains et milieux (PRO-7). */
function Protection({ produit: p }: { produit: Produit }) {
  const r = p.rentree;
  const phrase = r?.texte && (r.heures === null || r.heures === 0 || r.texte.replace(/[ .]+$/, "") !== `${r.heures} heures`);
  return (
    <>
      <h2>Délai de rentrée et distances</h2>
      <dl className="donnees">
        <dt>Délai de rentrée en plein champ</dt>
        {r ? (
          <dd>
            {r.heures ? <strong>{r.heures} heures</strong> : r.texte}
            {phrase && Boolean(r.heures) && <span className="ligne">E-Phy : « {r.texte} »</span>}
            <span className="ligne aide">{r.explication}</span>
          </dd>
        ) : (
          <dd>Non renseigné au catalogue. Lisez l'étiquette.</dd>
        )}
        <Conditions groupe={MILIEUX} conditions={p.conditions} />
      </dl>
      <ConditionsRepliees titre="Équipements de protection et emploi" groupe={PERSONNES} conditions={p.conditions} />
      <p className="aide">
        Sans zone non traitée (ZNT) sur l'étiquette, gardez au moins 5 m des points d'eau.
        {p.riverains_20m !== null &&
          !p.conditions.some((c) => c.categorie === "Riverains") &&
          ` Sans distance propre au produit, gardez en vigne ${
            p.riverains_20m
              ? "au moins 20 m"
              : "20 m si une de ses substances est un perturbateur endocrinien, ce que le catalogue ne dit pas, ou 10 m sinon,"
          } des lieux habités ou accueillant régulièrement des travailleurs. Une charte locale peut réduire les 10 m ; biocontrôle, substances de base et à faible risque en sont dispensés.`}{" "}
        Source :{" "}
        <a href={ARRETE_2017} target="_blank" rel="noreferrer">
          arrêté du 4 mai 2017
        </a>
        , articles 3, 12, 14-1 et 14-2, lu le 25/12/2026.
      </p>
    </>
  );
}

function precisions(u: Usage): string[] {
  const { stade_min: min, stade_max: max } = u;
  return [
    u.applications_max && `${u.applications_max} application${u.applications_max > 1 ? "s" : ""} au plus`,
    u.intervalle_jours && `${u.intervalle_jours} jours entre deux applications`,
    u.delai_recolte_jours !== null && `${u.delai_recolte_jours} jours avant la récolte`,
    u.delai_recolte_stade && `au plus tard au stade ${u.delai_recolte_stade}`,
    ...zones(u),
    min && max ? `stades ${min} à ${max}` : min ? `à partir du stade ${min}` : max && `jusqu'au stade ${max}`,
  ].filter((t): t is string => Boolean(t));
}

function LigneUsage({ usage: u }: { usage: Usage }) {
  const retire = u.etat === "Retrait";
  return (
    <div>
      <strong className="fiche-titre">{u.libelle.split("*").slice(1).join(", ")}</strong>
      <span className="ligne">
        {u.dose ? `Dose autorisée : ${quantite(u.dose, u.unite)}` : "Dose non précisée"}
      </span>
      {precisions(u).length > 0 && <span className="ligne">{precisions(u).join(", ")}</span>}
      {retire && (
        <span className="situation situation-limitee">
          Usage retiré{u.fin_utilisation && `, fin d'utilisation le ${jour(u.fin_utilisation)}`}
        </span>
      )}
      {u.etat === "Autorisé (Provisoire)" && <span className="ligne">Autorisation provisoire</span>}
      {u.condition && <span className="aide">{u.condition}</span>}
    </div>
  );
}

function DosesReference({ doses }: { doses: DoseReference[] }) {
  return (
    <>
      <h2>Doses de référence IFT</h2>
      <p>
        Campagne {doses[0]!.campagne}. Elles servent à calculer l'IFT (indicateur de fréquence
        de traitements). Ce ne sont pas des doses conseillées.
      </p>
      <table>
        <thead>
          <tr>
            <th scope="col">Cible</th>
            <th scope="col">Dose</th>
            <th scope="col">Segment</th>
          </tr>
        </thead>
        <tbody>
          {doses.map((d) => (
            <tr key={d.id}>
              <th scope="row">
                {d.cible ?? "Toutes cibles"}
                {d.type_dose === "TS" && " (plants)"}
              </th>
              <td>{d.dose ? quantite(d.dose, d.unite) : "Sans dose"}</td>
              <td>{d.biocontrole ? "Biocontrôle" : SEGMENTS[d.segment]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

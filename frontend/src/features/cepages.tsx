import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useMemo, useRef, useState } from "react";
import { CarteDifferee } from "../components/CarteDifferee";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { api, ErreurApi, type ApercuCvi, type ColonneCvi, type Etablissement, type Parcelle, type Plantation, type Rapprochement } from "../lib/api";
import { enBase64 } from "../lib/fichier";
import { simple } from "../lib/filtres";
import { ares, pluriel } from "../lib/format";
import { etiquette, trier } from "../lib/parcelles";
import { AvecExploitation } from "./exploitation";
import { useParcellaire } from "./parcelles";

const TAILLE_MAX = 5_000_000;
/** « SAINT ELOI » et « Saint-Éloi » : la même commune. */
const normaliser = (t: string) => simple(t).replace(/[^a-z0-9]+/g, " ").trim();
const COLONNES: [ColonneCvi, string][] = [
  ["cepage", "Cépage"],
  ["surface", "Surface plantée"],
  ["commune", "Commune"],
  ["section", "Section cadastrale"],
  ["numero", "Numéro de parcelle cadastrale"],
  ["lieu_dit", "Lieu-dit"],
  ["annee", "Année de plantation"],
  ["ordre", "Numéro d'ordre de la plantation"],
];

/** Cépages repris du casier viticole, puis rattachés aux parcelles (PAR-14). */
export function Cepages() {
  return (
    <Page titre="Cépages" retour={{ vers: "/parcelles", nom: "Parcelles" }} large>
      <AvecExploitation>{(e) => <GestionCepages key={e.id} exploitation={e} />}</AvecExploitation>
    </Page>
  );
}

/** `replie` : dans la configuration pas à pas, l'import est proposé, pas imposé (ADM-9). */
export function GestionCepages({ exploitation, replie = false }: { exploitation: Etablissement; replie?: boolean }) {
  const cache = useQueryClient();
  // Change à chaque import : la liste reprend alors son ordre, « à rattacher » d'abord.
  const [version, setVersion] = useState(0);
  const [imports, setImports] = useState(0);
  const [importees, setImportees] = useState<{ plantations: number; rattachees: number } | null>(null);
  const plantations = useQuery({
    queryKey: ["cepages", exploitation.id],
    queryFn: () => api<Plantation[]>("GET", `/cepages?etablissement_id=${exploitation.id}`),
  });
  const parcellaire = useParcellaire(exploitation, null);
  const cadastre = useMutation({
    mutationFn: () => api<Rapprochement>("GET", `/cepages/cadastre?etablissement_id=${exploitation.id}`),
    // La liste se remonte alors, « à vérifier » d'abord.
    onSuccess: () => setVersion((v) => v + 1),
  });
  return (
    <Chargement requete={plantations}>
      {(lignes) => (
        <Chargement requete={parcellaire}>
          {(p) => (
            <>
              {importees && (
                <Message niveau="succes">
                  {importees.plantations} plantations importées, dont {importees.rattachees} déjà rattachées.
                </Message>
              )}
              <ImportCvi
                key={`import-${imports}`}
                exploitation={exploitation}
                ouvert={lignes.length === 0 && !replie}
                fini={async (bilan, chercher) => {
                  await cache.invalidateQueries({ queryKey: ["cepages", exploitation.id] });
                  await cache.invalidateQueries({ queryKey: ["parcelles"] });
                  setImportees(bilan);
                  setImports((n) => n + 1);
                  setVersion((v) => v + 1);
                  cadastre.reset();
                  if (chercher && bilan.rattachees < bilan.plantations) cadastre.mutate();
                }}
              />
              {lignes.length > 0 && (
                <Rattachements
                  key={`liste-${version}`}
                  exploitation={exploitation}
                  plantations={lignes}
                  parcelles={p.parcelles.filter((x) => !x.retiree)}
                  cadastre={{
                    enCours: cadastre.isPending,
                    erreur: cadastre.error,
                    resultat: cadastre.data ?? null,
                    chercher: () => !cadastre.isPending && cadastre.mutate(),
                  }}
                />
              )}
            </>
          )}
        </Chargement>
      )}
    </Chargement>
  );
}

function ImportCvi({
  exploitation,
  ouvert,
  fini,
}: {
  exploitation: Etablissement;
  ouvert: boolean;
  fini: (bilan: { plantations: number; rattachees: number }, chercher: boolean) => Promise<void>;
}) {
  const id = useId();
  const [fichier, setFichier] = useState<string | null>(null);
  const [apercu, setApercu] = useState<ApercuCvi | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [chercher, setChercher] = useState(true);
  const [occupe, setOccupe] = useState<"" | "lecture" | "import">("");
  const demande = useRef(0);

  async function lire(contenu: () => Promise<string>, options: { colonnes?: ApercuCvi["choix"]; unite?: string } = {}) {
    const numero = ++demande.current;
    setErreur(null);
    setOccupe("lecture");
    try {
      const encode = await contenu();
      const corps = { etablissement_id: exploitation.id, fichier: encode, ...options };
      const vu = await api<ApercuCvi>("POST", "/cepages/apercu", corps);
      if (numero !== demande.current) return;
      setFichier(encode);
      setApercu(vu);
    } catch (e) {
      if (!(e instanceof ErreurApi)) throw e;
      if (numero === demande.current) setErreur(e.message);
    } finally {
      if (numero === demande.current) setOccupe("");
    }
  }

  async function importer(vu: ApercuCvi) {
    setErreur(null);
    setOccupe("import");
    try {
      const corps = { etablissement_id: exploitation.id, fichier, colonnes: vu.choix, unite: vu.unite };
      await fini(await api("POST", "/cepages/import", corps), chercher);
    } catch (e) {
      if (!(e instanceof ErreurApi)) throw e;
      setErreur(e.message);
      setOccupe("");
    }
  }

  const changer = (vu: ApercuCvi, colonnes: ApercuCvi["choix"], unite?: string) => {
    // Affiché tout de suite ; les totaux suivent.
    setApercu({ ...vu, choix: colonnes, unite: unite ?? vu.unite });
    void lire(() => Promise.resolve(fichier!), { colonnes, unite });
  };

  return (
    <details className="repli" open={ouvert || undefined}>
      <summary>Importer le casier viticole (CVI)</summary>
      <div className="formulaire">
      <ol className="etapes">
        <li>
          Sur <strong>douane.gouv.fr</strong>, connectez-vous et ouvrez « Exploitation viti-vinicole (Fiche de compte) ».
        </li>
        <li>Téléchargez le parcellaire planté, au format .csv.</li>
        <li>Choisissez-le ici. Rien n'est enregistré avant votre accord.</li>
      </ol>
      <div className="champ">
        <label htmlFor={id}>Fichier CSV du parcellaire planté</label>
        <input
          id={id}
          type="file"
          accept=".csv,.txt,text/csv"
          aria-describedby={`${id}-aide`}
          onClick={(e) => (e.currentTarget.value = "")}
          onChange={(e) => {
            const choisi = e.target.files?.[0];
            if (!choisi) return;
            setApercu(null);
            void lire(() =>
              choisi.size > TAILLE_MAX
                ? Promise.reject(new ErreurApi("Ce fichier est trop gros pour un parcellaire viticole.", 0))
                : enBase64(choisi),
            );
          }}
        />
        <p id={`${id}-aide`} className="aide">
          Lu par votre application, jamais envoyé ailleurs. Il n'est pas conservé : seules les colonnes choisies
          ci-dessous le sont.
        </p>
      </div>
      {occupe === "lecture" && !apercu && <p role="status">Lecture du fichier…</p>}
      {erreur && <Message niveau="erreur">{erreur}</Message>}
      {apercu && (
        <>
          <h2>Vérifiez les colonnes</h2>
          <p>Elles sont proposées d'après leur nom. Comparez avec les exemples, et corrigez si besoin.</p>
          {COLONNES.map(([cle, nom]) => {
            const colonne = apercu.choix[cle];
            const exemples = colonne === null ? [] : apercu.colonnes[colonne]!.exemples;
            return (
              <div className="champ" key={cle}>
                <label htmlFor={`${id}-${cle}`}>{nom}</label>
                <select
                  id={`${id}-${cle}`}
                  value={colonne ?? ""}
                  aria-describedby={`${id}-${cle}-exemples`}
                  onChange={(e) =>
                    changer(
                      apercu,
                      { ...apercu.choix, [cle]: e.target.value === "" ? null : Number(e.target.value) },
                      // Une autre colonne de surface a peut-être une autre unité.
                      cle === "surface" ? undefined : apercu.unite,
                    )
                  }
                >
                  <option value="">Absente du fichier</option>
                  {apercu.colonnes.map((c, i) => (
                    <option key={i} value={i}>
                      {c.nom}
                    </option>
                  ))}
                </select>
                <p id={`${id}-${cle}-exemples`} className="aide">
                  {exemples.length > 0
                    ? `Exemples : ${exemples.join(" ; ")}`
                    : cle === "section" && apercu.premiere?.section
                      ? "Lue dans la référence cadastrale."
                      : "Aucun exemple."}
                </p>
              </div>
            );
          })}
          {apercu.choix.surface !== null && (
            <div className="champ">
              <label htmlFor={`${id}-unite`}>Unité des surfaces</label>
              <select
                id={`${id}-unite`}
                value={apercu.unite}
                aria-describedby={`${id}-total`}
                onChange={(e) => changer(apercu, apercu.choix, e.target.value)}
              >
                <option value="ha">Hectares</option>
                <option value="a">Ares</option>
                <option value="ca">Centiares ou m²</option>
              </select>
              <p id={`${id}-total`} className="aide">
                Le total ci-dessous doit être celui de votre vignoble.
              </p>
            </div>
          )}
          <p role="status">
            {apercu.plantations === 0
              ? "Aucun cépage lu. Choisissez la colonne du cépage."
              : `${apercu.plantations} plantation${apercu.plantations > 1 ? "s" : ""}, ${ares(apercu.surface_m2)} au total.`}
          </p>
          {apercu.premiere && (
            <p>
              Première ligne lue : {reference(apercu.premiere)}, {decrire(apercu.premiere)}.
            </p>
          )}
          {apercu.cepages.length > 0 && (
            <ul className="points">
              {apercu.cepages.map((c) => (
                <li key={c.cepage}>
                  {c.cepage} : {ares(c.surface_m2)}, {c.nombre} ligne{c.nombre > 1 ? "s" : ""}
                </li>
              ))}
            </ul>
          )}
          {apercu.plantations > 0 && apercu.sans_cepage > 0 && (
            <p>
              {apercu.sans_cepage} ligne{apercu.sans_cepage > 1 ? "s" : ""} sans cépage : ignorée
              {apercu.sans_cepage > 1 && "s"}.
            </p>
          )}
          {apercu.surfaces_illisibles.length > 0 && (
            <Message niveau="avertissement">
              Des surfaces ne sont pas lisibles et resteront vides : {apercu.surfaces_illisibles.join(" ; ")}.
            </Message>
          )}
          {apercu.plantations > 0 && (
            <>
              {apercu.remplacees > 0 && (
                <p>
                  Remplace les {apercu.remplacees} plantations déjà importées. Celles qui n'ont pas changé restent
                  rattachées à leur parcelle.
                </p>
              )}
              <Message niveau="avertissement">
                <Methode />
              </Message>
              <label className="case">
                <input type="checkbox" checked={chercher} onChange={(e) => setChercher(e.target.checked)} />
                Proposer les rattachements d'après le cadastre
              </label>
              <button
                className="bouton bouton-principal debut"
                type="button"
                aria-disabled={occupe !== ""}
                onClick={() => occupe === "" && void importer(apercu)}
              >
                {occupe === "import" ? "Import…" : `Importer ${apercu.plantations} plantations`}
              </button>
            </>
          )}
        </>
      )}
      </div>
    </details>
  );
}

/** Ce que fait le rapprochement, ses limites, et ce qui part de chez vous. */
function Methode() {
  return (
    <>
      Pour relier ces plantations à vos parcelles, l'application superpose le plan cadastral et votre déclaration
      Telepac, puis propose la parcelle la plus recouverte. Les deux plans n'ont pas la même précision :{" "}
      <strong>des erreurs sont possibles</strong>. Vérifiez les propositions avant de les valider. Vous pourrez
      ensuite changer chaque rattachement à la main. Les codes de vos communes sont envoyés au service public
      cadastre.data.gouv.fr, sans aucune autre donnée de votre registre.
    </>
  );
}

const reference = (p: Pick<Plantation, "commune" | "insee" | "section" | "numero">) =>
  [p.commune ?? (p.insee && `commune ${p.insee}`), p.section && `section ${p.section}`, p.numero && `n° ${p.numero}`].filter(Boolean).join(", ") ||
  "Sans référence cadastrale";

interface Cadastre {
  enCours: boolean;
  erreur: Error | null;
  resultat: Rapprochement | null;
  chercher: () => void;
}

type Proposee = Pick<Rapprochement["propositions"][number], "parcelle_id" | "part" | "a_verifier">;

function memeCommune(plantation: Plantation, parcelles: Parcelle[]): Parcelle[] {
  const commune = normaliser(plantation.commune ?? "");
  return parcelles.filter(
    (p) =>
      (plantation.insee && p.insee === plantation.insee) ||
      (commune && [p.insee, p.commune].some((c) => normaliser(c ?? "") === commune)),
  );
}

/** La ligne que la carte montre. */
interface Ligne {
  plantations: number[];
  libelle: string;
}

function useRattacher(exploitation: Etablissement, oublier: (ids: Iterable<number>) => void) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn: ({ plantations, parcelle_id }: { plantations: number[]; parcelle_id: number | null }) =>
      api("PUT", "/cepages/rattachements", { etablissement_id: exploitation.id, plantations, parcelle_id }),
    onSuccess: async (_, { plantations, parcelle_id }) => {
      const ids = new Set(plantations);
      oublier(ids);
      cache.setQueryData<Plantation[]>(["cepages", exploitation.id], (avant) =>
        avant?.map((p) => (ids.has(p.id) ? { ...p, parcelle_id } : p)),
      );
      await cache.invalidateQueries({ queryKey: ["parcelles"], refetchType: "none" });
    },
  });
}

function Rattachements({
  exploitation,
  plantations,
  parcelles,
  cadastre,
}: {
  exploitation: Etablissement;
  plantations: Plantation[];
  parcelles: Parcelle[];
  cadastre: Cadastre;
}) {
  const cache = useQueryClient();
  const bilan = useId();
  // Par plantation : chacune peut être écartée ou changée à part.
  const [proposees, setProposees] = useState(
    () => new Map(cadastre.resultat?.propositions.flatMap((x) => x.plantations.map((id) => [id, x as Proposee]))),
  );
  // Ordre figé : une ligne ne doit pas s'échapper au moment où on la rattache.
  const [ordre] = useState(() => {
    const groupes = new Map<string, Plantation[]>();
    for (const p of plantations) {
      // Sans numéro, rien ne dit que deux lignes sont au même endroit.
      const cle = p.numero ? `${p.insee} ${reference(p)}` : `${reference(p)} ${p.id}`;
      groupes.set(cle, [...(groupes.get(cle) ?? []), p]);
    }
    // À vérifier, puis sans proposition, puis propositions nettes, puis déjà rattachées.
    const rang = (g: Plantation[]) => {
      if (g.every((p) => p.parcelle_id !== null)) return 3;
      const proposee = proposees.get(g[0]!.id);
      return proposee ? (proposee.a_verifier ? 0 : 2) : 1;
    };
    return [...groupes.values()].sort((a, b) => rang(a) - rang(b)).map((g) => g.map((p) => p.id));
  });
  const connues = new Map(plantations.map((p) => [p.id, p]));
  const restent = plantations.filter((p) => p.parcelle_id === null).length;
  const triees = useMemo(() => trier(parcelles), [parcelles]);
  const reperes = useMemo(() => triees.map((p) => ({ ...p, cle: String(p.id), libelle: etiquette(p) })), [triees]);
  const [ligne, setLigne] = useState<Ligne | null>(null);
  const [touchee, setTouchee] = useState<number | null>(null);
  const premiere = ligne?.plantations[0];
  const enregistree = premiere === undefined ? null : (connues.get(premiere)?.parcelle_id ?? null);
  const proposee = premiere === undefined || enregistree !== null ? undefined : proposees.get(premiere);
  const montree = touchee ?? enregistree ?? proposee?.parcelle_id ?? null;
  const surlignee = useMemo(() => new Set(montree === null ? [] : [String(montree)]), [montree]);
  // Sans parcelle connue, la carte se rapproche de la commune de la ligne.
  const plantee = premiere === undefined ? undefined : connues.get(premiere);
  const zone = new Set(plantee && memeCommune(plantee, triees).map((p) => String(p.id)));
  const traces = useMemo(
    () => new Map(cadastre.resultat?.traces.flatMap((t) => t.plantations.map((id) => [id, t.contour] as const))),
    [cadastre.resultat],
  );
  const trace = (premiere !== undefined && traces.get(premiere)) || null;
  const nouvelle = touchee !== null && touchee !== enregistree;
  const nomMontree = triees.find((p) => p.id === montree)?.libelle;
  const montrer = (suivante: Ligne | null) => {
    setLigne(suivante);
    setTouchee(null);
  };
  const attendues = [...proposees].filter(([id]) => connues.get(id)?.parcelle_id === null);
  const oublier = (ids: Iterable<number>) =>
    setProposees((avant) => {
      const suivantes = new Map(avant);
      for (const id of ids) suivantes.delete(id);
      return suivantes;
    });
  const rattacher = useRattacher(exploitation, oublier);
  const valider = useMutation({
    mutationFn: (choix: [number, Proposee][]) =>
      api("PUT", "/cepages/rattachements/lot", {
        etablissement_id: exploitation.id,
        liens: choix.map(([id, x]) => ({ plantations: [id], parcelle_id: x.parcelle_id })),
      }),
    onSuccess: async (_, choix) => {
      const liens = new Map(choix);
      cache.setQueryData<Plantation[]>(["cepages", exploitation.id], (avant) =>
        avant?.map((p) => ({ ...p, parcelle_id: liens.get(p.id)?.parcelle_id ?? p.parcelle_id })),
      );
      oublier(liens.keys());
      await cache.invalidateQueries({ queryKey: ["parcelles"], refetchType: "none" });
    },
  });
  const r = cadastre.resultat;
  // Un choix fait à la main est déjà enregistré. Le bouton le compte : il annonce le résultat final.
  const enregistres = plantations.length - restent;
  const total = attendues.length + enregistres;
  const douteuses = attendues.filter(([, x]) => x.a_verifier).length;
  const refs = (n: number) => pluriel(n, "référence");
  return (
    <>
      <h2>Rattacher aux parcelles</h2>
      <p role="status">
        {restent === 0
          ? "Toutes les plantations sont rattachées."
          : `${pluriel(restent, "plantation")} à rattacher sur ${plantations.length}.`}
      </p>
      {restent > 0 && attendues.length === 0 && !cadastre.enCours && (
        <>
          <Message niveau="avertissement">
            <Methode />
          </Message>
          <button className="bouton" type="button" onClick={cadastre.chercher}>
            Proposer d'après le cadastre
          </button>
        </>
      )}
      {cadastre.enCours && <p role="status">Lecture du plan cadastral de vos communes…</p>}
      {cadastre.erreur && <Message niveau="erreur">{cadastre.erreur.message}</Message>}
      {r && restent > 0 && (
        <>
          {attendues.length > 0 && (
            <Message niveau="avertissement">
              {pluriel(attendues.length, "rattachement")} proposé{attendues.length > 1 && "s"} d'après le cadastre
              {douteuses > 0 && `, dont ${douteuses} à vérifier en premier`}. Des erreurs sont possibles : corrigez la
              parcelle si besoin. Une proposition n'est enregistrée qu'après votre validation. Vos propres choix le sont
              tout de suite.
            </Message>
          )}
          {r.communes_en_echec.length > 0 && (
            <Message niveau="erreur">
              Plan cadastral indisponible pour : {r.communes_en_echec.join(", ")}. Réessayez plus tard, ou rattachez à la
              main.
            </Message>
          )}
          <ul className="points">
            {r.propositions.length === 0 && <li>Aucune proposition.</li>}
            {r.sans_correspondance > 0 && <li>{refs(r.sans_correspondance)} hors de vos parcelles Telepac</li>}
            {r.absentes_du_plan > 0 && <li>{refs(r.absentes_du_plan)} absente du plan cadastral actuel</li>}
            {r.incompletes > 0 && <li>{refs(r.incompletes)} sans commune, section ou numéro lisible</li>}
          </ul>
        </>
      )}
      <div className="duo">
        <div>
          {/* Au-dessus de la carte : la consigne se voit dès le clic, et le bouton ne déplace pas la carte. */}
          <div className={ligne ? "consigne consigne-active" : "consigne"}>
            <p role="status">
              {ligne || nomMontree ? (
                <>
                  {ligne && `${ligne.libelle} : `}
                  <strong>{nomMontree ?? "touchez sa parcelle sur la carte"}</strong>
                  {touchee === null && proposee && " (proposée)"}
                </>
              ) : (
                "Choisissez une ligne de la liste, ou touchez une parcelle pour lire son nom."
              )}
            </p>
            {ligne && (trace || montree === null) && (
              <p className="aide">
                {trace
                  ? "En pointillés : son contour au cadastre."
                  : cadastre.resultat
                    ? "Son contour n'a pas été trouvé au cadastre."
                    : "« Proposer d'après le cadastre » trace aussi son contour."}
              </p>
            )}
            {ligne && (
              <button
                className="bouton"
                type="button"
                aria-disabled={!nouvelle || rattacher.isPending}
                onClick={() =>
                  nouvelle &&
                  !rattacher.isPending &&
                  rattacher.mutate({ plantations: ligne.plantations, parcelle_id: touchee })
                }
              >
                Rattacher à cette parcelle
              </button>
            )}
          </div>
          {rattacher.error && <Message niveau="erreur">{rattacher.error.message}</Message>}
          <CarteDifferee
            reperes={reperes}
            selection={surlignee}
            zone={zone}
            trace={trace}
            toucher={(cle) => setTouchee(Number(cle))}
          />
        </div>
        <div>
          {valider.error && <Message niveau="erreur">{valider.error.message}</Message>}
          <ul className="fiches fiches-simples">
            {ordre.map((ids) => {
              const lignes = ids.flatMap((id) => connues.get(id) ?? []);
              return (
                lignes.length > 0 && (
                  <li key={ids[0]}>
                    <Reference
                      exploitation={exploitation}
                      lignes={lignes}
                      parcelles={triees}
                      proposees={proposees}
                      oublier={oublier}
                      montree={ligne}
                      montrer={montrer}
                    />
                  </li>
                )
              );
            })}
          </ul>
          {attendues.length > 0 && (
            <div className="barre-action">
              {enregistres > 0 && (
                <p id={bilan} className="aide">
                  {attendues.length} proposé{attendues.length > 1 && "s"} d'après le cadastre, {enregistres} déjà
                  enregistré{enregistres > 1 && "s"}.
                </p>
              )}
              <button
                className="bouton bouton-principal"
                type="button"
                aria-describedby={enregistres > 0 ? bilan : undefined}
                aria-disabled={valider.isPending}
                onClick={() => !valider.isPending && valider.mutate(attendues)}
              >
                {valider.isPending
                  ? "Enregistrement…"
                  : total > 1
                    ? `Valider les ${total} rattachements`
                    : "Valider le rattachement"}
              </button>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

const decrire = (p: Pick<Plantation, "cepage" | "surface_m2" | "annee">) =>
  [p.cepage, p.surface_m2 !== null && ares(p.surface_m2), p.annee && `planté en ${p.annee}`]
    .filter(Boolean)
    .join(", ");

function Reference({
  exploitation,
  lignes,
  parcelles,
  proposees,
  oublier,
  montree,
  montrer,
}: {
  exploitation: Etablissement;
  lignes: Plantation[];
  parcelles: Parcelle[];
  proposees: Map<number, Proposee>;
  oublier: (ids: Iterable<number>) => void;
  montree: Ligne | null;
  montrer: (ligne: Ligne | null) => void;
}) {
  const [separees, setSeparees] = useState(() => new Set(lignes.map((p) => p.parcelle_id)).size > 1);
  // La carte ne doit plus viser tout le groupe : on y choisit désormais un cépage.
  const separer = () => {
    setSeparees(true);
    if (montree?.plantations.join() === lignes.map((p) => p.id).join()) montrer(null);
  };
  const premiere = lignes[0]!;
  const nom = reference(premiere);
  const choix = (concernees: Plantation[], libelle: string) => (
    <ChoixParcelle
      key={concernees.map((p) => p.id).join()}
      exploitation={exploitation}
      plantations={concernees}
      parcelles={parcelles}
      libelle={libelle}
      proposee={concernees[0]!.parcelle_id === null ? proposees.get(concernees[0]!.id) : undefined}
      oublier={oublier}
      montree={montree?.plantations.join() === concernees.map((p) => p.id).join()}
      montrer={montrer}
    />
  );
  return (
    <div>
      <strong className="fiche-titre">{nom}</strong>
      {premiere.lieu_dit && <span className="aide">{premiere.lieu_dit}</span>}
      {separees ? (
        lignes.map((p) => choix([p], decrire(p)))
      ) : (
        <>
          {lignes.map((p) => (
            <span className="ligne" key={p.id}>
              {decrire(p)}
            </span>
          ))}
          {choix(lignes, "Parcelle")}
          {lignes.length > 1 && (
            <button className="lien" type="button" onClick={separer}>
              Rattacher chaque cépage à part
            </button>
          )}
        </>
      )}
    </div>
  );
}

function ChoixParcelle({
  exploitation,
  plantations,
  parcelles,
  libelle,
  proposee,
  oublier,
  montree,
  montrer,
}: {
  exploitation: Etablissement;
  plantations: Plantation[];
  parcelles: Parcelle[];
  libelle: string;
  proposee: Proposee | undefined;
  oublier: (ids: Iterable<number>) => void;
  montree: boolean;
  montrer: (ligne: Ligne) => void;
}) {
  const id = useId();
  const premiere = plantations[0]!;
  const ids = plantations.map((p) => p.id);
  const rattacher = useRattacher(exploitation, oublier);
  const nom = reference(premiere);
  const ligne = { plantations: ids, libelle: libelle === "Parcelle" ? nom : `${nom}, ${premiere.cepage}` };
  const voir = () => montrer(ligne);
  const valeur = rattacher.isPending ? rattacher.variables.parcelle_id : (premiere.parcelle_id ?? proposee?.parcelle_id ?? null);
  const action = valeur === null ? "Choisir sur la carte" : "Voir sur la carte";
  // Même commune d'abord : un simple tri, à l'identique, qui ne choisit rien.
  const memes = memeCommune(premiere, parcelles);
  const autres = parcelles.filter((p) => !memes.includes(p));
  const options = (liste: Parcelle[]) =>
    liste.map((p) => (
      <option key={p.id} value={p.id}>
        {p.libelle}
        {p.surface_m2 !== null && ` (${ares(p.surface_m2)})`}
      </option>
    ));
  const absente = valeur !== null && !parcelles.some((p) => p.id === valeur);
  return (
    <div className={montree ? "champ champ-montre" : "champ"}>
      <label htmlFor={id}>{libelle}</label>
      <select
        id={id}
        aria-label={`${libelle}, ${reference(premiere)}`}
        value={valeur ?? ""}
        disabled={rattacher.isPending}
        aria-describedby={proposee && `${id}-proposee`}
        onFocus={voir}
        onChange={(e) => {
          const choisie = e.target.value === "" ? null : Number(e.target.value);
          // Écarter une proposition : rien n'était enregistré.
          if (choisie === null && premiere.parcelle_id === null) oublier(ids);
          else rattacher.mutate({ plantations: ids, parcelle_id: choisie });
        }}
      >
        <option value="">À rattacher</option>
        {absente && <option value={valeur}>Parcelle retirée</option>}
        {memes.length > 0 ? (
          <>
            <optgroup label="Même commune">{options(memes)}</optgroup>
            {autres.length > 0 && <optgroup label="Autres communes">{options(autres)}</optgroup>}
          </>
        ) : (
          options(autres)
        )}
      </select>
      {proposee && !rattacher.isPending && (
        <p id={`${id}-proposee`} className={proposee.a_verifier ? "a-verifier" : "aide"}>
          {proposee.a_verifier && <strong>À vérifier. </strong>}
          Proposé d'après le cadastre : {proposee.part}&nbsp;% de la surface plantée y tient.
        </p>
      )}
      {premiere.parcelle_id !== null && !rattacher.isPending && <p className="aide">Enregistré.</p>}
      <button
        className="lien"
        type="button"
        aria-pressed={montree}
        aria-label={`${action}, ${ligne.libelle}`}
        onClick={voir}
      >
        {montree && valeur === null ? "Touchez sa parcelle sur la carte" : action}
      </button>
      {rattacher.error && <Message niveau="erreur">{rattacher.error.message}</Message>}
    </div>
  );
}

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { Telechargement } from "../components/Telechargement";
import {
  api,
  ErreurApi,
  type BilanIft,
  type CampagneIft,
  type DetailIft,
  type Etablissement,
  type SegmentIft,
  type TotauxIft,
} from "../lib/api";
import { entier, ares, ift, jour } from "../lib/format";
import { SEGMENTS_IFT } from "../lib/libelles";
import { AvecCampagne, useAnnee, useCampagnes } from "./campagne";
import { AvecExploitation } from "./exploitation";
import { Points } from "../components/Points";
import { Repli } from "../components/Repli";

/** Toujours affichés, dans le même ordre, même nuls (DESIGN-SYSTEM.md §2). */
const PRINCIPAUX: SegmentIft[] = ["fongicides", "herbicides", "biocontrole", "insecticides", "autres"];

const segmentsDe = (...totaux: TotauxIft[]): SegmentIft[] =>
  totaux.some((t) => t.segments.semences) ? [...PRINCIPAUX, "semences"] : PRINCIPAUX;

export function Ift({ modifiable }: { modifiable: boolean }) {
  return (
    <Page titre="IFT">
      <p>L'IFT (indicateur de fréquence de traitements) compte les doses de référence appliquées pendant une campagne.</p>
      <AvecExploitation inactives>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {(annee) => <Exploitation key={e.id} exploitation={e} annee={annee} modifiable={modifiable} />}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

export const useBilanIft = (exploitation: Etablissement, annee: number) =>
  useQuery({
    // « registre » : une correction ou une nouvelle saisie refait le calcul.
    queryKey: ["registre", exploitation.id, "ift", annee],
    queryFn: () => api<BilanIft>("GET", `/ift?etablissement_id=${exploitation.id}&annee=${annee}`),
  });

interface ExploitationProps {
  exploitation: Etablissement;
  annee: number;
  modifiable: boolean;
}

function Exploitation({ exploitation, annee, modifiable }: ExploitationProps) {
  const requete = useBilanIft(exploitation, annee);
  return (
    <Chargement requete={requete}>
      {(b) => <Bilan bilan={b} exploitation={exploitation} modifiable={modifiable} />}
    </Chargement>
  );
}

interface BilanProps {
  bilan: BilanIft;
  exploitation: Etablissement;
  modifiable: boolean;
}

function Bilan({ bilan: b, exploitation, modifiable }: BilanProps) {
  const fichier = (nom: string) => `/ift/${nom}?etablissement_id=${exploitation.id}&annee=${b.annee}`;
  const n = b.par_convention;
  return (
    <>
      <section aria-labelledby="total">
        <h2 id="total">Campagne {b.annee}</h2>
        <p>
          Du {jour(b.debut)} au {jour(b.fin)}
        </p>
        {b.traitements === 0 ? (
          <p className="vide">Aucun traitement enregistré pendant cette campagne.</p>
        ) : b.ift === null ? (
          <Message niveau="avertissement">
            L'IFT de l'exploitation ne peut pas être calculé : aucune parcelle n'a de surface. Indiquez-les dans{" "}
            <Link to={`/parcelles?exploitation=${exploitation.id}`}>Parcelles</Link>.
          </Message>
        ) : (
          <>
            <p>
              <span className="chiffre">{ift(b.ift.total)}</span> IFT de l'exploitation
            </p>
            {b.campagne_doses !== b.annee && (
              <p className="situation situation-limitee">
                Provisoire, doses {b.campagne_doses}
              </p>
            )}
            <Segments totaux={b.ift} />
            <p className="aide">
              Moyenne des parcelles, pondérée par leur surface : {ares(b.surface_m2)} en tout, parcelles non
              traitées comprises. Ce n'est pas l'IFT signé par le ministère.
            </p>
          </>
        )}
        {(b.reserves.length > 0 || n > 0) && (
          <Points
            liste={[
              ...b.reserves,
              ...(n > 0
                ? [`${entier(n)} traitement${n > 1 ? "s comptés" : " compté"} pour 1 par convention, faute de dose de référence utilisable.`]
                : []),
            ]}
          />
        )}
      </section>
      <Vendanges key={b.annee} bilan={b} exploitation={exploitation} modifiable={modifiable} />
      {b.parcelles.length > 0 && b.traitements > 0 && (
        <>
          <h2>Par parcelle</h2>
          <p>Ouvrez une parcelle pour voir le calcul de chaque traitement.</p>
          <table className="chiffres">
            <thead>
              <tr>
                <th scope="col">Parcelle</th>
                <th scope="col">Surface</th>
                <th scope="col">IFT</th>
              </tr>
            </thead>
            <tbody>
              {b.parcelles.map((p) => (
                <tr key={p.id}>
                  <th scope="row">
                    {p.traitements > 0 ? (
                      <Link
                        className="lien-ligne"
                        to={`/ift/parcelles/${p.id}?exploitation=${exploitation.id}`}
                      >
                        {p.nom}
                      </Link>
                    ) : (
                      p.nom
                    )}
                  </th>
                  <td>{p.surface_m2 === null ? "Inconnue" : ares(p.surface_m2)}</td>
                  <td>{ift(p.ift.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <Comparaison exploitation={exploitation} />
      {b.traitements > 0 && (
        <>
          <h2>Fichiers de la campagne {b.annee}</h2>
          <ul className="fiches fiches-simples">
            <Fichier nom="Bilan en PDF" aide="Le résultat et le détail de chaque calcul." chemin={fichier("bilan.pdf")} />
            <Fichier nom="Bilan en CSV" aide="Une ligne par traitement, pour un tableur." chemin={fichier("bilan.csv")} />
            <Fichier
              nom="Enquête statistique, en JSON"
              aide="Les données que la notice du ministère prévoit si votre exploitation est tirée au sort pour une enquête."
              chemin={fichier("enquete.json")}
            >
              {b.manques_enquete.length > 0 && (
                <span className="ligne">Il manque des données pour une enquête : {b.manques_enquete.join(", ")}.</span>
              )}
            </Fichier>
          </ul>
        </>
      )}
    </>
  );
}

interface FichierProps {
  nom: string;
  aide: string;
  chemin: string;
  children?: ReactNode;
}

function Fichier({ nom, aide, chemin, children }: FichierProps) {
  return (
    <li>
      <div>
        <strong className="fiche-titre">{nom}</strong>
        <span className="aide">{aide}</span>
        {children}
      </div>
      <Telechargement key={chemin} chemin={chemin} nom={nom} />
    </li>
  );
}

/** Une barre par segment. Le nom et la valeur sont écrits : la couleur ne porte rien seule. */
function Segments({ totaux }: { totaux: TotauxIft }) {
  const valeur = (s: SegmentIft) => Number(totaux.segments[s] ?? 0);
  const segments = segmentsDe(totaux);
  const plus = Math.max(...segments.map(valeur));
  return (
    <ul className="segments">
      {segments.map((s) => (
        <li key={s}>
          <span>{SEGMENTS_IFT[s]}</span>
          <strong>{ift(totaux.segments[s] ?? "0")}</strong>
          <span className="barre" aria-hidden="true">
            {valeur(s) > 0 && (
              <span className={`segment-${s}`} style={{ width: `${(100 * valeur(s)) / plus}%` }} />
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Les dates qui bornent la campagne (IFT-1). */
function Vendanges({ bilan: b, exploitation, modifiable }: BilanProps) {
  if (!modifiable || b.vendanges.length === 0) return null;
  const manque = b.vendanges.some((v) => v.jour === null);
  const versDates = (annee: number) => `/ift/vendanges/${annee}?exploitation=${exploitation.id}`;
  return (
    <Repli titre="Dates de fin de vendange" ouvrir={manque && b.traitements > 0}>
      <p>
        Une campagne va de la fin d'une vendange à la fin de la suivante. Un traitement fait après la vendange compte
        pour l'année d'après. Sans date, la campagne change au 1er novembre.
        Les traitements déjà enregistrés gardent leur numéro.
      </p>
      <div className="periode">
        {b.vendanges.map((v) => (
          <Vendange key={`${v.annee}-${v.jour}`} annee={v.annee} jour={v.jour} exploitation={exploitation} />
        ))}
      </div>
      <h3>Dates propres à certaines parcelles</h3>
      <p>Pour des vendanges tardives, par exemple. Les autres parcelles gardent la date de l'exploitation.</p>
      {b.vendanges.some((v) => v.propres.length > 0) && (
        <ul className="fiches fiches-simples">
          {b.vendanges.flatMap((v) =>
            v.propres.map((x) => (
              <li key={x.jour}>
                <div>
                  <strong className="fiche-titre">
                    Vendange {v.annee} finie le {jour(x.jour)}
                  </strong>
                  <span className="aide">{x.parcelles.map((p) => p.nom).join(" ; ")}</span>
                </div>
                <Link
                  className="bouton"
                  to={`${versDates(v.annee)}&jour=${x.jour}`}
                  aria-label={`Modifier la date du ${jour(x.jour)}`}
                >
                  Modifier
                </Link>
              </li>
            )),
          )}
        </ul>
      )}
      <div className="rangee">
        {b.vendanges.map((v) => (
          <Link key={v.annee} className="bouton" to={versDates(v.annee)}>
            Choisir des parcelles pour {v.annee}
          </Link>
        ))}
      </div>
    </Repli>
  );
}

function Vendange({ annee, jour: connu, exploitation }: { annee: number; jour: string | null; exploitation: Etablissement }) {
  const cache = useQueryClient();
  const [saisi, setSaisi] = useState(connu ?? "");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const id = `vendange-${annee}`;

  async function enregistrer() {
    if (envoi) return;
    setEnvoi(true);
    setErreur(null);
    try {
      await api("PUT", `/ift/vendanges/${annee}`, { etablissement_id: exploitation.id, jour: saisi || null });
      await cache.invalidateQueries({ queryKey: ["registre", exploitation.id, "ift"] });
    } catch (e) {
      if (!(e instanceof ErreurApi)) throw e;
      setErreur(e.message);
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <form
      className="vendange"
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void enregistrer();
      }}
    >
      <div className="champ">
        <label htmlFor={id}>Dernier jour de la vendange {annee}</label>
        <input
          id={id}
          type="date"
          value={saisi}
          min={`${annee}-07-01`}
          max={`${annee}-12-31`}
          aria-invalid={erreur !== null}
          aria-describedby={erreur ? `${id}-erreur` : undefined}
          onChange={(e) => setSaisi(e.target.value)}
        />
        {erreur && (
          <p id={`${id}-erreur`} className="erreur-champ" role="alert">
            <span aria-hidden="true">×</span> {erreur}
          </p>
        )}
      </div>
      <button className="bouton" type="submit" aria-disabled={envoi || saisi === (connu ?? "")}>
        {saisi === "" && connu ? "Effacer la date" : "Enregistrer la date"}
      </button>
    </form>
  );
}

/** Segments en lignes et campagnes en colonnes : trois campagnes tiennent sur un téléphone (IFT-6). */
function Comparaison({ exploitation }: { exploitation: Etablissement }) {
  const requete = useQuery({
    queryKey: ["registre", exploitation.id, "ift", "campagnes"],
    queryFn: () => api<CampagneIft[]>("GET", `/ift/campagnes?etablissement_id=${exploitation.id}`),
  });
  const campagnes = requete.data;
  if (requete.isError) return <Message niveau="erreur">{requete.error.message}</Message>;
  if (!campagnes || campagnes.length < 2) return null;
  const provisoires = campagnes.filter((c) => c.campagne_doses !== c.annee);
  return (
    <>
      <h2 id="comparaison">Comparer les campagnes</h2>
      <div className="defile" role="region" aria-labelledby="comparaison" tabIndex={0}>
        <table className="chiffres">
          <thead>
            <tr>
              <th scope="col">Segment</th>
              {campagnes.map((c) => (
                <th key={c.annee} scope="col">
                  {c.annee}
                  {provisoires.includes(c) && "*"}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {segmentsDe(...campagnes.flatMap((c) => c.ift ?? [])).map((s) => (
              <tr key={s}>
                <th scope="row">{SEGMENTS_IFT[s]}</th>
                {campagnes.map((c) => (
                  <td key={c.annee}>{c.ift ? ift(c.ift.segments[s] ?? "0") : "–"}</td>
                ))}
              </tr>
            ))}
            <tr className="total">
              <th scope="row">Total</th>
              {campagnes.map((c) => (
                <td key={c.annee}>{c.ift ? ift(c.ift.total) : "–"}</td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      {provisoires.length > 0 && (
        <p className="aide">
          * Provisoire : doses{" "}
          {provisoires.map((c) => `${c.campagne_doses} pour ${c.annee}`).join(", ")}.
        </p>
      )}
    </>
  );
}

/** Toucher une valeur ouvre son calcul (IFT-4). */
export function IftParcelle() {
  const { id } = useParams();
  const [adresse] = useSearchParams();
  const exploitation = Number(adresse.get("exploitation"));
  const annee = useAnnee(exploitation);
  const campagnes = useCampagnes(exploitation);
  const requete = useQuery({
    queryKey: ["registre", exploitation, "ift", annee, id],
    queryFn: () =>
      api<DetailIft>("GET", `/ift/parcelles/${encodeURIComponent(id!)}?etablissement_id=${exploitation}&annee=${annee}`),
    enabled: annee !== undefined,
  });
  const d = requete.data;
  return (
    <Page
      titre={d ? d.parcelle.nom : "Parcelle"}
      retour={{ vers: `/ift?exploitation=${exploitation}`, nom: "IFT" }}
    >
      {campagnes.isError && <Message niveau="erreur">{campagnes.error.message}</Message>}
      <Chargement requete={requete}>
        {({ parcelle: p, calculs, ...lu }) => (
          <>
            <p>
              <span className="chiffre">{ift(p.ift.total)}</span> IFT de la parcelle, campagne {lu.annee}
            </p>
            <p>
              Du {jour(lu.debut)} au {jour(lu.fin)}
            </p>
            {lu.campagne_doses !== lu.annee && (
              <p className="situation situation-limitee">Provisoire, doses {lu.campagne_doses}</p>
            )}
            <Segments totaux={p.ift} />
            <h2>Calculs</h2>
            <p className="aide">Dose appliquée ÷ dose de référence × part de la surface traitée.</p>
            <ul className="fiches fiches-simples">
              {calculs.map((c) => (
                <li key={c.id}>
                  <div>
                    <strong className="fiche-titre">{c.produit}</strong>
                    <span className="aide">
                      {jour(c.jour)}
                      {c.segment && `, ${SEGMENTS_IFT[c.segment]}`}
                    </span>
                    <p className="operation">{c.operation}</p>
                    {c.remarques.map((r) => (
                      <span key={r} className="ligne">
                        {r}
                      </span>
                    ))}
                    <Link
                      className="ligne"
                      to={`/traitements/${c.intervention_id}`}
                      aria-label={`Voir le traitement du ${jour(c.jour)}, ${c.produit}`}
                    >
                      Voir le traitement
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </Chargement>
    </Page>
  );
}

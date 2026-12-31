import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { Chargement } from "../components/Chargement";
import { ChoixParcelles } from "../components/ChoixParcelles";
import { ChoixStade } from "../components/ChoixStade";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { Points } from "../components/Points";
import { Repli } from "../components/Repli";
import { ErreurSaisie, Liste, Refus, Saisi } from "../components/Saisi";
import {
  api,
  ErreurApi,
  type Compte,
  type Etablissement,
  type Intervention,
  type Parcellaire,
  type Parcelle,
  type Produit,
  type References,
  type Numero,
  type Registre,
  type Reprises,
  type Saisie,
} from "../lib/api";
import { ares, traitementNumero } from "../lib/format";
import { bilan, trier } from "../lib/parcelles";
import { useApresPause } from "../lib/pause";
import {
  aujourdhui,
  enAres,
  dupliquer,
  identifiant,
  rangement,
  RENTREE_VIDE,
  saisieVide,
  verifiable,
  volumeRequis,
  volumeUtile,
  type EnCours,
} from "../lib/saisie";
import { useAnnee } from "./campagne";
import { AvecExploitation } from "./exploitation";
import { useIntervention } from "./intervention";
import { ProduitsSaisis } from "./produitsSaisis";

const RETOUR = { vers: "/traitements", nom: "Traitements" };

/** Nouvelle saisie, copie d'une ancienne ou brouillon repris (INT-1, INT-9). */
export function NouveauTraitement({ compte }: { compte: Compte }) {
  const [adresse] = useSearchParams();
  const copie = adresse.get("copie");
  const brouillon = adresse.get("brouillon");
  return (
    <AvecExploitation>
      {(e) =>
        copie ? (
          <Copie key={copie} compte={compte} exploitation={e} id={copie} />
        ) : brouillon ? (
          <Brouillon key={brouillon} compte={compte} exploitation={e} id={brouillon} />
        ) : (
          <Editeur
            key={e.id}
            exploitation={e}
            place={`${compte.id}.${e.id}`}
            depart={() => ({ cle: identifiant(), brouillon: identifiant(), saisie: saisieVide() })}
          />
        )
      }
    </AvecExploitation>
  );
}

interface ReprisProps {
  compte: Compte;
  exploitation: Etablissement;
  id: string;
}

function Copie({ compte, exploitation, id }: ReprisProps) {
  const requete = useIntervention(id);
  return (
    <Attente requete={requete}>
      {(i) => (
        <Editeur
          exploitation={exploitation}
          place={`${compte.id}.${exploitation.id}.copie-${id}`}
          depart={() => ({ cle: identifiant(), brouillon: identifiant(), saisie: dupliquer(i.saisie) })}
          note="Copie d'un traitement passé. Vérifiez la date, les parcelles et les doses, puis choisissez le stade."
        />
      )}
    </Attente>
  );
}

function Brouillon({ compte, exploitation, id }: ReprisProps) {
  const requete = useQuery({
    queryKey: ["registre", exploitation.id, null],
    queryFn: () => api<Registre>("GET", `/interventions?etablissement_id=${exploitation.id}`),
    refetchOnWindowFocus: false,
  });
  return (
    <Attente requete={requete}>
      {(r) => {
        const garde = r.brouillons.find((b) => b.id === id);
        return garde ? (
          <Editeur
            exploitation={exploitation}
            place={`${compte.id}.${exploitation.id}.brouillon-${id}`}
            depart={() => ({ cle: identifiant(), brouillon: id, saisie: enAres({ ...saisieVide(), ...garde.saisie }) })}
          />
        ) : (
          <Page titre="Brouillon introuvable" retour={RETOUR}>
            <p>Il a été enregistré ou supprimé.</p>
          </Page>
        );
      }}
    </Attente>
  );
}

export function CorrigerTraitement({ compte }: { compte: Compte }) {
  const { id } = useParams();
  const requete = useIntervention(id!);
  const etablissements = useQuery({
    queryKey: ["etablissements"],
    queryFn: () => api<Etablissement[]>("GET", "/etablissements"),
  });
  return (
    <Attente requete={requete}>
      {(i) => (
        <Attente requete={etablissements}>
          {(tous) => {
            const exploitation = tous.find((e) => e.id === i.etablissement_id)!;
            return (
              <Editeur
                key={`${i.id}-${i.version}`}
                exploitation={exploitation}
                place={`${compte.id}.correction-${i.id}-${i.version}`}
                depart={() => ({ cle: identifiant(), brouillon: "", saisie: i.saisie })}
                corrige={i}
              />
            );
          }}
        </Attente>
      )}
    </Attente>
  );
}

function Attente<T>({ requete, children }: Parameters<typeof Chargement<T>>[0]) {
  if (requete.data !== undefined) return children(requete.data);
  return (
    <Page titre="Traitement" retour={RETOUR}>
      <Chargement requete={requete}>{children}</Chargement>
    </Page>
  );
}

interface Props {
  exploitation: Etablissement;
  /** Où la saisie en cours est gardée sur l'appareil. */
  place: string;
  depart: () => EnCours;
  corrige?: Intervention;
  note?: string;
}

function Editeur({ exploitation, place, depart, corrige, note }: Props) {
  const stockage = useMemo(() => rangement(place), [place]);
  const [reprise, setReprise] = useState(() => stockage.lire());
  const [enCours, setEnCours] = useState<EnCours>(() => reprise ?? depart());
  const [garde, setGarde] = useState(true);
  const [erreur, setErreur] = useState<{ champ: string | null; message: string } | null>(null);
  const [envoi, setEnvoi] = useState<"" | "enregistrer" | "brouillon">("");
  const formulaire = useRef<HTMLFormElement>(null);
  const touchee = useRef(false);
  const [adresse, setAdresse] = useSearchParams();
  const lieu = useLocation();
  const naviguer = useNavigate();
  const cache = useQueryClient();
  const { saisie, motif = "" } = enCours;
  // Un volume déjà noté reste visible : il part au registre. Le vider ne retire pas le champ sous les doigts.
  const [volumeNote, setVolumeNote] = useState(saisie.volume !== "");
  // Déjà lus par chaque produit de la cuve : rien de plus n'est demandé au serveur.
  const catalogue = useQueries({
    queries: saisie.produits.map((p) => ({
      queryKey: ["produit", p.amm],
      queryFn: () => api<Produit>("GET", `/produits/${encodeURIComponent(p.amm!)}`),
      enabled: p.amm !== null && /^\d{7}$/.test(p.amm),
    })),
  }).map((q) => q.data);

  function garder(suite: (avant: EnCours) => EnCours) {
    touchee.current = true;
    setErreur(null);
    // Forme fonctionnelle : deux changements dans le même geste s'ajoutent.
    setEnCours(suite);
  }
  const changer = (valeurs: Partial<Saisie>) =>
    garder((avant) => ({ ...avant, saisie: { ...avant.saisie, ...valeurs } }));
  // INT-10 : à chaque changement, mais pas avant le premier.
  useEffect(() => {
    if (touchee.current) setGarde(stockage.garder(enCours));
  }, [enCours, stockage]);

  const numero = useQuery({
    queryKey: ["reprises", exploitation.id, "numero", saisie.date],
    queryFn: () =>
      api<Numero>("GET", `/interventions/numero?etablissement_id=${exploitation.id}&jour=${saisie.date}`),
    enabled: /^20\d\d-\d\d-\d\d$/.test(saisie.date),
    placeholderData: (avant) => avant,
  });
  // Le parcellaire suit la campagne de la date, comme au bilan IFT (PAR-7).
  const annee = String(
    numero.data?.campagne ?? (/^20\d\d-/.test(saisie.date) ? saisie.date : aujourdhui()).slice(0, 4),
  );
  const consultee = useAnnee(exploitation.id);
  const parcellaire = useQuery({
    queryKey: ["parcelles", exploitation.id, "saisie", annee],
    queryFn: async () => {
      const lire = (campagne: string) =>
        api<Parcellaire>("GET", `/parcelles?etablissement_id=${exploitation.id}&campagne=${campagne}`);
      const lu = await lire(annee);
      // Rien d'aussi ancien : la première description connue sert.
      const premiere = lu.campagnes.at(-1);
      return lu.parcelles.length === 0 && premiere ? lire(premiere) : lu;
    },
    placeholderData: (avant) => avant,
  });
  const references = useQuery({
    queryKey: ["references"],
    queryFn: () => api<References>("GET", "/interventions/references"),
    staleTime: Infinity,
  });
  const reprises = useQuery({
    queryKey: ["reprises", exploitation.id],
    queryFn: () => api<Reprises>("GET", `/interventions/reprises?etablissement_id=${exploitation.id}`),
  });
  const etablissements = useQuery({
    queryKey: ["etablissements"],
    queryFn: () => api<Etablissement[]>("GET", "/etablissements"),
  });

  const contenu = JSON.stringify(saisie);
  const demande = useApresPause(contenu, 500);
  const verification = useQuery({
    queryKey: ["verification", exploitation.id, corrige?.id, demande],
    queryFn: ({ signal }) =>
      api<{ avertissements: string[]; a_completer: string[]; rentree: string | null }>(
        "POST",
        "/interventions/verification",
        { etablissement_id: exploitation.id, intervention_id: corrige?.id ?? null, saisie: JSON.parse(demande) },
        signal,
      ),
    enabled: verifiable(JSON.parse(demande) as Saisie),
    retry: false,
  });
  const avis = contenu === demande ? verification.data : undefined;

  const connues = useMemo(() => {
    const choisies = new Set(saisie.parcelles.map((p) => p.id));
    return trier((parcellaire.data?.parcelles ?? []).filter((p) => !p.retiree || choisies.has(p.id)));
  }, [parcellaire.data, saisie.parcelles]);
  const selection = useMemo(() => new Set(saisie.parcelles.map((p) => p.id)), [saisie.parcelles]);

  function choisir(ids: Iterable<number>) {
    const avant = new Map(saisie.parcelles.map((p) => [p.id, p]));
    changer({ parcelles: [...ids].map((id) => avant.get(id) ?? { id, surface: "", unite: "a" }) });
  }

  function montrer(e: ErreurApi) {
    const trouve = e.champ ? formulaire.current?.elements.namedItem(e.champ) : null;
    const element = trouve instanceof RadioNodeList ? trouve[0] : trouve;
    if (!(element instanceof HTMLElement)) {
      // Sans champ à montrer, le message va près du bouton.
      setErreur({ champ: null, message: e.message });
      return;
    }
    setErreur({ champ: e.champ, message: e.message });
    for (let d = element.closest("details"); d; d = d.parentElement?.closest("details") ?? null) d.open = true;
    element.focus({ preventScroll: true });
    // Après l'affichage : le champ et son message doivent être visibles ensemble.
    setTimeout(() => formulaire.current?.querySelector('[role="alert"]')?.scrollIntoView({ block: "center" }));
  }

  async function envoyer(quoi: "enregistrer" | "brouillon") {
    if (envoi) return;
    const actif = document.activeElement;
    setErreur(null);
    setEnvoi(quoi);
    try {
      if (quoi === "brouillon") {
        await api("PUT", `/brouillons/${enCours.brouillon}`, { etablissement_id: exploitation.id, saisie });
      }
      const recu =
        quoi === "enregistrer" &&
        (corrige
          ? await api<{ id: string }>("PUT", `/interventions/${corrige.id}`, {
              version: corrige.version,
              cle: enCours.cle,
              motif,
              saisie,
            })
          : await api<{ id: string }>("POST", "/interventions", {
              etablissement_id: exploitation.id,
              cle: enCours.cle,
              saisie,
              brouillon: enCours.brouillon,
            }));
      stockage.oublier();
      for (const cle of ["registre", "reprises", "intervention", "verification"])
        void cache.invalidateQueries({ queryKey: [cle] });
      void naviguer(recu ? `/traitements/${recu.id}` : "/traitements", {
        replace: true,
        state: { fait: recu ? (corrige ? "Correction enregistrée." : "Traitement enregistré.") : "Brouillon gardé." },
      });
    } catch (e) {
      // Le formulaire redevient utilisable avant qu'on y place le curseur.
      flushSync(() => setEnvoi(""));
      if (!(e instanceof ErreurApi)) throw e;
      if (actif instanceof HTMLElement) actif.focus({ preventScroll: true });
      montrer(e);
    }
  }

  const fermer = () =>
    lieu.key === "default" ? setAdresse(sans(adresse, "parcelles"), { replace: true }) : void naviguer(-1);

  // INT-13 : le numéro définitif est donné à l'enregistrement. Hors ligne, on ne le devine pas.
  const prochain = numero.data;
  const deplace = corrige && saisie.date !== corrige.saisie.date && prochain && prochain.campagne !== corrige.campagne;
  const suite = prochain && (!corrige || deplace) ? prochain : corrige;
  const titre = corrige
    ? `Corriger le ${traitementNumero(corrige.numero).toLowerCase()}`
    : prochain
      ? traitementNumero(prochain.numero)
      : "Nouveau traitement";
  if (adresse.has("parcelles") && parcellaire.data) {
    return (
      <Page titre="Parcelles traitées" large>
        <ChoixParcelles
          parcelles={connues}
          groupes={parcellaire.data.groupes}
          selection={selection}
          changer={choisir}
        >
          <button className="bouton bouton-principal" type="button" onClick={fermer}>
            {selection.size > 0 ? "Garder ces parcelles" : "Revenir à la saisie"}
          </button>
        </ChoixParcelles>
      </Page>
    );
  }

  const prestataires = (etablissements.data ?? []).filter(
    (e) => e.type === "prestataire" && (e.actif || e.id === saisie.prestataire_id),
  );
  // Une saisie gardée par le navigateur peut citer un prestataire supprimé depuis (ADM-8).
  const disparu =
    etablissements.data && saisie.prestataire_id && !prestataires.some((e) => e.id === saisie.prestataire_id);
  const requis = volumeRequis(saisie.produits);
  const utile = volumeUtile(saisie.produits, catalogue);
  // INT-5 : inutile pour une dose par hectare.
  const volume = (requis || utile || volumeNote) && (
    <Saisi
      nom="volume"
      libelle="Volume de bouillie"
      valeur={saisie.volume}
      nombre
      unite="L/ha"
      aide={
        requis
          ? "Nécessaire : une dose est donnée par volume de bouillie."
          : utile
            ? "Facultatif. Il permet de comparer votre dose à celle autorisée, donnée par volume de bouillie."
            : "Facultatif pour une dose par hectare."
      }
      changer={(v) => {
        setVolumeNote(true);
        changer({ volume: v });
      }}
    />
  );
  const complete = Boolean(
    saisie.heure_debut || saisie.heure_fin || saisie.prestataire_id || saisie.rentree || saisie.commentaire,
  );

  return (
    <Page titre={titre} retour={corrige ? { vers: `/traitements/${corrige.id}`, nom: "Traitement" } : RETOUR}>
      {reprise && (
        <div className="reprise" inert={envoi !== ""}>
          <Message niveau="information">
            Votre saisie non enregistrée est toujours là.{" "}
            <button
              className="lien"
              type="button"
              onClick={() => {
                stockage.oublier();
                touchee.current = false;
                setReprise(null);
                setErreur(null);
                const neuf = depart();
                setEnCours(neuf);
                setVolumeNote(neuf.saisie.volume !== "");
              }}
            >
              {corrige ? "Repartir du traitement enregistré" : "L'effacer et recommencer"}
            </button>
          </Message>
        </div>
      )}
      {note && !reprise && <Message niveau="information">{note}</Message>}
      {!garde && (
        <Message niveau="avertissement">
          Cet appareil ne peut pas garder la saisie en cours. Ne fermez pas la page avant d'avoir enregistré.
        </Message>
      )}
      <form
        ref={formulaire}
        className="formulaire saisie"
        // Une frappe faite pendant l'envoi n'en ferait pas partie, puis serait effacée avec lui.
        inert={envoi !== ""}
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void envoyer("enregistrer");
        }}
      >
        <ErreurSaisie value={erreur}>
          <Saisi
            nom="date"
            libelle="Date du traitement"
            type="date"
            valeur={saisie.date}
            max={aujourdhui()}
            aide={
              suite &&
              `Campagne ${suite.campagne}${consultee && consultee !== suite.campagne ? `, et non ${consultee} affichée en haut` : ""}${deplace ? `, où ce traitement prendra le n°\u00a0${suite.numero}` : ""}.`
            }
            changer={(date) => changer({ date })}
          />

          <Section titre="Parcelles">
            <Chargement requete={parcellaire}>
              {(p) =>
                connues.length === 0 ? (
                  <p className="vide">
                    Aucune parcelle. <Link to="/parcelles">Ajoutez d'abord vos parcelles</Link> : votre saisie reste ici.
                  </p>
                ) : (
                  <>
                    <Raccourcis
                      connues={connues}
                      groupes={p.groupes}
                      dernieres={corrige ? [] : (reprises.data?.parcelles ?? [])}
                      selection={selection}
                      choisir={choisir}
                    />
                    <button
                      className="bouton"
                      type="button"
                      name="parcelles"
                      onClick={() => setAdresse(avec(adresse, "parcelles"))}
                    >
                      {selection.size > 0 ? "Modifier les parcelles" : "Choisir sur la carte ou dans la liste"}
                    </button>
                    {selection.size > 0 && (
                      <Surfaces saisie={saisie} connues={connues} changer={changer} />
                    )}
                  </>
                )
              }
            </Chargement>
            <Refus champ="parcelles" />
          </Section>

          <Section titre="Produits">
            <ProduitsSaisis
              produits={saisie.produits}
              date={saisie.date}
              unites={references.data?.unites ?? []}
              derniers={reprises.data?.produits ?? []}
              changer={(produits) => changer({ produits })}
            />
            {saisie.produits.length > 0 && volume}
          </Section>

          <Section titre="Stade de la vigne">
            <p className="aide">Facultatif, sauf si l'étiquette limite le produit à certains stades.</p>
            <Chargement requete={references}>
              {(r) => (
                <ChoixStade
                  stades={r.stades}
                  valeur={saisie.stade}
                  dernier={reprises.data?.stade ?? null}
                  changer={(stade) => changer({ stade })}
                />
              )}
            </Chargement>
            <Refus champ="stade" />
          </Section>

          <Repli titre="Heures, prestataire, rentrée anticipée, remarques" ouvrir={complete}>
            <div className="formulaire">
              <div className="deux-champs">
                <Saisi nom="heure_debut" libelle="Début" type="time" valeur={saisie.heure_debut ?? ""}
                  changer={(v) => changer({ heure_debut: v || null })} />
                <Saisi nom="heure_fin" libelle="Fin" type="time" valeur={saisie.heure_fin ?? ""}
                  changer={(v) => changer({ heure_fin: v || null })} />
              </div>
              <p className="aide">Les heures sont à noter si l'étiquette ou la réglementation en impose.</p>
              {prestataires.length > 0 || disparu ? (
                <Liste
                  nom="prestataire_id"
                  libelle="Qui a traité ?"
                  valeur={String(saisie.prestataire_id ?? "")}
                  changer={(v) => changer({ prestataire_id: v ? Number(v) : null })}
                >
                  <option value="">{exploitation.nom}, avec ses moyens</option>
                  {disparu && <option value={String(saisie.prestataire_id)}>Prestataire supprimé, à remplacer</option>}
                  {prestataires.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.nom}, prestataire
                    </option>
                  ))}
                </Liste>
              ) : (
                <p className="aide">
                  Un prestataire a traité ? Ajoutez-le d'abord dans <Link to="/reglages#etablissements">Réglages</Link>.
                </p>
              )}
              <RentreeAnticipee saisie={saisie} changer={changer} />
              <Saisi nom="commentaire" libelle="Remarques" long valeur={saisie.commentaire}
                changer={(commentaire) => changer({ commentaire })} />
            </div>
          </Repli>

          {corrige && (
            <Saisi nom="motif" libelle="Pourquoi cette correction ? (facultatif)" valeur={motif}
              changer={(texte) => garder((avant) => ({ ...avant, motif: texte }))}
              aide="L'ancienne version reste dans l'historique, avec votre nom et la date." />
          )}
        </ErreurSaisie>

        {avis && avis.avertissements.length > 0 && (
          <Message niveau="avertissement">
            <Points liste={avis.avertissements} />
          </Message>
        )}
        {avis?.rentree && <Message niveau="information">{avis.rentree}</Message>}
        {avis && avis.a_completer.length > 0 && (
          <Message niveau="information">
            À compléter pour l'export : {avis.a_completer.join(" ; ")}. Vous pouvez enregistrer maintenant et corriger
            plus tard.
          </Message>
        )}
        {erreur && !erreur.champ && <Message niveau="erreur">{erreur.message}</Message>}
        {!corrige && (
          <button className="bouton" type="button" aria-disabled={envoi !== ""} onClick={() => void envoyer("brouillon")}>
            {envoi === "brouillon" ? "Enregistrement…" : "Garder en brouillon"}
          </button>
        )}
        <div className="barre-action">
          <button className="bouton bouton-principal" type="submit" aria-disabled={envoi !== ""}>
            <span className={envoi === "enregistrer" ? "invisible" : ""}>
              {corrige ? "Enregistrer la correction" : "Enregistrer le traitement"}
            </span>
            <span className={envoi === "enregistrer" ? "" : "invisible"}>Enregistrement…</span>
          </button>
        </div>
      </form>
    </Page>
  );
}

function avec(adresse: URLSearchParams, cle: string) {
  const suite = new URLSearchParams(adresse);
  suite.set(cle, "");
  return suite;
}

function sans(adresse: URLSearchParams, cle: string) {
  const suite = new URLSearchParams(adresse);
  suite.delete(cle);
  return suite;
}

function Section({ titre, children }: { titre: string; children: ReactNode }) {
  return (
    <section className="section">
      <h2>{titre}</h2>
      {children}
    </section>
  );
}

interface RaccourcisProps {
  connues: Parcelle[];
  groupes: Parcellaire["groupes"];
  dernieres: number[];
  selection: ReadonlySet<number>;
  choisir: (ids: Iterable<number>) => void;
}

/** Un geste pour les choix courants. Chacun remplace la sélection. */
function Raccourcis({ connues, groupes, dernieres, selection, choisir }: RaccourcisProps) {
  const ids = new Set(connues.filter((p) => !p.retiree).map((p) => p.id));
  const lots = [
    { nom: "Les mêmes que la dernière fois", ids: dernieres },
    ...groupes.map((g) => ({ nom: g.nom, ids: g.parcelles })),
    { nom: "Toutes", ids: [...ids] },
  ]
    .map((l) => ({ ...l, ids: l.ids.filter((id) => ids.has(id)) }))
    .filter((l) => l.ids.length > 0);
  return (
    <div className="rangee" role="group" aria-label="Choix rapide des parcelles">
      {lots.map((l) => (
        <button
          key={l.nom}
          className="bouton pastille"
          type="button"
          aria-pressed={l.ids.length === selection.size && l.ids.every((id) => selection.has(id))}
          onClick={() => choisir(l.ids)}
        >
          {l.nom} ({l.ids.length})
        </button>
      ))}
    </div>
  );
}

interface SurfacesProps {
  saisie: Saisie;
  connues: Parcelle[];
  changer: (valeurs: Partial<Saisie>) => void;
}

/** Surface traitée par parcelle (INT-4). Vide : toute la parcelle. */
function Surfaces({ saisie, connues, changer }: SurfacesProps) {
  const parId = new Map(connues.map((p) => [p.id, p]));
  const choisies = saisie.parcelles.flatMap((p) => parId.get(p.id) ?? []);
  const ajustees = saisie.parcelles.filter((p) => p.surface.trim()).length;
  const modifier = (id: number, valeurs: Partial<Saisie["parcelles"][number]>) =>
    changer({ parcelles: saisie.parcelles.map((p) => (p.id === id ? { ...p, ...valeurs } : p)) });
  return (
    <>
      <p className="compteur" role="status">
        {bilan(choisies)}
        {ajustees > 0 && `, dont ${ajustees} traitée${ajustees > 1 ? "s" : ""} en partie`}
      </p>
      {choisies.length <= 6 && <p>{choisies.map((p) => p.libelle).join(", ")}</p>}
      <Repli
        titre="Parcelle traitée en partie ? Ajuster les surfaces"
        ouvrir={ajustees > 0 || choisies.some((p) => p.surface_m2 === null)}
      >
        <ul className="surfaces">
          {saisie.parcelles.map((p) => {
            const parcelle = parId.get(p.id);
            const nom = parcelle?.libelle ?? "Parcelle";
            return (
              <li key={p.id}>
                <Saisi
                  nom={`surface.${p.id}`}
                  libelle={nom}
                  nombre
                  valeur={p.surface}
                  aide={parcelle?.surface_m2 ? `Vide : toute la parcelle, ${ares(parcelle.surface_m2)}.` : "Surface inconnue."}
                  changer={(surface) => modifier(p.id, { surface })}
                />
                <select
                  aria-label={`Unité pour ${nom}`}
                  value={p.unite}
                  onChange={(e) => modifier(p.id, { unite: e.target.value as "a" | "%" })}
                >
                  <option value="a">ares</option>
                  <option>%</option>
                </select>
              </li>
            );
          })}
        </ul>
      </Repli>
    </>
  );
}

/** Mentions de l'article 3 de l'arrêté du 4 mai 2017 (INT-7). */
function RentreeAnticipee({ saisie, changer }: Pick<SurfacesProps, "saisie" | "changer">) {
  const r = saisie.rentree;
  const poser = (valeurs: Partial<NonNullable<Saisie["rentree"]>>) => changer({ rentree: { ...r!, ...valeurs } });
  return (
    <>
      <label className="case">
        <input type="checkbox" checked={r !== null} onChange={(e) => changer({ rentree: e.target.checked ? RENTREE_VIDE : null })} />
        <span>
          <strong>Quelqu'un est rentré avant la fin du délai</strong>
          <span className="aide">Rentrée anticipée dans la parcelle : le registre doit en dire la raison.</span>
        </span>
      </label>
      {r && (
        <>
          <Saisi nom="moment" libelle="Moment de la rentrée" type="datetime-local" valeur={r.moment}
            changer={(moment) => poser({ moment })} />
          <Saisi nom="delai" libelle="Délai après l'application" valeur={r.delai} aide="En heures et minutes. Exemple : 04:30."
            changer={(delai) => poser({ delai })} />
          <Saisi nom="lieu" libelle="Lieu" valeur={r.lieu} changer={(l) => poser({ lieu: l })} />
          <Saisi nom="motif_rentree" libelle="Motif" valeur={r.motif} changer={(m) => poser({ motif: m })} />
          <Saisi nom="mesures" libelle="Mesures pour limiter l'exposition" valeur={r.mesures}
            aide="Exemple : combinaison, gants, durée réduite." changer={(mesures) => poser({ mesures })} />
        </>
      )}
    </>
  );
}

import { useQueryClient } from "@tanstack/react-query";
import { useId, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { CarteDifferee } from "../components/CarteDifferee";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { api, ErreurApi, type Apercu, type Etablissement, type LigneApercu } from "../lib/api";
import { enBase64 } from "../lib/fichier";
import { ares } from "../lib/format";
import { bilan, etiquette, numeros } from "../lib/parcelles";
import { useChangerCampagne } from "./campagne";
import { AvecExploitation } from "./exploitation";
import { relireParcellaire } from "./parcelles";

/** Au-delà, ce n'est pas un dossier PAC : inutile de l'envoyer. */
const TAILLE_MAX = 20_000_000;

export function ImportTelepac() {
  const naviguer = useNavigate();
  const changer = useChangerCampagne();
  return (
    <Page titre="Importer un dossier Telepac" retour={{ vers: "/parcelles", nom: "Parcelles" }} large>
      <AvecExploitation>
        {(e) => (
          <Import
            key={e.id}
            exploitation={e}
            apres={(campagne) => {
              changer(e.id, Number(campagne));
              return naviguer(`/parcelles?exploitation=${e.id}`);
            }}
          />
        )}
      </AvecExploitation>
    </Page>
  );
}

interface ImportProps {
  exploitation: Etablissement;
  apres: (campagne: string) => void | Promise<void>;
}

export function Import({ exploitation, apres }: ImportProps) {
  const id = useId();
  const [fichier, setFichier] = useState<string | null>(null);
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [lecture, setLecture] = useState(false);
  const demande = useRef(0);

  async function lire(contenu: () => Promise<string>, campagne?: string) {
    const numero = ++demande.current;
    setErreur(null);
    setApercu(null);
    setLecture(true);
    try {
      const encode = await contenu();
      const corps = { etablissement_id: exploitation.id, fichier: encode, campagne };
      const vu = await api<Apercu>("POST", "/parcellaire/apercu", corps);
      if (numero !== demande.current) return;
      setFichier(encode);
      setApercu(vu);
    } catch (e) {
      if (!(e instanceof ErreurApi)) throw e;
      if (numero === demande.current) setErreur(e.message);
    } finally {
      if (numero === demande.current) setLecture(false);
    }
  }

  return (
    <>
      <ol className="etapes">
        <li>
          Sur <strong>telepac.agriculture.gouv.fr</strong>, ouvrez « Import/Export ».
        </li>
        <li>Choisissez « Export dossier complet (XML) » et enregistrez le fichier.</li>
        <li>Choisissez-le ici. Rien n'est enregistré avant votre accord.</li>
      </ol>
      <div className="champ">
        <label htmlFor={id}>Fichier XML de Telepac</label>
        <input
          id={id}
          type="file"
          accept=".xml,text/xml,application/xml"
          aria-describedby={`${id}-aide`}
          // Permet de choisir à nouveau le même fichier après une correction.
          onClick={(e) => (e.currentTarget.value = "")}
          onChange={(e) => {
            const choisi = e.target.files?.[0];
            if (!choisi) return;
            void lire(() =>
              choisi.size > TAILLE_MAX
                ? Promise.reject(new ErreurApi("Ce fichier est trop gros pour un dossier PAC.", 0))
                : enBase64(choisi),
            );
          }}
        />
        <p id={`${id}-aide`} className="aide">
          Lu par votre application, jamais envoyé ailleurs. Il n'est pas conservé : seules les parcelles le
          sont.
        </p>
      </div>
      {lecture && <p role="status">Lecture du dossier…</p>}
      {erreur && <Message niveau="erreur">{erreur}</Message>}
      {apercu && fichier && (
        <Controle
          key={apercu.empreinte}
          exploitation={exploitation}
          fichier={fichier}
          apercu={apercu}
          apres={apres}
          changerCampagne={(c) => void lire(() => Promise.resolve(fichier), c)}
        />
      )}
    </>
  );
}

const compter = (n: number, un: string, plusieurs: string) => n > 0 && `${n} ${n > 1 ? plusieurs : un}`;

function Controle({
  exploitation,
  fichier,
  apercu,
  apres,
  changerCampagne,
}: ImportProps & {
  fichier: string;
  apercu: Apercu;
  changerCampagne: (campagne: string) => void;
}) {
  const id = useId();
  const cache = useQueryClient();
  const [noms, setNoms] = useState<Record<string, string>>(() =>
    Object.fromEntries(apercu.parcelles.map((p) => [p.reference, p.nom ?? ""])),
  );
  const [choix, setChoix] = useState<Record<string, number | null>>({});
  const [gardees, setGardees] = useState<ReadonlySet<number>>(new Set());
  const [reprendrePacage, setReprendrePacage] = useState(false);
  const [montree, setMontree] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [erreur, setErreur] = useState<string | null>(null);

  const doutes = apercu.parcelles.filter((p) => p.statut === "doute");
  const indecis = doutes.filter((p) => choix[p.reference] === undefined);
  const reprises = new Set(Object.values(choix));
  const disparues = apercu.disparues.filter((d) => !reprises.has(d.id));
  const modifiees = apercu.parcelles.filter((p) => p.changements.length > 0).length;
  const connues = apercu.parcelles.filter((p) => p.statut === "connue").length;
  const nouvelles = apercu.parcelles.length - connues - doutes.length;
  const detail = [
    compter(nouvelles, "nouvelle", "nouvelles"),
    compter(connues - modifiees, "inchangée", "inchangées"),
    compter(modifiees, "modifiée", "modifiées"),
    compter(doutes.length, "à vérifier", "à vérifier"),
    compter(disparues.length, "absente du fichier", "absentes du fichier"),
  ].filter(Boolean);

  const reperes = useMemo(
    () => apercu.parcelles.map((p) => ({ ...p, cle: p.reference, libelle: etiquette({ ...p, nom: noms[p.reference] || null }) })),
    [apercu, noms],
  );
  const surligner = useMemo(() => new Set(montree ? [montree] : []), [montree]);
  const annee = Number(apercu.campagne);

  async function importer() {
    if (envoi) return;
    const [premier] = indecis;
    if (premier) {
      setErreur("Dites d'abord ce que deviennent les parcelles à vérifier.");
      document.getElementById(`${id}-${premier.reference}`)?.scrollIntoView({ block: "start" });
      return;
    }
    setEnvoi(true);
    setErreur(null);
    try {
      await api("POST", "/parcellaire/import", {
        etablissement_id: exploitation.id,
        fichier,
        campagne: apercu.campagne,
        empreinte: apercu.empreinte,
        noms,
        choix,
        gardees: [...gardees],
        reprendre_pacage: reprendrePacage,
      });
      if (reprendrePacage) await cache.invalidateQueries({ queryKey: ["etablissements"] });
      await relireParcellaire(cache);
      await apres(apercu.campagne);
    } catch (e) {
      if (!(e instanceof ErreurApi)) throw e;
      setErreur(e.message);
      setEnvoi(false);
    }
  }

  const ligne = (p: LigneApercu) => (
    <li key={p.reference} id={`${id}-${p.reference}`}>
      <div>
        <strong className="fiche-titre">{numeros(p)}</strong>
        <span className="ligne">
          {[
            p.surface_m2 !== null && ares(p.surface_m2),
            p.culture,
            p.bio && "bio",
            p.insee && `commune ${p.insee}`,
          ]
            .filter(Boolean)
            .join(", ")}
        </span>
        {p.changements.length > 0 && <span className="ligne">Modifiée : {p.changements.join(" ; ")}.</span>}
        {p.ecart && (
          <span className="situation situation-limitee">
            La PAC retient {ares(p.surface_admissible_ares! * 100)}. Vérifiez la surface plantée.
          </span>
        )}
      </div>
      {p.statut === "doute" && (
        <fieldset className="choix">
          <legend>Est-ce une parcelle déjà connue ?</legend>
          {[...p.candidates, { id: null, nom: null, libelle: null }].map((c) => (
            <label key={c.id}>
              <input
                type="radio"
                name={`${id}-${p.reference}`}
                checked={choix[p.reference] === c.id}
                onChange={() => {
                  setChoix({ ...choix, [p.reference]: c.id });
                  // Une parcelle reconnue garde son nom, sauf si un autre vient d'être tapé.
                  const repris = p.candidates.map((x) => x.nom ?? "");
                  const saisi = noms[p.reference] ?? "";
                  if (!saisi || repris.includes(saisi)) setNoms({ ...noms, [p.reference]: c.nom ?? "" });
                  setErreur(null);
                  setMontree(p.reference);
                }}
              />
              <span>{c.id === null ? "Non, c'est une nouvelle parcelle" : `Oui, c'est « ${c.libelle} »`}</span>
            </label>
          ))}
        </fieldset>
      )}
      <div className="champ">
        <label htmlFor={`${id}-nom-${p.reference}`}>Nom (facultatif)</label>
        <input
          id={`${id}-nom-${p.reference}`}
          value={noms[p.reference]}
          maxLength={80}
          autoComplete="off"
          onFocus={() => setMontree(p.reference)}
          onChange={(e) => setNoms({ ...noms, [p.reference]: e.target.value })}
        />
      </div>
    </li>
  );

  return (
    <>
      <h2>Vérifiez avant d'importer</h2>
      <p role="status">
        <strong>{bilan(apercu.parcelles)}</strong> : {detail.join(", ")}.
      </p>
      {apercu.avertissements.map((a) => (
        <Message key={a} niveau="avertissement">
          {a}
        </Message>
      ))}
      <div className="champ">
        <label htmlFor={`${id}-campagne`}>Campagne du dossier</label>
        <select id={`${id}-campagne`} value={apercu.campagne} onChange={(e) => changerCampagne(e.target.value)}>
          {[annee - 2, annee - 1, annee, annee + 1].map((a) => (
            <option key={a}>{a}</option>
          ))}
        </select>
        <p className="aide">
          Ce parcellaire servira à partir de cette campagne, jusqu'au prochain import. Changer la campagne
          relit le fichier.
        </p>
      </div>
      {apercu.pacage_propose && (
        <label className="case">
          <input
            type="checkbox"
            checked={reprendrePacage}
            onChange={(e) => setReprendrePacage(e.target.checked)}
          />
          <span>
            <strong>
              {apercu.pacage_actuel ? "Remplacer" : "Enregistrer"} le numéro PACAGE de l'exploitation
            </strong>
            <span className="aide">
              {apercu.pacage_actuel
                ? `Actuel : ${apercu.pacage_actuel}. Dans le dossier : ${apercu.pacage_propose}.`
                : `Dans le dossier : ${apercu.pacage_propose}. Il n'est pas encore renseigné.`}
            </span>
          </span>
        </label>
      )}
      <div className="duo">
        <div>
          {/* Avec la carte, il reste visible en haut : la liste peut être très longue. */}
          {erreur && <Message niveau="erreur">{erreur}</Message>}
          <button className="bouton bouton-principal" type="button" aria-disabled={envoi} onClick={() => void importer()}>
            {envoi ? "Import en cours…" : `Importer ${apercu.parcelles.length} parcelle${apercu.parcelles.length > 1 ? "s" : ""}`}
          </button>
          <CarteDifferee
            reperes={reperes}
            selection={surligner}
            toucher={(reference) => {
              setMontree(reference);
              document.getElementById(`${id}-nom-${reference}`)?.focus();
            }}
          />
        </div>
        <div>
          {disparues.length > 0 && (
            <>
              <h2>Absentes du fichier</h2>
              <p>Elles ne seront plus proposées à partir de {apercu.campagne}. Rien n'est effacé.</p>
              <ul className="parcelles">
                {disparues.map((d) => (
                  <li key={d.id}>
                    <label className="case">
                      <input
                        type="checkbox"
                        checked={gardees.has(d.id)}
                        onChange={(e) => {
                          const suite = new Set(gardees);
                          if (e.target.checked) suite.add(d.id);
                          else suite.delete(d.id);
                          setGardees(suite);
                        }}
                      />
                      <span>
                        <strong>Garder « {d.libelle} »</strong>
                        <span className="aide">Si vous l'exploitez toujours.</span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </>
          )}
          {doutes.length > 0 && (
            <>
              <h2>À vérifier</h2>
              <ul className="parcelles apercu">{doutes.map(ligne)}</ul>
            </>
          )}
          <h2>Parcelles</h2>
          <p className="aide">
            Telepac ne fournit pas de nom. Touchez une parcelle sur la carte pour la nommer, ou faites-le plus
            tard.
          </p>
          <ul className="parcelles apercu">
            {apercu.parcelles.filter((p) => p.statut !== "doute").map(ligne)}
          </ul>
          {apercu.ignorees.length > 0 && (
            <details className="repli">
              <summary>Non importées ({apercu.ignorees.length})</summary>
              <ul className="parcelles">
                {apercu.ignorees.map((i) => (
                  <li key={i.libelle}>
                    {i.libelle} : {i.motif}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      </div>
    </>
  );
}

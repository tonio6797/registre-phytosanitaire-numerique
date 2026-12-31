import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { api, type Etat, type Referentiel, type Sauvegarde } from "../lib/api";
import { dateHeure, entier, jour, taille } from "../lib/format";
import { MOTIFS } from "../lib/libelles";

// Les autres sont repliées : il peut y en avoir une trentaine.
const RECENTES = 3;
export const ESPACE_FAIBLE = 500_000_000;

export const useEtat = () =>
  useQuery({
    queryKey: ["etat"],
    queryFn: () => api<Etat>("GET", "/etat"),
    refetchInterval: (requete) => (requete.state.data?.synchronisation_en_cours ? 1000 : false),
  });

export function Sauvegardes() {
  const cache = useQueryClient();
  const etat = useEtat();
  const liste = useQuery({
    queryKey: ["sauvegardes"],
    queryFn: () => api<Sauvegarde[]>("GET", "/sauvegardes"),
  });
  const sauvegarder = useMutation({
    mutationFn: () => api<Sauvegarde>("POST", "/sauvegardes"),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ["etat"] });
      await cache.invalidateQueries({ queryKey: ["sauvegardes"] });
    },
  });
  return (
    <>
      <Chargement requete={etat}>
        {(e) => (
          <>
            {e.erreur_sauvegarde && (
              <Message niveau="erreur">
                La dernière sauvegarde automatique a échoué ({e.erreur_sauvegarde}). Un nouvel essai a
                lieu toutes les heures.
              </Message>
            )}
            {e.sauvegarde_ancienne && (
              <Message niveau="avertissement">
                Aucune sauvegarde depuis plus de 48 heures. Créez-en une maintenant.
              </Message>
            )}
            {e.espace_libre < ESPACE_FAIBLE && (
              <Message niveau="avertissement">
                Il ne reste que {taille(e.espace_libre)} sur le disque. Libérez de la place pour que
                les sauvegardes continuent.
              </Message>
            )}
            <dl className="donnees">
              <dt>Dernière sauvegarde</dt>
              <dd>{e.derniere_sauvegarde ? dateHeure(e.derniere_sauvegarde.date) : "Aucune"}</dd>
              <dt>Espace libre</dt>
              <dd>{taille(e.espace_libre)}</dd>
            </dl>
          </>
        )}
      </Chargement>
      <p>
        Une sauvegarde se fait chaque jour sur cette machine. Téléchargez-en une régulièrement et gardez-la ailleurs : si
        la machine tombe en panne, c'est elle qui sauvera votre registre. Le fichier contient tout le registre et les
        comptes : rangez-le comme un document confidentiel.
      </p>
      {sauvegarder.isError && <Message niveau="erreur">{sauvegarder.error.message}</Message>}
      {sauvegarder.isSuccess && (
        <Message niveau="succes">La sauvegarde est créée. Vous pouvez la télécharger.</Message>
      )}
      <button
        className="bouton"
        type="button"
        aria-disabled={sauvegarder.isPending}
        onClick={() => {
          if (!sauvegarder.isPending) sauvegarder.mutate();
        }}
      >
        {sauvegarder.isPending ? "Sauvegarde…" : "Sauvegarder maintenant"}
      </button>
      <Chargement requete={liste}>
        {(sauvegardes) =>
          sauvegardes.length === 0 ? (
            <p className="vide">Aucune sauvegarde pour l'instant.</p>
          ) : (
            <>
              <Fichiers sauvegardes={sauvegardes.slice(0, RECENTES)} />
              {sauvegardes.length > RECENTES && (
                <details className="repli">
                  <summary>Sauvegardes plus anciennes ({sauvegardes.length - RECENTES})</summary>
                  <Fichiers sauvegardes={sauvegardes.slice(RECENTES)} />
                </details>
              )}
            </>
          )
        }
      </Chargement>
    </>
  );
}

function Fichiers({ sauvegardes }: { sauvegardes: Sauvegarde[] }) {
  return (
    <ul className="fiches">
      {sauvegardes.map((s) => (
        <li key={s.nom}>
          <div>
            <strong className="fiche-titre">{dateHeure(s.date)}</strong>
            <span>{MOTIFS[s.motif]}</span>
          </div>
          <span>{taille(s.taille)}</span>
          <a
            className="bouton"
            href={`/api/sauvegardes/${s.nom}`}
            download
            aria-label={`Télécharger la sauvegarde du ${dateHeure(s.date)}`}
          >
            Télécharger
          </a>
        </li>
      ))}
    </ul>
  );
}

export function DonneesOfficielles() {
  const cache = useQueryClient();
  const synchroniser = useMutation({
    mutationFn: () => api("POST", "/referentiels/synchronisation"),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["etat"] }),
  });
  return (
    <Chargement requete={useEtat()}>
      {(e) => (
        <>
          <p>
            Vérifiées chaque semaine, et chaque mois pour les communes. En cas d'échec, les dernières
            données restent en place et un nouvel essai a lieu une heure plus tard.
          </p>
          <ul className="fiches">
            {e.referentiels.map((r) => (
              <li key={r.source}>
                <LigneReferentiel referentiel={r} />
              </li>
            ))}
            <li>
              <div>
                <strong className="fiche-titre">Cultures et stades de la vigne</strong>
                <span>
                  {e.cultures} cultures et {e.stades_vigne} stades BBCH de la DGAL, fournis avec
                  l'application
                </span>
              </div>
            </li>
          </ul>
          {synchroniser.isError && <Message niveau="erreur">{synchroniser.error.message}</Message>}
          <button
            className="bouton"
            type="button"
            aria-disabled={e.synchronisation_en_cours || synchroniser.isPending}
            onClick={() => {
              if (!e.synchronisation_en_cours && !synchroniser.isPending) synchroniser.mutate();
            }}
          >
            {e.synchronisation_en_cours ? "Mise à jour en cours…" : "Mettre à jour les données"}
          </button>
        </>
      )}
    </Chargement>
  );
}

const REFERENTIELS: Record<Referentiel["source"], { nom: string; contenu: (r: Referentiel) => string; attente?: string }> = {
  ephy: {
    nom: "Catalogue E-Phy (Anses)",
    contenu: (r) =>
      `${entier(r.lignes)} produits, données du ${jour(r.publie_le!)}` +
      (r.ignorees ? `, ${r.ignorees} ${r.ignorees > 1 ? "mélanges écartés" : "mélange écarté"}` : ""),
  },
  ift: {
    nom: "Doses de référence IFT (ministère)",
    contenu: (r) => `${entier(r.lignes)} doses vigne, campagnes ${r.campagnes.join(", ")}`,
  },
  communes: {
    nom: "Communes (geo.api.gouv.fr)",
    contenu: (r) => `${entier(r.lignes)} communes`,
    attente: "Liste fournie avec l'application",
  },
};

function LigneReferentiel({ referentiel: r }: { referentiel: Referentiel }) {
  const { nom, contenu, attente = "Pas encore chargé" } = REFERENTIELS[r.source];
  return (
    <div>
      <strong className="fiche-titre">{nom}</strong>
      <span className="ligne">{r.lignes ? contenu(r) : attente}</span>
      {r.verifie_le && <span className="aide">Vérifié le {dateHeure(r.verifie_le)}</span>}
      {r.erreur && <Message niveau="avertissement">La dernière mise à jour a échoué. {r.erreur}</Message>}
    </div>
  );
}

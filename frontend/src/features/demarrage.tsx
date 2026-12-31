import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { api, type Etablissement, type Parcellaire } from "../lib/api";
import { ROLES } from "../lib/libelles";
import { bilan } from "../lib/parcelles";
import { GestionCepages } from "./cepages";
import { FormulaireCompte, useComptes } from "./comptes";
import { FormulaireEtablissement, useEtablissements } from "./etablissements";
import { AvecExploitation } from "./exploitation";
import { Import } from "./importTelepac";
import { useParcellaire } from "./parcelles";
import { RechercheProduits, useFavoris } from "./produits";

const ETAPES = [
  { id: "exploitation", nom: "Exploitation", titre: "Votre exploitation" },
  { id: "parcelles", nom: "Parcelles", titre: "Vos parcelles" },
  { id: "produits", nom: "Produits", titre: "Vos produits habituels" },
  { id: "equipe", nom: "Équipe", titre: "Qui d'autre traite ?" },
] as const;

type Etape = (typeof ETAPES)[number]["id"];
type Faites = Record<Etape, boolean>;

const adresse = (etape: string) => `/demarrer/${etape}`;

/**
 * Configuration pas à pas (ADM-9). Rien n'est noté à part : ce qui est fait se lit dans le registre.
 * On peut donc s'arrêter, passer une étape, ou revenir des mois plus tard.
 */
export function Demarrage() {
  return <Chargement requete={useEtablissements()}>{(tous) => <Parcours tous={tous} />}</Chargement>;
}

function Parcours({ tous }: { tous: Etablissement[] }) {
  const { etape } = useParams();
  const naviguer = useNavigate();
  const exploitations = tous.filter((e) => e.type === "exploitation" && e.actif);
  const prestataires = tous.filter((e) => e.type === "prestataire" && e.actif);
  const [exploitation] = exploitations;
  const parcelles = useQuery({
    queryKey: ["parcelles", exploitation?.id, null],
    queryFn: () => api<Parcellaire>("GET", `/parcelles?etablissement_id=${exploitation!.id}`),
    enabled: exploitation !== undefined,
  });
  const favoris = useFavoris();
  const comptes = useComptes();
  const faites: Faites = {
    exploitation: exploitation !== undefined,
    parcelles: parcelles.data?.parcelles.some((p) => !p.retiree) ?? false,
    produits: (favoris.data?.length ?? 0) > 0,
    equipe: prestataires.length > 0 || (comptes.data?.filter((c) => c.actif).length ?? 0) > 1,
  };

  // Tout le reste dépend de l'exploitation.
  if (!exploitation && etape !== "exploitation") return <Navigate to={adresse("exploitation")} replace />;
  if (etape === "fin") return <Fin faites={faites} />;
  const rang = ETAPES.findIndex((e) => e.id === etape);
  const courante = ETAPES[rang];
  if (!courante) return <Navigate to={adresse("exploitation")} replace />;
  const suite = adresse(ETAPES[rang + 1]?.id ?? "fin");

  const contenus: Record<Etape, ReactNode> = {
    exploitation: (
      <>
        <p>
          Cherchez votre entreprise : ses informations se remplissent seules. Le SIRET identifie votre registre
          auprès de l'administration.
        </p>
        <FormulaireEtablissement
          key={exploitation?.id}
          existant={exploitation}
          type="exploitation"
          action="Enregistrer et continuer"
          apres={() => naviguer(suite)}
        />
      </>
    ),
    parcelles: <AvecExploitation>{(e) => <Parcelles key={e.id} exploitation={e} />}</AvecExploitation>,
    produits: (
      <>
        <p>
          Ajoutez les produits que vous employez souvent. Ils passeront en premier quand vous noterez un
          traitement.
        </p>
        <RechercheProduits />
      </>
    ),
    equipe: <Equipe prestataires={prestataires} />,
  };

  return (
    <Page titre={courante.titre} large>
      <Etapes courante={courante.id} faites={faites} />
      {contenus[courante.id]}
      {courante.id !== "exploitation" && (
        <div className="suite">
          <Link className="bouton" to={adresse(ETAPES[rang - 1]!.id)}>
            Précédent
          </Link>
          <Link className={faites[courante.id] ? "bouton bouton-principal" : "bouton"} to={suite}>
            {faites[courante.id] ? "Continuer" : "Passer cette étape"}
          </Link>
        </div>
      )}
      <p className="aide">
        Vous pouvez vous arrêter à tout moment et reprendre depuis Réglages, « Configuration pas à pas ».
      </p>
    </Page>
  );
}

function Etapes({ courante, faites }: { courante: Etape; faites: Faites }) {
  const rang = ETAPES.findIndex((e) => e.id === courante);
  return (
    <nav className="etapes-config" aria-label="Étapes de la configuration">
      <p className="aide">
        Étape {rang + 1} sur {ETAPES.length}
      </p>
      <ol>
        {ETAPES.map((e, i) => {
          const contenu = (
            <>
              <span className="etape-numero" aria-hidden="true">
                {faites[e.id] ? "✓" : i + 1}
              </span>
              <span className="etape-nom">{e.nom}</span>
            </>
          );
          const nom = `Étape ${i + 1}, ${e.nom}${faites[e.id] ? ", faite" : ""}`;
          return (
            <li key={e.id} className={faites[e.id] ? "faite" : undefined}>
              {faites.exploitation || e.id === "exploitation" ? (
                <Link to={adresse(e.id)} aria-label={nom} aria-current={e.id === courante ? "step" : undefined}>
                  {contenu}
                </Link>
              ) : (
                <span className="etape-fermee">{contenu}</span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function Parcelles({ exploitation }: { exploitation: Etablissement }) {
  const requete = useParcellaire(exploitation, null);
  return (
    <Chargement requete={requete}>
      {(p) => {
        const actives = p.parcelles.filter((x) => !x.retiree);
        return actives.length > 0 ? (
          <>
            <Message niveau="succes">{bilan(actives)} dans votre registre.</Message>
            <p>
              Pour les nommer, corriger une surface ou importer un autre dossier, ouvrez{" "}
              <Link to="/parcelles">Parcelles</Link>.
            </p>
            <h2>Importer aussi vos cépages ?</h2>
            <p>
              C'est facultatif. Votre casier viticole les donne : ils s'afficheront avec vos parcelles et serviront à
              les filtrer.
            </p>
            <GestionCepages exploitation={exploitation} replie />
          </>
        ) : (
          <>
            <p>
              Reprenez-les de votre déclaration PAC. Sans dossier Telepac, vous pouvez{" "}
              <Link to={`/parcelles/nouvelle?exploitation=${exploitation.id}`}>les ajouter une par une</Link>.
            </p>
            {/* Une fois l'import fait, cette étape montre le bilan. */}
            <Import exploitation={exploitation} apres={() => undefined} />
          </>
        );
      }}
    </Chargement>
  );
}

function Equipe({ prestataires }: { prestataires: Etablissement[] }) {
  return (
    <>
      <p>
        Si vous traitez seul, passez cette étape. Sinon, chaque personne a son propre compte : le registre note qui a
        enregistré quoi.
      </p>
      <h2>Personnes qui utilisent ce registre</h2>
      <Chargement requete={useComptes()}>
        {(comptes) => (
          <ul className="fiches fiches-simples">
            {comptes
              .filter((c) => c.actif)
              .map((c) => (
                <li key={c.id}>
                  <div>
                    <strong className="fiche-titre">{c.nom}</strong>
                    <span>{ROLES[c.role].nom}</span>
                  </div>
                </li>
              ))}
          </ul>
        )}
      </Chargement>
      <Ajout titre="Ajouter une personne">{(fini) => <FormulaireCompte apres={fini} />}</Ajout>
      <h2>Prestataires qui traitent pour vous</h2>
      {prestataires.length > 0 ? (
        <ul className="fiches fiches-simples">
          {prestataires.map((e) => (
            <li key={e.id}>
              <strong className="fiche-titre">{e.nom}</strong>
            </li>
          ))}
        </ul>
      ) : (
        <p className="aide">ETA, CUMA ou voisin. Leur SIRET est demandé dans le registre.</p>
      )}
      <Ajout titre="Ajouter un prestataire">
        {(fini) => <FormulaireEtablissement type="prestataire" action="Ajouter le prestataire" apres={fini} />}
      </Ajout>
    </>
  );
}

/** Formulaire replié. Une fois l'ajout fait, il se referme, vide, et la liste au-dessus le montre. */
function Ajout({ titre, children }: { titre: string; children: (fini: () => void) => ReactNode }) {
  const [tour, setTour] = useState(0);
  return (
    <details className="repli" key={tour}>
      <summary>{titre}</summary>
      {children(() => setTour(tour + 1))}
    </details>
  );
}

function Fin({ faites }: { faites: Faites }) {
  const restent = ETAPES.filter((e) => !faites[e.id]);
  return (
    <Page titre={faites.parcelles ? "Votre registre est prêt" : "Il manque vos parcelles"}>
      {faites.parcelles ? (
        <p>Vous pouvez noter votre premier traitement.</p>
      ) : (
        <p>Un traitement se note sur une parcelle : ajoutez-en au moins une avant de commencer.</p>
      )}
      {faites.parcelles ? (
        <Link className="bouton bouton-principal" to="/traitements/nouveau">
          Noter un traitement
        </Link>
      ) : (
        <Link className="bouton bouton-principal" to={adresse("parcelles")}>
          Ajouter mes parcelles
        </Link>
      )}
      {restent.some((e) => e.id !== "parcelles") && (
        <>
          <h2>À faire quand vous voulez</h2>
          <ul className="points">
            {restent
              .filter((e) => e.id !== "parcelles")
              .map((e) => (
                <li key={e.id}>
                  <Link to={adresse(e.id)}>{e.titre}</Link>
                </li>
              ))}
          </ul>
        </>
      )}
      <h2>Pour aller plus loin</h2>
      <p>
        <Link to="/ift">Indiquez votre fin de vendange</Link> : elle sépare deux campagnes dans le calcul de l'IFT
        (indicateur de fréquence de traitements).
      </p>
    </Page>
  );
}

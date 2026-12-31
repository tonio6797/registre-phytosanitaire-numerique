import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import { Chargement } from "./components/Chargement";
import { Page } from "./components/Page";
import { Connexion, Initialisation } from "./features/acces";
import { FicheCompte, MonCompte, NouveauCompte } from "./features/comptes";
import { CampagneConsultee, MenuCampagne } from "./features/campagne";
import { MenuCompte, MenuTheme } from "./features/entete";
import { FicheEtablissement } from "./features/etablissements";
import { Accueil } from "./features/accueil";
import { FicheTraitement, Traitements } from "./features/interventions";
import { Demarrage } from "./features/demarrage";
import { Exports } from "./features/exports";
import { Ift, IftParcelle } from "./features/ift";
import { Cepages } from "./features/cepages";
import { ImportTelepac } from "./features/importTelepac";
import { Surfaces } from "./features/surfaces";
import { FicheGroupe, FicheParcelle, LotParcelles, Parcelles } from "./features/parcelles";
import { FicheProduit, Produits } from "./features/produits";
import { VendangePropre } from "./features/vendange";
import { dansReglages, Reglages } from "./features/reglages";
import { CorrigerTraitement, NouveauTraitement } from "./features/saisie";
import { api, lireSession, quandLaSessionExpire, type Compte } from "./lib/api";
import { oublierSession } from "./lib/deconnexion";

export function App() {
  const cache = useQueryClient();
  const session = useQuery({ queryKey: ["session"], queryFn: lireSession, staleTime: 60_000 });
  const demarrage = useQuery({
    queryKey: ["demarrage"],
    queryFn: () => api<{ a_initialiser: boolean; delai_depasse: boolean }>("GET", "/demarrage"),
    enabled: session.data === null,
    staleTime: Infinity,
  });

  useEffect(() => {
    quandLaSessionExpire(() => oublierSession(cache));
  }, [cache]);

  return (
    <Chargement requete={session}>
      {(s) =>
        s ? (
          <Application compte={s.compte} libre={s.libre} />
        ) : (
          <>
            <header className="entete">
              <span className="marque">Registre phytosanitaire</span>
              <MenuTheme />
            </header>
            <Chargement requete={demarrage}>
              {(d) => (d.a_initialiser ? <Initialisation delaiDepasse={d.delai_depasse} /> : <Connexion />)}
            </Chargement>
          </>
        )
      }
    </Chargement>
  );
}

function Application({ compte, libre }: { compte: Compte; libre: boolean }) {
  const exploitant = compte.role === "exploitant";
  const saisisseur = compte.role !== "lecteur";
  const [ouvert, setOuvert] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOuvert(false), [pathname]);
  const liens = [
    { vers: "/", nom: "Accueil" },
    { vers: "/traitements", nom: "Traitements" },
    { vers: "/produits", nom: "Produits" },
    { vers: "/parcelles", nom: "Parcelles" },
    { vers: "/ift", nom: "IFT" },
    { vers: "/export", nom: "Export" },
  ];
  const regle = dansReglages(pathname);
  return (
    <CampagneConsultee>
      <header className="entete">
        <span className="marque">
          Registre<span className="marque-suite"> phytosanitaire</span>
        </span>
        <MenuCampagne />
        <button
          className="bouton menu-bouton"
          type="button"
          aria-expanded={ouvert}
          aria-controls="menu"
          onClick={() => setOuvert(!ouvert)}
        >
          {ouvert ? "Fermer" : "Menu"}
        </button>
        <nav
          id="menu"
          className={ouvert ? "ouvert" : ""}
          aria-label="Principale"
          // Aussi pour la page où l'on est déjà.
          onClick={(e) => (e.target as Element).closest("a") && setOuvert(false)}
        >
          {liens.map((l) => (
            <NavLink key={l.vers} to={l.vers}>
              {l.nom}
            </NavLink>
          ))}
          <Link to="/reglages" className={regle ? "active" : undefined} aria-current={regle ? "page" : undefined}>
            Réglages
          </Link>
        </nav>
        <div className="entete-actions">
          <MenuTheme />
          <MenuCompte compte={compte} libre={libre} />
        </div>
      </header>
      <Routes>
        <Route path="/" element={<Accueil compte={compte} />} />
        <Route path="/traitements" element={<Traitements modifiable={saisisseur} exploitant={exploitant} />} />
        <Route path="/traitements/:id" element={<FicheTraitement modifiable={saisisseur} />} />
        {saisisseur && (
          <>
            <Route path="/traitements/nouveau" element={<NouveauTraitement compte={compte} />} />
            <Route path="/traitements/:id/corriger" element={<CorrigerTraitement compte={compte} />} />
          </>
        )}
        <Route path="/reglages" element={<Reglages compte={compte} libre={libre} />} />
        {/* Anciennes pages, réunies dans Réglages : les favoris marchent toujours. */}
        <Route path="/etablissements" element={<Navigate to="/reglages#etablissements" replace />} />
        <Route path="/mon-compte" element={<MonCompte compte={compte} libre={libre} />} />
        <Route path="/parcelles" element={<Parcelles modifiable={exploitant} />} />
        <Route path="/export" element={<Exports modifiable={saisisseur} />} />
        <Route path="/ift" element={<Ift modifiable={exploitant} />} />
        <Route path="/ift/parcelles/:id" element={<IftParcelle />} />
        <Route path="/produits" element={<Produits />} />
        <Route path="/produits/:amm" element={<FicheProduit />} />
        {exploitant && (
          <>
            <Route path="/demarrer/:etape?" element={<Demarrage />} />
            <Route path="/etablissements/nouveau" element={<FicheEtablissement key="nouveau" />} />
            <Route path="/etablissements/:id" element={<FicheEtablissement />} />
            <Route path="/ift/vendanges/:annee" element={<VendangePropre />} />
            <Route path="/parcelles/import" element={<ImportTelepac />} />
            <Route path="/parcelles/cepages" element={<Cepages />} />
            <Route path="/parcelles/nouvelle" element={<FicheParcelle key="nouvelle" />} />
            <Route path="/parcelles/selection" element={<LotParcelles />} />
            <Route path="/parcelles/surfaces" element={<Surfaces />} />
            <Route path="/parcelles/:id" element={<FicheParcelle />} />
            <Route path="/groupes/nouveau" element={<FicheGroupe key="nouveau" />} />
            <Route path="/groupes/:id" element={<FicheGroupe />} />
            <Route path="/comptes" element={<Navigate to="/reglages#comptes" replace />} />
            <Route path="/etat" element={<Navigate to="/reglages#sauvegardes" replace />} />
            <Route path="/comptes/nouveau" element={<NouveauCompte />} />
            <Route path="/comptes/:id" element={<FicheCompte />} />
          </>
        )}
        <Route
          path="*"
          element={
            <Page titre="Page introuvable">
              <p>Cette page n'existe pas, ou votre rôle n'y donne pas accès.</p>
            </Page>
          }
        />
      </Routes>
    </CampagneConsultee>
  );
}

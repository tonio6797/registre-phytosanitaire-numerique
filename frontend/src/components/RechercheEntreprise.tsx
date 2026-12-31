import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { api, type Entreprise } from "../lib/api";
import { adresse, siret } from "../lib/format";
import { useListe } from "../lib/liste";
import { useApresPause } from "../lib/pause";
import { rechercheUtile } from "../lib/recherche";
import { Message } from "./Message";

export function RechercheEntreprise({ choisir }: { choisir: (entreprise: Entreprise) => void }) {
  const id = useId();
  const [texte, setTexte] = useState("");
  const [ouvert, setOuvert] = useState(false);
  const [choisie, setChoisie] = useState<Entreprise | null>(null);
  // L'annuaire est limité à 7 demandes par seconde.
  const demande = useApresPause(texte.trim());
  const utile = rechercheUtile(texte.trim());
  const recherche = useQuery({
    queryKey: ["entreprises", demande],
    queryFn: ({ signal }) =>
      api<Entreprise[]>("GET", `/entreprises?q=${encodeURIComponent(demande)}`, undefined, signal),
    enabled: ouvert && rechercheUtile(demande),
    staleTime: 5 * 60_000,
    retry: false,
  });
  const visible = ouvert && utile;
  const attente = visible && (demande !== texte.trim() || recherche.isFetching);
  // Rien à choisir tant que la réponse ne correspond pas au texte affiché.
  const liste = visible && !attente && !recherche.isError ? (recherche.data ?? []) : [];

  function retenir(entreprise: Entreprise) {
    choisir(entreprise);
    setChoisie(entreprise);
    setTexte("");
    setOuvert(false);
    setActif(-1);
  }

  const { actif, setActif, auClavier } = useListe(id, liste, retenir, () => setOuvert(false));

  return (
    <div className="champ recherche">
      <label htmlFor={id}>Rechercher l'entreprise</label>
      <input
        id={id}
        type="text"
        role="combobox"
        value={texte}
        autoComplete="off"
        spellCheck={false}
        enterKeyHint="search"
        aria-expanded={liste.length > 0}
        aria-controls={`${id}-liste`}
        aria-autocomplete="list"
        aria-activedescendant={actif >= 0 && liste[actif] ? `${id}-${actif}` : undefined}
        aria-describedby={`${id}-aide`}
        onChange={(e) => {
          setTexte(e.target.value);
          setOuvert(true);
          setActif(-1);
          setChoisie(null);
        }}
        onKeyDown={(e) => {
          // Ce champ ne sert qu'à chercher : Entrée n'enregistre jamais.
          if (e.key === "Enter") e.preventDefault();
          auClavier(e);
        }}
      />
      <p id={`${id}-aide`} className="aide">
        Nom, commune ou SIRET. Ce que vous tapez ici est envoyé à l'annuaire public de l'État.
      </p>
      <p className="etat-recherche" role="status">
        {attente
          ? "Recherche…"
          : visible && recherche.isSuccess && liste.length === 0
            ? "Aucun résultat. Remplissez les champs ci-dessous."
            : ""}
      </p>
      {visible && recherche.isError && !attente && (
        <Message niveau="avertissement">{recherche.error.message}</Message>
      )}
      <ul id={`${id}-liste`} role="listbox" aria-label="Entreprises trouvées" hidden={!liste.length}>
        {liste.map((e, rang) => (
          <li
            key={e.siret}
            id={`${id}-${rang}`}
            role="option"
            aria-selected={rang === actif}
            onClick={() => retenir(e)}
          >
            <strong>{e.nom || "Nom non diffusé"}</strong>
            {e.enseigne && e.enseigne !== e.nom && <span>{e.enseigne}</span>}
            <span>{adresse(e) || "Adresse non diffusée"}</span>
            <span className="mono">{siret(e.siret)}</span>
            {!e.ouvert && <span className="erreur-champ">Établissement fermé</span>}
          </li>
        ))}
      </ul>
      {choisie && (
        <Message niveau={choisie.ouvert ? "succes" : "avertissement"}>
          {choisie.ouvert
            ? "Les champs sont remplis. Vérifiez-les avant d'enregistrer."
            : "Cet établissement est fermé selon l'annuaire. Vérifiez son SIRET."}
          {!choisie.nom && " Son nom n'est pas public : indiquez-le vous-même."}
        </Message>
      )}
    </div>
  );
}

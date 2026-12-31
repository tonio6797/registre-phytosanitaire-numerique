import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { api, type Commune } from "../lib/api";
import { useListe } from "../lib/liste";
import { useApresPause } from "../lib/pause";
import { useErreur } from "./Formulaire";

/** Code INSEE, avec propositions par code, nom ou code postal. La liste vient de l'instance. */
export function ChampCommune({ nom, valeur }: { nom: string; valeur?: string | null }) {
  const id = useId();
  const erreur = useErreur(nom);
  const [texte, setTexte] = useState(valeur ?? "");
  const [ouvert, setOuvert] = useState(false);
  const tape = texte.trim();
  const demande = useApresPause(tape, 150);
  const recherche = useQuery({
    queryKey: ["communes", demande],
    queryFn: ({ signal }) =>
      api<Commune[]>("GET", `/communes?q=${encodeURIComponent(demande)}`, undefined, signal),
    enabled: demande.length > 1,
    staleTime: Infinity,
    retry: false,
  });
  // Rien à choisir tant que la réponse ne correspond pas au texte affiché.
  const reponse = demande === tape && tape.length > 1 ? recherche.data : undefined;
  const reconnue = reponse?.find((c) => c.insee === tape.toUpperCase());
  const liste = ouvert && reponse ? reponse : [];

  function retenir(commune: Commune) {
    setTexte(commune.insee);
    setOuvert(false);
    setActif(-1);
  }
  const { actif, setActif, auClavier } = useListe(id, liste, retenir, () => setOuvert(false));

  let etat = "";
  // Un même nombre peut être le code INSEE d'une commune et le code postal d'une autre.
  const ambigu = ouvert && reponse?.some((c) => c !== reconnue && c.codes_postaux.includes(tape));
  if (reconnue && ambigu)
    etat = `C'est le code INSEE de ${reconnue.nom}, mais aussi un code postal. Choisissez la commune.`;
  else if (reconnue) etat = `Commune : ${reconnue.nom}.`;
  else if (reponse?.length === 0) etat = "Aucune commune actuelle ne correspond. Vérifiez votre saisie.";
  else if (reponse && /^\d{5}$/.test(tape)) etat = "C'est un code postal. Choisissez la commune.";

  return (
    <div className="champ recherche">
      <label htmlFor={id}>Commune (facultatif)</label>
      <input
        id={id}
        name={nom}
        type="text"
        role="combobox"
        value={texte}
        autoComplete="off"
        spellCheck={false}
        aria-expanded={liste.length > 0}
        aria-controls={`${id}-liste`}
        aria-autocomplete="list"
        aria-activedescendant={actif >= 0 && liste[actif] ? `${id}-${actif}` : undefined}
        aria-invalid={erreur !== null}
        aria-describedby={`${id}-aide ${id}-etat${erreur ? ` ${id}-erreur` : ""}`}
        onChange={(e) => {
          setTexte(e.target.value);
          setOuvert(true);
          setActif(-1);
        }}
        onKeyDown={auClavier}
      />
      <p id={`${id}-aide`} className="aide">
        Tapez le code INSEE, le nom ou le code postal, puis choisissez.
      </p>
      <p id={`${id}-etat`} className="etat-recherche" role="status">
        {etat}
      </p>
      {erreur && (
        <p id={`${id}-erreur`} className="erreur-champ" role="alert">
          <span aria-hidden="true">×</span> {erreur}
        </p>
      )}
      <ul id={`${id}-liste`} role="listbox" aria-label="Communes proposées" hidden={!liste.length}>
        {liste.map((c, rang) => (
          <li
            key={c.insee}
            id={`${id}-${rang}`}
            role="option"
            aria-selected={rang === actif}
            onClick={() => retenir(c)}
          >
            <strong>{c.nom}</strong>
            <span>
              Code INSEE {c.insee}
              {c.codes_postaux.length > 0 && `, code postal ${c.codes_postaux.slice(0, 3).join(", ")}`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

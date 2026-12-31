import { useState, type KeyboardEvent } from "react";

/** Flèches, Entrée et Échap dans un champ qui propose une liste. */
export function useListe<T>(id: string, liste: T[], retenir: (choix: T) => void, fermer: () => void) {
  const [actif, setActif] = useState(-1);
  function auClavier(e: KeyboardEvent) {
    const choix = liste[actif];
    if (e.key === "Enter" && choix) {
      // Entrée choisit une proposition, elle n'envoie pas le formulaire.
      e.preventDefault();
      retenir(choix);
    } else if (e.key === "Escape") {
      fermer();
      setActif(-1);
    } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && liste.length > 0) {
      e.preventDefault();
      const pas = e.key === "ArrowDown" ? 1 : -1;
      const suivant = actif < 0 && pas < 0 ? liste.length - 1 : actif + pas;
      const borne = (suivant + liste.length) % liste.length;
      setActif(borne);
      document.getElementById(`${id}-${borne}`)?.scrollIntoView({ block: "nearest" });
    }
  }
  return { actif, setActif, auClavier };
}

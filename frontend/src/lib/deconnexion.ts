import type { QueryClient } from "@tanstack/react-query";

/** Revient à la connexion et oublie les données lues par la personne précédente. */
export function oublierSession(cache: QueryClient) {
  // Une réponse « session expirée » peut arriver après la déconnexion. Tout est déjà oublié :
  // recommencer effacerait ce que l'écran de connexion est en train de lire.
  if (cache.getQueryData(["session"]) === null) return;
  cache.setQueryData(["session"], null);
  cache.removeQueries({ predicate: (q) => q.queryKey[0] !== "session" });
}

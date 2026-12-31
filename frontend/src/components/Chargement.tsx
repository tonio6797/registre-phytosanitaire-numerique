import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Message } from "./Message";

interface Props<T> {
  requete: UseQueryResult<T>;
  children: (donnees: T) => ReactNode;
}

export function Chargement<T>({ requete, children }: Props<T>) {
  if (requete.data !== undefined) return children(requete.data);
  if (requete.isError) {
    return (
      <>
        <Message niveau="erreur">{requete.error.message}</Message>
        <button className="bouton" type="button" onClick={() => void requete.refetch()}>
          Réessayer
        </button>
      </>
    );
  }
  return <p role="status">Chargement…</p>;
}

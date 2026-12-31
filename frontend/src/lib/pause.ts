import { useEffect, useState } from "react";

/** Laisse finir la frappe avant de suivre la valeur. */
export function useApresPause(valeur: string, delai = 300): string {
  const [stable, setStable] = useState(valeur);
  useEffect(() => {
    const minuterie = setTimeout(() => setStable(valeur), delai);
    return () => clearTimeout(minuterie);
  }, [valeur, delai]);
  return stable;
}

import { ErreurApi } from "./api";

export function enBase64(fichier: File): Promise<string> {
  return new Promise((ok, echec) => {
    const lecteur = new FileReader();
    lecteur.onload = () => ok(String(lecteur.result).split(",")[1] ?? "");
    lecteur.onerror = () => echec(new ErreurApi("Ce fichier ne peut pas être lu.", 0));
    lecteur.readAsDataURL(fichier);
  });
}

import type { ReactNode } from "react";

const NIVEAUX = {
  information: { mot: "À savoir", icone: "i" },
  avertissement: { mot: "Attention", icone: "!" },
  erreur: { mot: "Erreur", icone: "×" },
  succes: { mot: "C'est fait", icone: "✓" },
};

interface Props {
  niveau: keyof typeof NIVEAUX;
  children: ReactNode;
}

export function Message({ niveau, children }: Props) {
  const { mot, icone } = NIVEAUX[niveau];
  return (
    <div className={`message message-${niveau}`} role={niveau === "erreur" ? "alert" : "status"}>
      <span className="message-icone" aria-hidden="true">
        {icone}
      </span>
      <div>
        <strong>{mot}.</strong> {children}
      </div>
    </div>
  );
}

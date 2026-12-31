import { Component, lazy, Suspense, type ReactNode } from "react";
import type { CarteProps } from "./Carte";
import { Message } from "./Message";

// La carte pèse plus que tout le reste : elle n'est chargée que par les écrans qui l'utilisent.
const Carte = lazy(() => import("./Carte"));

/** Une carte en panne ne doit jamais emporter la page. */
class Secours extends Component<{ children: ReactNode }, { panne: boolean }> {
  state = { panne: false };
  static getDerivedStateFromError() {
    return { panne: true };
  }
  render() {
    if (!this.state.panne) return this.props.children;
    return <Message niveau="information">La carte n'a pas pu se charger. La liste permet de tout faire.</Message>;
  }
}

export function CarteDifferee(props: CarteProps) {
  return (
    <Secours>
      <Suspense fallback={<div className="carte-cadre carte-attente">Chargement de la carte…</div>}>
        <Carte {...props} />
      </Suspense>
    </Secours>
  );
}

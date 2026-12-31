"""Limitation des tentatives de connexion, en mémoire : l'instance n'a qu'un processus."""

import threading
import time
from collections.abc import Callable

FENETRE = 15 * 60
MAX_PAR_ADRESSE = 5
MAX_PAR_COMPTE = 30


class LimiteTentatives:
    def __init__(self, horloge: Callable[[], float] = time.monotonic):
        self._horloge = horloge
        self._echecs: dict[tuple[str, ...], list[float]] = {}
        self._verrou = threading.Lock()

    def _recents(self, cle: tuple[str, ...]) -> list[float]:
        limite = self._horloge() - FENETRE
        return [t for t in self._echecs.get(cle, []) if t > limite]

    def bloque(self, adresse: str, identifiant: str) -> bool:
        with self._verrou:
            return (
                len(self._recents((adresse, identifiant))) >= MAX_PAR_ADRESSE
                or len(self._recents((identifiant,))) >= MAX_PAR_COMPTE
            )

    def echec(self, adresse: str, identifiant: str) -> None:
        with self._verrou:
            if len(self._echecs) > 10_000:
                self._echecs = {c: r for c in self._echecs if (r := self._recents(c))}
            for cle in ((adresse, identifiant), (identifiant,)):
                self._echecs[cle] = [*self._recents(cle), self._horloge()]

    def succes(self, adresse: str, identifiant: str) -> None:
        with self._verrou:
            self._echecs.pop((adresse, identifiant), None)

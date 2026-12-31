"""Erreurs affichables telles quelles à l'utilisateur."""


class ErreurMetier(Exception):
    def __init__(self, message: str, champ: str | None = None, statut: int = 422):
        super().__init__(message)
        self.message = message
        self.champ = champ
        self.statut = statut


class Introuvable(ErreurMetier):
    def __init__(self, message: str):
        super().__init__(message, statut=404)

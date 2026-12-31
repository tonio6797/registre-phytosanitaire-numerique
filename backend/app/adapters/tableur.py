"""Texte libre écrit dans un CSV."""


def cellule_csv(valeur: str) -> str:
    """Un tableur exécuterait ce texte comme une formule."""
    return f"'{valeur}" if valeur.startswith(("=", "+", "-", "@", "\t", "\r")) else valeur

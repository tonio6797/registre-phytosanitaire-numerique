import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.erreurs import ErreurMetier

LONGUEUR_MIN, LONGUEUR_MAX = 12, 200

# Argon2id, réglage recommandé par l'OWASP : 46 Mio, une passe.
_hacheur = PasswordHasher(time_cost=1, memory_cost=47104, parallelism=1)
# Borne la mémoire sur une petite machine : deux calculs à la fois au plus.
_places = threading.BoundedSemaphore(2)
_LEURRE = _hacheur.hash("compte inexistant")


def hacher(mot_de_passe: str, champ: str = "mot_de_passe") -> str:
    if len(mot_de_passe) < LONGUEUR_MIN:
        raise ErreurMetier(
            f"Le mot de passe compte au moins {LONGUEUR_MIN} caractères. "
            "Une phrase facile à retenir convient bien.",
            champ,
        )
    if len(mot_de_passe) > LONGUEUR_MAX:
        raise ErreurMetier(f"Le mot de passe dépasse {LONGUEUR_MAX} caractères.", champ)
    with _places:
        return _hacheur.hash(mot_de_passe)


def verifier(empreinte: str | None, mot_de_passe: str) -> bool:
    """Sans empreinte, fait le même travail : le délai ne révèle pas si le compte existe."""
    if len(mot_de_passe) > LONGUEUR_MAX:
        return False
    with _places:
        try:
            _hacheur.verify(empreinte or _LEURRE, mot_de_passe)
        except VerifyMismatchError, InvalidHashError:
            return False
    return empreinte is not None

from enum import StrEnum


class Role(StrEnum):
    EXPLOITANT = "exploitant"
    OPERATEUR = "operateur"
    LECTEUR = "lecteur"


class TypeEtablissement(StrEnum):
    EXPLOITATION = "exploitation"
    PRESTATAIRE = "prestataire"

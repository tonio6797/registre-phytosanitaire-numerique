"""Une intervention telle que l'écran la saisit. Les nombres sont du texte, tels que tapés."""

from dataclasses import dataclass, field


@dataclass
class ParcelleTraitee:
    id: int
    # Vide : toute la parcelle.
    surface: str = ""
    # « a » ou « % ». « ha » : brouillon ou page ouverte avant le passage aux ares.
    unite: str = "ha"


@dataclass
class ProduitApplique:
    nom: str
    amm: str | None = None
    dose: str = ""
    unite: str = ""
    cible: str | None = None
    mode: str | None = None
    # Numéro d'une ligne déjà enregistrée. Vide pour un produit ajouté.
    ligne: int | None = None


@dataclass
class RentreeAnticipee:
    """Mentions de l'article 3 de l'arrêté du 4 mai 2017 modifié."""

    delai: str = ""
    moment: str = ""
    lieu: str = ""
    motif: str = ""
    mesures: str = ""


@dataclass
class Saisie:
    date: str
    parcelles: list[ParcelleTraitee] = field(default_factory=list)
    produits: list[ProduitApplique] = field(default_factory=list)
    heure_debut: str | None = None
    heure_fin: str | None = None
    prestataire_id: int | None = None
    stade: str | None = None
    # Litres de bouillie par hectare, communs à toute la cuve.
    volume: str = ""
    rentree: RentreeAnticipee | None = None
    commentaire: str = ""

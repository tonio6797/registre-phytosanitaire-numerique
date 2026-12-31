from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class HorodatageUTC(TypeDecorator[datetime]):
    """SQLite perd le fuseau : on stocke en UTC et on le remet à la lecture."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Horodatage sans fuseau")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=UTC)


class DecimalTexte(TypeDecorator[Decimal]):
    """SQLite n'a pas de nombre décimal exact : on stocke l'écriture, sans zéro inutile."""

    impl = String(30)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, Decimal):
            raise TypeError("Un nombre décimal est attendu")
        texte = format(value, "f")
        return texte.rstrip("0").rstrip(".") if "." in texte else texte

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


def maintenant() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Compte(Base):
    """Jamais supprimé : il pourra être l'auteur de traitements. On le désactive."""

    __tablename__ = "compte"
    __table_args__ = (
        CheckConstraint("role IN ('exploitant', 'operateur', 'lecteur')", name="role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    identifiant: Mapped[str] = mapped_column(String(60), unique=True)
    nom: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20))
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255))
    actif: Mapped[bool] = mapped_column(default=True)
    cree_le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)


class SessionCompte(Base):
    __tablename__ = "session_compte"

    jeton_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("compte.id"), index=True)
    csrf: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(HorodatageUTC)

    compte: Mapped[Compte] = relationship(lazy="joined")


class Etablissement(Base):
    __tablename__ = "etablissement"
    __table_args__ = (
        CheckConstraint("type IN ('exploitation', 'prestataire')", name="type"),
        CheckConstraint("length(siret) = 14", name="siret"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    siret: Mapped[str] = mapped_column(String(14), unique=True)
    nom: Mapped[str] = mapped_column(String(160))
    type: Mapped[str] = mapped_column(String(20))
    pacage: Mapped[str | None] = mapped_column(String(9))
    forme_juridique: Mapped[str | None] = mapped_column(String(120))
    capital: Mapped[str | None] = mapped_column(String(60))
    adresse: Mapped[str | None] = mapped_column(String(200))
    code_postal: Mapped[str | None] = mapped_column(String(5))
    commune: Mapped[str | None] = mapped_column(String(120))
    siege: Mapped[str | None] = mapped_column(String(300))
    numero_tva: Mapped[str | None] = mapped_column(String(13))
    code_naf: Mapped[str | None] = mapped_column(String(6))
    ville_rcs: Mapped[str | None] = mapped_column(String(120))
    telephone: Mapped[str | None] = mapped_column(String(30))
    courriel: Mapped[str | None] = mapped_column(String(254))
    actif: Mapped[bool] = mapped_column(default=True)
    cree_le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)
    # Ligne vidée et masquée, mais gardée : SQLite redonnerait son numéro à l'établissement suivant,
    # et une saisie restée dans un navigateur désignerait alors une autre entreprise (ADM-8).
    supprime_le: Mapped[datetime | None] = mapped_column(HorodatageUTC)

    @property
    def siren(self) -> str:
        return self.siret[:9]


class ExecutionTache(Base):
    """Résultat des tâches de fond, affiché sur la page d'état."""

    __tablename__ = "execution_tache"

    id: Mapped[int] = mapped_column(primary_key=True)
    tache: Mapped[str] = mapped_column(String(60), index=True)
    terminee_le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)
    reussie: Mapped[bool]
    message: Mapped[str] = mapped_column(String(500), default="")


class ImportLot(Base):
    """Un fichier officiel chargé. Le plus récent d'une source décrit les données en place."""

    __tablename__ = "import_lot"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20), index=True)
    campagne: Mapped[str | None] = mapped_column(String(4))
    empreinte: Mapped[str] = mapped_column(String(64))
    # Version du code de lecture.
    analyse: Mapped[int]
    publie_le: Mapped[date | None]
    importe_le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)
    # Dernière fois où le fichier officiel était encore celui-ci.
    verifie_le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)
    lignes: Mapped[int]
    ignorees: Mapped[int]


class CommuneOfficielle(Base):
    """Dernière liste officielle des communes (PAR-12). Une commune disparue y garde son nom."""

    __tablename__ = "commune"

    insee: Mapped[str] = mapped_column(String(5), primary_key=True)
    nom: Mapped[str] = mapped_column(String(200))
    # Séparés par une espace.
    codes_postaux: Mapped[str] = mapped_column(String(500))
    # Nom sans accent ni ponctuation, « st » écrit « saint » : la recherche se fait en base.
    recherche: Mapped[str] = mapped_column(String(250), server_default="")
    actuelle: Mapped[bool]


class Produit(Base):
    """Copie locale du catalogue E-Phy, remplacée à chaque import.

    Un traitement copie ce dont il a besoin : il ne référence jamais cette table.
    """

    __tablename__ = "produit"

    amm: Mapped[str] = mapped_column(String(7), primary_key=True)
    nom: Mapped[str] = mapped_column(String(200))
    autres_noms: Mapped[str | None] = mapped_column(String(500))
    type: Mapped[str] = mapped_column(String(20))
    titulaire: Mapped[str | None] = mapped_column(String(200))
    fonctions: Mapped[str | None] = mapped_column(String(300))
    substances: Mapped[str | None] = mapped_column(String(1000))
    amateur: Mapped[bool]
    autorise: Mapped[bool]
    retire_le: Mapped[date | None]
    # Produit français dont un permis de commerce parallèle reprend les usages.
    amm_reference: Mapped[str | None] = mapped_column(String(7))
    # « autorise », « retire », ou rien si le produit n'a jamais eu d'usage sur vigne.
    usage_vigne: Mapped[str | None] = mapped_column(String(10))
    fin_utilisation: Mapped[date | None]
    # Mentions de danger, « H317 H410 ». Vide : aucune. NULL : pas encore chargées.
    mentions: Mapped[str | None] = mapped_column(String(300))
    # Noms et AMM sans accent ni majuscule.
    recherche: Mapped[str] = mapped_column(String(800))


class Usage(Base):
    __tablename__ = "usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    amm: Mapped[str] = mapped_column(ForeignKey("produit.amm"), index=True)
    libelle: Mapped[str] = mapped_column(String(200))
    mode: Mapped[str | None] = mapped_column(String(100))
    cible: Mapped[str | None] = mapped_column(String(100))
    etat: Mapped[str] = mapped_column(String(40))
    dose: Mapped[Decimal | None] = mapped_column(DecimalTexte)
    unite: Mapped[str | None] = mapped_column(String(40))
    stade_min: Mapped[str | None] = mapped_column(String(10))
    stade_max: Mapped[str | None] = mapped_column(String(10))
    delai_recolte_jours: Mapped[int | None]
    delai_recolte_stade: Mapped[str | None] = mapped_column(String(10))
    applications_max: Mapped[int | None]
    intervalle_jours: Mapped[int | None]
    fin_utilisation: Mapped[date | None]
    condition: Mapped[str | None] = mapped_column(String(2000))
    # Zones non traitées, en mètres.
    znt_aquatique: Mapped[int | None]
    znt_arthropodes: Mapped[int | None]
    znt_plantes: Mapped[int | None]


class ConditionEmploi(Base):
    """Délai de rentrée, riverains et milieux : phrases de l'autorisation, telles quelles."""

    __tablename__ = "condition_emploi"

    id: Mapped[int] = mapped_column(primary_key=True)
    amm: Mapped[str] = mapped_column(ForeignKey("produit.amm"), index=True)
    categorie: Mapped[str] = mapped_column(String(60))
    texte: Mapped[str] = mapped_column(String(8000))


class DoseReference(Base):
    __tablename__ = "dose_reference"
    __table_args__ = (Index("ix_dose_reference_campagne_amm", "campagne", "amm"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    campagne: Mapped[str] = mapped_column(String(4))
    amm: Mapped[str] = mapped_column(String(7))
    # TC : traitement de la culture. TS : traitement des semences et plants.
    type_dose: Mapped[str] = mapped_column(String(2))
    # Sans cible, c'est la dose à la culture.
    cible_id: Mapped[str | None] = mapped_column(String(10))
    cible: Mapped[str | None] = mapped_column(String(100))
    dose: Mapped[Decimal | None] = mapped_column(DecimalTexte)
    unite: Mapped[str | None] = mapped_column(String(20))
    segment: Mapped[str] = mapped_column(String(20))
    biocontrole: Mapped[bool]


class Parcelle(Base):
    """Identité stable d'une parcelle. Ce qui change d'une année à l'autre est à part (PAR-7)."""

    __tablename__ = "parcelle"

    id: Mapped[int] = mapped_column(primary_key=True)
    etablissement_id: Mapped[int] = mapped_column(ForeignKey("etablissement.id"), index=True)
    # Nom d'usage. Sans nom, on affiche les numéros d'îlot et de parcelle.
    nom: Mapped[str | None] = mapped_column(String(80))
    # Masquée partout, mais gardée : SQLite redonnerait son numéro à la parcelle suivante, et un
    # brouillon désignerait alors une autre parcelle (PAR-13).
    supprimee_le: Mapped[datetime | None] = mapped_column(HorodatageUTC)

    versions: Mapped[list[ParcelleCampagne]] = relationship(
        back_populates="parcelle", order_by="ParcelleCampagne.campagne"
    )


class ProduitFavori(Base):
    """« Mes produits » d'un compte (PRO-8).

    Sans clé étrangère vers `produit`, remplacé à chaque import. Le nom est copié : un produit
    disparu du catalogue reste reconnaissable.
    """

    __tablename__ = "produit_favori"

    compte_id: Mapped[int] = mapped_column(ForeignKey("compte.id"), primary_key=True)
    amm: Mapped[str] = mapped_column(String(7), primary_key=True)
    nom: Mapped[str] = mapped_column(String(200))


class ParcelleCampagne(Base):
    """Une parcelle telle que décrite pour une campagne. Vaut jusqu'à la description suivante."""

    __tablename__ = "parcelle_campagne"
    __table_args__ = (UniqueConstraint("parcelle_id", "campagne"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parcelle_id: Mapped[int] = mapped_column(ForeignKey("parcelle.id"))
    campagne: Mapped[str] = mapped_column(String(4))
    # Plus exploitée à partir de cette campagne. Un retour s'écrit dans une version ultérieure.
    retiree: Mapped[bool] = mapped_column(default=False)
    # Vides pour une parcelle hors RPG. Sans zéro de tête, comme dans Telepac.
    ilot: Mapped[str | None] = mapped_column(String(4))
    numero: Mapped[str | None] = mapped_column(String(3))
    insee: Mapped[str | None] = mapped_column(String(5))
    code_culture: Mapped[str | None] = mapped_column(String(3))
    precision: Mapped[str | None] = mapped_column(String(3))
    bio: Mapped[bool]
    # Corrections faites à la main sur une parcelle déclarée. Vides : la déclaration vaut.
    precision_saisie: Mapped[str | None] = mapped_column(String(3))
    bio_saisi: Mapped[bool | None]
    # Code Telepac, tel quel : « AB », par exemple.
    type_bio: Mapped[str | None] = mapped_column(String(20))
    # Mètres carrés entiers. La surface saisie l'emporte sur celle du contour.
    surface_contour_m2: Mapped[int | None]
    surface_saisie_m2: Mapped[int | None]
    surface_admissible_ares: Mapped[int | None]
    # Polygones en degrés WGS84 : anneau extérieur, puis trous.
    contour: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    longitude: Mapped[float | None]
    latitude: Mapped[float | None]

    parcelle: Mapped[Parcelle] = relationship(back_populates="versions")

    @property
    def precision_retenue(self) -> str | None:
        return self.precision_saisie or self.precision

    @property
    def bio_retenu(self) -> bool:
        return self.bio if self.bio_saisi is None else self.bio_saisi

    @property
    def surface_m2(self) -> int | None:
        if self.surface_saisie_m2 is not None:
            return self.surface_saisie_m2
        if self.surface_contour_m2 is not None:
            return self.surface_contour_m2
        ares = self.surface_admissible_ares
        return None if ares is None else ares * 100


class Groupe(Base):
    """Cépage, secteur ou autre : une parcelle peut être dans plusieurs groupes (PAR-9)."""

    __tablename__ = "groupe"
    __table_args__ = (UniqueConstraint("etablissement_id", "nom"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    etablissement_id: Mapped[int] = mapped_column(ForeignKey("etablissement.id"))
    nom: Mapped[str] = mapped_column(String(60))

    parcelles: Mapped[list[Parcelle]] = relationship(secondary="groupe_parcelle")


class GroupeParcelle(Base):
    __tablename__ = "groupe_parcelle"

    groupe_id: Mapped[int] = mapped_column(ForeignKey("groupe.id"), primary_key=True)
    parcelle_id: Mapped[int] = mapped_column(ForeignKey("parcelle.id"), primary_key=True)


class Plantation(Base):
    """Une ligne du casier viticole (PAR-14), par parcelle cadastrale.

    Remplacée à chaque import. L'exploitant la rattache à une parcelle : le casier ne connaît ni
    îlot, ni contour.
    """

    __tablename__ = "plantation"

    id: Mapped[int] = mapped_column(primary_key=True)
    etablissement_id: Mapped[int] = mapped_column(ForeignKey("etablissement.id"), index=True)
    parcelle_id: Mapped[int | None] = mapped_column(ForeignKey("parcelle.id"))
    commune: Mapped[str | None] = mapped_column(String(100))
    # Lu dans la référence cadastrale. Vide : le plan cadastral ne peut pas être consulté.
    insee: Mapped[str | None] = mapped_column(String(5))
    section: Mapped[str | None] = mapped_column(String(100))
    numero: Mapped[str | None] = mapped_column(String(100))
    lieu_dit: Mapped[str | None] = mapped_column(String(100))
    cepage: Mapped[str] = mapped_column(String(100))
    surface_m2: Mapped[int | None]
    annee: Mapped[str | None] = mapped_column(String(100))
    # Numéro de la plantation sur la parcelle cadastrale.
    ordre: Mapped[str | None] = mapped_column(String(100))


class ImportParcellaire(Base):
    """Trace d'un import. Le fichier, qui contient d'autres données, n'est pas gardé."""

    __tablename__ = "import_parcellaire"

    id: Mapped[int] = mapped_column(primary_key=True)
    etablissement_id: Mapped[int] = mapped_column(ForeignKey("etablissement.id"))
    campagne: Mapped[str] = mapped_column(String(4))
    empreinte: Mapped[str] = mapped_column(String(64))
    version_format: Mapped[str] = mapped_column(String(80))
    importe_le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)
    parcelles: Mapped[int]


class Intervention(Base):
    """Un passage : une date, des parcelles, une cuve. Jamais supprimée (INT-8).

    SIRET et noms sont copiés : l'enregistrement se suffit à lui-même. Les liens vers
    l'exploitation et le prestataire ne servent qu'à retrouver et à corriger.
    """

    __tablename__ = "intervention"
    __table_args__ = (
        CheckConstraint("statut IN ('enregistre', 'annule')", name="statut"),
        Index("ix_intervention_etablissement_id_jour", "etablissement_id", "jour"),
        Index(
            "uq_intervention_etablissement_id_campagne_numero",
            "etablissement_id",
            "campagne",
            "numero",
            unique=True,
        ),
    )

    # `idIntervention` de l'export.
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    etablissement_id: Mapped[int] = mapped_column(ForeignKey("etablissement.id"))
    statut: Mapped[str] = mapped_column(String(10), default="enregistre")
    # Le numéro repart à 1 à chaque campagne, dans l'ordre d'enregistrement (INT-13). La campagne
    # est celle connue ce jour-là : noter la vendange plus tard ne renumérote rien.
    campagne: Mapped[int] = mapped_column(server_default="0")
    numero: Mapped[int] = mapped_column(server_default="0")
    # Numéro de la dernière révision.
    version: Mapped[int]
    # Date et heures locales, à Paris.
    jour: Mapped[date]
    heure_debut: Mapped[str | None] = mapped_column(String(5))
    heure_fin: Mapped[str | None] = mapped_column(String(5))
    exploitation_siret: Mapped[str] = mapped_column(String(14))
    exploitation_nom: Mapped[str] = mapped_column(String(160))
    pacage: Mapped[str | None] = mapped_column(String(9))
    # Vides si l'exploitation a traité elle-même.
    prestataire_id: Mapped[int | None] = mapped_column(ForeignKey("etablissement.id"))
    prestataire_siret: Mapped[str | None] = mapped_column(String(14))
    prestataire_nom: Mapped[str | None] = mapped_column(String(160))
    # « 65 », ou « Stade 6 » si seule l'étape est connue.
    stade: Mapped[str | None] = mapped_column(String(10))
    # Litres de bouillie par hectare.
    volume: Mapped[Decimal | None] = mapped_column(DecimalTexte)
    # Délai, moment, lieu, motif et mesures. Vide sans rentrée anticipée (INT-7).
    rentree: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    commentaire: Mapped[str | None] = mapped_column(String(2000))
    cree_le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)

    traitements: Mapped[list[Traitement]] = relationship(
        back_populates="intervention", order_by="Traitement.ordre"
    )
    revisions: Mapped[list[Revision]] = relationship(order_by="Revision.numero")


class Traitement(Base):
    """Un produit sur une parcelle (INT-2). Tout ce qu'exige l'export y est copié."""

    __tablename__ = "traitement"
    __table_args__ = (
        CheckConstraint("statut IN ('enregistre', 'annule')", name="statut"),
        Index("ix_traitement_parcelle_id_amm", "parcelle_id", "amm"),
    )

    # `idTraitement` de l'export.
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    intervention_id: Mapped[str] = mapped_column(ForeignKey("intervention.id"), index=True)
    statut: Mapped[str] = mapped_column(String(10), default="enregistre")
    ordre: Mapped[int]
    # Même numéro pour un produit sur toutes ses parcelles.
    ligne: Mapped[int]
    produit: Mapped[str] = mapped_column(String(200))
    amm: Mapped[str | None] = mapped_column(String(7))
    dose: Mapped[Decimal] = mapped_column(DecimalTexte)
    unite: Mapped[str] = mapped_column(String(40))
    cible: Mapped[str | None] = mapped_column(String(100))
    mode: Mapped[str | None] = mapped_column(String(100))
    parcelle_id: Mapped[int] = mapped_column(ForeignKey("parcelle.id"))
    parcelle: Mapped[str] = mapped_column(String(80))
    ilot: Mapped[str | None] = mapped_column(String(4))
    numero: Mapped[str | None] = mapped_column(String(3))
    insee: Mapped[str | None] = mapped_column(String(5))
    longitude: Mapped[float | None]
    latitude: Mapped[float | None]
    # Destination de la récolte, code Telepac.
    precision: Mapped[str | None] = mapped_column(String(3))
    bio: Mapped[bool]
    surface_parcelle_m2: Mapped[int | None]
    surface_traitee_m2: Mapped[int]

    intervention: Mapped[Intervention] = relationship(back_populates="traitements")


class FinVendange(Base):
    """Dernier jour de vendange : il sépare deux campagnes (IFT-1). Modifiable, sans effet sur le
    registre."""

    __tablename__ = "fin_vendange"

    etablissement_id: Mapped[int] = mapped_column(ForeignKey("etablissement.id"), primary_key=True)
    annee: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    jour: Mapped[date]


class FinVendangeParcelle(Base):
    """Dernier jour de vendange d'une parcelle, s'il n'est pas celui de l'exploitation (IFT-1)."""

    __tablename__ = "fin_vendange_parcelle"

    parcelle_id: Mapped[int] = mapped_column(ForeignKey("parcelle.id"), primary_key=True)
    annee: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    jour: Mapped[date]


class Revision(Base):
    """État complet d'une intervention après chaque enregistrement. Ne change plus jamais."""

    __tablename__ = "revision"
    __table_args__ = (UniqueConstraint("intervention_id", "numero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    intervention_id: Mapped[str] = mapped_column(ForeignKey("intervention.id"))
    numero: Mapped[int]
    action: Mapped[str] = mapped_column(String(12))
    etat: Mapped[dict] = mapped_column(JSON)
    compte_id: Mapped[int] = mapped_column(ForeignKey("compte.id"))
    auteur: Mapped[str] = mapped_column(String(120))
    motif: Mapped[str | None] = mapped_column(String(500))
    le: Mapped[datetime] = mapped_column(HorodatageUTC, default=maintenant)
    # Clé de l'envoi et empreinte de son contenu : renvoyer après une coupure ne double rien.
    cle: Mapped[str] = mapped_column(String(36), unique=True)
    empreinte: Mapped[str] = mapped_column(String(64))


class Brouillon(Base):
    """Saisie mise de côté, telle que l'écran l'a laissée. Ce n'est pas encore le registre."""

    __tablename__ = "brouillon"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    etablissement_id: Mapped[int] = mapped_column(ForeignKey("etablissement.id"), index=True)
    compte_id: Mapped[int] = mapped_column(ForeignKey("compte.id"))
    saisie: Mapped[dict] = mapped_column(JSON)
    modifie_le: Mapped[datetime] = mapped_column(
        HorodatageUTC, default=maintenant, onupdate=maintenant
    )

    compte: Mapped[Compte] = relationship(lazy="joined")

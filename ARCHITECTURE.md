# Architecture

Choix techniques du registre phytosanitaire auto-hébergé. Le besoin est décrit dans [Product Requirements.md](Product%20Requirements.md).

**État** : le socle M0 (comptes, établissements, sauvegardes, conteneur), les référentiels M1 (E-Phy, doses IFT, cultures, stades) et le parcellaire M2 (Telepac, carte, groupes) sont implémentés. Le reste décrit la cible. Les adresses et formats externes ont été vérifiés le 23 décembre 2026, sauf mention contraire.

## 1. Principes

1. **Le registre d'abord.** Une panne de référentiel, de carte ou d'IFT n'empêche jamais d'enregistrer ni d'exporter.
2. **Une ligne enregistrée se suffit à elle-même.** Nom du produit, AMM, SIRET et localisation sont copiés dans le traitement. Un changement de référentiel ne réécrit pas le passé.
3. **Rien d'enregistré ne disparaît.** Une correction crée une révision, une annulation change un statut.
4. **Un seul conteneur, un seul fichier de données.** L'exploitant n'administre pas de serveur.
5. **Le format DGAL vit en bordure.** Le modèle interne ne dépend pas des intitulés de la notice.

## 2. Vue d'ensemble

```mermaid
flowchart LR
  N[Navigateur<br/>React + MapLibre] -->|HTTPS| P[Proxy inverse<br/>de l'exploitant]
  P --> A
  subgraph C[Conteneur Docker]
    A[API FastAPI<br/>+ fichiers du front]
    T[Tâches planifiées]
    A --- D[(SQLite<br/>/data)]
    T --- D
  end
  T -->|hebdomadaire| E[E-Phy<br/>data.gouv.fr]
  A -->|recherche au clavier| R[Annuaire des entreprises<br/>État]
  T -->|hebdomadaire| I[API IFT v5<br/>ministère]
  T -->|mensuel| M[Communes<br/>geo.api.gouv.fr]
  N -->|tuiles| G[Géoplateforme IGN]
```

## 3. Choix techniques

| Brique | Choix | Raison | Écarté |
|---|---|---|---|
| Backend | Python 3.14, FastAPI, Pydantic | Outils solides pour XML, projections et PDF | Node : moins à l'aise sur ces trois points |
| Base | SQLite en mode WAL | Un fichier, sauvegarde simple, volume modeste | PostgreSQL + PostGIS : un service de plus sans besoin spatial réel |
| Accès aux données | SQLAlchemy 2, Alembic | Migrations versionnées | |
| XML Telepac | Bibliothèque standard, DOCTYPE refusé | Fichier externe, donc non fiable : sans DOCTYPE, pas d'entité piégée | lxml : dépendance compilée, sans gain ici |
| Projection | Formule Lambert-93 vers WGS84 dans `domain/geometrie.py` | Telepac est en projection, la carte et la notice en WGS84. Écart nul avec PROJ sur 528 points de métropole | pyproj : 10 Mo pour une seule formule |
| PDF | ReportLab | Mémoire stable : 50 Mo pour 3 000 lignes, en 2 s | WeasyPrint : 419 Mo et 10 s pour le même tableau, trop pour un petit NAS (mesuré le 25 décembre 2026). Navigateur sans tête : plus lourd encore |
| Front | React, TypeScript, Vite, TanStack Query | Formulaires riches, écosystème stable | Rendu serveur seul : carte et reprise de saisie plus difficiles |
| Carte | MapLibre GL JS | Libre, sans clé | Leaflet : suffisant, mais moins fluide sur beaucoup de polygones |
| Tests | pytest, Vitest, Playwright | | |

Les versions exactes sont figées par `backend/uv.lock` et `frontend/package-lock.json`.

SQLite suppose **un seul processus d'écriture** : un worker Uvicorn, qui porte aussi le planificateur. Une dizaine d'utilisateurs reste très loin de la limite. Le fichier doit être sur un disque local, jamais sur un partage SMB ou NFS.

## 4. Organisation du code

```text
backend/
  app/
    api/            routes HTTP, sans règle métier
    domain/         règles pures : IFT, unités, SIRET, campagne, complétude
    services/       cas d'usage et transactions
    adapters/
      cadastre.py   plan cadastral d'une commune
      cvi.py        CSV du casier viticole vers plantations
      entreprises/  annuaire public vers SIRET, nom et coordonnées
      telepac/      XML vers parcelles
      ephy/         CSV vers produits et usages
      ift/          API v5 vers doses de référence, bilan en PDF et CSV
      pdf.py        mise en page commune aux PDF
      dgal/         registre vers JSON, CSV et PDF
    referentiels/   cultures OEPP et stades BBCH en CSV, embarqués dans l'image
    db/             modèles et migrations
    jobs/           synchronisations et sauvegardes
    cli.py          servir, sauvegarder, restaurer, mot-de-passe
  tests/
    fixtures/       fichiers externes réduits et anonymisés
frontend/
  src/
    features/       parcelles, interventions, ift, exports, administration
    components/     composants du design system, dessins des stades compris
    lib/            client de l'API, formats, libellés
  e2e/              parcours dans un vrai navigateur
```

`domain/` n'importe ni FastAPI, ni SQLAlchemy, ni client HTTP. C'est ce qui rend l'IFT et l'export testables à l'unité.

## 5. Modèle de données

```mermaid
erDiagram
  ETABLISSEMENT ||--o{ PARCELLE : "exploite"
  PARCELLE ||--o{ PARCELLE_CAMPAGNE : "décrite par"
  PARCELLE |o--o{ PLANTATION : "porte"
  ETABLISSEMENT ||--o{ INTERVENTION : "détient le registre"
  INTERVENTION ||--|{ TRAITEMENT : "regroupe"
  PARCELLE_CAMPAGNE ||--o{ TRAITEMENT : "reçoit"
  INTERVENTION ||--|{ REVISION : "historise"
  ETABLISSEMENT ||--o{ BROUILLON : "prépare"
  PRODUIT ||--o{ USAGE : "autorisé pour"
  PRODUIT |o..o{ DOSE_REFERENCE : "même AMM"
```

| Entité | Contenu essentiel |
|---|---|
| `etablissement` | SIRET (le SIREN en est déduit), nom, PACAGE, rôle : exploitation ou prestataire, coordonnées et mentions légales, date de suppression. Supprimé, il est vidé et masqué, mais son numéro reste pris, comme pour une parcelle |
| `parcelle` | Identité stable, nom d'usage, date de suppression. Une parcelle supprimée est masquée, pas effacée : SQLite redonnerait son numéro à une autre |
| `parcelle_campagne` | Campagne, îlot, numéro, INSEE, retirée ou non, surface du contour, corrections manuelles (surface, culture, bio), surface admissible, contour WGS84, point représentatif, bio, culture |
| `groupe` | Cépage ou secteur. Une parcelle peut être dans plusieurs groupes |
| `plantation` | Une ligne du casier viticole : référence cadastrale, cépage, surface, année, et la parcelle choisie par l'exploitant. Remplacée à chaque import. Ce n'est pas une donnée du registre |
| `import_parcellaire` | Campagne, version du format, empreinte SHA-256, date |
| `intervention` | Date, heures, copie de l'exploitation et du prestataire, stade BBCH, volume de bouillie, rentrée anticipée, statut |
| `traitement` | Copie du produit et de l'AMM, dose, unité, cible, mode, surface traitée, copie de la localisation |
| `revision` | Numéro, action, état complet de l'intervention et de ses traitements en JSON, auteur, date, motif, clé et empreinte de l'envoi |
| `brouillon` | Saisie inachevée, telle que l'écran l'a laissée, et son auteur |
| `produit` | Tout le catalogue E-Phy, retirés et permis de commerce parallèle compris |
| `produit_favori` | « Mes produits » d'un compte : AMM et copie du nom, car le catalogue est remplacé à chaque import |
| `usage` | Usages E-Phy sur vigne et usages des adjuvants, retirés compris, avec leurs ZNT chiffrées |
| `condition_emploi` | Phrases d'E-Phy sur la rentrée, les riverains et les milieux, pour les produits qui ont un usage |
| `dose_reference` | Doses vigne : campagne, AMM, cible, dose, unité, segment, biocontrôle |
| `fin_vendange` | Dernier jour de vendange d'une exploitation, par année. Modifiable : ce n'est pas une donnée du registre |
| `fin_vendange_parcelle` | Même date, propre à une parcelle. Elle passe avant celle de l'exploitation |
| `commune` | Dernière liste officielle : code INSEE, nom, codes postaux, nom prêt à chercher, encore actuelle ou non. Posée au premier démarrage depuis `communes.csv`, puis lue en base à la demande |
| `import_lot` | Source, campagne, dates de publication, d'import et de vérification, empreinte SHA-256, compteurs |
| `execution_tache` | Résultat et erreur de chaque sauvegarde ou synchronisation |

Règles de stockage :

- Un traitement correspond à **un produit sur une parcelle**.
- Les états sont `enregistre` et `annule`. Seuls les traitements enregistrés sont exportés. Un brouillon est à part : ce n'est pas un fait du registre.
- Le volume de bouillie est porté par l'intervention : tous les produits partagent la même cuve. L'export le répète sur chaque traitement.
- Une correction garde l'identifiant des traitements connus, annule ceux qu'elle retire et en crée pour ce qu'elle ajoute. Ce qui était copié (nom, SIRET, localisation) reste figé, sauf pour le produit ou la parcelle qui change, ou si la date change d'année. Une localisation absente est complétée par la correction, si la parcelle en a reçu une depuis.
- `idTraitement` et `idIntervention` sont des UUID, attribués une fois et jamais réutilisés.
- `intervention.numero` est le numéro montré à l'écran (INT-13) : une suite par exploitation et par campagne (`intervention.campagne`), dans l'ordre d'enregistrement. La campagne est calculée à l'enregistrement avec la fin de vendange de l'exploitation, sans les dates propres à des parcelles : un passage en couvre plusieurs. Elle est figée : noter la vendange plus tard ne renumérote rien, et le bilan IFT, recalculé, peut alors classer ce traitement ailleurs. Un index garde le numéro unique et un déclencheur refuse de le changer au sein d'une campagne. Une correction de la date qui change la campagne donne le numéro suivant de la nouvelle. Il ne sort pas dans le JSON de la DGAL.
- `GET /api/campagnes` donne les campagnes à proposer et celle par défaut (ADM-13) : celles qui ont un traitement ou un parcellaire, plus celle en cours. Le choix reste dans la mémoire de la page (`features/campagne.tsx`), ni en base ni sur l'appareil. Un ancien lien avec `?campagne=2025` est repris, puis nettoyé.
- Un traitement copie la description de la parcelle en vigueur pour sa **campagne**, avec la fin de vendange de l'exploitation, et non pour son année civile : un passage de décembre 2026 suit la description de 2027 si elle existe.
- Doses et surfaces sont des entiers mis à l'échelle ou des `Decimal` en texte. Jamais de flottant.
- `numIlot`, `numParcelle`, `codeCommuneInsee`, AMM et SIRET sont du **texte**.
- La date est une date civile, l'heure une heure locale Europe/Paris. Les horodatages techniques sont en UTC.
- Des déclencheurs SQL refusent `UPDATE` et `DELETE` sur `revision`, `DELETE` sur les interventions et les traitements, et `UPDATE` sur ceux qui sont annulés. Un brouillon peut être supprimé. Une migration qui recrée ces tables recrée aussi leurs déclencheurs.

L'IFT n'est pas une donnée du registre. Il est recalculé à la demande, avec la version des doses employée.

## 6. Sources externes

Aucune n'est appelée pendant une saisie. Les données sont copiées localement, puis lues localement.

### 6.1 Telepac

Fichier choisi par l'utilisateur, exporté par « Import/Export > Export dossier complet (XML) » ([tutoriel tiers](https://phyz.eu/tutoriels/exporter-parcelles-telepac-xml/)). Il n'y a pas d'API publique connue.

Nous n'avons trouvé **aucune description officielle publique** du format. La structure ci-dessous a été relevée le 23 décembre 2026 sur un export réel de la campagne 2026 (`fichier-xsd="Echanges-producteur-export-2026-V1"`) :

| Donnée | Emplacement, sous `producteurs/producteur` |
|---|---|
| PACAGE | attribut `numero-pacage`. Proposé à l'import s'il manque à l'exploitation ou diffère, repris sur accord seulement. Illisible : signalé, jamais proposé |
| Version du format | attribut `fichier-xsd` |
| SIRET, raison sociale | `demandeur/siret`, `demandeur/identification-societe/exploitation` |
| Îlot | `rpg/ilot`, attribut `numero-ilot` |
| Commune INSEE | `rpg/ilot/commune` : portée par l'îlot, pas par la parcelle |
| Parcelle | `rpg/ilot/parcelles/parcelle/descriptif-parcelle`, attribut `numero-parcelle` |
| Culture | `culture-principale/code-culture` et `culture-principale/precision` |
| Bio | `agri-bio`, attributs `conduite-bio` et `type-conduite-bio` |
| Contour | `parcelle/geometrie`, polygone GML 2, trous possibles (`innerBoundaryIs`) |
| Surface admissible | `parcelle/surface-admissible`, **entier en ares** |

Points d'attention :

- Encodage `ISO-8859-1`, à lire dans le prologue. Coordonnées `x,y` en Lambert-93 (EPSG:2154).
- L'attribut `campagne` vaut « Courante ». L'année se déduit de `fichier-xsd` et l'utilisateur la confirme.
- Les numéros d'îlot et de parcelle n'ont pas de zéros de tête. Ils sont complétés à l'export DGAL.
- Le fichier ne contient **aucun nom de parcelle**. L'écran d'import propose de les saisir, carte à l'appui.
- **Surface** : `surface-admissible` est arrondie à l'are, ce qui pèse lourd sur une petite parcelle, et peut être inférieure au contour : les éléments non admissibles (bâti, fossé maçonné, cours d'eau…) en sont déduits, mais les tournières y restent **[V]** ([instruction DGPE/SDPAC/2026-389](https://info.agriculture.gouv.fr/boagri/instruction-2026-389), consultée le 28 décembre 2026). Ce n'est donc pas la surface plantée. L'aire du contour sert de surface par défaut, la surface admissible est conservée à côté et un écart de plus d'un are est signalé. L'utilisateur peut corriger, ou reprendre la surface du casier viticole (PAR-16) : elle devient une correction comme une autre. L'écran renvoie la valeur qu'il montrait ; si le casier a changé entre-temps, la reprise en lot est refusée. Seule la valeur est gardée, pas sa source : la fiche coche « Casier viticole » quand les deux sont égales. Seuil d'alerte **choisi par nous [H]** : un are, ou 5 % de la surface utilisée.
- **Unité** : les surfaces sont gardées en m² entiers, montrées et saisies en ares. Un envoi sans unité, ou `ha`, vient d'un brouillon ou d'une page d'avant ce changement : il reste lu en hectares. L'export DGAL garde `ha` et `m2` (§8).
- Le fichier contient aussi un courriel, un assureur et les demandes d'aides. Seules les données du tableau sont lues. Le fichier n'est pas conservé, seule son empreinte l'est.
- Les surfaces non agricoles (`sna-declaree`) et zones de densité (`zdh-declaree`) sont ignorées en v1.

Culture et précision viennent des [codes cultures PAC 2026](https://www.data.gouv.fr/datasets/codes-cultures-pac) :

| Code | Précision | Sens | Registre |
|---|---|---|---|
| `VRC` | `001` | Raisin de cuve | `VITVI`, destination cuve |
| `VRC` | `002` | Raisin de table | `VITVI`, destination table |
| `VRC` | `003` | Vigne sans production | `VITVI`, destination à préciser |

« Vigne rouge » (`PPP`, `005`) est une plante médicinale au sens de la PAC : elle est signalée, pas importée d'office.

D'autres variantes existent dans les exemples de projets libres ([CartoBio](https://github.com/AgenceBio/cartobio-api), [Ekylibre](https://github.com/ekylibre/ekylibre)) : second espace de noms `…echange-producteur-import`, îlots sous `rpg/ilots/ilot`, encodage `windows-1252`. L'analyseur cherche donc les éléments par nom local et non par chemin fixe. Il refuse un fichier dont les coordonnées sortent de l'emprise de la métropole, plutôt que d'afficher des parcelles au mauvais endroit.

Le rapprochement entre deux campagnes utilise le numéro îlot-parcelle **et** le recouvrement des contours, car les numéros peuvent changer. Un doute est soumis à l'utilisateur.

- **Reconnue** : recouvrement réciproque d'au moins 80 %, ou d'au moins 50 % avec le même numéro.
- **Doute** : même numéro ailleurs, recouvrement partiel d'au moins 20 %, ou parcelle placée à la main dans un contour déclaré. L'import attend la réponse.
- **Absente du fichier** : retirée à partir de cette campagne, sauf avis contraire. Rien n'est effacé, et une parcelle hors RPG n'est jamais concernée. Si elle revient plus tard, elle reste retirée pour les campagnes d'absence.
- **Description** : elle vaut pour sa campagne et les suivantes, jusqu'à la prochaine. Un nouvel import ne touche pas aux campagnes passées.
- **Surface, culture et bio corrigés à la main** : notés à côté de la valeur déclarée, qui reste intacte. Une correction est gardée tant que la déclaration ne change pas sur ce point (le contour, pour la surface). Sinon l'aperçu annonce la nouvelle valeur.
- L'aperçu porte une empreinte. Si le parcellaire a changé entre-temps, l'import est refusé et l'aperçu est à refaire.

Le recouvrement est mesuré sur une grille d'une centaine de points, ce qui évite une bibliothèque de géométrie.

### 6.2 E-Phy (Anses)

[Jeu de données](https://www.data.gouv.fr/datasets/575e9fac88ee38072a640390/), hebdomadaire, Licence Ouverte. L'archive CSV UTF-8 se télécharge par une adresse stable :
`https://www.data.gouv.fr/api/1/datasets/r/cb51408e-2b97-43a4-94e2-c0de5c3bf5b2`

Particularités constatées sur l'archive du 23 décembre 2026 :

- Séparateur `;`, dernière colonne vide, nom de colonne avec espace initial (`" date decision"`).
- **En-têtes trompeurs** : `identifiant usage lib court` contient le code (`12703203`) et `identifiant usage` le libellé (`Vigne*Trt Part.Aer.*Mildiou(s)`).
- Le libellé suit `culture*mode*cible`, sauf pour `Vigne*Désherbage*Cult. Installées`, où la cible est « Désherbage ».
- 854 usages autorisés sur vigne, 433 AMM, dont 402 professionnelles, exprimés dans une vingtaine d'unités.
- 14 entrées sur 15 207 n'ont pas un AMM de 7 chiffres. Ce sont surtout des mélanges (`2190686/2161101`), à saisir comme deux produits.
- Les permis de commerce parallèle sont dans un fichier séparé, avec leur propre numéro. Leurs usages sont ceux du produit français de référence.
- `produits_usages_utf8.csv` est le fichier lu : il contient aussi les usages retirés et leur date de fin d'utilisation. L'Anses y écrit `tade cultural max (BBCH)`. Il ne donne pas le code de l'usage.
- Un produit peut être autorisé alors que ses usages sur vigne sont retirés. L'écran le dit, avec la date de fin d'utilisation.
- Un même usage peut avoir plusieurs lignes, avec des doses ou des stades différents : toutes sont gardées.

**Protection (PRO-7)**, relevé sur la même archive :

- `produits_phrases_de_risque_utf8.csv` donne les mentions de danger. L'en-tête `Libellé court phrase de risque ` finit par une espace.
- `produits_condition_emploi_utf8.csv` donne des phrases libres par catégorie. « Délai de rentrée » est rempli pour 470 des 493 produits autorisés sur vigne, adjuvants compris.
- Les catégories gardées sont dans `CATEGORIES` (`adapters/ephy/catalogue.py`) : protection des personnes, emploi, milieux. « Etiquetage », « Stockage », « Respect LMR » et « Restriction glyphosate », vide pour la vigne, sont écartées.
- `domain/protection.py` ne lit en heures que les formes connues. « 6 jours » ou « Attendre le séchage complet » restent des phrases. Si le texte est plus court que ce qu'imposent les mentions, le plus long est retenu et l'écart est dit.
- Les colonnes ZNT des usages sont **incomplètes** : NATIVO a une ZNT arthropodes dans ses phrases, pas dans ses colonnes. Les deux sont donc affichées.
- E-Phy ne signale pas les perturbateurs endocriniens, pour qui les 20 m des riverains s'appliquent. L'écran n'annonce donc jamais 10 m comme acquis.
- Sans mentions chargées, ou sans usage vigne, le délai est dit inconnu. Un catalogue lu par une version plus ancienne est rechargé sans attendre une semaine.
- Un permis de commerce parallèle reprend les mentions et les phrases de son produit de référence.

**Recherche** : les noms sont comparés sans accent ni majuscule. Si aucun ne contient la saisie, les noms ressemblants sont proposés et annoncés comme tels. Un numéro d'AMM n'est jamais rapproché d'un autre.

### 6.3 Doses de référence IFT

API publique du ministère, utilisable sans clé lors de nos essais :
`https://ecoagri.api.agriculture.gouv.fr/ift/v5/api`

| Usage | Chemin |
|---|---|
| Campagnes | `/campagnes`, `/campagnes/courante` |
| Doses vigne | `/doses-reference/{campagne}/GCU4/csv` |
| Cibles et unités | `/cibles/csv`, `/unites` |
| Calcul, pour les tests | `/ift/traitement` |

Le fichier vigne 2026 compte 2 776 lignes, séparées par des tabulations, en UTF-8. La culture vigne y porte l'identifiant `1194`, alors que le référentiel DGAL utilise `27001` et `VITVI`. Les lignes sans `Id_cible` sont les doses à la culture.

L'ancienne adresse `alim.agriculture.gouv.fr`, encore citée par des pages officielles, répond 404. L'adresse est donc un paramètre (`REGISTRE_ADRESSE_IFT`). Aucune limite d'usage ni garantie de service n'a été trouvée.

**Cibles** : 23 cibles vigne d'E-Phy portent le même nom côté IFT, 13 non (« Cicadelles (1) » et « Cicadelles », par exemple). La table de correspondance, `adapters/ift/cibles.py`, est tenue à la main **[D]** : chaque nom y est rapproché de celui que portent les mêmes produits dans la liste IFT. Une cible sans correspondance utilise la dose à la culture, et l'interface le dit. Aucun rapprochement approximatif n'est fait en silence.

### 6.4 Référentiels DGAL

[Cultures et codes OEPP](https://agriculture.gouv.fr/telecharger/156212) et [stades BBCH](https://agriculture.gouv.fr/telecharger/156203), convertis en CSV dans `backend/app/referentiels/` et livrés avec l'application. La vigne y a 43 stades BBCH et 7 stades principaux. Ils changent rarement et une mise à jour mérite une relecture.

**Communes** : `communes.csv` vient de l'[API Découpage administratif](https://geo.api.gouv.fr/communes?fields=nom,code,codesPostaux) (Licence Ouverte), copiée le 24 décembre 2026 : 34 969 communes. L'instance télécharge la même liste chaque mois dans la table `commune`, sans rien envoyer (PAR-12, §6.6) ; `communes.csv` sert tant que ce n'est pas fait. Une commune absente de la nouvelle liste garde son nom, mais n'est plus proposée. La liste sert à proposer un code INSEE sans appel réseau (PAR-5) et à afficher le nom de la commune dans les filtres (PAR-11). Un code absent de la liste, celui d'une commune fusionnée par exemple, est accepté avec un avertissement.

### 6.5 Fond de carte

WMTS de la Géoplateforme IGN, sans clé : `https://data.geopf.fr/wmts`, jeu de tuiles `PM`.

- `ORTHOIMAGERY.ORTHOPHOTOS` : photo aérienne, par défaut
- `GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2` : plan
- `CADASTRALPARCELS.PARCELLAIRE_EXPRESS` : cadastre transparent, à poser sur la photo ou le plan, éteint par défaut. De loin il montre les communes, puis les sections, puis les parcelles. Un simple repère : il ne change ni contour ni surface
- `LANDUSE.AGRICULTURE.LATEST` : RPG public, en repère facultatif (pas encore proposé)

À la construction, chaque fichier du front reçoit une copie `.gz`, envoyée telle quelle : le code de la carte passe d'environ 1,6 Mo à 0,4 Mo sans travail pour le processeur du NAS. MapLibre est servi par l'instance, worker compris, et chargé seulement par les écrans qui ont une carte. Les noms utilisent la police déjà embarquée : aucun service de glyphes. La politique de sécurité n'autorise qu'une adresse extérieure, `data.geopf.fr`.

L'attribution « © IGN » est affichée. Les conditions d'usage restent à relire avant la première version publique.

### 6.6 Synchronisation

Télécharger, lire et vérifier en mémoire, puis remplacer en une transaction. En cas d'échec, les anciennes données restent en place et la page d'état affiche l'erreur.

- **Quand** : au premier démarrage, puis chaque semaine (chaque mois pour les communes), ou une heure après un échec. L'exploitant peut aussi la lancer. Elle tourne hors des requêtes, une à la fois.
- **Refus** : archive illisible, colonne absente, état, unité ou segment inconnu, plus de 1 % de valeurs illisibles, une seule commune illisible ou en double, baisse de plus de 20 % du nombre de lignes.
- **Fichier inchangé** : seule la date de vérification avance.
- **IFT** : les trois campagnes les plus récentes sont suivies. Les plus anciennes déjà chargées restent.

### 6.7 Annuaire des entreprises

- [API Recherche d'entreprises](https://recherche-entreprises.api.gouv.fr/docs/), sans clé, 7 requêtes par seconde et par adresse au plus (consulté le 24 décembre 2026).
- Le navigateur interroge l'instance, qui interroge l'API. Une demande part 300 ms après la dernière frappe, à partir de 3 lettres, ou de 9 ou 14 chiffres. L'instance espace ses appels de 0,2 s, tous utilisateurs confondus.
- `[NON-DIFFUSIBLE]` remplace une donnée protégée : elle est laissée vide, à saisir à la main. Certaines entreprises sont absentes.
- Le code NAF repris est celui de la NAF 2025 (`activite_principale_naf25`), en vigueur le 1er janvier 2027 ([Insee](https://www.insee.fr/fr/information/8181066), consulté le 24 décembre 2026).
- Le numéro de TVA est calculé d'après le SIREN : `FR`, clé `(12 + 3 × (SIREN mod 97)) mod 97`, SIREN. L'annuaire ne dit pas si l'entreprise est assujettie, l'écran invite donc à l'effacer au besoin.
- Le capital, la ville du RCS, le téléphone et le courriel ne sont pas fournis.
- L'API Sirene de l'Insee est écartée : elle demande une clé par installation. Le PACAGE ne figure pas dans la réponse.

### 6.8 Casier viticole (CVI)

Fichier choisi par l'utilisateur. Le service [« Fiche de compte »](https://www.douane.gouv.fr/services-en-ligne/exploitation-viti-vinicole-fiche-de-compte) des douanes fournit le parcellaire planté en `.csv` **[V]** (consulté le 25 décembre 2026).

- **Ses colonnes ne sont décrites dans aucune source publique trouvée.** Elles ont été relevées sur un seul export, du 25 décembre 2026 **[V]** : UTF-8, `;`, 23 colonnes, une ligne par plantation. Rien ne garantit qu'elles restent les mêmes : l'import propose une colonne pour chaque donnée d'après son nom, montre des exemples et le total des surfaces, et attend l'accord. Encodage (UTF-8 ou Windows-1252), séparateur et lignes de titre sont reconnus.
- La référence cadastrale tient en 15 caractères : commune sur 6 (`210054` pour `21054`), préfixe sur 3 (vide), section sur 2, numéro sur 4 **[V]**. Le cas d'un préfixe rempli est supposé **[H]**. Une autre forme reste entière.
- « Superficie de la plantation » est en hectares. « Contenance cadastrale » est celle de toute la parcelle : ne pas les confondre. La campagne `9999-9999` veut dire inconnue **[D]**.
- Le casier suit les parcelles **cadastrales**, Telepac les parcelles **culturales**. Aucun fichier ne les relie. Le plan cadastral permet une proposition (§6.9), que l'exploitant valide ou change.
- D'un import à l'autre, une plantation se reconnaît à sa commune, sa section, son numéro, son cépage, son année et son numéro d'ordre. Si deux lignes identiques étaient sur des parcelles différentes, elles sont à rattacher de nouveau.
- Le fichier n'est pas conservé. Les colonnes non choisies ne sont pas lues.

### 6.9 Plan cadastral (PAR-15)

[Cadastre Etalab](https://cadastre.data.gouv.fr/datasets/cadastre-etalab), dérivé du plan de la DGFiP, un fichier GeoJSON compressé par commune : `…/latest/geojson/communes/21/21054/cadastre-21054-parcelles.json.gz` **[V]** (consulté le 25 décembre 2026). [Licence Ouverte](https://www.data.gouv.fr/datasets/cadastre/). Adresse réglable par `REGISTRE_ADRESSE_CADASTRE`.

- L'identifiant d'une parcelle tient en 14 caractères : INSEE, préfixe sur 3, section sur 2, numéro sur 4, complétés par des zéros. Il se construit depuis la référence du casier.
- Une parcelle par ligne : le fichier est lu ligne à ligne et seules les parcelles cherchées sont gardées. Leurs contours partent vers l'écran avec les propositions, pour les tracer sur la carte. Rien n'est conservé ensuite.
- Le serveur demande un fichier par commune. Il n'envoie ni référence, ni surface, ni nom.
- La part comparée est celle de la **surface plantée**, pas de la parcelle cadastrale : une grande parcelle peut n'être plantée que dans un coin.
- Seuils, **choisis par nous [H]** : aucune proposition sous 20 % ; « à vérifier » sous 70 %, ou si une deuxième parcelle atteint 20 %. Les feuilles du plan sont juxtaposées « sans correction de topologie » (page citée) et Telepac est dessiné sur photo : un écart de quelques mètres est normal.
- Essayé sur un dossier réel : toutes les références ont été trouvées au plan, et la plupart des propositions étaient nettes. Leur exactitude n'a pas été contrôlée sur le terrain.
- C'est un `GET` : il n'écrit rien et ne bloque pas la saisie. Une commune en échec n'arrête pas les autres.

## 7. Moteur IFT

Fonction pure de `domain/`, calculée en `Decimal`. Elle renvoie la valeur, le segment, la dose retenue et la règle appliquée.

```text
si adjuvant ou engrais : hors IFT
si rodenticide, répulsif ou taupicide, sans dose officielle : hors IFT
doses    = celles des plants si le mode est « Trt Plants Boutures », sinon celles du champ
dose_ref = dose(campagne, AMM, vigne, cible) sinon dose(campagne, AMM, vigne)
ratio    = dose convertie / dose_ref
ratio    = 1 si dose, dose_ref ou conversion manquante
IFT      = ratio × surface traitée / surface de la parcelle
segment  = biocontrôle si signalé, sinon segment de la dose de référence,
           sinon celui de la cible, sinon celui de la fonction du produit
```

IFT d'une parcelle : somme de ses traitements. IFT de l'exploitation : moyenne des parcelles pondérée par leur surface, parcelles non traitées comprises.

- **Campagne** : du lendemain d'une fin de vendange à la suivante. Sans date saisie, elle finit le 31 octobre et le bilan le dit. Une parcelle peut avoir sa propre date, par exemple en vendanges tardives : un même passage peut alors compter pour deux campagnes, selon la parcelle. Les bornes affichées pour le bilan restent celles de l'exploitation ; l'écran, le PDF et le JSON d'enquête suivent la date de chaque parcelle.
- **Doses** : celles de la campagne ; sinon les dernières avant elle, sinon les premières connues. Le bilan est alors « Provisoire ». Sans aucune dose téléchargée, aucun chiffre n'est affiché.
- **Surfaces** : la part traitée vient du traitement, où elle est figée. La pondération suit le parcellaire de la campagne, ou le plus ancien connu si le registre commence après. Une parcelle sans surface est hors de la moyenne, et c'est dit. Si aucune n'a de surface, l'IFT de l'exploitation est « non calculable », pas nul.
- **Biocontrôle sans dose officielle** : il va dans le segment de sa cible, comme dans l'API, qui ne connaît le biocontrôle que par la liste des doses.
- **Accès** : `GET /api/ift` et `/api/ift/parcelles/{id}` pour tous les rôles. Seul l'exploitant fixe les dates de vendange.

### Cas de référence

Valeurs renvoyées par l'API du ministère le 23 décembre 2026, campagne 2026, vigne. Elles deviennent des tests unitaires.

| AMM | Cible | Dose | Bouillie | Surface | IFT | Règle vérifiée |
|---|---|---|---|---|---|---|
| 2000018 | 51 | 6,25 kg/ha | | 100 % | **0,5** | Dose à la cible, 12,5 kg/ha |
| 2000018 | 51 | 25 kg/ha | | 100 % | **2** | Pas de plafond |
| 2000018 | 51 | 5 kg/hL | 200 L/ha | 100 % | **0,8** | Conversion par la bouillie |
| 2000018 | 51 | 1,25 kg/hL | 2 000 L/ha | 100 % | **2** | `Volume_Max_Bouillie` (1 000) n'est pas appliqué |
| 2000018 | 51 | 1,25 kg/hL | absente | 100 % | **1** | Conversion impossible |
| 2000018 | 51 | 6,25 L/ha | | 100 % | **1** | Unités incompatibles |
| 2000018 | aucune | 6,25 kg/ha | | 40 % | **0,2** | Dose à la culture, surface partielle |
| 2000018 | 64 | 6,25 kg/ha | | 100 % | **0,5** | Cible sans dose, repli sur la culture |
| 2000018 | aucune | absente | | 100 % | **1** | Dose non saisie |
| 2000327 | 46 | 0,6 L/ha | 200 L/ha | 100 % | **1** | Référence de 0,3 L/hL |
| 9999999 | aucune | 6,25 kg/ha | | 100 % | **1** | AMM inconnue |

Un test séparé, hors intégration continue par défaut, compare le moteur à l'API réelle pour détecter un changement de règle (`REGISTRE_ESSAI_API_IFT=1`). Dernier passage : 25 décembre 2026, 11 cas sur 11.

### Unités

E-Phy, la notice et l'IFT n'écrivent pas les unités de la même façon. Une table unique les convertit :

| Unité E-Phy | Équivalent |
|---|---|
| `g/m²` | 10 kg/ha |
| `g/10 m²` | 1 kg/ha |
| `g/100 m²` | 0,1 kg/ha |
| `mL/m²` | 10 L/ha |
| `mL/10 m²` | 1 L/ha |
| `L/10 m²` | 1 000 L/ha |
| `L/100 m²` | 100 L/ha |
| `g/ha`, `mL/ha` | 0,001 kg/ha, 0,001 L/ha |
| `diffuseurs/ha`, `diffuseurs actifs/ha`, `pièges/ha` | 1 unité/ha |

La table sert au calcul. Le registre garde l'unité saisie. Aucune conversion entre masse et volume n'est tentée.

## 8. Export DGAL

`adapters/dgal/` transforme des traitements enregistrés en fichiers. Chaque version de la notice a son module, par exemple `notice_2026_09`. `dgal/pdf.py` n'en dépend pas.

Le ZIP contient :

```text
registre_<SIRET>_<début>_<fin>.pdf     lecture humaine
registre_<SIRET>_<début>_<fin>.json    format électronique de référence
registre_<SIRET>_<début>_<fin>.csv     mêmes données, pour tableur
```

Le PDF regroupe par intervention : ses produits, puis ses parcelles, puisque chaque produit va sur chaque parcelle. Trois produits sur 70 parcelles y tiennent en 73 lignes, contre 210 entrées dans le JSON et le CSV. Il embarque Atkinson Hyperlegible Next, convertie en TrueType dans `adapters/polices/` avec sa licence. Un caractère absent de la police y devient `?` ; le JSON garde l'original.

`GET /api/exports` donne, pour deux dates, l'aperçu (nombre de traitements, lacunes, brouillons) et `GET /api/exports/registre.zip` le fichier, construit en mémoire. Tous les rôles y ont accès. Une exploitation inactive reste exportable.

L'en-tête du PDF reprend les coordonnées et mentions légales de l'établissement à la date d'édition (ADM-6) ; une mention vide est omise. Le nom et le SIRET de chaque traitement restent ceux figés à l'enregistrement. Les mentions suivent [celles des documents commerciaux](https://bpifrance-creation.fr/encyclopedie/developper-lactivite-son-entreprise/vendre/mentions-a-porter-documents-commerciaux) (consulté le 24 décembre 2026) ; aucun texte lu ne les impose sur le registre lui-même.

Extrait JSON, données fictives :

```json
[
  {
    "idTraitement": "0b9f4a52-6c1e-4f0e-9d3b-2f6f3c1f7a10",
    "idIntervention": "7d1c2e88-31a4-4a55-8a0f-51b0a6c9e201",
    "siretApplicateur": "00000000000000",
    "nomProduit": "PRODUIT EXEMPLE",
    "numeroAMMProduit": "0000000",
    "dateIntervention": "12/05/2027",
    "doseProduitValeur": 2.5,
    "doseProduitUnite": "kg/ha",
    "usageCible": "Mildiou(s)",
    "surfaceTraitee": 1.24,
    "surfaceUnite": "ha",
    "numIlot": "0001",
    "numParcelle": "001",
    "codeCommuneInsee": "33394",
    "cultureOepp": "VITVI",
    "codeBbch": "55",
    "modeDeConduite": "Non"
  }
]
```

Conventions, faute d'enveloppe imposée par la notice :

- **JSON** : tableau à plat, UTF-8. Un champ sans objet est omis. Les quantités sont des nombres, les identifiants du texte.
- **CSV** : UTF-8 avec BOM, séparateur `;`, point décimal comme dans la notice, toutes les colonnes toujours présentes. Une cellule de texte libre qui commence par `=`, `+`, `-` ou `@` est neutralisée.
- **Localisation** : îlot, parcelle et commune, **ou** coordonnées GPS (latitude, puis longitude). Si les deux manquent, le traitement est signalé comme incomplet et part avec ce qui est connu.
- **Arrondis** : dose à 4 décimales, bouillie à 2, à l'export seulement. Surface en `m2` entiers sous un hectare, en `ha` à 2 décimales au-delà.
- **Bouillie** : exportée dès qu'elle est connue, même si la dose est par hectare.
- **Rentrée anticipée** : `delaiRentree` porte le délai ; moment, lieu, motif et mesures s'ajoutent au `commentaire`, comme le demande la notice.
- Une intervention par un prestataire renseigne `siretApplicateur` (prestataire) et `siretBeneficiaire` (exploitation).

La complétude est contrôlée par une fonction unique de `domain/`, partagée entre le formulaire et l'export.

### Enquête statistique (EXP-6)

`GET /api/ift/enquete.json` suit le §4.2 de la notice, pour une campagne. Choix faits :

- `surface` et `surfaceTraitee` partagent `surfaceUnite`, seule unité prévue **[H]** : `ha`, ou `m2` si la parcelle fait moins d'un hectare ou si la part traitée s'arrondirait à zéro.
- `siretBeneficiaire` porte toujours l'exploitation, car la liste ne contient pas `siretApplicateur` **[D]**.
- `destinationCulture` vient de Telepac : raisin de cuve ou de table, omis pour une vigne sans production. `modeDeCulture` ne vise que laitue et fraise.
- L'écran compte les données absentes, sans empêcher le téléchargement.

## 9. Saisie sur le terrain

- La saisie en cours est gardée dans `localStorage` à chaque modification, par compte et par exploitation. Il écrit aussitôt : fermer l'onglet juste après ne perd rien, ce qu'IndexedDB ne garantit pas.
- Chaque envoi porte une clé d'idempotence : renvoyer après une coupure ne crée pas de doublon. La même clé avec un autre contenu est refusée (409), pour ne pas perdre une modification en silence. La clé ne vient pas de `crypto.randomUUID`, absent d'une adresse `http://`.
- Une correction porte le numéro de version qu'elle a lue. S'il a changé, elle est refusée (409).
- `POST /api/interventions/verification` rend les avertissements et ce qui manque, sans rien enregistrer. Les doses ne sont comparées qu'après une conversion certaine ; sinon l'écran le dit.
- Le hors-ligne complet (P1) ajoutera un service worker, une copie locale des produits et parcelles, et une file d'envoi. La clé d'idempotence est posée dès la v1 pour cela.

## 10. Sécurité et vie privée

- Mots de passe hachés avec Argon2id, session par cookie `HttpOnly`, `SameSite=Lax`, et `Secure` dès que le navigateur est en HTTPS, protection CSRF, limitation des tentatives.
- Rôles vérifiés côté serveur sur chaque route.
- `REGISTRE_SANS_AUTHENTIFICATION=oui` (ADM-12) supprime toute authentification, quelle que soit l'adresse. La session de l'exploitant n'est pas enregistrée : remettre l'authentification la ferme partout. Les requêtes d'un autre site restent refusées. Risque accepté par qui l'active : qui atteint l'application a tous les droits, sauvegardes comprises. Le nom demandé n'est pas contrôlé, donc un site malveillant dont le nom pointe vers le NAS (*DNS rebinding*) y accède aussi. L'historique ne distingue plus les personnes.
- Le premier compte se crée librement dans les 15 minutes qui suivent un démarrage sans aucun compte. Risque accepté pour simplifier l'installation : pendant ce délai, le premier venu devient exploitant d'une instance vide.
- Cinq échecs de connexion en 15 minutes bloquent le couple adresse et identifiant. Les compteurs sont en mémoire.
- Un compte n'est jamais supprimé, seulement désactivé. Le dernier exploitant actif est protégé.
- Fichiers importés : taille limitée, XML sans entités externes, ZIP contrôlé contre les chemins et tailles abusifs.
- Le HTTP simple est admis sur le réseau local, avec un avertissement à l'écran : mots de passe et données y circulent en clair. `REGISTRE_HTTPS_OBLIGATOIRE=oui` l'interdit. Le HTTPS est assuré par le proxy de l'exploitant. Pour un accès distant, un VPN est préférable à une exposition sur Internet.
- Le registre contient des données personnelles (noms, SIRET d'exploitant individuel). Il n'est envoyé à personne. Trois exceptions, annoncées à l'écran : les tuiles IGN révèlent la zone consultée, le texte tapé dans la recherche d'entreprise part vers l'annuaire public de l'État, et les codes des communes du casier viticole partent vers le service du cadastre.
- `/ift/traitement` n'est jamais appelé avec les données d'un utilisateur, sauf l'action explicite prévue par IFT-7.

## 11. Exploitation

```text
/data/registre.db       base
/data/backups/          sauvegardes
/data/registre.lock     verrou : un seul processus sur la base
```

- Sauvegarde quotidienne par l'API de sauvegarde de SQLite, jamais par copie du fichier ouvert. Rotation : 14 jours, 12 mois, 6 ans, comptés parmi les sauvegardes présentes pour qu'une horloge déréglée n'en efface aucune à tort. Seules les quotidiennes expirent.
- Une sauvegarde est contrôlée (intégrité, version) avant de porter son nom définitif.
- La restauration se fait en ligne de commande, serveur arrêté : le verrou l'impose. La base remplacée est conservée et les sessions sont fermées.
- L'instance recommande une copie hors machine et affiche l'âge de la dernière sauvegarde.
- Avant chaque migration, une sauvegarde est faite automatiquement.
- `/data` est un dossier du NAS. Le conteneur démarre en root avec trois droits seulement (`CHOWN`, `SETGID`, `SETUID`), prend l'identité du propriétaire de ce dossier, puis tourne sans privilège. Un dossier appartenant à root est confié à l'utilisateur 1000.
- Images pour `amd64` et `arm64`.
- GitHub Actions teste chaque envoi, construit l'image et vérifie qu'elle démarre sur les deux architectures. Elle n'est publiée sur `ghcr.io` que par une release GitHub : `v1.2.3` donne `1.2.3` et `latest`. Une préversion ne reçoit pas `latest`.
- L'action « Nettoyer les images », lancée à la main, liste les images que ni `latest` ni une version n'utilisent, et ne les supprime que si la case est cochée. Elle s'arrête si l'action « Image » est en cours. `latest` cite des images sans étiquette, une par processeur : ne jamais supprimer « tout ce qui n'a pas d'étiquette ».
- **Version** (ADM-14) : le numéro n'est écrit que dans `backend/pyproject.toml`, copié dans l'image. `GET /api/version` le donne à tout compte connecté. Une release dont l'étiquette diffère du numéro n'est pas publiée en image, et un test exige que `NOUVEAUTES.md` commence par ce numéro.
- `/healthz` pour la supervision, journaux sans donnée du registre.

## 12. Points à valider

| Point | Comment |
|---|---|
| Autres variantes Telepac (années antérieures, plusieurs cultures) | D'autres exports réels, si disponibles |
| Rendu des unités dans l'export (`kg/ha`, `L/ha`) | Comparer avec le convertisseur annoncé par le ministère |
| Exclusion des adjuvants de l'IFT | Question au ministère |
| Unité du champ `surface` dans l'enquête statistique | Question au ministère |
| Surfaces en `m2` sous un hectare | Comparer avec le convertisseur annoncé par le ministère |

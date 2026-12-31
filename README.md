# Registre phytosanitaire numérique

Le registre des traitements de la vigne, au format électronique, sur votre propre machine. Application web gratuite pour les exploitations viticoles françaises, à installer sur un NAS ou un petit serveur, et à utiliser depuis un téléphone ou un ordinateur.

![Page d'accueil : derniers traitements, produits, parcelles, IFT et export](docs/captures/accueil.png)

<sub>Captures faites avec une exploitation fictive.</sub>

## Pourquoi

Les traitements réalisés à partir du 1er janvier 2027 doivent être consignés dans un format électronique lisible par machine ([arrêté du 24 décembre 2025](https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000053228465)). Un PDF ou un traitement de texte ne suffit pas ([notice de la DGAL](https://agriculture.gouv.fr/telecharger/156242)). L'obligation vise chaque établissement (SIRET) qui traite ou fait traiter ses parcelles.

| Date du traitement | Mise au format électronique |
|---|---|
| Avant le 1er janvier 2027 | Facultative |
| De 2027 à 2029 | Avant le 31 janvier de l'année suivante |
| À partir du 1er janvier 2030 | Dans les 30 jours |

Dans tous les cas, le traitement lui-même se note sans tarder. Textes vérifiés le 23 décembre 2026.

## Ce que fait l'application

- **Traitements** : date, parcelles, produits de la cuve, dose et stade de la vigne choisi en images. Une correction garde l'ancienne version.
- **Parcelles** : import du dossier PAC depuis Telepac, carte sur fond IGN, cépages repris du casier viticole (CVI).
- **Produits** : recherche dans le catalogue officiel E-Phy de l'Anses, avec doses autorisées, délai de rentrée et zones non traitées. L'application avertit d'un dépassement, sans empêcher d'enregistrer ce qui a été fait.
- **IFT** : indicateur de fréquence de traitements calculé avec les doses de référence du ministère de l'Agriculture. Chaque valeur est expliquée, et le bilan sort en PDF et en CSV.
- **Export** : un ZIP avec un PDF à lire, et les fichiers JSON et CSV aux intitulés de la notice de la DGAL. Ce qui manque est signalé avant.
- **Plusieurs personnes** : comptes exploitant, opérateur et lecteur.

<p>
  <img src="docs/captures/saisie.png" alt="Saisie d'un traitement sur un téléphone" width="27%">
  <img src="docs/captures/ift.png" alt="Bilan IFT d'une campagne, par type de produit" width="70%">
</p>

### Limites

- **Vigne seulement**, en France métropolitaine, et traitements des parcelles seulement : ni locaux, ni plants, ni semences.
- **Une installation par exploitation**, avec un ou plusieurs SIRET.
- **Pas de saisie hors ligne** pour l'instant. Une saisie commencée survit à une coupure de réseau, mais il faut du réseau pour l'enregistrer.
- **Projet jeune** : gardez vos sauvegardes et relisez vos exports.

La suite prévue est dans la [feuille de route](FEUILLE-DE-ROUTE.md).

## Vos données restent chez vous

Ni compte en ligne, ni télémétrie, ni publicité. L'application télécharge les référentiels officiels. Trois fonctions seulement transmettent quelque chose à un service public :

| Fonction | Ce qui est transmis | À qui |
|---|---|---|
| Recherche d'une entreprise | Le texte tapé | Annuaire des entreprises de l'État |
| Carte | La zone affichée | IGN |
| Rattachement des cépages | Les codes des communes | Service du cadastre |

Si ces services sont en panne, la saisie, le calcul de l'IFT et l'export continuent de fonctionner.

## Installer sur un NAS

Comptez 1 Go de mémoire vive (estimation). Il faut un NAS `amd64` ou `arm64` avec une application de conteneurs : Container Manager sur Synology (DSM 7.2 ou plus récent), Container Station 3 sur QNAP.

1. **Créez le dossier des données** avec le gestionnaire de fichiers du NAS : `registre`, dans le dossier partagé `docker` (Synology) ou `Container` (QNAP).
2. **Créez un projet** nommé `registre` et collez-y le contenu de [`compose.yaml`](compose.yaml). Le chemin `/volume1/docker/registre` convient à la plupart des Synology. Ailleurs, remplacez-le par celui de votre dossier.
   - Synology : Container Manager > Projet > Créer, puis « Créer docker-compose.yml ».
   - QNAP : Container Station > Applications > Créer.
3. **Démarrez-le**, puis ouvrez `http://ADRESSE-DU-NAS:8765` depuis n'importe quel appareil de la maison.
4. **Créez votre compte** dans les 15 minutes. Ce délai évite qu'un autre le fasse à votre place. S'il est dépassé, redémarrez le projet.
5. **Laissez-vous guider** : l'application vous aide à renseigner votre exploitation, vos parcelles, vos cépages, vos produits et les autres personnes. Vous pouvez vous arrêter et reprendre depuis Réglages.

Pour mettre à jour, retéléchargez l'image `latest` puis recréez le projet. Vos données restent dans leur dossier. Le numéro installé se lit dans Réglages, « À propos », et les changements dans les [nouveautés](NOUVEAUTES.md).

Le dossier contient la base `registre.db` et les sauvegardes dans `backups`. Incluez `backups` dans la sauvegarde de votre NAS. Ne modifiez ni ne déplacez `registre.db` pendant que l'application tourne.

Sur une autre machine avec Docker, adaptez le chemin des données dans `compose.yaml`, puis lancez :

```bash
docker compose up -d
```

### Depuis l'extérieur

L'adresse `http://` n'est pas chiffrée : **gardez-la pour votre réseau, n'ouvrez jamais le port 8765 sur Internet**. Hors de chez vous, passez par le VPN du NAS. Vous pouvez aussi utiliser son proxy inverse avec un certificat HTTPS, dirigé vers `http://localhost:8765`. Il n'y a rien à régler dans l'application.

## Sauvegarder et restaurer

Une sauvegarde se fait chaque jour à partir de 2 h, et avant chaque mise à jour de la base. L'application garde les 14 derniers jours, 12 derniers mois et 6 dernières années. Les sauvegardes faites à la demande ne sont jamais effacées.

Elles sont sur la même machine que l'application. **Téléchargez-en une régulièrement** depuis Réglages, « Sauvegardes » et gardez-la ailleurs. Le fichier contient tout le registre : il est confidentiel.

Pour restaurer, arrêtez d'abord l'application :

```bash
docker compose stop
```

Depuis un fichier téléchargé, placé dans le dossier courant sous le nom `sauvegarde.db` :

```bash
docker compose run --rm -v ./sauvegarde.db:/reprise.db:ro registre registre restaurer /reprise.db
```

Ou depuis une sauvegarde restée sur la machine, en donnant son nom :

```bash
docker compose run --rm registre registre restaurer NOM_DE_LA_SAUVEGARDE.db
```

Puis redémarrez :

```bash
docker compose up -d
```

Le fichier est contrôlé avant tout remplacement. La base remplacée est conservée dans les sauvegardes, et chacun doit se reconnecter.

## Dépannage

**Mot de passe de l'exploitant oublié** :

```bash
docker compose exec registre registre mot-de-passe IDENTIFIANT
```

**Réglages** (variables d'environnement, facultatives) :

| Variable | Défaut | Rôle |
|---|---|---|
| `REGISTRE_HEURE_SAUVEGARDE` | `2` | Heure de la sauvegarde, à Paris |
| `REGISTRE_HTTPS_OBLIGATOIRE` | `non` | `oui` empêche de garder une session ouverte sans HTTPS |
| `REGISTRE_SANS_AUTHENTIFICATION` | `non` | `oui` supprime l'écran de connexion. Voir ci-dessous |
| `REGISTRE_ADRESSE_EPHY` | data.gouv.fr | Archive du catalogue E-Phy, si l'adresse officielle change |
| `REGISTRE_ADRESSE_IFT` | ministère de l'Agriculture | API des doses de référence IFT, si l'adresse officielle change |
| `REGISTRE_ADRESSE_COMMUNES` | geo.api.gouv.fr | Liste des communes, si l'adresse officielle change |
| `REGISTRE_ADRESSE_CADASTRE` | cadastre.data.gouv.fr | Plan cadastral par commune, si l'adresse officielle change |
| `REGISTRE_PROXYS` | `127.0.0.1` | Réseaux d'où vient le proxy HTTPS. Permet de compter les essais de connexion par appareil |

**Se passer de mot de passe** : ajoutez ces deux lignes au service `registre` dans `compose.yaml`, puis recréez le projet.

```yaml
    environment:
      REGISTRE_SANS_AUTHENTIFICATION: "oui"
```

- Chacun entre avec le compte de l'exploitant : les traitements sont enregistrés à son nom, quelle que soit la personne. Sur une installation neuve, ce compte est créé seul ; changez son nom dans « Mon compte ».
- Toute personne qui atteint l'adresse peut lire, modifier et télécharger le registre. **N'ouvrez l'application ni sur Internet, ni par un proxy inverse**, et mettez vos invités sur un Wi-Fi séparé.
- Pour revenir en arrière, donnez d'abord un mot de passe au compte (Réglages, « Comptes », « Modifier »), puis retirez ces lignes et recréez le projet. S'il est trop tard, suivez « Mot de passe de l'exploitant oublié ». L'identifiant du compte créé seul est `exploitant`.

## Participer

Signalez un problème ou proposez une idée dans les [tickets](https://github.com/tonio6797/registre-phytosanitaire-numerique/issues). **N'y joignez jamais un vrai export Telepac ou CVI, un registre ou une sauvegarde** : ces fichiers contiennent des SIRET, des noms et l'emplacement de vos parcelles. Masquez aussi ces informations sur vos captures d'écran.

Pour développer : serveur en Python (FastAPI, SQLite), interface en TypeScript (React). Les commandes et les règles du projet sont dans [CLAUDE.md](CLAUDE.md), les choix techniques dans [ARCHITECTURE.md](ARCHITECTURE.md).

| Document | Contenu |
|---|---|
| [Product Requirements.md](Product%20Requirements.md) | Réglementation, périmètre, exigences, questions ouvertes |
| [NOUVEAUTES.md](NOUVEAUTES.md) | Ce qui change à chaque version |
| [FEUILLE-DE-ROUTE.md](FEUILLE-DE-ROUTE.md) | Ce qui reste à faire et ce qui bloque |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Choix techniques, données, sources externes, calcul de l'IFT, export |
| [DESIGN-SYSTEM.md](DESIGN-SYSTEM.md) | Règles visuelles, composants, rédaction |

## Sources de données

- Catalogue des produits : [Données E-Phy - Anses](https://www.data.gouv.fr/datasets/575e9fac88ee38072a640390/), Licence Ouverte
- Doses de référence : [ministère de l'Agriculture](https://www.data.gouv.fr/datasets/doses-de-reference-indicateur-de-frequence-de-traitements-phytosanitaires)
- Cultures OEPP et stades BBCH : [ministère de l'Agriculture](https://agriculture.gouv.fr/le-registre-dutilisation-des-produits-phytopharmaceutiques-au-format-electronique)
- Police : [Atkinson Hyperlegible Next](https://github.com/googlefonts/atkinson-hyperlegible-next), SIL Open Font License 1.1
- Communes : [API Découpage administratif](https://geo.api.gouv.fr/decoupage-administratif/communes), Licence Ouverte
- Plan cadastral : [Cadastre Etalab](https://cadastre.data.gouv.fr/datasets/cadastre-etalab), Licence Ouverte
- Fonds de carte : [IGN, Géoplateforme](https://geoservices.ign.fr/)

## Avertissement

Ce projet n'est ni édité ni approuvé par l'administration. Il aide à tenir le registre, mais l'exploitant reste responsable de son contenu. Avant tout traitement, l'étiquette du produit et la décision d'AMM font foi.

## Licence

Le code est publié sous [licence publique générale GNU Affero, version 3](LICENSE) (`AGPL-3.0-only`). Vous pouvez l'utiliser, le modifier et le redistribuer. Si vous distribuez l'application, modifiée ou non, ou si vous proposez par le réseau une version modifiée, vous devez en donner le code source sous la même licence.

La police et les données officielles gardent leurs propres licences, indiquées plus haut.

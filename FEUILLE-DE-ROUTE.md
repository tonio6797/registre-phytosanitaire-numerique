# Feuille de route

Ce qui est prévu après les jalons M0 à M5. Les exigences sont définies dans [Product Requirements.md](Product%20Requirements.md) ; ce fichier dit seulement ce qui reste à faire, pourquoi et ce qui bloque.

Mise à jour : 28 décembre 2026. L'ordre ci-dessous est celui de la demande, pas un engagement de date.

## À faire

### Saisie hors ligne (INT-11, P1)

- **But** : enregistrer un traitement dans une parcelle sans réseau, puis l'envoyer au retour de la connexion.
- **Déjà là** : la saisie en cours survit à une coupure ou à la fermeture de l'onglet (INT-10), et chaque envoi porte une clé qui évite les doublons.
- **À construire** : application installable, copie locale des parcelles, produits et stades, file d'envoi visible.
- **Point bloquant** : un navigateur n'autorise ce mode que sur une adresse `https://`. L'adresse `http://` d'un NAS ne suffit pas. Il faut d'abord une installation HTTPS simple.
- **Terminé quand** : un traitement saisi en mode avion arrive une seule fois dans le registre.

### Import du fichier d'un prestataire (EXP-8, P2)

- **But** : reprendre les traitements faits par une entreprise extérieure, depuis son fichier ou le [tableur du ministère](https://agriculture.gouv.fr/telecharger/157498).
- **À construire** : lecture du fichier, aperçu, rapprochement des parcelles et des produits confirmé par l'exploitant, puis enregistrement comme interventions de prestataire.
- **Point bloquant** : aucun schéma officiel du JSON n'est publié. Il faut un vrai fichier de prestataire, anonymisé.
- **Terminé quand** : un fichier importé deux fois ne crée aucun doublon et chaque ligne écartée est expliquée.

### IFT signé par le ministère (IFT-7, P2)

- **But** : obtenir, pour un bilan, le justificatif signé par le service officiel de calcul.
- **Point d'attention** : c'est le seul envoi de données du registre vers un tiers. Il restera une action volontaire, avec la liste de ce qui part affichée avant l'envoi.
- **À vérifier** : conditions d'usage de l'API, contenu exact envoyé, valeur du justificatif en contrôle ou pour la certification HVE.
- **Terminé quand** : le justificatif est rangé avec le bilan, et un refus du service ne change rien au calcul local.

### Import shapefile (PAR-8, P1)

- **But** : lire le ZIP « Export îlots et parcelles » de Telepac, pour ceux qui n'ont pas l'export XML.
- **À construire** : lecture des fichiers `.shp`, `.dbf` et `.prj`, puis le même aperçu et le même rapprochement que l'import XML.
- **Point bloquant** : il faut un export réel, à anonymiser, pour relever les noms de champs.
- **Terminé quand** : le ZIP et le XML d'un même dossier donnent le même parcellaire.

### Substances de base (PRO-10, P1)

- **But** : noter une prêle ou une ortie, souvent employée comme stimulateur de défense, sans qu'elle passe pour un produit incomplet.
- **Aujourd'hui** : elle se saisit hors catalogue. L'application signale l'AMM manquante et la compte pour 1 dans l'IFT « autres », faute de dose de référence.
- **Pas concernés** : les stimulateurs qui ont une AMM. Ils sont au catalogue et comptent en biocontrôle s'ils sont sur la liste officielle.
- **À construire** : un type « substance de base », sans AMM demandée, et une mention claire à l'écran et dans le PDF. Hors de l'IFT si la règle le confirme.
- **Point bloquant** : l'[arrêté du 24 décembre 2025](https://aida.ineris.fr/reglementation/arrete-241225-relatif-a-tenue-registres-dutilisation-produits-phytopharmaceutiques) (consulté le 28 décembre 2026) ne les cite pas. Restent à établir : leur place au registre, dans l'export et dans l'IFT.
- **Terminé quand** : une substance de base s'enregistre sans alerte d'AMM, et l'écran dit si elle compte dans l'IFT et pourquoi.

## Fait depuis M5

- Délai de rentrée et zones non traitées (PRO-7).
- Cépages depuis le casier viticole (PAR-14), rattachés d'après le plan cadastral (PAR-15).

## À trancher

- Questions à l'administration : [Product Requirements.md](Product%20Requirements.md), §9.

# Design system

Règles visuelles et rédactionnelles du registre. Elles servent un usage précis : saisir vite, dehors, avec un résultat dont on est sûr.

**État** : valeurs de départ. Les contrastes ont été calculés, mais rien n'a encore été essayé sur le terrain.

## 1. Principes

1. **Lisible en plein soleil.** Le thème clair est le défaut. Fort contraste, pas de gris pâle, pas de texte fin.
2. **Utilisable avec des gants.** Grandes cibles, peu de clavier, action principale en bas de l'écran.
3. **Choisir plutôt que taper.** Derniers produits, dernières parcelles, valeurs préremplies et modifiables.
4. **Montrer d'où vient la valeur.** Une valeur calculée ou préremplie dit sa source.
5. **Avertir sans bloquer.** Seule une donnée illisible empêche d'enregistrer.

L'identité tient à deux références : le bleu-vert de la bouillie bordelaise pour l'action, et la fiche de cave pour la mise en page, dense et alignée. Pas de feuille décorative ni de dégradé vert.

## 2. Couleurs

Les composants utilisent les rôles, jamais les valeurs.

| Rôle | Jeton | Clair | Sombre |
|---|---|---|---|
| Fond de page | `--bg` | `#F4F6F3` | `#101613` |
| Surface | `--surface` | `#FFFFFF` | `#19211D` |
| Texte | `--ink` | `#17211C` | `#EDF2EE` |
| Texte secondaire | `--ink-muted` | `#4F5B54` | `#AEBAB2` |
| Séparateur | `--line` | `#C9D1CB` | `#36423B` |
| Bord de champ | `--control` | `#76837B` | `#7E8C84` |
| Action | `--primary` | `#0B5C6B` | `#6CC5D6` |
| Texte sur action | `--on-primary` | `#FFFFFF` | `#101613` |
| Fond d'information | `--info-bg` | `#E1F0F3` | `#10313A` |
| Erreur | `--danger` | `#A8261C` | `#FF9B90` |
| Fond d'erreur | `--danger-bg` | `#FBE9E7` | `#3A1A17` |
| Avertissement | `--warning` | `#7A4B00` | `#F2BD63` |
| Fond d'avertissement | `--warning-bg` | `#FFF1D6` | `#35270C` |
| Succès | `--success` | `#1C6438` | `#83D09C` |
| Fond de succès | `--success-bg` | `#E4F2E8` | `#15301F` |

Contrastes calculés : au moins 6:1 pour chaque texte sur son fond prévu, au moins 3,6:1 pour les bords de champ. `--line` est décoratif et ne porte jamais seul une information.

Une couleur d'état est toujours accompagnée d'une icône et d'un mot.

### Dessins de la vigne

Réservées aux dessins des stades. Elles ne portent aucune information : le code et le nom sont toujours écrits.

| Partie | Jeton | Clair | Sombre |
|---|---|---|---|
| Bois | `--vigne-bois` | `#D9C3A5` | `#6B563B` |
| Feuille, baie verte | `--vigne-vert` | `#CFE3B4` | `#3F5F2C` |
| Pousse | `--vigne-pousse` | `#B3D089` | `#5B8038` |
| Bourre | `--vigne-duvet` | `#F3E9DC` | `#A39583` |
| Étamine | `--vigne-etamine` | `#D9A400` | `#F0C14B` |
| Baie mûre | `--vigne-mure` | `#7B4A86` | `#A06FB0` |
| Feuille sèche | `--vigne-seche` | `#ECC276` | `#8F6420` |

### Segments IFT

L'ordre et la couleur sont fixes. Un segment absent ne décale pas les autres.

| Segment | Clair | Sombre |
|---|---|---|
| Fongicides | `#257DE0` | `#338CED` |
| Herbicides | `#F47230` | `#E76624` |
| Biocontrôle | `#00B894` | `#00A888` |
| Insecticides et acaricides | `#F2A600` | `#D28E05` |
| Autres | `#EE7FAC` | `#E24D8B` |

La palette passe les contrôles de daltonisme entre segments voisins. En thème clair, quatre teintes sur cinq sont sous 3:1 sur blanc : **chaque segment porte son nom et sa valeur en texte**, en `--ink`, et un tableau accompagne le graphique.

## 3. Typographie

- **Atkinson Hyperlegible Next** pour toute l'interface : elle distingue bien `0`/`O` et `1`/`l`/`I`.
- **Atkinson Hyperlegible Mono** pour SIRET, AMM, codes et colonnes de chiffres.

Les polices sont servies par l'application. Repli : `system-ui, sans-serif` et `ui-monospace, monospace`.

| Usage | Taille / interligne | Graisse |
|---|---|---|
| Titre de page | 28 / 34 px | 700 |
| Titre de section | 20 / 26 px | 700 |
| Texte et champs | 17 / 26 px | 400 |
| Libellé de champ | 16 / 22 px | 600 |
| Aide, légende | 15 / 21 px | 400 |
| Chiffre clé (IFT) | 40 / 44 px | 700 |

15 px est un minimum. Les tailles sont écrites en `rem` pour suivre le réglage du navigateur.

## 4. Espace et formes

- Échelle d'espacement : 4, 8, 12, 16, 24, 32, 48 px.
- Cible tactile : 48 px de haut au minimum, 56 px pour l'action principale, 8 px entre deux cibles.
- Rayon : 6 px pour les champs et boutons, 10 px pour les feuilles modales. Pas de rayon sur les tableaux.
- Les blocs se séparent par l'espace et une ligne. Une ombre indique seulement un élément posé au-dessus.
- Largeurs : une colonne sous 720 px ; à partir de 1 024 px, carte et liste côte à côte.

## 5. Composants

### Menu

Dans l'ordre : Accueil, Traitements, Produits, Parcelles, IFT, Export, Réglages. Ce qui se règle de temps en temps est dans « Réglages », en dernier : une seule page, une rubrique sous l'autre, avec leur contenu et leurs actions. Un sommaire y mène ; il reste visible à gauche à partir de 1 024 px. Une longue liste n'y montre que ses premières lignes. Les fiches à remplir s'ouvrent à part et ramènent à leur rubrique.

À droite de l'en-tête, deux boutons ouvrent un petit menu, sur toutes les pages :

- le thème, en icône (soleil, lune ou demi-disque), avec les trois choix en toutes lettres ;
- le nom de la personne connectée : son rôle, « Mon compte » et « Se déconnecter ».

À la suite du titre, une liste porte la campagne consultée, écrite par la seule année de sa récolte : « Campagne 2026 ». Sur téléphone, elle passe sous le titre, faute de place. Sur une campagne passée, une ligne ajoute « Campagne passée » et un lien pour revenir. Les pages n'ont pas d'autre choix de campagne.

Le menu se ferme par Échap, en touchant ailleurs ou en sortant au clavier. Sous 1 120 px, la navigation passe derrière « Menu ». Sous 480 px, le titre se réduit à « Registre » et un nom long est coupé.

### Accueil et tuiles

L'action principale d'abord, puis une tuile par rubrique. Une tuile montre une information utile, pas seulement un lien : son titre mène à la page entière. La première dit où ne pas rentrer. Elles se chargent séparément, sur une colonne au téléphone et trois sur ordinateur. Une tuile vide le dit en une phrase.

### Configuration pas à pas

Une étape par écran, avec le vrai formulaire et non un lien vers lui. Les étapes restent visibles en haut : numéro, puis coche une fois faite. Sous 720 px, leurs noms sont masqués, le titre de la page suffit. « Passer cette étape » est un bouton ordinaire ; il devient « Continuer », en bouton principal, quand l'étape est faite.

### Bloc replié

Il s'ouvre seul quand son contenu l'exige, mais seule la personne le referme (`Repli.tsx`) : vider un champ ne doit pas cacher ses voisins.

### Bouton

Un seul bouton principal par écran, avec un verbe précis : « Enregistrer le traitement », jamais « Valider ». Sur mobile, il reste fixé en bas. Exception : à l'import Telepac, il est en haut avec la carte et reste visible, car la liste peut être très longue. Pendant l'envoi, il garde sa largeur et affiche « Enregistrement… ».

Un fichier préparé à la demande (bilan IFT, export du registre) passe par `Telechargement.tsx` : le bouton affiche « Préparation… », une phrase dit d'attendre, puis que le fichier est prêt. Un second appui ne relance rien.

### Champ

Libellé visible au-dessus, aide en dessous, puis message d'erreur. Le texte indicatif ne remplace jamais le libellé. L'unité est affichée dans le champ, à droite. Les nombres ouvrent le clavier décimal et acceptent virgule et point.

Une valeur préremplie porte sa source : « Unité de l'AMM », « Surface PAC 2026 ».

### Recherche de produit

Chaque résultat affiche nom, AMM, fonction et état. Les derniers produits utilisés apparaissent avant toute frappe. À la saisie, « Mes produits » passent en premier, puis les derniers utilisés. Cible et unité reprennent celles de la dernière fois ; la dose se redonne, d'un geste si elle est la même. Un produit retiré reste trouvable, avec la mention « Retiré le 01/02/2016 ».

La fiche donne le délai de rentrée en gras, sa raison en dessous, puis les phrases de l'autorisation telles quelles. À la saisie, le délai de la cuve est un message d'information, jamais un avertissement.

### Colonnes d'un fichier inconnu

Une liste déroulante par donnée attendue, préremplie d'après le nom des colonnes, avec trois exemples du fichier en aide. Le total calculé s'affiche avant l'import : c'est lui qui révèle une mauvaise unité.

### Sélecteur de stade BBCH

- Une rangée d'étapes : Repos et bourgeons, Feuilles, Grappes, Floraison, Fruits, Maturation, Fin de saison.
- Sous l'étape, des vignettes d'au moins 104 px : dessin, code, libellé court.
- Le libellé officiel complet s'affiche à la sélection.
- « Je connais seulement l'étape » enregistre le stade principal.
- Le dernier stade enregistré est présélectionné comme étape, pas comme réponse.

Vingt stades ont leur dessin : 00, 03, 05, 08, 11, 13, 15, 53, 55, 57, 61, 65, 69, 71, 75, 77, 81, 85, 89 et 93. Les 23 autres restent accessibles en liste.

Les dessins sont **originaux**, en SVG, au trait, avec le même cadrage sur un même rameau. Ceux de la monographie BBCH et des guides techniques ne sont pas repris sans autorisation écrite. Ils sont dans `DessinBbch.tsx`. Un viticulteur ou un technicien doit relire la série : **ce n'est pas encore fait**.

### Carte

- Contour blanc de 3 px doublé d'un trait sombre de 1 px, pour rester visible sur la photo aérienne.
- Parcelle sélectionnée : remplissage `--primary`, plus soutenu de loin, coche au centre et contour `--primary` bordé de blanc, plus épais.
- Le nom de la parcelle s'affiche quand la place le permet.
- La carte a toujours une **liste équivalente**, utilisable au clavier et au lecteur d'écran.
- Elle **reste visible** pendant que la liste défile, sur téléphone aussi, sauf clavier ouvert ou écran couché.
- Choisir dans la liste ou par groupe **cadre la carte sur la sélection**. Filtrer la cadre sur toutes les parcelles trouvées. Toucher la carte ne la déplace pas : la parcelle voisine doit rester sous le doigt.
- Au rattachement des cépages, la carte montre la parcelle de la ligne en cours. La toucher en désigne une autre ; un bouton confirme, car un toucher ne doit rien enregistrer seul. La consigne et ce bouton sont **au-dessus** de la carte, visibles dès le clic, et la ligne en cours est marquée. Sans parcelle connue, la carte cadre la commune de la ligne. Le contour cadastral est un trait orange **en pointillés**, doublé de sombre : il ne se confond pas avec nos contours et ne se touche pas.
- Boutons « Photo » et « Plan » au choix, « Cadastre » à part : il se pose sur l'un ou l'autre, éteint au départ, sous nos contours.
- Les filtres sont repliés, agissent sur la liste **et** la carte, et ne montrent que les critères qui départagent les parcelles. Leurs choix et leurs nombres suivent les autres filtres posés ; un choix déjà fait reste affiché, même à zéro. La sélection survit au filtre : le compteur dit combien de parcelles choisies sont cachées.
- Fiche d'une parcelle : ses surfaces sont dans un seul bloc de choix, la valeur à droite de chaque option. Le champ de saisie n'apparaît qu'avec « Autre surface ».
- Compteur permanent : « 4 parcelles, 382,00 a ».
- Les petites parcelles sont fréquentes : la zone tactile fait 48 px même si le contour est plus petit, et un groupe se sélectionne en un geste. Il limite aussi la liste, la carte et les filtres à ses parcelles ; plusieurs groupes s'ajoutent. « Effacer les filtres » réaffiche tout sans perdre la sélection.

### Message d'état

| Niveau | Quand | Effet |
|---|---|---|
| Information | Contexte utile, donnée provisoire | Aucun |
| Avertissement | Écart avec l'AMM, champ attendu à l'export | Enregistrement possible |
| Erreur | Donnée illisible ou impossible | Correction nécessaire |

Le message est placé près du champ. Une notification fugitive ne sert qu'à confirmer, jamais à signaler un problème.

### Tableau et registre

En-tête fixe, nombres alignés à droite, unité dans l'en-tête si elle est commune. Sous 720 px, chaque ligne devient un bloc : date et parcelle, puis produit et dose.

### IFT

Le total en grand, puis une barre horizontale par segment, puis le tableau par parcelle et celui des campagnes. Pas de jauge ni de vert et rouge : l'IFT n'est pas une note. Toucher une valeur ouvre son calcul :

> 1,25 kg/ha ÷ 2,5 kg/ha × 80 % de la surface = 0,40

Un résultat fait avec les doses d'une autre campagne porte la mention « Provisoire, doses 2026 ».

### États vides

Ils disent quoi faire : « Aucune parcelle. Importez votre dossier Telepac, ou placez une parcelle sur la carte. »

## 6. Rédaction

- Vouvoiement, phrases courtes, verbes à l'impératif pour les actions.
- Mots du métier : parcelle, bouillie, vendange, mildiou. Un sigle est expliqué à sa première apparition.
- Dates `12/05/2027`, heures `14:30`, surfaces en ares, `382,00 a`, avec espace insécable. Les doses restent par hectare, comme sur l'étiquette.
- Une erreur dit ce qui ne va pas et comment le corriger :

| À éviter | À écrire |
|---|---|
| « SIRET invalide » | « Le SIRET compte 14 chiffres. Il en manque 2. » |
| « Erreur d'import » | « Ce fichier est un ZIP. Dans Telepac, choisissez "Export dossier complet (XML)". » |
| « Dose non conforme » | « 3 kg/ha dépasse la dose autorisée de 2,5 kg/ha. Vous pouvez enregistrer si c'est la dose appliquée. » |

Ne jamais écrire « conforme » à propos d'un traitement. Écrire « complet pour l'export », seule chose que l'application vérifie.

## 7. PDF du registre

A4 paysage, noir sur blanc, lisible une fois photocopié. La première page porte les coordonnées et mentions légales renseignées. L'en-tête répète le nom, le SIRET et la période. Le pied porte la pagination et la date d'édition. Une ligne n'est jamais coupée entre deux pages, et l'en-tête du tableau des parcelles rappelle la date du traitement quand il se poursuit. Les champs manquants sont marqués « manquant » en toutes lettres.

## 8. Accessibilité

- WCAG 2.2 AA, vérifié par un outil automatique et par un parcours complet au clavier.
- Focus visible : anneau `--primary` de 3 px, décalé de 2 px.
- Zoom à 200 % sans perte ni défilement horizontal, hors carte et grands tableaux.
- `prefers-reduced-motion` respecté. Les transitions durent 150 ms au plus et ne portent aucune information.
- Vignettes BBCH : boutons radio natifs, dont l'intitulé reprend le code et le libellé officiel.

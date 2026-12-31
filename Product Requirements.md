# Product Requirements

Registre phytosanitaire numérique auto-hébergé, pour une exploitation viticole française.

- **État** : jalons M0 à M5 livrés. PRO-7, PAR-14 et PAR-15 ajoutés ensuite. La suite est dans [FEUILLE-DE-ROUTE.md](FEUILLE-DE-ROUTE.md)
- **Sources vérifiées le** : 23 décembre 2026
- **Documents liés** : [ARCHITECTURE.md](ARCHITECTURE.md) · [DESIGN-SYSTEM.md](DESIGN-SYSTEM.md) · [CLAUDE.md](CLAUDE.md)

Les affirmations réglementaires portent un niveau de certitude :
**[V]** vérifié dans le texte ou les données source, **[D]** déduction de notre part, **[H]** hypothèse à confirmer.

## 1. Problème

Tout utilisateur professionnel de produits phytopharmaceutiques consigne chaque utilisation dans un registre. Pour les utilisations à partir du 1er janvier 2027, ce registre doit exister dans un format électronique lisible par machine. Un PDF ou un traitement de texte ne suffit pas **[V]** ([notice DGAL][notice], §2.i).

L'exploitant doit donc produire des données structurées et exactes à partir d'un geste fait dehors, au pied du pulvérisateur. La réponse attendue : une saisie courte, préremplie par les référentiels officiels, et un export conforme sans retouche.

### Objectifs

1. Enregistrer un traitement courant en moins d'une minute sur téléphone.
2. Sortir à tout moment un registre conforme, lisible par machine et par un humain.
3. Calculer un IFT identique à celui de l'Atelier de calcul du ministère.
4. Garder les données chez l'exploitant, sur sa propre machine.

### Non-objectifs

- Conseiller un produit, une dose ou une date de traitement.
- Remplacer l'étiquette, l'AMM ou le conseil d'un professionnel.
- Télédéclarer : le registre est conservé et présenté sur demande, il n'est pas transmis d'office **[V]** ([ministère][ministere]).
- Gérer les stocks, la facturation, la météo ou la fertilisation.

## 2. Cadre réglementaire

### 2.1 Échéances

| Date d'utilisation du produit | Échéance du format électronique |
|---|---|
| Avant le 1er janvier 2027 | Conversion facultative |
| Du 1er janvier 2027 au 31 décembre 2029 | Avant le 31 janvier de l'année suivante |
| À partir du 1er janvier 2030 | 30 jours au maximum après l'utilisation |

**[V]** [Arrêté du 24 décembre 2025][arrete], article 4. Ce délai ne concerne que la **conversion** : l'information elle-même doit être consignée « sans tarder » (article 3).

La page du ministère écrit « à partir du 2 janvier 2030 » dans un paragraphe et « 1er janvier 2030 » dans son tableau. Nous suivons l'arrêté.

### 2.2 Autres obligations qui structurent le produit

| Obligation | Source | Conséquence |
|---|---|---|
| Un registre par établissement (SIRET), qu'il traite ou fasse traiter | Art. 2 **[V]** | Le SIRET est la racine des données |
| Conservation d'au moins 5 ans, pérennité et intégrité garanties | Art. 3 **[V]** | Pas de suppression physique, historique des corrections, sauvegardes |
| Communication sans tarder à l'autorité de contrôle ; 10 jours ouvrables au plus pour le format électronique demandé avant échéance | Art. 5 **[V]** | Export disponible à tout moment |
| Le prestataire fournit au bénéficiaire un accès au registre ou une copie | Art. 5 **[V]** | Saisie des traitements d'une ETA ou CUMA ; import de leur fichier en P2 |
| Rentrée anticipée inscrite au registre : moment, lieu, motif, mesures de protection | Annexe I et [arrêté du 4 mai 2017][arrete2017], art. 3 **[V]** | Champs dédiés |

### 2.3 Contrat de données DGAL

La [notice du 22 septembre 2026][notice] fixe des **intitulés de champs** et leurs formats. Elle accepte JSON, XML, CSV, et le tableur s'il permet un export complet **[V]**.

Elle ne publie pas de schéma JSON ni d'enveloppe de fichier **[V]**. Le « fichier au format de la notice » est donc chez nous : une liste de traitements dont les clés sont exactement les intitulés standards. La structure autour est notre choix **[D]**.

Champs d'un traitement de surface (notice §3.1), seul type couvert par la v1 :

| Champ | Format | Obligation | Origine dans l'application |
|---|---|---|---|
| `idTraitement` | texte | oui | généré |
| `idIntervention` | texte | oui | généré ; commun aux produits d'un mélange |
| `siretApplicateur` | 14 chiffres | oui | exploitation, ou prestataire |
| `siretBeneficiaire` | 14 chiffres | si prestation | exploitation |
| `nomProduit` | texte | oui | E-Phy, copié à la saisie |
| `numeroAMMProduit` | 7 chiffres | oui | E-Phy, copié à la saisie |
| `dateIntervention` | jj/mm/aaaa | oui | saisie |
| `heureDebut`, `heureFin` | HH:MM | si requis | saisie |
| `delaiRentree` | HH:MM | si rentrée anticipée | saisie |
| `doseProduitValeur` | 9999.9999 | oui | saisie |
| `doseProduitUnite` | texte | oui | E-Phy, modifiable |
| `volumeDeBouillie`, `uniteBouillie` | 9999.99, texte | si dose par volume ; exporté dès qu'il est connu | saisie |
| `usageCible` | texte | facultatif, **obligatoire en enquête** | usage E-Phy |
| `modeApplication` | texte | facultatif | usage E-Phy |
| `surfaceTraitee`, `surfaceUnite` | 9999.99, ha ou m² | oui | parcelle, modifiable |
| `numIlot`, `numParcelle`, `codeCommuneInsee` | 4, 3 et 5 caractères | si parcelle au RPG | import Telepac |
| `coordonneesGps` | `[-]deg.ddddd , [-]deg.ddddd` (WGS84) | si parcelle hors RPG | point sur la carte |
| `cultureOepp` | texte, code préféré | oui | `VITVI` par défaut |
| `codeBbch` | texte | si pertinent | sélecteur en images |
| `modeDeConduite` | Oui/Non | oui | parcelle (agriculture biologique) |
| `commentaire` | texte | le cas échéant | saisie, rentrée anticipée |

Données complémentaires pour les enquêtes statistiques (notice §4.2) : `campagne`, `pacage`, `surface`, `partSurfaceTraitee`, `usageCible`, `destinationCulture` (raisin de cuve ou de table si `VITVI`), `modeDeCulture`. Pour ces enquêtes, la notice demande du **JSON** **[V]**.

### 2.4 Ambiguïtés des textes et choix retenus

| Sujet | Divergence constatée | Choix v1 |
|---|---|---|
| Surface totale | Notice : `surface`. [Annexe tableur][annexe] : `surfaceParcelle` et `surfaceTotaleUnite` | Export statistique aux noms de la notice ; question à la DGAL |
| Heures | Arrêté : fuseau CET. Notice : heure locale | Heure locale, Europe/Paris |
| `volumeDeBouillie` | 2 décimales dans la notice, 4 dans l'annexe | 2 décimales |
| `codeBbch` | Arrêté : 2 chiffres. Notice : texte, stade principal admis | Code à 2 chiffres ; `Stade N` si l'utilisateur n'est pas plus précis |
| `codeCommuneInsee` | Dit « numérique » | Texte : `2A004` existe, et les zéros de tête comptent |
| `surfaceTraitee` | « ha ou m² », 2 décimales : 40 m² deviendraient 0 ha | `m2` sans arrondi sous 1 ha, `ha` au-delà **[D]** |
| `usageCible` | Facultatif au registre, obligatoire en enquête | Signalé s'il manque, jamais bloquant |
| `numIlot`, `numParcelle` | « Numérique » sur 4 et 3 caractères | Texte complété par des zéros (`0001`, `001`) **[D]** |

## 3. Utilisateurs

| Profil | Contexte | Besoin principal |
|---|---|---|
| Exploitant | Bureau et vigne, téléphone et ordinateur | Être en règle, suivre son IFT, répondre à un contrôle |
| Opérateur (salarié) | Au pied du pulvérisateur, téléphone, soleil, gants | Enregistrer vite et sans erreur |
| Lecteur (conseiller, contrôleur) | Bureau | Consulter ou recevoir un fichier exploitable |

L'ETA ou la CUMA n'a pas de compte en v1. L'exploitant enregistre son intervention avec le SIRET du prestataire.

## 4. Périmètre

- **Culture** : vigne (`VITVI`). Le modèle n'interdit pas les autres, l'interface ne les propose pas.
- **Type de traitement** : surface uniquement (annexe II.A). Les espaces fermés, le traitement de plants et le semis de semences traitées sont hors v1.
- **Échelle** : une instance par exploitation, un ou plusieurs établissements (SIRET), une dizaine de comptes.
- **Territoire** : France métropolitaine (projection Lambert-93).

## 5. Exigences fonctionnelles

Priorités : **P0** indispensable à la v1, **P1** suit de près, **P2** plus tard.

### 5.1 Parcelles et carte

| ID | P | Exigence |
|---|---|---|
| PAR-1 | P0 | Importer le « dossier complet (XML) » exporté de Telepac, et proposer d'en reprendre le numéro PACAGE |
| PAR-2 | P0 | Afficher un aperçu avant import : parcelles créées, modifiées, disparues, ignorées. Rien n'est écrit avant validation |
| PAR-3 | P0 | Conserver îlot, parcelle, commune INSEE, surface, code culture et précision, conduite bio et contour. Surface, culture et bio se corrigent à la main, une parcelle à la fois ou culture et bio pour toute une sélection ; la valeur déclarée reste conservée |
| PAR-4 | P0 | Afficher les parcelles sur fond IGN (photo aérienne ou plan, avec le cadastre par-dessus si on le demande) et sélectionner par la carte ou par une liste |
| PAR-5 | P0 | Créer à la main une parcelle hors RPG avec un point GPS |
| PAR-6 | P0 | Donner un nom d'usage à une parcelle, conservé aux imports suivants |
| PAR-7 | P0 | Versionner le parcellaire par campagne : un nouvel import ne modifie jamais un traitement déjà enregistré. Un traitement copie la description de sa campagne, de vendange à vendange |
| PAR-8 | P1 | Importer le ZIP shapefile « Export îlots et parcelles » |
| PAR-9 | P0 | Regrouper des parcelles (cépage, secteur) et les sélectionner d'un geste, ce qui limite aussi la liste, la carte et les filtres à ces parcelles. Un vignoble morcelé compte des dizaines de petites parcelles |
| PAR-10 | P0 | Nommer les parcelles à l'import : Telepac ne fournit pas de nom |
| PAR-11 | P1 | Filtrer la liste et la carte selon les données importées : nom, îlot, commune, culture, bio, surface, déclarée ou ajoutée à la main, et points à vérifier (écart avec la surface PAC ou celle du casier viticole, correction manuelle, sans nom). Chaque filtre ne propose que ce que les autres laissent possible |
| PAR-12 | P1 | Vérifier chaque mois la liste officielle des communes, ou à la demande. Sans réseau, la dernière liste chargée ou celle livrée avec l'application sert toujours. Une commune disparue garde son nom sur les parcelles, mais n'est plus proposée |
| PAR-13 | P1 | Supprimer une parcelle créée par erreur, tant qu'aucun traitement, même annulé, ne la cite. Sinon, la retirer à partir d'une campagne |
| PAR-14 | P1 | Reprendre les cépages du casier viticole (CVI) : importer le parcellaire planté en CSV, faire confirmer ses colonnes, puis rattacher chaque plantation à une parcelle, par la liste ou sur la carte des îlots. Les cépages et les lieux-dits s'affichent, se cherchent et se filtrent. Un nouvel import garde les rattachements des plantations inchangées |
| PAR-15 | P1 | Proposer une parcelle à chaque référence cadastrale du casier, en superposant le plan cadastral public et les contours Telepac. La carte trace la référence en cours, même sans proposition. L'écran prévient avant l'import de la méthode, des erreurs possibles et de l'envoi des codes de communes. Une proposition n'est enregistrée qu'après validation, un choix fait à la main l'est tout de suite, et le bouton compte les deux. Chaque rattachement se change à la main |
| PAR-16 | P1 | Comparer la surface utilisée à celle du casier viticole, qui donne la surface plantée. Un écart de plus d'un are, ou de plus de 5 %, se signale, et l'exploitant choisit les parcelles où reprendre la valeur du casier. La fiche réunit les surfaces (contour, casier, autre) et coche celle qui sert ; la surface admissible n'y est qu'une information. Rien ne change sans son accord, ni dans les traitements enregistrés. Sans surface pour chaque plantation rattachée, pas de comparaison |

**Acceptation PAR-1** : sur un export réel, le nombre de parcelles est celui du dossier PAC et chaque surface admissible est reprise à l'are près ; chaque contour se superpose à la photo aérienne ; un fichier invalide produit un message qui dit quel fichier récupérer et où.

### 5.2 Produits

| ID | P | Exigence |
|---|---|---|
| PRO-1 | P0 | Charger le catalogue E-Phy depuis data.gouv.fr, avec mise à jour hebdomadaire et manuelle |
| PRO-2 | P0 | Rechercher par nom, second nom commercial ou AMM, avec tolérance aux accents et fautes légères |
| PRO-3 | P0 | Chercher dans tout le catalogue. Les produits professionnels qui ont un usage vigne passent devant ; les autres disent « sans usage sur la vigne » ou « gamme jardin » |
| PRO-4 | P0 | Préremplir l'unité, la cible et le mode d'application depuis l'usage choisi |
| PRO-5 | P0 | Continuer à fonctionner sans réseau sortant avec le dernier catalogue chargé, dont la date est affichée |
| PRO-6 | P1 | Avertir : produit retiré ou fin d'utilisation dépassée, dose ou nombre d'applications dépassé, stade hors plage. Le délai avant récolte est affiché, pas contrôlé : la date de vendange n'est pas connue |
| PRO-7 | P1 | Afficher le délai de rentrée, les ZNT et les conditions d'emploi. À la saisie, le plus long délai de la cuve, avec la date et l'heure de rentrée possible si l'heure de fin est connue |
| PRO-8 | P1 | « Mes produits » : liste de favoris propre à chaque compte, affichée avant toute recherche. À la saisie, les derniers produits utilisés suivent les favoris |
| PRO-9 | P1 | « Mes produits » commence par les produits de la campagne choisie dans l'en-tête (ADM-13) : nombre de passages, et nombre d'applications par cible comparé au maximum autorisé |
| PRO-10 | P1 | Saisir une substance de base (prêle, ortie…), qui n'a pas d'AMM, sans la traiter comme un produit incomplet. Pas encore livré : la règle est à confirmer, voir §9 |

Un avertissement **n'empêche jamais l'enregistrement**. Le registre décrit ce qui a été fait, y compris une erreur.

Les données E-Phy ouvertes ne sont pas opposables : l'interface le rappelle et cite « Données E-Phy - Anses » avec leur date.

### 5.3 Saisie d'une intervention

| ID | P | Exigence |
|---|---|---|
| INT-1 | P0 | Saisir une intervention : date, parcelles, un ou plusieurs produits, stade, applicateur |
| INT-2 | P0 | Produire un traitement par couple produit × parcelle, relié par `idIntervention` |
| INT-3 | P0 | Choisir le stade BBCH de la vigne parmi des illustrations, avec code et libellé officiels |
| INT-4 | P0 | Ajuster la surface traitée par parcelle, en ares ou en pourcentage |
| INT-5 | P0 | Saisir une dose par hectare ou par hectolitre ; dans ce cas, le volume de bouillie devient obligatoire. À l'hectare, il n'est pas demandé, sauf si la dose autorisée est par hectolitre : il sert alors à comparer, sans être obligatoire. Un volume déjà noté reste visible |
| INT-6 | P0 | Enregistrer un traitement réalisé par un prestataire (SIRET applicateur et bénéficiaire) |
| INT-7 | P0 | Déclarer une rentrée anticipée : délai, moment, lieu, motif, mesures |
| INT-8 | P0 | Corriger ou annuler, en conservant l'ancienne version, l'auteur et la date |
| INT-9 | P0 | Dupliquer une intervention passée |
| INT-10 | P0 | Conserver la saisie en cours en cas de perte de réseau ou de fermeture de l'onglet |
| INT-11 | P1 | Enregistrer hors ligne et synchroniser au retour du réseau |
| INT-12 | P1 | Rappeler l'échéance du 31 janvier s'il reste des brouillons |
| INT-13 | P1 | Numéroter les traitements de chaque exploitation dans l'ordre d'enregistrement, en repartant à 1 à chaque campagne, de vendange à vendange. La liste est par campagne. Une correction garde le numéro, sauf si la nouvelle date change la campagne. Noter une fin de vendange plus tard ne renumérote rien. Une annulation ne le libère pas. Une nouvelle saisie annonce le prochain |

**Règle de mélange** : trois produits sur quatre parcelles donnent une intervention et douze traitements.

**Minimum pour enregistrer** : une date passée, une parcelle, un produit avec sa dose et son unité, et le volume de bouillie si la dose est par hectolitre. Le reste est signalé « à compléter pour l'export ». Une saisie plus incomplète se garde en brouillon, hors du registre.

**Délai de rentrée** : celui de l'autorisation, 6 heures en plein champ à défaut, 24 ou 48 heures selon les mentions de danger **[V]** (même arrêté, article 3, II et III, relu le 25 décembre 2026). La phrase d'E-Phy est toujours montrée quand elle ne se résume pas en heures. Pour un mélange, le plus long délai est retenu **[D]**.

**Zones non traitées** : 5 mètres au moins des points d'eau si l'étiquette n'en donne pas ; en vigne, 10 ou 20 mètres des lieux habités si l'autorisation n'en fixe pas **[V]** (articles 12, 14-1 et 14-2). La distance réelle n'est pas contrôlée : l'application ne connaît ni les cours d'eau, ni les habitations.

**Rentrée anticipée** : le registre mentionne « le moment de la rentrée, le lieu, le motif » et les mesures limitant l'exposition **[V]** ([arrêté du 4 mai 2017][arrete2017], article 3, VI, consulté le 24 décembre 2026).

**Nombre d'applications** : compté par parcelle, par produit et par usage (cible et mode) sur l'année civile **[H]**. E-Phy ne précise pas la période. L'intervalle minimal se compare aux applications du même usage. « Mes produits » (PRO-9) compte de la même façon, mais sur la campagne, de vendange à vendange **[H]** : la parcelle la plus traitée est comparée au maximum, car le total des passages de l'exploitation ne s'y compare pas.

**Acceptation INT-1** : un traitement courant (dernières parcelles, produit favori) s'enregistre en moins de 60 secondes et 12 interactions sur un téléphone de 360 px de large. Mesuré par un test : 6 interactions.

### 5.4 IFT

| ID | P | Exigence |
|---|---|---|
| IFT-1 | P0 | Calculer l'IFT de chaque traitement avec les doses de référence de sa campagne |
| IFT-2 | P0 | Agréger par parcelle, puis pour l'exploitation en pondérant par la surface |
| IFT-3 | P0 | Séparer herbicides, fongicides, insecticides-acaricides, autres et biocontrôle |
| IFT-4 | P0 | Expliquer chaque valeur : dose appliquée, dose de référence, surface, règle de repli |
| IFT-5 | P0 | Marquer comme provisoire un calcul fait avec les doses d'une campagne antérieure |
| IFT-6 | P1 | Comparer les campagnes |
| IFT-7 | P2 | Obtenir l'IFT signé de l'API du ministère, sur action explicite de l'utilisateur |

Règles de calcul, issues du [guide méthodologique][guideift] et contrôlées sur l'API v5 du ministère le 23 décembre 2026 **[V]** :

1. `IFT = dose appliquée / dose de référence × part de surface traitée`.
2. La dose de référence à la cible est prioritaire. À défaut, la dose à la culture s'applique.
3. Sans dose de référence, sans dose saisie, ou si les unités ne sont pas convertibles, l'IFT vaut 1 multiplié par la part de surface traitée.
4. Une dose par hectolitre est convertie avec le volume de bouillie par hectare.
5. Chaque passage compte. Un mélange de deux produits compte pour deux traitements.
6. Un produit de biocontrôle va dans le segment biocontrôle, quelle que soit sa fonction.
7. En vigne, rodenticides, répulsifs et taupicides sont exclus, sauf si le ministère leur a donné une dose de référence : son API les compte alors. La dévitalisation des souches est comptée.
8. L'IFT n'est jamais plafonné à 1.
9. Les plants et boutures ont leurs propres doses de référence.
10. Un permis de commerce parallèle est cherché sous son propre numéro d'AMM.

Les règles 7, 9 et 10 ont été contrôlées sur l'API le 25 décembre 2026.

Deux points restent à confirmer auprès du ministère :

- **Adjuvants [D]** : aucun des 304 adjuvants d'E-Phy n'a de dose de référence vigne en 2026. La règle 3 les compterait chacun pour 1, ce qui gonflerait l'IFT. Nous les excluons.
- **Campagne [H]** : elle va de la récolte *n-1* à la récolte *n* **[V]**. L'application demande la date de fin de vendange. Sans elle, la bascule se fait au 1er novembre et le bilan l'indique. Certaines parcelles peuvent avoir leur propre date, par exemple en vendanges tardives.

**Acceptation IFT-1** : tous les cas du tableau de référence d'[ARCHITECTURE.md](ARCHITECTURE.md#7-moteur-ift) donnent la valeur de l'API du ministère.

### 5.5 Exports

| ID | P | Exigence |
|---|---|---|
| EXP-1 | P0 | En un clic, un ZIP contenant le PDF, le JSON et le CSV du registre pour la période et le SIRET choisis |
| EXP-2 | P0 | PDF lisible : identité, coordonnées et mentions légales de l'établissement (ADM-6), période, traitements par date, pagination, date d'édition |
| EXP-3 | P0 | JSON et CSV : intitulés exacts de la notice, un traitement par entrée, une information par champ |
| EXP-4 | P0 | Avant export, lister les traitements incomplets avec un lien pour corriger chacun |
| EXP-5 | P0 | Exporter malgré des lacunes, en les signalant dans le PDF et à l'écran |
| EXP-6 | P1 | Export JSON « enquête statistique » |
| EXP-7 | P1 | Bilan IFT en PDF et CSV |
| EXP-8 | P2 | Importer le fichier d'un prestataire ou le [tableur du ministère][tableur] |

Le PDF seul n'est pas le registre électronique : l'écran d'export le dit et fournit toujours le fichier structuré avec lui.

### 5.6 Administration

| ID | P | Exigence |
|---|---|---|
| ADM-1 | P0 | Comptes locaux avec rôles exploitant, opérateur et lecteur |
| ADM-2 | P0 | Établissements et prestataires, SIRET contrôlé (14 chiffres et clé) |
| ADM-3 | P0 | Sauvegarde quotidienne automatique, téléchargement et restauration documentée |
| ADM-4 | P0 | Page d'état : dernière sauvegarde et ses erreurs (M0), date et erreurs de synchronisation des référentiels (avec leur premier import) |
| ADM-5 | P1 | Recherche d'une entreprise au fil de la frappe, par nom, commune ou SIRET, pour remplir un établissement. Saisie manuelle toujours possible |
| ADM-6 | P0 | Coordonnées et mentions légales de l'établissement, facultatives, pour l'en-tête des PDF : adresse, siège, forme juridique, capital, RCS, TVA, NAF, téléphone, courriel |
| ADM-7 | P1 | Page Réglages, qui réunit établissements, comptes, sauvegardes et données officielles. Les listes et les actions y sont directement ; seules les fiches à remplir s'ouvrent à part. Chacun n'y voit que ce que son rôle permet |
| ADM-8 | P1 | Supprimer un établissement créé par erreur, tant qu'aucun traitement, même annulé ou corrigé depuis, ni aucun brouillon ne le cite. Les parcelles d'une exploitation partent avec elle. Sinon, l'archiver. Une exploitation qui a des parcelles, des traitements ou des brouillons ne peut pas devenir prestataire : son registre ne serait plus exportable |
| ADM-9 | P1 | Configuration pas à pas, réservée à l'exploitant : exploitation, parcelles et, si on le veut, cépages, produits habituels, comptes et prestataires. Elle s'ouvre seule tant qu'il n'y a pas d'exploitation. Le reste peut être passé, et repris depuis Réglages. L'avancement se déduit des données, il n'est pas noté à part |
| ADM-10 | P1 | Dans l'en-tête, sur toutes les pages : un bouton pour le thème, gardé sur l'appareil, et un bouton au nom de la personne connectée, pour ouvrir « Mon compte » ou se déconnecter. Dans « Mon compte », chacun, quel que soit son rôle, change son nom et son mot de passe. Le rôle reste à l'exploitant, et les traitements déjà enregistrés gardent le nom d'alors |
| ADM-11 | P1 | Page d'accueil en tuiles : délais de rentrée en cours, derniers traitements et brouillons, produits habituels et leur situation, parcelles, IFT de la campagne, export à compléter, et sauvegarde pour l'exploitant. Un délai qui ne peut pas être calculé (heure de fin ou délai inconnu) reste affiché tant qu'il peut courir : au plus tard minuit, plus le délai de la cuve ; si celui d'un produit n'est pas connu, la plus longue durée citée, 48 heures au moins |
| ADM-12 | P1 | Authentification désactivable par une variable d'environnement, sans condition d'adresse. Ni compte à créer, ni écran de connexion : chacun entre avec le premier compte exploitant actif, créé au besoin. L'écran des comptes le rappelle |
| ADM-13 | P1 | Dans l'en-tête, choisir la campagne consultée. Traitements, produits utilisés, parcelles, IFT, export et tuiles de l'accueil la suivent ; elle tient d'une page à l'autre, pas à la réouverture. Par défaut, la dernière campagne traitée ou importée de Telepac. Une campagne passée est signalée, et corriger une parcelle y affiche un avertissement. Le choix ne décide jamais de la campagne d'un traitement : c'est sa date. Délais de rentrée, brouillons et cépages n'en dépendent pas, et l'export propose la campagne choisie, avec des dates modifiables. Une campagne s'écrit par la seule année de sa récolte : « Campagne 2026 » |
| ADM-14 | P1 | Numéroter les versions de l'application, en trois nombres, et afficher le numéro installé dans Réglages, « À propos », pour tous les rôles. Une release GitHub publie l'image sous son numéro et sous `latest`. Des liens mènent aux nouveautés et au code source. L'application ne vérifie pas elle-même s'il existe une version plus récente |

## 6. Exigences non fonctionnelles

| Domaine | Exigence |
|---|---|
| Hébergement | Un conteneur Docker sur un NAS, un mini-PC ou un VPS ; 1 Go de RAM suffit **[H]** |
| Navigateurs | Deux dernières versions de Chrome, Firefox, Safari et Edge, mobile compris |
| Performance | Recherche de produit en moins de 200 ms, export de 1 000 traitements en moins de 10 s sur l'instance |
| Autonomie | Saisie, consultation, calcul et export fonctionnent si tous les services externes sont en panne |
| Vie privée | Aucune télémétrie. Aucune donnée du registre n'est envoyée à un tiers, sauf le texte tapé dans la recherche d'entreprise (ADM-5), la zone de carte affichée, vue par l'IGN (PAR-4), et les codes des communes du casier viticole, demandés au service du cadastre (PAR-15) |
| Accessibilité | WCAG 2.2 niveau AA |
| Intégrité | Historique non modifiable depuis l'application, conservation de 5 ans au moins |
| Langue | Français |

Le fond de carte fait exception à l'autonomie : le navigateur demande ses tuiles à l'IGN, qui voit donc la zone consultée. Hors réseau, les contours s'affichent sans fond.

## 7. Jalons

| Jalon | Contenu | Terminé quand |
|---|---|---|
| M0 Socle | Conteneur, comptes, établissements, sauvegarde | Une restauration complète a été testée |
| M1 Référentiels | E-Phy, doses IFT, cultures OEPP, stades BBCH | Une synchronisation en échec laisse les anciennes données utilisables |
| M2 Parcellaire | Import Telepac, carte, hors RPG | Validé sur un export réel |
| M3 Saisie | Interventions, stades en images, corrections | L'acceptation INT-1 est tenue sur téléphone |
| M4 Exports | JSON, CSV, PDF, contrôle de complétude | Chaque champ de la notice est couvert par un test |
| M5 IFT | Calcul, bilan, explications | L'acceptation IFT-1 est tenue |

M0 à M4 suffisent pour être en règle. L'ordre place donc l'export avant l'IFT.

## 8. Risques

| Risque | Effet | Réponse |
|---|---|---|
| Le format XML de Telepac change d'une campagne à l'autre | Import cassé | Analyseur tolérant, tests sur exports réels anonymisés, saisie manuelle toujours possible |
| La DGAL publie un schéma JSON ou révise la notice | Export à adapter | Module d'export isolé et versionné, registre interne indépendant du format |
| L'API IFT change d'adresse, comme `alim.agriculture.gouv.fr` qui ne répond plus | Doses non mises à jour | Copie locale, adresse configurable, import CSV manuel |
| Doses 2026/2027 non publiées (erreur 404 au 23 décembre 2026) | IFT provisoire | Repli sur 2025/2026, puis recalcul |
| Perte de la machine de l'exploitant | Perte d'un registre obligatoire | Sauvegarde hors machine demandée à l'installation |

L'État annonce aussi une application gratuite pour début 2027 et diffuse déjà un tableur. Notre valeur tient à l'import du parcellaire, à l'IFT intégré et à l'auto-hébergement.

## 9. Décisions et questions ouvertes

Décidé :

- **Ordre de la suite** : [feuille de route](FEUILLE-DE-ROUTE.md) (25 décembre 2026).
- **Licence du code** : AGPL-3.0 (31 décembre 2026).
- **Hors-ligne complet (INT-11)** : après la v1 (23 décembre 2026). La v1 conserve la saisie en cours si le réseau coupe (INT-10).

Hypothèse retenue, sauf avis contraire du porteur du projet :

- **[H]** Une instance sert une seule exploitation.

À poser à l'administration : noms des champs de surface, enveloppe JSON attendue, traitement des adjuvants dans l'IFT, présence des substances de base au registre et dans l'IFT.

[arrete]: https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000053228465
[arrete2017]: https://aida.ineris.fr/reglementation/arrete-040517-relatif-a-mise-marche-a-lutilisation-produits-phytopharmaceutiques
[ministere]: https://agriculture.gouv.fr/le-registre-dutilisation-des-produits-phytopharmaceutiques-au-format-electronique
[notice]: https://agriculture.gouv.fr/telecharger/156242
[annexe]: https://agriculture.gouv.fr/telecharger/156245
[tableur]: https://agriculture.gouv.fr/telecharger/157498
[guideift]: https://static.data.gouv.fr/resources/doses-de-reference-indicateur-de-frequence-de-traitements-phytosanitaires/20180528-110701/IFT_manuel_V3_avril_2018.pdf

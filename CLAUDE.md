# CLAUDE.md

Registre phytosanitaire auto-hébergé pour la viticulture française. Le registre produit est un document réglementaire : une donnée fausse ou perdue a des conséquences pour l'exploitant.

**État** : socle M0 livré (comptes, établissements, sauvegardes, conteneur). Ajout ensuite : recherche d'entreprise (ADM-5), coordonnées et mentions légales (ADM-6). M1 livré : catalogue E-Phy, doses IFT, cultures et stades, recherche de produits. M2 livré : import Telepac, carte, parcelles hors RPG, groupes. M3 livré : interventions, stades en images, corrections, brouillons. M4 livré : export ZIP (PDF, JSON, CSV) et contrôle de complétude. M5 livré : bilan IFT par campagne, explications, date de fin de vendange, bilan PDF et CSV, JSON d'enquête statistique. Ajout ensuite : délai de rentrée et ZNT (PRO-7), cépages du casier viticole (PAR-14), rattachés d'après le plan cadastral (PAR-15), surfaces en ares et comparées au casier (PAR-16), campagne choisie dans l'en-tête (ADM-13), numéro de version (ADM-14). La suite est dans `FEUILLE-DE-ROUTE.md`.

## À lire avant de coder

- `Product Requirements.md` : quoi et pourquoi. Les exigences ont un identifiant (`PAR-1`, `INT-2`…).
- `ARCHITECTURE.md` : comment. Particularités des sources externes au §6, cas de test IFT au §7, export au §8.
- `DESIGN-SYSTEM.md` : avant tout travail d'interface.

Si le code et un document divergent, corriger l'un des deux dans le même commit.

## Règles à ne pas enfreindre

1. **Ne jamais supprimer ni réécrire un traitement enregistré.** Corriger crée une révision, annuler change le statut.
2. **Ne jamais bloquer l'enregistrement d'un fait réel.** Dose dépassée ou produit retiré : avertir, puis enregistrer.
3. **Copier, ne pas référencer.** Nom, AMM, SIRET et localisation sont figés dans le traitement.
4. **Pas de flottant** pour les doses, surfaces et IFT : `Decimal`.
5. **SIRET, AMM, INSEE, îlot et parcelle sont du texte.** `2A004` et `0001` doivent survivre.
6. **Intitulés DGAL à l'identique** (`numeroAMMProduit`, `codeBbch`…), et seulement dans `adapters/dgal/`.
7. **Aucun appel réseau pendant une saisie, un calcul ou un export.** Les référentiels sont lus en local. Exceptions : la recherche d'entreprise (ADM-5) et le plan cadastral (PAR-15), dont la panne ne bloque rien.
8. **Aucune donnée du registre vers un tiers.** Ni télémétrie, ni CDN, ni police distante. Exceptions, annoncées à l'écran : le texte tapé dans la recherche d'entreprise (ADM-5), la zone affichée, vue par l'IGN qui fournit le fond de carte (PAR-4), et les codes des communes du casier viticole, demandés au service du cadastre (PAR-15).
9. **Pas de rapprochement approximatif silencieux** entre cibles, produits ou unités. Sans correspondance, appliquer la règle de repli et l'afficher.

## Pièges connus

- E-Phy : la colonne `identifiant usage lib court` contient le **code**, `identifiant usage` le **libellé**.
- La vigne est `VITVI` (OEPP), `27001` (DGAL) et `1194` (API IFT).
- Un adjuvant n'a pas de dose de référence : l'exclure de l'IFT, ne pas le compter pour 1.
- `Volume_Max_Bouillie` figure dans les doses IFT, mais l'API officielle ne l'applique pas au calcul.
- E-Phy : un produit « autorisé » peut avoir tous ses usages vigne retirés. Lire `usage_vigne`, pas seulement `autorise`.
- E-Phy : le délai de rentrée est une phrase libre. Passer par `services/produits.rentree`, qui dit « inconnu » plutôt que 6 heures à tort. Les colonnes ZNT sont incomplètes : afficher aussi les phrases.
- CVI : colonnes du CSV des douanes relevées sur un seul export, non documentées. Ne pas figer leurs noms, l'utilisateur les confirme. La référence cadastrale contient la section.
- Plan cadastral : le lire ligne à ligne (`adapters/cadastre.py`), une grande ville dépasse 25 Mo. Il ne donne que des propositions, jamais un rattachement enregistré seul.
- Écriture en base : `app.state.ecriture` (`BEGIN IMMEDIATE`). `lecture` ne sert qu'à lire.
- IFT : un permis de commerce parallèle utilise les doses de **son** numéro d'AMM, pas celles du produit de référence. Les plants (`Trt Plants Boutures`) ont leurs doses à part (`TS`).
- L'IFT n'est pas plafonné à 1. Le biocontrôle prime sur les autres segments.
- La campagne va de vendange à vendange. Un cuivre d'octobre peut compter pour l'année suivante, et une parcelle peut avoir sa propre fin de vendange : passer par `Vendanges.pour`.
- Telepac : plusieurs versions de XML, encodages anciens, coordonnées en Lambert-93. `surface-admissible` est en **ares** entiers, `campagne` vaut « Courante », la commune est portée par l'îlot.
- Parcelles : une description vaut jusqu'à la suivante. Passer par `version_en_vigueur`, et lire `surface_m2`, `precision_retenue` et `bio_retenu`, qui tiennent compte des corrections manuelles.
- Campagne consultée : dans le front, passer par `AvecCampagne` ou `useAnnee` (ADM-13), jamais par l'adresse. Elle ne sert qu'à consulter : la date d'un traitement décide de la sienne.
- Surfaces : m² en base, ares à l'écran, `ha` ou `m2` dans l'export DGAL, doses par hectare. Un ancien brouillon porte `unite: "ha"` : le lire tel quel.
- `revision`, `intervention` et `traitement` ont des déclencheurs SQL. Une migration qui recrée l'une de ces tables les perd : les recréer.
- Pas de `crypto.randomUUID` dans le front : il n'existe pas sur l'adresse `http://` d'un NAS. Utiliser `identifiant()`.
- Ne pas garder un référentiel entier en mémoire : un petit NAS l'écrit sur son disque et la page suivante attend. Le chercher en SQL.
- PDF : le texte saisi passe par `sur` (`adapters/pdf.py`) avant un `Paragraph`, sinon ReportLab y lit des balises.
- Une notice de la DGAL n'est pas un schéma : la structure du JSON est notre choix.

## Réglementation

- Ne pas affirmer une règle de mémoire. Lire le texte, donner le lien et la date de consultation.
- Distinguer ce qui est vérifié, déduit et supposé, comme dans le PRD (**[V]**, **[D]**, **[H]**).
- Légifrance refuse les requêtes automatiques. [AIDA (Ineris)](https://aida.ineris.fr/reglementation/arrete-241225-relatif-a-tenue-registres-dutilisation-produits-phytopharmaceutiques) reprend l'arrêté.
- Une nouvelle version de la notice donne un nouveau module d'export. L'ancien reste.

## Conventions

- Interface, documentation, messages de commit et vocabulaire métier en **français**.
- Dans le code : termes métier en français sans accent (`traitement`, `parcelle`, `dose_reference`), termes techniques en anglais (`service`, `adapter`).
- `domain/` reste pur : ni base, ni HTTP, ni framework.
- Une exigence livrée cite son identifiant dans le commit et dans le test qui la couvre.
- Pas de nouvelle dépendance sans raison écrite dans le commit.

## Tests attendus

- **IFT** : tous les cas de référence d'`ARCHITECTURE.md` §7.
- **Export** : un test par champ de la notice (présence, format, omission), plus un aller-retour JSON.
- **Imports** : fichiers réduits dans `tests/fixtures/`, avec variantes de format et cas invalides.
- **Interface** : le parcours de saisie sur un écran de 360 px.

Les exports Telepac contiennent PACAGE, SIRET, noms, courriel et assureur ; ceux du casier viticole, le numéro CVI et les références cadastrales. **Anonymiser avant tout commit** : identifiants remplacés, géométries déplacées.

## Commandes

Backend, depuis `backend/` :

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
REGISTRE_DONNEES=/tmp/registre uv run python -m app.cli servir
```

Front, depuis `frontend/` (`npm run dev` relaie `/api` vers le port 8000) :

```bash
npm ci
npm run dev
npm test
npm run build
npm run e2e
```

`npm run e2e` démarre de vraies instances : il lui faut `backend/.venv` et un `npm run build` à jour. `backend/tests/faux_ministere.py` y remplace les sources officielles.

`.github/workflows/image.yml` relance ces contrôles à chaque envoi et essaie l'image. Il ne la publie sur `ghcr.io` que lors d'une release GitHub, sous son numéro et sous `latest`. Les actions sont figées par empreinte. `compose.yaml` est destiné à être collé dans un NAS : il ne contient ni `build` ni variable. Image locale :

```bash
docker build -t ghcr.io/tonio6797/registre-phytosanitaire-numerique:latest .
```

Comparer le moteur IFT à l'API du ministère, avec des valeurs fictives (hors CI) :

```bash
REGISTRE_ESSAI_API_IFT=1 uv run pytest tests/test_ift.py -k api_du_ministere
```

Migration : ajouter un fichier numéroté dans `backend/app/db/migrations/versions/`. Un test compare les migrations aux modèles. Elles s'appliquent au démarrage, après une sauvegarde.

Nouvelle version (ADM-14) : décrire les changements pour l'exploitant en tête de `NOUVEAUTES.md`, sous `## X.Y.Z`, puis changer le numéro depuis `backend/` :

```bash
uv version X.Y.Z
```

Premier nombre : l'exploitant a quelque chose à faire. Deuxième : une fonction s'ajoute. Troisième : corrections seulement. Une fois sur `main`, une release GitHub `vX.Y.Z`, créée sur demande seulement, publie l'image. Reprendre la section de `NOUVEAUTES.md` comme texte de la release.

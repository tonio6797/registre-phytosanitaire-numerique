"""Cibles d'E-Phy et noms correspondants dans la liste des doses IFT (IFT-1).

Tenue à la main. Une cible absente d'ici et de la liste IFT utilise la dose à la culture, et l'écran
le dit : aucun rapprochement par ressemblance.

Établie le 25 décembre 2026 : pour chaque cible d'E-Phy, le nom IFT est celui que portent les mêmes
produits, le plus souvent avec la même dose (« Cicadelles (1) » : 33 produits sur 35).
"""

CORRESPONDANCE = {
    "Désherbage": "Adventices",
    "Cicadelles (1)": "Cicadelles",
    "Autres cicadelles": "Cicadelles autres que de la flavescence dorée",
    "Bactériose(s)": "Bactéries",
    "Stimul. Déf. Plantes - Maladies": "Stimul. Déf. Naturelles",
    # Seule l'apostrophe change.
    "Champignons producteurs d'ota": "Champignons producteurs d’ota",
    "Régul. Croiss. Org. Aériens": "Régulation croissance",
    "Act. Qual. Fruits": "Régulation croissance",
    "Act. Nouaison": "Régulation croissance",
    "Act. Chute Fruits": "Régulation croissance",
    "Act. Rhizogénèse": "Régulation croissance",
}

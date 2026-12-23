# Agent IA de reporting en suivi-évaluation

Cet agent part d'un export KoboToolbox, contrôle la qualité des données, calcule les indicateurs, les compare aux cibles et rédige un rapport Word.

*An AI agent for M&E reporting: it picks analysis tools, computes indicators with confidence intervals, and has every number in its narrative checked against tool outputs before the Word report is written.*

## Le problème

Le rapport de suivi demande chaque mois les mêmes tâches : nettoyer, calculer, comparer, rédiger. Un modèle de langage peut aider à rédiger, mais il ne doit jamais inventer un chiffre dans un rapport destiné à un bailleur.

## Principe

**L'agent choisit, les outils calculent, un contrôle vérifie.**

1. Le modèle décide quelles analyses lancer parmi trois outils : qualité des données, indicateurs, résultats par région ou par sexe.
2. Les calculs sont faits en Python, jamais par le modèle.
3. Chaque nombre du commentaire est comparé aux résultats des outils. Un nombre inconnu est renvoyé pour correction. Après deux corrections infructueuses, un texte standard le remplace.
4. Les analyses indispensables sont lancées même si le modèle les oublie.
5. Toutes les analyses sont conservées dans `journal_agent.json`.

Sans modèle de langage, l'agent suit un plan d'analyse fixe et produit le même rapport avec un texte standard.

## Exemple

Sur l'enquête fictive fournie, 426 fiches reçues et 399 retenues :

| Indicateur | Référence | Valeur (intervalle à 95 %) | Cible | Statut |
|---|---:|---:|---:|---|
| Accès à un point d'eau | 52 % | 76,2 % (71,8 à 80,1) | 75 % | non concluant |
| Lavage des mains au savon | 38 % | 65,2 % (60,4 à 69,7) | 65 % | non concluant |
| Latrine fonctionnelle | 41 % | 54,9 % (49,9 à 59,7) | 70 % | non atteinte |
| Satisfaction | 60 % | 84,2 % (80,3 à 87,5) | 80 % | atteinte |

« Non concluant » veut dire que la cible se trouve dans l'intervalle de confiance : l'échantillon ne permet pas de trancher.

L'agent a aussi retrouvé les erreurs glissées volontairement dans les données, dont 12 entretiens trop courts, tous réalisés par l'enquêteur E04. Le rapport complet se trouve dans `resultats/rapport.docx`.

## Utilisation

```bash
pip install -r requirements.txt
python src/rapport.py donnees/export_kobo_demo.csv
python -m pytest
```

Avec un modèle local, sans envoi des données sur internet : installez [Ollama](https://ollama.com) et un modèle qui gère les outils, par exemple `ollama pull mistral-nemo`, puis ajoutez `--modele mistral-nemo`.

Pour vos données : l'export doit contenir `_uuid`, `start`, `end`, `consentement`, `age`, `region`, `sexe` et des indicateurs codés oui/non. Les indicateurs et leurs cibles se règlent dans `donnees/cibles.csv`.

## Limites

- Les données de démonstration sont **fictives**, créées par `src/simuler.py`.
- Le comportement de l'agent est testé avec un modèle simulé. La qualité d'un vrai modèle n'a pas été mesurée.
- Le contrôle porte sur les nombres. Il ne détecte pas une phrase fausse sans chiffre, ni un nombre exact attribué au mauvais indicateur : une relecture humaine reste nécessaire.
- Les intervalles supposent un échantillon aléatoire simple. Une enquête en grappes demande des intervalles plus larges.
- Seuls les indicateurs oui/non sont pris en charge.

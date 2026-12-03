# Guide de soutenance — démonstration en 10 minutes

Objectif : montrer la chaîne complète exigences → génération IA → validation humaine →
exécution Selenium → rapport, sans temps mort et sans résultat simulé.

## Préparation (5 minutes avant la soutenance)

```powershell
cd $HOME\Documents\intelligent-software-testing-ai
.\.venv\Scripts\Activate.ps1

# 1. Données fraîches et déterministes
python scripts\init_demo.py --reset

# 2. Vérifier que Gemini répond (facultatif mais rassurant)
python -c "from istai.llm.gemini_client import GeminiClient; c=GeminiClient(); print('configuré:', c.configured, c.masked_key())"

# 3. Ouvrir deux terminaux : plateforme + application cible
streamlit run app.py
```

Ouvrir dans le navigateur : **http://localhost:8501** (plateforme) et
**http://127.0.0.1:5000** (application cible, terminal 2 : `python -m target_app.app`).

Vérifications préalables recommandées :

```powershell
python scripts\smoke_test_ui.py     # les 9 pages s'affichent
pytest tests -q                     # 147 tests unitaires
```

---

## Déroulé minuté

### 0:00 – 1:00 · Contexte et architecture (page Tableau de bord)

- Deux applications : la To-Do List testée, la plateforme qui teste.
- 6 User Stories, 30 cas de test, 30 scénarios automatisés, 4 suites.
- Montrer les 5 indicateurs du tableau de bord et le schéma du processus en 5 étapes.

### 1:00 – 2:30 · Exigences (page User Stories)

- Ouvrir **US-03 — Ajout de tâches** : 5 critères d'acceptation, 3 règles métier.
- Souligner que les User Stories sont **stables** : elles ne sont pas recréées à chaque
  exécution (le seed est idempotent).
- Modifier un critère puis enregistrer : le bandeau « régénération recommandée » apparaît.
  *Annuler la modification* (ou revenir en arrière en réenregistrant le texte d'origine).

### 2:30 – 4:30 · Generate Tests (page Génération des tests)

- Cliquer sur **Prévisualiser le prompt** : rôle ISTQB, contraintes de couverture, schéma
  JSON strict, catalogue des scénarios automatisables.
- Sélectionner **US-03** et **US-05**, 5 cas par User Story, puis **Generate Tests**.
- Lire le message de succès (nombre de cas, modèle, identifiant de génération) et l'historique
  des générations.
- Insister : la génération est **persistée** ; elle ne sera pas refaite au moment de
  l'exécution.

> Sans clé Gemini : la page affiche un message explicite et l'on passe directement à la suite.
> Les 30 cas de démonstration restent disponibles.

### 4:30 – 5:30 · Validation humaine (page Validation des tests)

- Filtrer sur **À valider** : montrer `TC-US03-005` (échappement HTML) et `TC-US05-005`
  (identifiant inconnu).
- Accepter `TC-US03-005` avec un commentaire, refuser `TC-US05-005` en justifiant.
- Montrer qu'un cas refusé n'est **plus exécutable** ; les compteurs changent.

### 5:30 – 6:30 · Cas de test et exports (page Cas de test)

- Filtres par statut / User Story / suite.
- Télécharger **JSON** puis **CSV** : ouvrir le CSV dans Excel pour montrer les 10 champs
  obligatoires (identifiant, User Story, objectif, préconditions, données, étapes, résultat
  attendu, type, technique, critère couvert).

### 6:30 – 8:00 · Run Tests (page Exécution des tests)

- Suite **Tests fonctionnels**, navigateur **Chrome**, tous les cas validés.
- Cliquer **Run Tests** : la plateforme démarre une instance isolée de la cible, lance pytest,
  lit le rapport JUnit et enregistre chaque résultat.
- Commenter les compteurs (total / réussis / échecs / ignorés) et la durée.
- Ouvrir le **journal pytest** pour prouver que l'exécution est réelle.

### 8:00 – 9:00 · Les quatre suites (page Suites de tests)

- Montrer les 4 blocs : nombre de cas et nombre de scénarios automatisés par suite.
- Suite cross-browser : 6 scénarios × 2 navigateurs.
- Suite responsive : 3 viewports, contrôle du débordement horizontal.
- Suite performance : seuil de 5 s, mesures consignées — préciser qu'il ne s'agit pas d'un
  test de charge.

### 9:00 – 9:40 · Rapports et anomalies (page Historique & rapports)

- Sélectionner une exécution : résultats détaillés, graphique de répartition.
- Exporter le rapport (JSON / CSV).
- Montrer une anomalie détectée, sa sévérité, puis la marquer résolue.

### 9:40 – 10:00 · Conclusion (page Configuration)

- Gemini : clé masquée, test de connexion, aucune clé dans le code ni dans Git.
- Rappel des chiffres : 6 User Stories, 30 cas, 30 scénarios automatisés, 62 tests collectés,
  147 tests unitaires, 9 pages.
- Perspectives : Locust pour la charge, CI GitHub Actions, Appium si application mobile.

---

## Questions probables du jury

| Question | Réponse courte |
|---|---|
| Pourquoi Selenium et pas Appium ? | Application retenue : Web. Le sujet impose Selenium pour le Web, Appium pour le mobile. |
| Comment garantissez-vous que l'IA ne produit pas n'importe quoi ? | Prompt contraint + validation stricte du JSON + validation humaine obligatoire avant exécution. |
| Où sont stockés les cas de test ? | SQLite (`data/platform.db`), tables `test_cases`, `test_case_suites`, `generations`. |
| Que se passe-t-il si une exigence change ? | Empreinte SHA-256 recalculée → `needs_regeneration` → régénération, anciens cas en `obsolete`. |
| Pourquoi seulement 46 scénarios pour 30 cas ? | 30 cas fonctionnels + 16 scénarios non fonctionnels ; un cas peut être couvert par plusieurs suites. |
| Vos tests de performance sont-ils fiables ? | Ce sont des mesures réelles mono-utilisateur, pas un test de charge ; la limite est assumée. |
| Où est la clé API ? | Dans `.env`, côté serveur uniquement, exclue de Git, jamais affichée en clair. |
| Comment prouvez-vous qu'un test a réellement tourné ? | Rapport JUnit, journal pytest, horodatage et durée enregistrés en base ; aucun statut codé en dur. |

---

## Plan B en cas d'incident

| Incident | Réaction |
|---|---|
| Gemini indisponible / quota | Montrer le message d'erreur géré, puis les 30 cas déjà persistés et exécutables. |
| Navigateur absent | Choisir l'autre navigateur ; sinon montrer les `skipped` motivés et le rapport. |
| Port 5000 occupé | `$env:TARGET_APP_PORT="5055"` puis relancer (la plateforme choisit un port libre). |
| Streamlit ne démarre pas | Vérifier `.\.venv\Scripts\Activate.ps1` puis `streamlit run app.py` depuis la racine. |
| Manque de temps | Sauter les étapes 4:30 et 9:00, garder génération → exécution → rapport. |

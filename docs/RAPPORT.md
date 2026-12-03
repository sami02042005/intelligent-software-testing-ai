# Rapport de conception et de réalisation

**Projet :** Automatisation intelligente des tests logiciels d'une application avec IA générative
**Module :** Test logiciel (Certification ISTQB) — 1ʳᵉ année Ingénieur
**Établissement :** Faculté des Sciences de Sfax — Département Informatique
**Année universitaire :** 2026-2027

---

## 1. Objet du rapport

Ce rapport décrit la conception et la réalisation de la solution demandée : une plateforme
capable d'analyser des exigences fonctionnelles, de générer automatiquement des cas de test
boîte noire à l'aide d'un modèle de langage, de les faire valider par un humain, puis de les
automatiser avec Selenium WebDriver et d'en analyser les résultats.

Le livrable respecte l'ensemble des exigences du cahier des charges : analyse des exigences,
Prompt Engineering, scénarios positifs et négatifs, classes d'équivalence, valeurs limites,
combinaisons de conditions métier, transitions d'états, validation humaine, minimum de 20 cas
automatisés, quatre suites distinctes, rapports et détection d'anomalies.

---

## 2. Partie 1 — Application choisie et présentée

### 2.1 Application cible

Une application Web de gestion de tâches (**To-Do List**), développée spécifiquement pour
servir de système sous test. Elle est réellement fonctionnelle et s'appuie sur une base de
données SQLite (`users`, `tasks`).

Choix : application **Web** (et non mobile), donc automatisation avec **Selenium WebDriver**
et non Appium, conformément à l'alternative prévue par le cahier des charges.

### 2.2 Fonctionnalités principales

| Groupe | Fonctionnalités | Règles métier structurantes |
|---|---|---|
| 1. Inscription | Formulaire e-mail + mot de passe + confirmation | E-mail unique insensible à la casse, mot de passe ≥ 8 caractères, hachage Werkzeug |
| 2. Connexion | Connexion, déconnexion, protection des pages | Message d'erreur générique (pas de fuite d'existence du compte), session HttpOnly / SameSite=Lax |
| 3. Ajout de tâche | Titre, description, priorité, échéance | Titre obligatoire ≤ 100 caractères, description ≤ 500, échéance au format AAAA-MM-JJ non passée |
| 4. Modification | Formulaire pré-rempli, enregistrement, annulation | Contrôle strict du propriétaire (404 sinon), mêmes règles de validation qu'à l'ajout |
| 5. Suppression | Suppression via POST + confirmation | Interdiction de supprimer par GET, suppression définitive, contrôle du propriétaire |
| 6. Recherche et état | Recherche titre/description, filtres, bascule d'état | Recherche insensible à la casse, transition réversible À faire ↔ Terminée, compteurs cohérents |

Autres éléments de sécurité : protection **CSRF** sur tous les POST, échappement Jinja2
systématique, validation serveur indépendante du navigateur.

### 2.3 User Stories et critères d'acceptation

6 User Stories stables (US-01 à US-06), chacune avec 4 à 5 critères d'acceptation et 2 à 3
règles métier. L'intégralité est consultable dans `docs/CAS_DE_TEST.md` et dans la page
*User Stories* de la plateforme.

---

## 3. Partie 2 — Génération automatique des cas de test

### 3.1 Architecture de la solution

La solution est découpée en couches à responsabilité unique :

| Module | Responsabilité | Ne fait pas |
|---|---|---|
| `config/settings.py` | Charge `.env`, expose chemins, modèle et seuils | Aucun accès base ou réseau |
| `target_app/*` | Application sous test (routes, validation, SQL) | Connaît pas la plateforme |
| `istai/database/*` | Schéma SQLite, dépôts, données de démonstration | Aucune logique métier |
| `istai/llm/gemini_client.py` | Appel Gemini et traduction des erreurs | Ne persiste rien |
| `istai/llm/prompts.py` | Prompt Engineering | Ne connaît pas la base |
| `istai/llm/parser.py` | Analyse et validation stricte du JSON | Ne complète jamais un cas incomplet |
| `istai/services/*` | Cas d'usage : exigences, génération, validation, exécution | Aucun affichage |
| `istai/pages/*` + `dashboard.py` | Interface Streamlit | Aucun SQL direct |
| `istai/selenium_tests/*` | Catalogue, fixtures, page objects, 4 suites | Ne décide pas du statut des cas |

Flux **Generate Tests** :
`page → test_generation_service → prompts.build_prompt → GeminiClient.generate_json →
parser.parse_test_cases → database.test_cases.create_test_case → SQLite`.

Flux **Run Tests** :
`page → execution_service.run_suite → démarrage de la cible isolée → pytest →
JUnit XML → database.runs (résultats + anomalies) → page`.

Aucun module d'exécution n'importe le module LLM : la séparation demandée est structurelle,
pas seulement visuelle.

### 3.2 Entrées du module de génération

Pour chaque fonctionnalité, la plateforme transmet au modèle :

- l'identifiant, le titre et la User Story ;
- la liste complète des critères d'acceptation (codes `AC-xx`) ;
- les règles métier et contraintes (codes `RG-xx`) ;
- le nombre de cas attendus par User Story (paramétrable de 3 à 8, valeur par défaut 5) ;
- le catalogue des scénarios réellement automatisables (`automation_id` → suites).

### 3.3 Prompt Engineering

Le prompt (`istai/llm/prompts.py`) applique six principes :

1. **Rôle explicite** : « ingénieur QA senior certifié ISTQB ».
2. **Contraintes de couverture** : imposer un scénario positif, un négatif, une classe
   d'équivalence, une valeur limite, une combinaison de conditions ou une transition d'états.
3. **Interdiction d'inventer** : aucune fonctionnalité hors exigences, aucun `automation_id`
   hors catalogue.
4. **Schéma de sortie strict** : un exemple JSON champ par champ, avec les valeurs autorisées.
5. **Sortie JSON seule** : `response_mime_type="application/json"` côté SDK, température 0.3.
6. **Données concrètes** : interdiction des placeholders du type `<valeur>`.

Le prompt complet est visible dans l'interface (bouton *Prévisualiser le prompt*), ce qui
permet de l'expliquer au professeur pendant la démonstration.

### 3.4 Contrôle de la réponse du modèle

`parse_test_cases` refuse toute réponse non exploitable :

- réponse vide, non JSON, ou sans tableau ;
- objet JSON accepté uniquement sous la clé `test_cases` ;
- champ obligatoire manquant (message précisant le champ et le cas) ;
- `user_story_id` inconnu, `test_type` hors `positive`/`negative`, étapes vides,
  `test_data` qui n'est pas un objet.

Aucune correction silencieuse : un cas invalide fait échouer la génération avec un message
explicite, et l'échec est journalisé dans la table `generations` (statut `error`).

### 3.5 Sortie attendue — conformité au cahier des charges

Chaque cas généré contient les 10 champs exigés, plus des métadonnées de traçabilité :

`id`, `user_story_id`, `objective`, `preconditions`, `test_data`, `steps`,
`expected_result`, `test_type`, `technique`, `acceptance_criterion`,
`automation_id`, `status`, `source`, `suites`, `requirements_hash`.

Les cas sont générés en JSON structuré, affichés dans l'interface, **exportables en JSON et
CSV**, puis vérifiés et validés avant automatisation.

### 3.6 Couverture des techniques de conception

| Technique | Exemples de cas |
|---|---|
| Scénario nominal | TC-US01-001 (inscription valide), TC-US03-001 (ajout complet) |
| Classes d'équivalence | TC-US01-002 (e-mail invalide), TC-US02-004 (champs vides) |
| Valeurs limites | TC-US01-003 (mot de passe < 8), TC-US03-003 (titre 101 caractères), TC-US04-005 (titre 100) |
| Conditions métier | TC-US01-004 (unicité), TC-US03-004 (échéance passée), TC-US03-005 (échappement HTML) |
| Transition d'états | TC-US02-005 (déconnexion), TC-US04-003 (annulation), TC-US06-004/005 (bascule d'état) |
| Autorisation / robustesse | TC-US04-004 (tâche d'autrui), TC-US05-005 (identifiant inconnu) |

---

## 4. Partie 3 — Conception et automatisation

### 4.1 Catalogue des scénarios automatisés

`istai/selenium_tests/catalog.py` est la pièce maîtresse de la traçabilité : il associe à
chaque `automation_id` un **nœud pytest réel** pour chaque suite concernée. Un test unitaire
vérifie que **tous** les nœuds du catalogue sont effectivement collectés par pytest : il est
donc impossible d'annoncer un scénario automatisé qui n'existe pas.

### 4.2 Organisation modulaire

```
selenium_tests/
├── catalog.py        # automation_id → nœuds pytest
├── conftest.py       # fixtures : instance cible, navigateur, viewport, captures d'échec
├── helpers.py        # e-mails uniques, POST avec jeton CSRF
├── pages/            # BasePage, AuthPages, TasksPage (page objects)
└── suites/
    ├── functional/   # 6 fichiers, 30 scénarios, un par cas de test
    ├── cross_browser/# 6 scénarios paramétrés Chrome/Firefox
    ├── responsive/   # 5 scénarios × 3 viewports
    └── performance/  # 5 scénarios chronométrés
```

Les page objects centralisent les sélecteurs (`data-testid`) : un changement d'interface
n'impose pas de réécrire 30 scénarios.

### 4.3 Isolation des données

`conftest.py` démarre une instance de l'application cible dans un processus séparé, avec :

- une base SQLite **temporaire** par session de test ;
- un port libre ou fourni par la plateforme (`TARGET_BASE_URL`) ;
- un contrôle de disponibilité (`/health`) avant le premier scénario.

Chaque scénario crée son propre utilisateur (e-mail unique), ce qui évite tout couplage entre
tests. Les jeux de données sont donc reproductibles et parallélisables.

### 4.4 Résultat : nombre de cas automatisés

| Suite | Scénarios | Exécutions collectées |
|---|---|---|
| Fonctionnelle | 30 | 30 |
| Cross-browser | 6 × 2 navigateurs | 12 |
| Responsive | 5 × 3 viewports | 15 |
| Performance / robustesse | 5 | 5 |
| **Total** | **46 scénarios distincts** | **62 tests pytest** |

Exigence « au minimum 20 cas automatisés » : **largement satisfaite** (30 scénarios
fonctionnels automatisés, 62 tests collectés au total).

---

## 5. Partie 4 — Organisation et exécution des quatre suites

### Suite 1 — Tests fonctionnels

30 scénarios boîte noire organisés par User Story, couvrant scénarios positifs et négatifs.
Chaque assertion porte sur un comportement observable : message de la page, présence de la
tâche, compteurs, code HTTP.

### Suite 2 — Tests cross-browser

6 scénarios de fumée (inscription, connexion, ajout, suppression, recherche, bascule)
paramétrés sur **Chrome** et **Firefox**. Le paramétrage est explicite
(`@pytest.mark.parametrize("browser_name", BROWSERS, indirect=True)`) et le navigateur retenu
est enregistré dans la colonne `browser` de chaque résultat. Un navigateur non installé
produit un `skipped` contenant le motif technique exact.

### Suite 3 — Tests responsive design

5 scénarios rejoués en **mobile 375×667**, **tablette 768×1024** et **desktop 1366×768**. Les
vérifications sont réelles, pas déclaratives :

- visibilité des composants clés (`register-form`, `add-task-form`, `search-input`) ;
- absence de défilement horizontal : `scrollWidth <= innerWidth + 2` ;
- faisabilité de l'action métier à cette taille d'écran (inscription, ajout, recherche, bascule).

### Suite 4 — Tests de performance et de robustesse

Mesures réelles avec `time.perf_counter()` autour d'actions utilisateur :

- connexion, ajout de tâche, modification de tâche ;
- 5 recherches successives sur un jeu de 5 tâches (dont un terme sans résultat) ;
- 6 bascules d'état consécutives pour vérifier la stabilité de la transition.

Chaque mesure est consignée dans le rapport JUnit (`record_property`) et comparée au seuil
`PERF_THRESHOLD_SECONDS` (5 s par défaut).

**Limite explicitement assumée** : ces mesures décrivent l'expérience d'un utilisateur unique
sur une machine locale. Elles ne constituent pas un test de charge : aucun utilisateur
concurrent n'est simulé et aucun outil de charge n'est utilisé.

---

## 6. Validation humaine et cycle de vie des cas de test

Statuts : `generated` → `validated` / `rejected`, et `obsolete` après régénération.

- Seuls les cas `validated` sont exécutés par *Run Tests*.
- Chaque décision enregistre un commentaire et, pour une validation, une date.
- Modifier une User Story recalcule l'empreinte SHA-256 des exigences ; si elle change, la
  plateforme signale une régénération nécessaire et n'exécute pas de mise à jour silencieuse.
- Une régénération marque les anciens cas `obsolete` : ils restent consultables et exportables.

Jeu de démonstration livré : 30 cas — **26 validés**, **2 en attente de validation**
(TC-US03-005, TC-US05-005) et **2 refusés** (TC-US02-003 doublon fonctionnel,
TC-US04-005 couverture redondante). Ces deux refus illustrent concrètement la validation
humaine pendant la soutenance.

---

## 7. Rapports, anomalies et exports

- **Rapports d'exécution** : suite, navigateur, statut global, totaux, durée, horodatage.
- **Résultats unitaires** : cas de test, nœud pytest, statut, durée, navigateur, viewport,
  message d'échec.
- **Anomalies** : une anomalie est créée automatiquement par échec, avec sévérité
  (`critical` pour une erreur technique, `major` pour une assertion non satisfaite) et un
  indicateur de résolution.
- **Exports** : JSON et CSV, depuis l'interface et depuis `scripts/export_test_cases.py`.

---

## 8. Gestion des erreurs et sécurité

| Situation | Comportement |
|---|---|
| Clé Gemini absente | Message explicatif, aucune trace d'exception, reste de la plateforme opérationnel |
| Clé invalide / accès refusé | `InvalidAPIKeyError` avec message utilisateur |
| Quota ou débit dépassé | `QuotaExceededError` invitant à réessayer plus tard |
| Service injoignable | `LLMConnectionError` orientant vers la connexion Internet |
| Réponse IA non conforme | `InvalidResponseError` précisant le champ ou le cas fautif |
| Service Gemini surchargé (HTTP 503) | `LLMUnavailableError` : « temporairement indisponible », jamais « pas de connexion » |
| Délai dépassé (HTTP 408/504) | `LLMTimeoutError` : délai, avec reprise automatique |
| Réponse tronquée (`MAX_TOKENS`) | `LLMResponseTruncatedError` : détectée avant tout parsing, rien n'est enregistré |
| Réponse non JSON / invalide | `InvalidResponseError` avec cause classée : `no_json`, `truncated`, `syntax` (ligne/colonne), `shape`, `field`, `value` |
| Réponse coupée malgré `finish_reason=STOP` | Détectée par le parseur (document non refermé) → nouvelle tentative avec budget doublé |
| Champ obligatoire manquant | Une réparation guidée est demandée ; sinon aucune donnée n'est écrite |
| Erreur SQLite pendant l'écriture | `PersistenceError` : rollback complet, message distinct des erreurs Gemini |
| Navigateur absent | Test `skipped` avec motif technique, jamais compté comme réussi |
| Application cible non démarrée | Exécution en statut `error`, journal pytest conservé |
| Utilisateur non authentifié | Redirection vers la connexion |
| Accès à la tâche d'autrui | Réponse 404, aucune donnée exposée |

Sécurité des données : clé API exclusivement côté serveur, `.env` ignoré par Git, mots de
passe hachés, requêtes SQL paramétrées, protection CSRF, échappement des sorties.

---

## 9. Vérifications effectuées

| # | Vérification | Méthode | Résultat |
|---|---|---|---|
| 1 | Application cible fonctionnelle | client Flask + serveur HTTP réel | conforme |
| 2 | Génération Gemini réelle | appel API | dépend de la clé fournie par l'utilisateur |
| 3 | Persistance des cas après redémarrage | seed idempotent + test unitaire | conforme |
| 4 | Validation humaine | page *Validation* + tests unitaires | conforme |
| 5 | Exécution Selenium réelle | pytest + navigateur | dépend de Chrome/Firefox installés |
| 6 | Quatre suites implémentées | 62 tests collectés | conforme |
| 7 | Exports JSON et CSV | 30 cas, 10 champs obligatoires | conforme |
| 8 | Rapports et anomalies | exécution enregistrée et consultable | conforme |
| 9 | Installation en environnement propre | venv + `pip install -r requirements.txt` | conforme |
| 10 | Contenu du ZIP | `.env` et caches exclus | conforme |

Les points 2 et 5 ne peuvent être constatés que sur un poste disposant de la clé Gemini et
des navigateurs ; le dépôt ne contient volontairement ni clé ni résultat simulé.

---

## 10. Limites et perspectives

1. **Tests de charge** : la suite 4 reste une mesure de performance fonctionnelle ; une
   extension Locust/JMeter serait nécessaire pour de la charge multi-utilisateurs.
2. **Appium** : non utilisé, l'application retenue étant Web (choix autorisé par le sujet).
3. **Modèle** : `gemini-2.0-flash` par défaut ; le modèle est configurable par variable
   d'environnement pour rester compatible avec les quotas de chaque compte.
4. **Parallélisation** : pytest-xdist pourrait être ajouté ; l'isolation des données le permet
   déjà.
5. **CI** : un workflow GitHub Actions pourrait exécuter `pytest tests` et les suites
   headless à chaque push.

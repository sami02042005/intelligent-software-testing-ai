# Automatisation intelligente des tests logiciels d'une application avec IA générative

**Projet universitaire — Test logiciel (Certification ISTQB) — Année 2026-2027**
Faculté des Sciences de Sfax · Département Informatique

Plateforme qui couvre la chaîne complète du test logiciel : **analyse des exigences →
génération de cas de test par un LLM (Gemini) → validation humaine → exécution
automatisée avec Selenium → rapports, anomalies et exports**.

| Élément | Valeur |
|---|---|
| Application cible | To-Do List Web (Flask + SQLite) — 6 groupes de fonctionnalités |
| Plateforme de test | Streamlit + Gemini (SDK officiel `google-genai`) |
| Automatisation | Selenium WebDriver 4 + Pytest |
| User Stories de démonstration | **6** (stables, non recréées à chaque exécution) |
| Cas de test persistés | **30** (5 par User Story) |
| Cas de test automatisés | **30** scénarios Selenium référencés |
| Suites de tests | **4** : fonctionnelle, cross-browser, responsive, performance/robustesse |
| Exports | JSON et CSV (10 champs obligatoires du cahier des charges) |

---

## 1. Présentation du projet

Le projet comporte **deux applications distinctes** :

1. **L'application cible — To-Do List** : application Web réellement fonctionnelle avec base
   de données, qui sert de système sous test.
2. **La plateforme intelligente de test** : le produit principal. Elle gère les exigences,
   génère les cas de test avec Gemini, permet leur validation humaine, exécute les cas
   validés avec Selenium et produit les rapports.

### Les six groupes de fonctionnalités de l'application cible

| # | Fonctionnalité | User Story | Ce qui est couvert |
|---|---|---|---|
| 1 | Inscription | US-01 | E-mail valide/invalide, mot de passe ≥ 8 caractères, unicité, champs obligatoires |
| 2 | Connexion / déconnexion | US-02 | Identifiants valides, mot de passe erroné, utilisateur inconnu, protection des pages |
| 3 | Ajout de tâches | US-03 | Titre obligatoire (≤ 100), description (≤ 500), priorité, échéance non passée |
| 4 | Modification de tâches | US-04 | Modification, annulation, contrôle du propriétaire, limites de longueur |
| 5 | Suppression de tâches | US-05 | Confirmation, annulation, persistance, identifiant inconnu |
| 6 | Recherche et changement d'état | US-06 | Recherche exacte/partielle/insensible à la casse, transitions À faire ↔ Terminée |

---

## 2. Architecture globale

```
┌──────────────────────────────────────────────────────────────────────────┐
│                    PLATEFORME INTELLIGENTE DE TEST                       │
│                            (Streamlit)                                   │
│                                                                          │
│  app.py ── st.navigation ──> 9 pages                                     │
│    ├── Tableau de bord          ├── Exécution des tests                  │
│    ├── User Stories             ├── Suites de tests                      │
│    ├── Génération des tests     ├── Historique & rapports                │
│    ├── Validation des tests     └── Configuration                        │
│    └── Cas de test                                                       │
└───────────────┬───────────────────────────┬──────────────────────────────┘
                │                           │
      ┌─────────▼──────────┐     ┌──────────▼───────────┐
      │  services/         │     │  llm/                │
      │  cas d'usage       │     │  Gemini + prompts    │
      │  - user_story      │     │  - gemini_client     │
      │  - test_generation │     │  - prompts           │
      │  - test_case       │     │  - parser            │
      │  - execution       │     │  - errors            │
      └───────┬────────────┘     └──────────┬───────────┘
              │                             │  HTTPS (clé serveur)
      ┌───────▼────────────┐                ▼
      │  database/         │        Google Gemini API
      │  SQLite plateforme │
      │  6 User Stories    │
      │  30 cas de test    │
      │  exécutions        │
      │  anomalies         │
      └───────┬────────────┘
              │  sous-processus : pytest + JUnit XML
      ┌───────▼───────────────────────────────────────────┐
      │  selenium_tests/  (4 suites, 62 tests collectés)   │
      │  functional (30) · cross-browser (6×2)             │
      │  responsive (5×3) · performance (5)                │
      └───────┬───────────────────────────────────────────┘
              │  HTTP
      ┌───────▼────────────────────────────┐
      │  APPLICATION CIBLE — To-Do List    │
      │  Flask + SQLite (instance isolée)  │
      │  6 groupes de fonctionnalités      │
      └────────────────────────────────────┘
```

### Deux opérations strictement séparées (exigence du cahier des charges)

| Opération | Page | Appelle Gemini ? | Effet |
|---|---|---|---|
| **Generate Tests** | *Génération des tests* | **Oui** | Analyse les User Stories et leurs critères, génère des cas en JSON, les persiste en statut `generated` |
| **Run Tests** | *Exécution des tests* | **Non** | Rejoue uniquement les cas `validated` déjà persistés, via pytest + Selenium |

Une régénération est proposée lorsqu'une User Story ou un critère est modifié :
un **empreinte SHA-256** des exigences est stockée avec chaque User Story et chaque cas de
test. Si l'empreinte change, la plateforme signale `needs_regeneration` et les anciens cas
des User Stories régénérées passent en statut `obsolete` (jamais supprimés).

---

## 3. Technologies utilisées

| Domaine | Technologie | Justification |
|---|---|---|
| Application cible | Flask 3 + SQLite | Léger, base de données réelle, facile à démarrer sur un PC étudiant |
| Plateforme | Streamlit | Interface rapide à développer, adaptée à une démonstration de 10 minutes |
| IA générative | `google-genai` (SDK officiel) + Gemini | API demandée par le cahier des charges, sortie JSON structurée |
| Automatisation | Selenium WebDriver 4 | Standard du test Web, Selenium Manager gère les pilotes |
| Exécution des tests | Pytest + JUnit XML | Résultats réellement parsés, pas de simulation |
| Données | SQLite, JSON, CSV | Persistance locale sans serveur ; exports conformes |
| Configuration | python-dotenv | Clé API hors du code source |

Aucun choix principal du cahier des charges n'a été remplacé.

---

## 4. Structure des dossiers

```
intelligent-software-testing-ai/
├── app.py                        # Point d'entrée Streamlit (st.navigation)
├── requirements.txt              # Dépendances (versions testées)
├── pytest.ini                    # Configuration Pytest
├── .env.example                  # Modèle de configuration (aucune clé réelle)
├── .gitignore                    # Exclut .env, caches, bases, environnements
├── README.md                     # Ce document
├── config/
│   └── settings.py               # Chemins, modèles, seuils (lecture de .env)
├── target_app/                   # APPLICATION CIBLE — To-Do List
│   ├── app.py                    # Routes Flask (inscription, connexion, tâches)
│   ├── database.py               # Schéma SQLite (users, tasks)
│   ├── repository.py             # Requêtes SQL (CRUD + recherche + compteurs)
│   ├── validation.py             # Règles métier serveur
│   ├── templates/                # Vues Jinja2
│   └── static/style.css
├── istai/                        # PLATEFORME INTELLIGENTE
│   ├── dashboard.py              # Page tableau de bord
│   ├── ui.py                     # Styles et composants partagés
│   ├── pages/                    # 8 pages Streamlit
│   │   ├── 1_User_Stories.py
│   │   ├── 2_Generation_Tests.py
│   │   ├── 3_Validation_Tests.py
│   │   ├── 4_Test_Cases.py
│   │   ├── 5_Execution.py
│   │   ├── 6_Suites.py
│   │   ├── 7_Historique_Rapports.py
│   │   └── 8_Configuration.py
│   ├── database/
│   │   ├── schema.py             # 8 tables + index
│   │   ├── connection.py         # Connexion, méta-données
│   │   ├── user_stories.py       # Dépôt des exigences
│   │   ├── test_cases.py         # Dépôt des cas de test
│   │   ├── runs.py               # Exécutions, résultats, anomalies
│   │   └── seed.py               # 6 User Stories + 30 cas de démonstration
│   ├── logging_config.py         # Journal rotatif data/logs/platform.log
│   ├── llm/
│   │   ├── gemini_client.py      # Client Gemini : délai, reprises, erreurs typées
│   │   ├── prompts.py            # Prompt Engineering
│   │   ├── parser.py             # Analyse/validation du JSON du LLM
│   │   └── errors.py             # Erreurs typées
│   ├── services/
│   │   ├── user_story_service.py     # Exigences + détection de changement
│   │   ├── test_generation_service.py# Generate Tests (persistance)
│   │   ├── test_case_service.py      # Validation humaine + exports
│   │   ├── execution_service.py      # Run Tests (pytest + JUnit)
│   │   └── requirements.py           # Empreinte des exigences
│   ├── selenium_tests/
│   │   ├── catalog.py            # automation_id → nœud pytest réel
│   │   ├── conftest.py           # Fixtures : cible, navigateurs, viewports
│   │   ├── helpers.py            # Utilitaires (e-mails uniques, CSRF)
│   │   ├── pages/                # Page Objects (Selenium)
│   │   └── suites/
│   │       ├── functional/       # Suite 1 — 6 fichiers (30 scénarios)
│   │       ├── cross_browser/    # Suite 2 — Chrome + Firefox
│   │       ├── responsive/       # Suite 3 — mobile, tablette, desktop
│   │       └── performance/      # Suite 4 — mesures réelles
│   └── exports/                  # Export JSON/CSV par défaut
├── scripts/
│   ├── init_demo.py              # Initialise/réinitialise les données de démonstration
│   ├── export_test_cases.py      # Export JSON/CSV en ligne de commande
│   ├── run_suite.py              # Exécute une suite depuis la ligne de commande
│   └── smoke_test_ui.py          # Vérifie le rendu des 9 pages sans navigateur
├── tests/                        # 179 tests unitaires et d'intégration
└── docs/
    ├── RAPPORT.md                # Rapport de conception et de réalisation
    ├── GUIDE_SOUTENANCE.md       # Déroulé de la démonstration en 10 minutes
    └── CAS_DE_TEST.md            # Catalogue des 30 cas de test
```

---

## 5. Prérequis

| Logiciel | Version minimale | Vérification |
|---|---|---|
| Windows | 10 ou 11 | — |
| Python | 3.11 (3.12/3.13 acceptés) | `python --version` |
| Google Chrome | version récente | `chrome://version` |
| Mozilla Firefox | version récente | Menu → À propos |
| Git | 2.40 | `git --version` |
| Connexion Internet | — | nécessaires pour Gemini et le téléchargement des pilotes |

> Selenium 4 télécharge automatiquement les pilotes (Selenium Manager). Aucun
> `chromedriver.exe` à installer manuellement.

---

## 6. Installation sous Windows (PowerShell)

### 6.1 Récupérer le projet

```powershell
cd $HOME\Documents
git clone https://github.com/sami02042005/intelligent-software-testing-ai.git
cd intelligent-software-testing-ai
```

### 6.2 Créer et activer un environnement virtuel

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

> Si PowerShell bloque l'activation : `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`
> puis relancer la ligne d'activation. En `cmd.exe`, utilisez `.venv\Scripts\activate.bat`.

### 6.3 Installer les dépendances

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 6.4 Initialiser les données de démonstration

```powershell
python scripts\init_demo.py
```

Sortie attendue : 6 User Stories, 30 cas de test, 5 par User Story.

---

## 7. Configuration de Gemini

1. Copiez le modèle de configuration :

```powershell
Copy-Item .env.example .env
```

2. Ouvrez `.env` et renseignez **votre** clé (aucune clé n'est présente dans le dépôt) :

```powershell
notepad .env
```

```dotenv
GEMINI_API_KEY=votre_cle_existante_google_ai_studio
GEMINI_MODEL=gemini-2.0-flash
```

3. Enregistrez, puis **redémarrez** Streamlit.

Règles de sécurité appliquées par le projet :

- la clé n'est lue que **côté serveur** (`config/settings.py` → `os.getenv`) ;
- `.env` est exclu par `.gitignore` et n'est jamais versionné ;
- `.env.example` ne contient aucune valeur réelle ;
- l'interface affiche seulement la clé masquée (`••••••••1234`).

**Sans clé**, la plateforme reste utilisable : un message explicatif s'affiche sur les pages
*Génération* et *Configuration*, et tout le reste (consultation, validation, exécution,
rapports, exports) fonctionne normalement.

Erreurs gérées avec un message clair et **distinct** : clé absente, clé invalide (401),
accès au modèle refusé (403), modèle ou paramètres invalides (400/404), quota dépassé (429),
service indisponible (500/502/503), délai dépassé (408/504), réponse tronquée
(`MAX_TOKENS`), réponse bloquée (filtre de sécurité), réponse non JSON, et erreur de
persistance SQLite. Une surcharge de Google n'est **jamais** présentée comme une panne de
connexion Internet.

Réglages utiles du fichier `.env` :

| Variable | Défaut | Rôle |
|---|---|---|
| `GEMINI_TIMEOUT_SECONDS` | `180` | Délai maximal d'un appel (le SDK n'en applique aucun par défaut) |
| `GEMINI_MAX_ATTEMPTS` | `3` | Tentatives totales pour les erreurs transitoires (503, 429, délais) |
| `GEMINI_MAX_OUTPUT_TOKENS` | `0` | Budget de sortie (0 = 4096 tokens, défaut de la plateforme) |
| `GEMINI_RESPONSE_SCHEMA` | `auto` | Sortie structurée : `auto` (schéma envoyé, désactivé si l'API le refuse), `on`, `off` |

La génération envoie **un appel par User Story** (≈ 5,5 ko de prompt, 5 cas), et non un
appel unique de 30 cas : prompts plus courts, réponses plus courtes, beaucoup moins de
surcharges, de délais dépassés et de réponses tronquées. L'écriture en base est
**transactionnelle** : en cas d'échec, aucun cas partiel n'est enregistré.

Le modèle reçoit un **schéma de réponse** (`response_schema`) : il ne peut produire qu'un JSON
conforme, avec les neuf champs obligatoires. Les données de test sont demandées en paires
`{"cle": …, "valeur": …}` (l'API Gemini refuse `additionalProperties`) puis reconverties en
dictionnaire : aucune perte. Si le schéma est refusé par l'API, l'appel est rejoué sans schéma.

Quand une réponse reste inexploitable (tronquée, mal formée, champ manquant), une **réparation
unique** est demandée au modèle avec le défaut constaté et un extrait de la réponse refusée. Si
elle échoue aussi, rien n'est enregistré.

---

## 8. Installation de Chrome et Firefox

| Navigateur | Installation |
|---|---|
| Chrome | https://www.google.com/chrome/ — installateur Windows standard |
| Firefox | https://www.mozilla.org/firefox/ — installateur Windows standard |

Les deux navigateurs sont nécessaires pour la suite **cross-browser**. Si un navigateur est
absent, ses tests sont marqués **`skipped`** avec le motif exact (`Navigateur firefox
indisponible : ...`) : aucun résultat n'est inventé.

---

## 9. Lancement de l'application

### 9.1 Application cible (To-Do List)

```powershell
python -m target_app.app
```

→ http://127.0.0.1:5000 (inscription, connexion, tâches).

### 9.2 Plateforme intelligente de test

Dans un second terminal PowerShell (environnement virtuel activé) :

```powershell
streamlit run app.py
```

→ http://localhost:8501

---

## 10. Exécution des tests

### 10.1 Depuis l'interface (recommandé pour la démonstration)

1. **Validation des tests** : accepter ou refuser les cas.
2. **Exécution des tests** : choisir la suite et le navigateur, puis **Run Tests**.
3. **Historique & rapports** : consulter les résultats, les anomalies et exporter.

La plateforme démarre elle-même une instance isolée de l'application cible (base SQLite
temporaire, port libre), exécute pytest, lit le rapport JUnit et enregistre chaque résultat.

### 10.2 En ligne de commande

```powershell
# Une suite précise, résultats enregistrés dans la base
python scripts\run_suite.py --suite functional
python scripts\run_suite.py --suite cross_browser --browser firefox
python scripts\run_suite.py --suite responsive
python scripts\run_suite.py --suite performance

# Exécution directe de pytest (l'application cible est démarrée automatiquement)
pytest istai/selenium_tests -q
pytest istai/selenium_tests/suites/functional -q
$env:SELENIUM_BROWSER="firefox"; pytest istai/selenium_tests -q
```

### 10.3 Tests unitaires de la plateforme et de l'application cible

```powershell
pytest tests -q
```

### 10.4 Vérification du rendu de l'interface (sans navigateur)

```powershell
python scripts\smoke_test_ui.py
```

### 10.5 Exports

```powershell
python scripts\export_test_cases.py                    # tous les cas
python scripts\export_test_cases.py --status validated  # cas validés
python scripts\export_test_cases.py --story US-03      # une User Story
```

Fichiers produits dans `istai\exports\`.

---

## 11. Les quatre suites de tests

| Suite | Contenu | Mécanisme réel |
|---|---|---|
| **1. Fonctionnelle** | 30 scénarios organisés par User Story (6 fichiers) | pytest + Selenium, un nœud par cas validé |
| **2. Cross-browser** | 6 scénarios de fumée × Chrome et Firefox = 12 exécutions | Paramétrage `pytest.mark.parametrize`, navigateur absent → `skipped` motivé |
| **3. Responsive design** | 5 scénarios × 3 viewports (375×667, 768×1024, 1366×768) = 15 exécutions | Redimensionnement réel du navigateur, contrôle de débordement horizontal et de visibilité |
| **4. Performance & robustesse** | 5 scénarios chronométrés + actions répétées | `time.perf_counter()` autour d'actions réelles, seuil `PERF_THRESHOLD_SECONDS` (5 s), mesures consignées dans le rapport JUnit |

Total : **62 tests collectés** par pytest.

> **Limite assumée** : la suite 4 mesure le temps de réponse perçu par **un** utilisateur
> (navigateur + serveur local). Ce n'est **pas** un test de charge multi-utilisateurs ; aucun
> outil de type JMeter/Locust n'est utilisé et aucune courbe de charge n'est simulée. C'est
> précisément la formulation demandée par le cahier des charges.

---

## 12. Rapports, anomalies et exports

- **Historique** : chaque exécution conserve suite, navigateur, statut, totaux, durée, dates.
- **Résultats détaillés** : un enregistrement par test (cas de test, nœud pytest, statut,
  durée, navigateur, viewport, message d'échec).
- **Anomalies** : créées automatiquement pour chaque échec ou erreur, avec sévérité
  (`critical` pour une erreur d'exécution, `major` pour un échec d'assertion) et possibilité
  de les marquer résolues.
- **Exports** : JSON et CSV des cas de test et des rapports d'exécution.

Champs obligatoires présents dans les exports :
`id`, `user_story_id`, `objective`, `preconditions`, `test_data`, `steps`,
`expected_result`, `test_type`, `technique`, `acceptance_criterion`
(complétés par `automation_id`, `status`, `source`, `suites`, `created_at`, `updated_at`).

---

## 13. Résolution des problèmes courants

| Symptôme | Cause | Solution |
|---|---|---|
| `Activate.ps1 cannot be loaded` | Politique d'exécution PowerShell | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `ModuleNotFoundError: No module named 'istai'` | Commande lancée hors de la racine | `cd` à la racine du projet, puis `streamlit run app.py` |
| `ModuleNotFoundError: No module named 'flask'` | Environnement virtuel non activé | `.\.venv\Scripts\Activate.ps1` puis `pip install -r requirements.txt` |
| Tous les tests sont `skipped` | Chrome/Firefox absents | Installer les navigateurs (section 8) |
| `Unable to obtain driver for chrome` | Selenium Manager sans Internet | Vérifier la connexion, ou installer `pip install --upgrade selenium` |
| « Clé API absente » | `.env` non créé ou non renseigné | `Copy-Item .env.example .env`, renseigner `GEMINI_API_KEY`, redémarrer Streamlit |
| « Quota dépassé » (`QuotaExceededError`) | Limite Gemini atteinte (HTTP 429) | Attendre le renouvellement du quota ou changer de modèle dans `.env` |
| « Service temporairement indisponible » (`LLMUnavailableError`) | Surcharge ou maintenance Google (HTTP 500/502/503) | Ce **n'est pas** un problème de connexion : réessayer quelques instants |
| « Gemini n'a pas répondu dans le délai imparti » (`LLMTimeoutError`) | HTTP 408/504 ou délai client | Réessayer ; augmenter `GEMINI_TIMEOUT_SECONDS` dans `.env` |
| « Réponse incomplète (limite de tokens) » (`LLMResponseTruncatedError`) | `finish_reason=MAX_TOKENS` | Réduire le nombre de cas par User Story ou augmenter `GEMINI_MAX_OUTPUT_TOKENS` |
| « Accès au modèle refusé » (`LLMAccessError`) | HTTP 403 : modèle indisponible pour cette clé/région | Choisir un autre `GEMINI_MODEL` |
| « Enregistrement des cas de test a échoué » (`PersistenceError`) | Base SQLite verrouillée ou illisible | Fermer l'autre instance, vérifier `data/platform.db` |
| `INTERNALERROR` au lancement des suites Selenium | Ancien bug `report.failed()` (propriété appelée comme méthode) | Corrigé : `report.failed`. Les échecs sont des `FAILED` normaux, les captures sont écrites dans `data/screenshots` |
| « Navigateur chrome indisponible » (tests `skipped`) | Chrome/chromedriver (ou Firefox/geckodriver) absent du PATH | Installer le navigateur puis relancer : Chrome fournit automatiquement son driver via Selenium Manager |
| `AttributeError: 'RegisterPage' object has no attribute 'all_flash_text'` | Ancienne duplication des helpers de messages flash dans `TasksPage` | Corrigé : `flash_text`/`all_flash_text` sont dans `BasePage`, donc sur toutes les pages |
| `StaleElementReferenceException` | La page se réaffiche entre la localisation et l'action | Corrigé : chaque interaction relocalise l'élément (4 tentatives bornées) |
| `run_suite` exécute moins de tests que `pytest` | Seuls les cas validés reliés à un `automation_id` étaient exécutés | Corrigé : la suite entière est exécutée (option « Exécuter toute la suite », cochée par défaut) |
| « La réponse JSON est incomplète » (`reason=truncated`) | Réponse coupée avant la fin | La plateforme rejoue l'appel avec un budget doublé ; sinon augmenter `GEMINI_MAX_OUTPUT_TOKENS` ou réduire le nombre de cas |
| « Le JSON est mal formé … ligne L, colonne C » (`reason=syntax`) | Souvent un guillemet double non échappé dans une valeur | Réparation automatique demandée ; le prompt interdit désormais les guillemets doubles |
| « … ne contient pas les champs obligatoires » (`reason=field`) | Cas incomplet | Réparation automatique ; si elle échoue, aucune écriture (pas de cas partiel) |
| « … ne contient aucun JSON » (`reason=no_json`) | Réponse en texte libre | Réparation automatique ; vérifier `GEMINI_MODEL` |
| « Réponse IA invalide » | Le modèle n'a pas respecté le JSON | Relancer la génération ; le prompt et le schéma imposent un format strict |

> Toute erreur affiche désormais un **type** (`LLMError`, `PersistenceError`, …), une
> **action conseillée** et des **détails techniques** repliés. La cause exacte
> (exception d'origine, code HTTP, statut, durée) est écrite dans
> `data/logs/platform.log` : consultez ce fichier avant toute conclusion.
| Port 5000 occupé | Autre service Windows | Modifier `TARGET_APP_PORT` dans `.env` |
| `sqlite3.OperationalError: database is locked` | Deux instances écrivant simultanément | Fermer l'autre instance ; la plateforme utilise des bases isolées pendant les tests |

---

## 14. Vérifications réalisées

Toutes les vérifications ci-dessous ont été exécutées sur le code livré :

| Vérification | Résultat |
|---|---|
| Application cible : inscription, connexion, ajout, recherche, bascule, suppression | ✅ vérifié par tests HTTP réels et par client Flask |
| 6 User Stories / 30 cas de test persistés | ✅ `python scripts\init_demo.py` |
| Persistance après redémarrage (aucune recréation) | ✅ seed idempotent, validé par test unitaire |
| Validation humaine (accepter/refuser/modifier) | ✅ page *Validation* + tests unitaires |
| Séparation Generate Tests / Run Tests | ✅ Run Tests n'appelle jamais le LLM |
| Exports JSON et CSV | ✅ 30 cas, 10 champs obligatoires |
| Moteur d'exécution (cible isolée + pytest + JUnit + persistance) | ✅ exécuté : résultats et statuts écrits en base |
| 4 suites réellement implémentées | ✅ 62 tests collectés par pytest |
| Les 9 pages Streamlit s'affichent sans erreur | ✅ `python scripts\smoke_test_ui.py` |
| 179 tests unitaires et d'intégration | ✅ `pytest tests -q` |
| Classification des erreurs Gemini (503, délais, quota, modèle, troncature) | ✅ 20 tests avec le vrai SDK contre un serveur HTTP local |
| Génération de bout en bout (SDK + HTTP + parsing + SQLite) | ✅ 5 tests hors ligne : 5 cas persistés, reprise après 503 |
| Génération Gemini réelle | ⚠️ dépend de votre clé : à exécuter chez vous (section 7) |
| Exécution Selenium réelle | ⚠️ nécessite Chrome/Firefox installés : à exécuter chez vous (section 8) |

**Transparence** : l'environnement de développement automatisé utilisé pour produire ce
dépôt ne disposait ni de navigateur graphique ni de clé Gemini. Les scénarios Selenium y
sont donc collectés puis `skipped` avec un motif explicite (jamais « réussis »), et la
génération IA y affiche le message de clé absente. Ces deux points se vérifient en une
minute sur votre PC après les sections 7 et 8.

---

## 15. Documentation complémentaire

- `docs/RAPPORT.md` — rapport de conception et de réalisation (livrable du cahier des charges).
- `docs/GUIDE_SOUTENANCE.md` — déroulé minuté de la démonstration de 10 minutes.
- `docs/CAS_DE_TEST.md` — catalogue détaillé des 30 cas de test.

---

## 16. Auteur

Projet réalisé dans le cadre du module **Test logiciel (Certification ISTQB)**, 1ʳᵉ année
Ingénieur, Faculté des Sciences de Sfax, année universitaire 2026-2027.

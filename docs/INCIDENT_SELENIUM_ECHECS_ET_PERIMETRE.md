# Incident : 4 échecs fonctionnels et périmètre d'exécution incohérent

Quatrième rapport de diagnostic et de correction.

---

## 1. Symptômes observés sur Windows + Chrome

| # | Test | Erreur |
|---|---|---|
| 1 | `test_us01_empty_fields` | `AttributeError: 'RegisterPage' object has no attribute 'all_flash_text'` |
| 2 | `test_us03_title_too_long` | `StaleElementReferenceException` dans `TasksPage.all_flash_text()` |
| 3 | `test_us03_past_due_date` | idem |
| 4 | `test_us06_search_exact` | `StaleElementReferenceException` dans `BasePage.type()` (champ de recherche) |

Et une incohérence de périmètre :

```
pytest istai\selenium_tests\suites\functional -q   →  4 failed, 26 passed  (30 tests)
python scripts\run_suite.py --suite functional     →  6 tests, tous « passed », 0 anomalie
```

---

## 2. Causes exactes

### 2.1 `all_flash_text` absent de `RegisterPage`

`all_flash_text()` et `flash_text()` étaient définis **uniquement** dans
`TasksPage`. `BasePage` — la classe mère de `RegisterPage`, `LoginPage` et
`TasksPage` — ne les avait pas. Un message flash est pourtant affiché sur
**toutes** les pages (`base.html` rend `data-testid="flash-{{ category }}"`).

**Correction** : les deux méthodes passent dans `BasePage` (comportement commun,
pas de duplication), `TasksPage` les hérite sans surcharge.

### 2.2 `StaleElementReferenceException`

Les pages Flask se réaffichent (redirection POST → GET après un formulaire,
filtrage dynamique de la recherche). Un élément localisé par l'attente explicite
est alors **détaché du DOM** avant que l'action (`clear`, `send_keys`, lecture de
`.text`) ne soit exécutée. L'ancien code utilisait l'élément une seule fois.

Trois défauts concrets :

- `TasksPage.all_flash_text()` gardait des références d'éléments issues de deux
  `find_elements` successifs puis lisait `.text` après le rendu ;
- `BasePage.type()` faisait `visible()` → `clear()` → `send_keys()` sans
  relocalisation ;
- `click()` et `text()` avaient le même défaut, latent.

**Correction** : `BasePage._retry_on_stale()` rejoue l'action en **relocalisant**
l'élément, avec un nombre de tentatives **borné** (4) et une courte pause. Au-delà,
l'exception remonte : un vrai échec applicatif reste un échec visible.

`all_flash_text()` relit la page à chaque tentative et ignore les messages qui
ont disparu entre deux lectures ; si plus aucun message n'est affiché, la chaîne
retournée est vide et l'assertion échoue normalement.

### 2.3 Périmètre d'exécution (6 tests au lieu de 30)

`run_suite` ne calculait ses nœuds qu'à partir des **cas validés reliés à un
`automation_id` du catalogue** :

```python
cases = test_repo.list_test_cases(conn, suite=suite, status="validated")
for case in cases:
    node = node_for(case.get("automation_id"), suite)
    if node: node_to_case[node] = case["id"]
```

Trois pertes silencieuses :

1. un cas **non validé** (ou régénéré par Gemini avec `automation_id = null`)
   ne produit aucun nœud ;
2. plusieurs cas reliés au même nœud sont écrasés par le dictionnaire ;
3. aucun message n'explique l'écart avec `pytest`.

D'où 6 tests exécutés et 0 anomalie — alors que la suite en compte 30.

**Correction** : sans sélection explicite, la suite est définie par le
**catalogue**, qui contient exactement les scénarios du dossier pytest
(`suite_nodes("functional")` → 30 nœuds, vérifié par test). Le catalogue et la
collecte pytest sont désormais confrontés automatiquement pour les quatre
suites. Une sélection explicite reste possible et les cas sans scénario sont
enregistrés en « ignoré » avec un motif explicite — plus jamais silencieux.

### 2.4 Enregistrement incomplet des résultats

Ajouts dans `run_suite` :

- chaque `testcase` du rapport JUnit produit une ligne, **même sans cas de test
  associé** (`test_case_id` NULL) : un test hors catalogue échoué reste visible ;
- un nœud demandé mais **absent** du rapport (plantage pytest, interruption) est
  enregistré en `error` avec une anomalie critique, au lieu de disparaître du
  total ;
- le message conserve la **capture d'écran** (`[capture d'écran] <chemin>`) ;
- un échec reste `failed` : le statut de l'exécution est `failed` dès qu'un test
  échoue (aucune conversion en `passed`).

---

## 3. Fichiers modifiés

| Fichier | Changement |
|---|---|
| `istai/selenium_tests/pages/base_page.py` | `_retry_on_stale`, `type`/`click`/`text`/`set_value_js` résilients, `flash_text`/`all_flash_text` partagés |
| `istai/selenium_tests/pages/tasks_page.py` | suppression des méthodes dupliquées (héritage) |
| `istai/services/execution_service.py` | `suite_nodes()`, périmètre complet de la suite, enregistrement exhaustif, nœuds manquants en erreur, cas sans scénario signalés, journalisation |
| `istai/pages/5_Execution.py` | option « Exécuter toute la suite » (cochée par défaut) + compteur de scénarios |
| `scripts/run_suite.py` | affiche le nombre de scénarios, les chemins du rapport et du journal, et le détail des anomalies |
| `tests/test_selenium_resilience_and_execution.py` | **21 nouveaux tests** |

---

## 4. Tests ajoutés (21)

| Domaine | Tests |
|---|---|
| `all_flash_text` partagé | présence sur `BasePage`, `RegisterPage`, `LoginPage`, `TasksPage` ; lecture réelle d'un message |
| Résilience | relocalisation après `clear` périmé, après `send_keys`, après `click`, après lecture de texte ; lecture des flash malgré un élément périmé ; message disparu → chaîne vide |
| Borne | après N tentatives, l'exception remonte (un vrai échec n'est pas masqué) |
| Périmètre | pour les 4 suites, `suite_nodes(suite)` == collecte pytest du dossier (et aucun test hors catalogue) |
| Enregistrement | 30 résultats enregistrés dont 4 échecs → statut `failed`, 4 anomalies, messages conservés ; test hors catalogue enregistré avec `test_case_id` NULL ; nœud absent du rapport → `error` ; capture d'écran présente dans le message ; cas sans scénario → ligne « ignoré » explicite |

---

## 5. Résultats obtenus ici

| Commande | Résultat |
|---|---|
| `pytest tests -q` | **179 passed** |
| `pytest -q` (tests + Selenium) | 179 passed, **62 skipped** |
| `run_suite.py --suite functional` | 30 scénarios, 30 résultats, statut `skipped` |
| `run_suite.py --suite cross_browser` | 6 scénarios → 12 résultats (× 2 navigateurs) |
| `run_suite.py --suite responsive` | 5 scénarios → 15 résultats (× 3 viewports) |
| `run_suite.py --suite performance` | 5 scénarios → 5 résultats |
| `smoke_test_ui.py` | 9/9 pages |

Les totaux coïncident désormais **exactement** avec la collecte pytest, alors
qu'ils étaient de 26 / 12 / 15 / 4 avant correction (et 6 chez vous).

---

## 6. Ce qui n'est pas vérifié ici

Cet environnement ne contient **aucun navigateur** (Chrome, Chromium, Firefox,
chromedriver, geckodriver : absents). Les 62 scénarios Selenium sont donc
`skipped` avec un motif explicite ; **les 4 tests corrigés n'ont pas été rejoués
dans un vrai Chrome**, et aucun résultat « vert » n'est revendiqué.

Ce qui est prouvé : la cause de chaque erreur, la correction au niveau du code,
et son comportement par des tests unitaires qui reproduisent exactement les
exceptions signalées (`StaleElementReferenceException` sur `clear`, `send_keys`,
lecture de `.text`, `click`) ainsi que le périmètre et l'enregistrement.

À valider sur votre poste : voir les commandes du README
(`pytest istai\selenium_tests\suites\functional -q` doit donner 30 passed).

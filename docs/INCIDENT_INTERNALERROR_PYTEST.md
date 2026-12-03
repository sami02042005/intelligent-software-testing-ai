# Incident : `TypeError: 'bool' object is not callable` → `INTERNALERROR` pytest

Troisième rapport de diagnostic et de correction.

---

## 1. Symptôme

Lancement de la phase d'exécution réelle (Selenium) :

```
File: istai/selenium_tests/conftest.py, line 136
    if report.when == "call" and report.failed():
TypeError: 'bool' object is not callable
```

pytest terminait la session en `INTERNALERROR` : **aucun** résultat exploitable,
ni réussite, ni échec, ni capture d'écran.

---

## 2. Cause exacte

`TestReport.failed` est une **propriété** booléenne (comme `passed` et
`skipped`), pas une méthode. `report.failed()` évalue la propriété puis tente
d'appeler le `bool` obtenu.

Vérification dans le pytest réellement installé :

```python
>>> from _pytest.reports import TestReport
>>> TestReport.failed
<property object at 0x...>
```

`pytest == 9.2.0` (épinglé dans `requirements.txt`) — l'API est identique
depuis pytest 3, la propriété n'a jamais été une méthode.

**Portée réelle du bug, pire que « seulement en cas d'échec »** : la condition
`report.when == "call" and report.failed()` évalue `report.failed()` pour
**chaque test qui atteint la phase d'appel**, qu'il réussisse ou non. Un seul
test exécuté suffisait donc à faire tomber toute la session.

Reproduction (fichier de test volontairement trivial, aucun navigateur) :

```
$ pytest istai/selenium_tests/test_zz_repro.py -q
INTERNALERROR>   File ".../istai/selenium_tests/conftest.py", line 136, in pytest_runtest_makereport
INTERNALERROR>     if report.when == "call" and report.failed():
INTERNALERROR> TypeError: 'bool' object is not callable
```

---

## 3. Correction

`istai/selenium_tests/conftest.py` :

```python
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    try:
        if report.when != "call" or not report.failed:   # propriété, pas un appel
            return
        capture_screenshot(item, report)
    except Exception:                                     # jamais d'INTERNALERROR
        logger.exception("Erreur dans le hook de capture (test %s)", item.nodeid)
```

Améliorations associées :

| Sujet | Avant | Après |
|---|---|---|
| Propriété `TestReport` | `report.failed()` → `TypeError` | `report.failed` |
| Erreur dans le hook | `INTERNALERROR`, session perdue | absorbée et journalisée : le test garde son statut |
| Nom de capture | `nodeid` brut (caractères `[ ] : /` problématiques sous Windows) | nom normalisé, tronqué à 180 caractères |
| Répertoire des captures | chemin figé | `data/screenshots` (surchargeable par `ISTAI_SCREENSHOT_DIR`) |
| Traçabilité | chemin seulement dans `report.sections` (perdu dans le XML) | + propriété JUnit `screenshot`, relue par la plateforme |
| Fermeture du navigateur | `instance.quit()` pouvait masquer un résultat | protégée par `try/except` + journal |
| `finish` des erreurs Selenium | — | échec **normal** (`FAILED`, code retour 1), plus jamais `INTERNALERROR` |

`istai/services/execution_service.py` lit désormais la propriété
`screenshot` du rapport JUnit et ajoute `[capture d'écran] <chemin>` au message
du résultat enregistré en base.

---

## 4. Vérification des autres hooks pytest

Le dépôt ne contient **qu'un** hook (`pytest_runtest_makereport`). Tous les
`conftest.py` sont désormais analysés automatiquement (AST) par un test qui
échoue si une propriété `TestReport` (`failed`, `passed`, `skipped`) est
appelée comme une méthode, y compris dans un futur hook.

Compatibilité pytest : `requirements.txt` épingle `pytest==9.2.0` ; un test
vérifie que la version installée correspond à l'épinglage et que les trois
attributs sont bien des propriétés.

---

## 5. Tests ajoutés (`tests/test_selenium_conftest_hook.py`, 11 tests)

| Test | Ce qu'il prouve |
|---|---|
| `test_report_status_attributes_are_properties_not_methods` | API réelle : `failed`/`passed`/`skipped` sont des propriétés, un appel lève `TypeError` |
| `test_installed_pytest_matches_requirements` | cohérence `requirements.txt` ↔ pytest installé |
| `test_no_hook_calls_a_testreport_property` | analyse AST de tous les `conftest.py` |
| `test_makereport_hook_uses_the_property_and_is_guarded` | `report.failed` sans parenthèses + `try/except` présent |
| `test_failed_test_is_recorded_as_a_normal_failure_without_internal_error` | session pytest **réellement exécutée** : aucun `INTERNALERROR`, code retour 1, capture PNG écrite, propriété JUnit présente |
| `test_passing_test_creates_no_screenshot` | pas de capture inutile |
| `test_capture_is_skipped_without_driver` | robustesse sans navigateur |
| `test_capture_swallows_driver_errors` | un `save_screenshot` en erreur ne casse rien |
| `test_screenshot_name_is_filesystem_safe` | noms de fichiers valides sous Windows |
| `test_junit_parser_exposes_the_screenshot_property` | la plateforme relit la capture ; l'échec est `failed`, pas `error` |
| `test_failure_without_screenshot_still_parsed` | rétro-compatibilité du parsing JUnit |

---

## 6. Résultats réellement obtenus

| Commande | Résultat |
|---|---|
| `pytest tests -q` | **158 passed** |
| `pytest -q` (tests + Selenium) | **158 passed, 62 skipped** — aucun `INTERNALERROR` |
| `scripts/run_suite.py --suite functional` | 26 cas, statut `skipped`, 0 anomalie |
| `scripts/run_suite.py --suite cross_browser` | 12 cas, statut `skipped` |
| `scripts/run_suite.py --suite responsive` | 15 cas, statut `skipped` |
| `scripts/run_suite.py --suite performance` | 4 cas, statut `skipped` |
| `scripts/smoke_test_ui.py` | 9/9 pages |

Les quatre suites **se lancent et sont collectées** (30 + 12 + 15 + 5 = 62
nœuds), l'application cible démarre, les rapports JUnit sont produits et
enregistrés en base.

---

## 7. Ce qui n'a pas pu être vérifié ici

Cet environnement **ne contient aucun navigateur ni driver** :

```
google-chrome chromium firefox chromedriver geckodriver : absents
```

Les 62 scénarios sont donc tous `skipped` avec le motif explicite
« Navigateur chrome/firefox indisponible ». Aucun test Selenium n'a été
réellement exécuté contre une page web, et **je ne prétends pas le contraire** :
la correction est prouvée au niveau du hook (session pytest réelle), du
classement des échecs et de la capture (pilote factice + rapport JUnit), pas par
une exécution Chrome/Firefox réelle.

À vérifier sur votre poste (Chrome installé) :

```powershell
pytest istai/selenium_tests/suites/functional -q      # doit PASSER, pas d'INTERNALERROR
python scripts\run_suite.py --suite functional
ls data\screenshots                                  # captures des échecs éventuels
```

Un échec doit apparaître comme `FAILED` (et non `INTERNALERROR`), avec un PNG
dans `data\screenshots` et son chemin dans le message du résultat en base.

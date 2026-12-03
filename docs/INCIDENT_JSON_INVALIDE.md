# Incident : « Le JSON renvoyé par le modèle est invalide (réponse probablement tronquée) »

Deuxième rapport de diagnostic et de correction.

---

## 1. Symptôme

Génération réelle avec `gemini-3.5-flash-lite`, 6 cas par User Story, toutes les
User Stories sélectionnées. Les journaux montrent plusieurs appels réussis
(réponses de 788 à 1 302 caractères) puis :

```
InvalidResponseError: Le JSON renvoyé par le modèle est invalide
(réponse probablement tronquée).
```

Un délai dépassé avait également été observé auparavant. La connexion, la clé
et le modèle fonctionnaient.

---

## 2. Ce que le code faisait réellement

`istai/llm/parser.py` (version précédente) :

```python
try:
    return json.loads(text)          # ← 1er échec ignoré sans analyse
except json.JSONDecodeError:
    pass
start, end = text.find("["), text.rfind("]")
try:
    return json.loads(text[start:end+1])
except json.JSONDecodeError as exc:
    raise InvalidResponseError(
        "Le JSON renvoyé par le modèle est invalide (réponse probablement tronquée)."
    ) from exc
```

La première erreur de `json.loads` était **perdue** : toute anomalie de syntaxe
(forcément une troncature « probable ») recevait le même message. Le diagnostic
était donc impossible, et la formulation accusait à tort une troncature.

---

## 3. Reproduction et causes réelles

Reproduction hors ligne avec le **vrai SDK** `google-genai` (serveur HTTP
local, aucun appel à Google). Neuf formes de réponses ont été envoyées au
parseur d'origine :

| Réponse du modèle | Ancien diagnostic | Cause réelle |
|---|---|---|
| Tableau de 6 cas complet | accepté | — |
| Objet `{"test_cases": [...]}` | accepté | — |
| Clôtures ```json | accepté | — |
| Prose autour du tableau | accepté | — |
| **Guillemet double non échappé dans une valeur** | « probablement tronquée » | **JSON mal formé** (`"Le message "Compte créé" est affiché"`) |
| **JSON coupé au milieu** | « probablement tronquée » | **troncature réelle** |
| **Tableau suivi d'un second tableau** | « probablement tronquée » | **deux documents JSON** |
| Champ `technique` absent | champ obligatoire manquant | — |
| Réponse en texte libre | aucun JSON | — |

Trois causes distinctes produisaient donc le **même** message. Les réponses de
788 à 1 302 caractères observées en production sont trop courtes pour 6 cas
complets (≈ 2 200–2 600 caractères) : elles étaient soit **coupées**, soit
**mal formées** par des guillemets français, soit les deux.

Deux facteurs aggravants ont été trouvés côté client :

- **aucun schéma de réponse** n'était imposé : seul `response_mime_type="application/json"`
  était envoyé, ce qui garantit le type MIME mais **pas** la validité ni la
  complétude du JSON ;
- **aucun budget de sortie explicite** : `GEMINI_MAX_OUTPUT_TOKENS=0` laissait la
  main au modèle, et une réponse trop longue pour le budget était coupée sans
  que la plateforme ne puisse la reconstituer.

---

## 4. Correction

### 4.1 Sortie structurée (cause racine évitée)

`istai/llm/prompts.py` expose désormais `TEST_CASES_SCHEMA`, un schéma JSON
complet transmis via `response_schema` : le modèle ne peut produire qu'un JSON
**conforme** (toutes les clés obligatoires, `test_type` limité à
`positive`/`negative`, `steps` en tableau de chaînes). Vérifié sur le fil : le
SDK envoie bien `generationConfig.responseSchema`.

Contrainte de l'API Gemini *Developer* : `additionalProperties` y est refusé.
Les données de test sont donc demandées sous la forme
`[{"cle": "email", "valeur": "demo@example.com"}]`, et le parseur les
reconvertit en dictionnaire — aucune perte, aucune transformation silencieuse.
L'objet libre reste accepté (compatibilité et mode sans schéma).

### 4.2 Repli automatique

Si un modèle refuse le schéma (HTTP 400), `GeminiClient` désactive la sortie
structurée pour la session et rejoue **immédiatement** l'appel sans schéma. La
génération ne dépend donc pas de cette fonctionnalité. Réglable par
`GEMINI_RESPONSE_SCHEMA=auto|on|off`.

### 4.3 Analyse exacte des réponses

Le parseur classe chaque rejet (`InvalidResponseError.reason`) :

| `reason` | Signification | Message affiché |
|---|---|---|
| `empty` | réponse vide | « La réponse du modèle est vide. » |
| `no_json` | texte libre | « … ne contient aucun JSON » |
| `truncated` | document non refermé | « … incomplète : le document s'arrête avant sa fermeture » |
| `syntax` | JSON mal formé | « … mal formé : syntaxe invalide ligne L, colonne C » |
| `shape` | forme inattendue | « … ne contient pas la clé « test_cases » », « plusieurs documents JSON » |
| `field` | champ obligatoire absent | « Le cas n°2 ne contient pas les champs obligatoires : technique » |
| `value` | valeur inexploitable | type, enum, liste vide, paire sans `valeur` |

Le balayage est **conscient des chaînes** : un `]` à l'intérieur d'une valeur ne
tronque plus le document, et une vraie coupure est distinguée d'une erreur de
syntaxe.

### 4.4 `finish_reason` et budget

- `finish_reason=MAX_TOKENS` (ou toute variante) → `LLMResponseTruncatedError`,
  jamais un succès ;
- `finish_reason` absent ou inattendu → **journalisé** avec le nombre de tokens
  (`prompt`, `candidates`, `thoughts`) ;
- budget de sortie explicite : **4 096 tokens** par défaut (au lieu d'« aucune
  valeur »), réglable par `GEMINI_MAX_OUTPUT_TOKENS` ;
- en cas de troncature, la génération rejoue **une fois** l'appel avec un budget
  doublé (plafond 16 384).

### 4.5 Récupération limitée, sans doublon

`istai/services/test_generation_service.py` :

1. appel nominal ;
2. si troncature → nouvel appel avec budget doublé ;
3. si la réponse reste inexploitable → **une** réparation guidée
   (`build_repair_prompt` : défaut constaté + extrait refusé + rappel strict du
   format) avec `temperature=0` ;
4. si la réparation échoue → `InvalidResponseError` préfixée du code de la User
   Story, **aucune écriture**.

Rien n'est inséré avant que **toutes** les User Stories soient analysées : la
transaction SQLite « tout ou rien » est conservée, donc aucun doublon ni
génération partielle. Le mode `on_invalid="skip"` n'est plus utilisé par le
service : un cas incomplet n'est plus ignoré en silence, il déclenche la
réparation (le parseur conserve ce mode pour un usage explicite).

### 4.6 Prompt renforcé

- sortie = un unique objet `{"test_cases": [...]}`, sans clôture Markdown ni
  texte autour ;
- les neuf clés obligatoires sont listées avec leur contraintes ;
- interdiction explicite des guillemets doubles à l'intérieur des valeurs
  (apostrophes ou guillemets simples à la place) ;
- une valeur = une ligne ;
- `test_data` en paires `{"cle", "valeur"}`.

---

## 5. Fichiers modifiés

| Fichier | Changement |
|---|---|
| `istai/llm/errors.py` | `InvalidResponseError.reason` + `as_dict()` |
| `istai/llm/parser.py` | analyse consciente des chaînes, 7 causes classées, normalisation `test_data`, refus des documents multiples |
| `istai/llm/prompts.py` | `TEST_CASES_SCHEMA`, prompt renforcé, `build_repair_prompt` |
| `istai/llm/gemini_client.py` | `response_schema`, repli si refus, budget 4 096 par défaut, diagnostics `finish_reason`/tokens |
| `config/settings.py`, `.env.example` | `GEMINI_RESPONSE_SCHEMA`, budget par défaut documenté |
| `istai/services/test_generation_service.py` | reprise troncature (budget doublé) + une réparation, sans écriture partielle |
| `istai/pages/8_Configuration.py` | affiche le mode de sortie structurée et le budget |
| `tests/gemini_fake_server.py` | modes `schema_rejected`, `finish_reason` paramétrable, usage tokens |
| `tests/test_json_parser_and_recovery.py` | **40 nouveaux tests** |
| `tests/test_generation_e2e_fake_api.py` | +1 test : 6 cas, sortie structurée, bout en bout |
| `tests/test_generation_workflow.py` | contrat « cas invalide » mis à jour (réparation au lieu du silence) |

---

## 6. Tests

| Suite | Résultat |
|---|---|
| `tests/test_json_parser_and_recovery.py` (40) | **40 passed** |
| `tests/test_generation_e2e_fake_api.py` (7) | **7 passed** |
| `tests/test_generation_workflow.py` (10) | **10 passed** |
| `tests/test_llm_error_mapping.py` (20) | **20 passed** |
| Suite complète | **147 passed** |
| `scripts/smoke_test_ui.py` | 9/9 pages |
| `scripts/init_demo.py` / `scripts/export_test_cases.py` | OK |

Couverture ajoutée : JSON valide (tableau, objet, Markdown, prose), JSON
tronqué, guillemets non échappés, forme inattendue, documents multiples, champ
manquant, valeurs inexploitables, schéma envoyé sur le fil, refus du schéma
avec repli, `MAX_TOKENS`, texte coupé avec `finish_reason=STOP`, réparation
unique, absence de doublon, transaction préservée.

**Ce qui n'a pas été vérifié** : aucun appel au vrai Gemini n'a été effectué
(aucune clé dans l'environnement de développement). Le SDK, la sérialisation
HTTP, le schéma, les exceptions, le parsing et SQLite sont réels ; la réponse
du modèle lui-même reste à confirmer avec votre clé.

---

## 7. Vérification locale (Windows)

```powershell
cd $HOME\Documents\intelligent-software-testing-ai
git pull origin main
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

pytest tests -q                      # attendu : 147 passed
streamlit run app.py
```

Si une réponse est malgré tout refusée, le message indique désormais la cause
exacte (`tronquée`, `mal formé ligne/colonne`, `champ manquant`, …) et
`data/logs/platform.log` contient `finish_reason`, les tokens consommés et la
zone fautive. Pour forcer la sortie structurée ou l'interdire :
`GEMINI_RESPONSE_SCHEMA=on` / `off` dans `.env`.

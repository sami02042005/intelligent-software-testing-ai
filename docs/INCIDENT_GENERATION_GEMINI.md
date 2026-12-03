# Incident : « Impossible de joindre le service Gemini » à la génération

Rapport de diagnostic et de correction.

---

## 1. Symptôme

En cliquant sur **Generate Tests**, la plateforme affichait :

> **Impossible de joindre le service Gemini. Vérifiez votre connexion Internet.**

alors que :

- la clé `GEMINI_API_KEY` était valide ;
- un appel direct `genai.Client(...).models.generate_content(...)` fonctionnait ;
- `GeminiClient().test_connection()` renvoyait bien `[{"statut": "ok"}]` ;
- Internet, le SDK et le modèle (`gemini-3.5-flash-lite`) fonctionnaient.

Le message était donc **faux** : le réseau n'était pas en cause.

---

## 2. Reproduction

Le bug a été reproduit hors ligne, avec le **vrai SDK** `google-genai`, en le
redirigeant vers un serveur HTTP local qui renvoie de vraies réponses d'erreur
(`HttpOptions.base_url`) :

| Réponse du service | Exception SDK | Ancien classement | Ancien message affiché |
|---|---|---|---|
| 200 OK | — | OK | — |
| 400 INVALID_ARGUMENT | `ClientError` | `LLMError` générique | payload brut affiché |
| 401 UNAUTHENTICATED | `ClientError` | `InvalidAPIKeyError` | message correct |
| 403 PERMISSION_DENIED | `ClientError` | `InvalidAPIKeyError` | « clé sans accès au modèle » |
| 404 NOT_FOUND | `ClientError` | `LLMError` générique | payload brut |
| 429 RESOURCE_EXHAUSTED | `ClientError` | `QuotaExceededError` | message correct |
| 500 INTERNAL | `ServerError` | `LLMError` générique | payload brut |
| **503 UNAVAILABLE** | `ServerError` | **`LLMConnectionError`** | **« Impossible de joindre le service Gemini »** |
| 504 DEADLINE_EXCEEDED | `ServerError` | `LLMError` générique | payload brut |
| délai client dépassé | `httpx2.ReadTimeout` | **`LLMConnectionError`** | **« Impossible de joindre le service Gemini »** |
| `finish_reason=MAX_TOKENS` | aucune (HTTP 200) | **succès** | JSON tronqué envoyé au parser |
| `finish_reason=SAFETY` | aucune (HTTP 200) | `InvalidResponseError` | « réponse vide » |

La ligne en gras **reproduit exactement le message signalé**. Le test de
régression correspondant est `tests/test_llm_error_mapping.py::test_http_503_message_is_not_a_connection_error`.

---

## 3. Cause racine

Trois défauts se combinaient.

### 3.1 Classification par recherche de mots (cause du message affiché)

`GeminiClient._map_exception()` classait les erreurs en cherchant des sous-chaînes
dans le texte de l'exception :

```python
if any(token in lowered for token in ("connection", "timeout", "timed out",
                                      "unavailable", "dns", "network")):
    return LLMConnectionError("Impossible de joindre le service Gemini. ...")
```

Or le message d'une surcharge du service contient `UNAVAILABLE` :

```
503 UNAVAILABLE. {'error': {'code': 503, 'message': 'The model is overloaded...'}}
```

Toute surcharge, tout délai dépassé et tout 5xx était donc présenté comme une
panne de connexion Internet. Les erreurs 400/404/500/504 n'étaient pas
classées du tout et le payload Google brut était affiché à l'utilisateur.

### 3.2 Aucun délai ni reprise configurés

Le SDK n'applique **aucune** reprise par défaut :
`retry_args(None)` → `stop_after_attempt(1)`. Aucun `HttpOptions.timeout` n'était
fourni. Un incident transitoire (503, 504, coupure) faisait donc échouer
définitivement la génération, et un appel bloqué pouvait rester suspendu.

### 3.3 Requête monolithique de 30 cas

Un seul appel demandait **30 cas de test** (6 User Stories × 5) : prompt de
~11,9 ko et réponse longue. C'est précisément la configuration qui provoque
surcharges (503), délais dépassés (504) et réponses tronquées
(`MAX_TOKENS`) — d'où l'échec reproductible à la génération alors que
`test_connection()`, minuscule et rapide, réussissait toujours.

À ces défauts s'ajoutaient deux fragilités : la troncature n'était pas détectée
(une réponse coupée pouvait être traitée comme un succès) et la persistance
n'était pas transactionnelle (une erreur SQLite en cours d'écriture laissait des
cas partiels et une génération en statut `running`).

---

## 4. Correction

| Fichier | Changement |
|---|---|
| `istai/llm/errors.py` | Taxonomie enrichie : `LLMTimeoutError`, `LLMUnavailableError`, `LLMModelError`, `LLMAccessError`, `LLMBlockedError`, `LLMResponseTruncatedError`. Chaque erreur porte `message`, `hint`, `details`, `retryable`. |
| `istai/llm/gemini_client.py` | Classification sur `APIError.code` / `APIError.status` (et sur les exceptions de transport `httpx`/`httpx2`), plus aucune recherche de mots pour les cas structurés. Détection `MAX_TOKENS` / `SAFETY` / réponse vide. `HttpOptions` avec délai et reprises. Journalisation de l'exception d'origine (`raise ... from exc`). |
| `config/settings.py` | `GEMINI_TIMEOUT_SECONDS` (180 s), `GEMINI_MAX_ATTEMPTS` (3), `GEMINI_MAX_OUTPUT_TOKENS` (0 = défaut du modèle). |
| `.env.example` | Documentation des trois nouvelles variables. |
| `istai/llm/prompts.py` | `build_story_prompt()` : un prompt par User Story (≈ 5,5 ko). `build_prompt()` conservé pour la prévisualisation. |
| `istai/llm/parser.py` | `validate_case()` extrait et réutilisable ; mode `on_invalid="skip"` avec avertissements ; message explicite si le JSON est tronqué. |
| `istai/services/errors.py` | `PersistenceError` et `GenerationIncompleteError` : une erreur SQLite n'est plus jamais une erreur Gemini. |
| `istai/services/test_generation_service.py` | Un appel Gemini par User Story ; validation avant écriture ; **écriture transactionnelle** (tout ou rien) ; rollback et ligne d'audit en cas d'échec ; `progress` pour l'interface. |
| `istai/ui.py` | `show_llm_error()` affiche message + action conseillée + détails techniques repliés (fonctionne aussi pour les erreurs de persistance). |
| `istai/pages/2_Generation_Tests.py` | Barre de progression par User Story, gestion distincte `LLMError` / `ServiceError` / exception imprévue, aucune erreur applicative présentée comme réseau. |
| `istai/pages/8_Configuration.py` | Affiche délai, tentatives, budget de sortie et chemin du journal ; utilise le nouvel affichage d'erreur. |
| `istai/logging_config.py` | Journalisation rotative dans `data/logs/platform.log` (pile complète) + console. |

Message obtenu après correction pour un HTTP 503 :

> **Le service Gemini est temporairement indisponible (surcharge ou maintenance).**
> _type d'erreur : `LLMUnavailableError`_
> La connexion Internet n'est pas en cause. Réessayez dans quelques instants ; les tentatives sont déjà rejouées automatiquement.

---

## 5. Tests exécutés

| Suite | Contenu | Résultat |
|---|---|---|
| `tests/test_llm_error_mapping.py` | 20 tests : vrai SDK face à un serveur HTTP local (400, 401, 403, 404, 429, 500, 502, 503, 504, délai, troncature, blocage, corps illisible, reprise après 503, vraie erreur de connexion, double wrapping) | **20 passed** |
| `tests/test_generation_e2e_fake_api.py` | 5 tests : génération complète (SDK + HTTP + SQLite), reprise après 503, 503 non classé réseau, quota, modèle inconnu | **5 passed** |
| `tests/test_generation_workflow.py` | 10 tests : 1 appel par User Story, persistance, obsolescence, rollback, `PersistenceError`, cas invalides ignorés, JSON tronqué, progression | **10 passed** |
| Suite complète | `pytest tests -q` | **105 passed** |
| Interface | `python scripts/smoke_test_ui.py` (9 pages) | **9/9 OK** |

Les tests de classification et de bout en bout utilisent le **vrai SDK** contre
un serveur local : la sérialisation HTTP, les exceptions et le parsing sont
réels. **Aucun appel au vrai Gemini n'a été effectué** (aucune clé disponible
dans l'environnement de développement) : la génération réelle par le modèle
reste à confirmer sur un poste configuré.

---

## 6. Vérification locale (Windows)

```powershell
cd $HOME\Documents\intelligent-software-testing-ai
git pull origin main
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. tests (dont la régression 503)
pytest tests -q

# 2. vérification de la classification en conditions réelles
python -c "from istai.llm.gemini_client import GeminiClient; print(GeminiClient().test_connection())"

# 3. génération réelle (1 appel par User Story)
streamlit run app.py
```

En cas de nouvel incident, la cause exacte se trouve dans
`data/logs/platform.log` (type d'exception, code HTTP, statut, modèle, durée).

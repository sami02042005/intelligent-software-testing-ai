# Catalogue des cas de test

Document généré automatiquement depuis la base SQLite de la plateforme (`data/platform.db`) : **6 User Stories**, **30 cas de test**.

Chaque cas contient les champs exigés par le cahier des charges : identifiant, User Story, objectif, préconditions, données de test, étapes, résultat attendu, type (positif/négatif), technique de conception et critère d'acceptation couvert.

## US-01 — Inscription

*User Story :* En tant que visiteur, je veux créer un compte avec mon adresse e-mail et un mot de passe afin d'accéder à mon espace personnel de tâches.

**Critères d'acceptation**

- `AC-01` — Le formulaire demande une adresse e-mail, un mot de passe et sa confirmation.
- `AC-02` — Une inscription valide crée le compte, ouvre la session et affiche les tâches.
- `AC-03` — Le mot de passe contient au moins 8 caractères et la confirmation doit correspondre.
- `AC-04` — Un e-mail invalide ou déjà utilisé est refusé avec un message explicite.
- `AC-05` — Les champs obligatoires sont validés côté serveur.

**Règles métier**

- `RG-01` — L'e-mail est normalisé en minuscules et son unicité est insensible à la casse.
- `RG-02` — Le mot de passe est haché ; il n'est jamais stocké en clair.
- `RG-03` — La session est ouverte automatiquement après l'inscription.

### Cas de test

#### TC-US01-001 — Vérifier qu'une inscription avec des données valides crée le compte.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US01-001` |
| User Story | `US-01` |
| Type | positive |
| Technique | Classes d'équivalence |
| Critère couvert | AC-02 |
| Statut | validated |
| Automatisation | `US01_REGISTER_VALID` |
| Suites | cross_browser, functional, responsive |
| Préconditions | Aucun compte n'existe avec l'adresse utilisée ; le navigateur est sur /register. |
| Données de test | `{'email': 'nouveau@example.com', 'password': 'Secret123', 'confirmation': 'Secret123'}` |
| Résultat attendu | Le compte est créé, la session est ouverte et la page Mes tâches s'affiche. |

**Étapes**

1. Saisir l'adresse e-mail
2. Saisir le mot de passe et sa confirmation
3. Cliquer sur S'inscrire

#### TC-US01-002 — Vérifier le rejet d'une adresse e-mail au format invalide.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US01-002` |
| User Story | `US-01` |
| Type | negative |
| Technique | Classes d'équivalence |
| Critère couvert | AC-04 |
| Statut | validated |
| Automatisation | `US01_INVALID_EMAIL` |
| Suites | functional |
| Préconditions | Le navigateur est sur /register. |
| Données de test | `{'email': 'adresse-invalide', 'password': 'Secret123', 'confirmation': 'Secret123'}` |
| Résultat attendu | Un message « format de l'adresse e-mail est invalide » s'affiche et aucun compte n'est créé. |

**Étapes**

1. Saisir une adresse sans @
2. Saisir un mot de passe valide
3. Soumettre le formulaire

#### TC-US01-003 — Vérifier la limite basse de 8 caractères du mot de passe.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US01-003` |
| User Story | `US-01` |
| Type | negative |
| Technique | Valeurs limites |
| Critère couvert | AC-03 |
| Statut | validated |
| Automatisation | `US01_SHORT_PASSWORD` |
| Suites | functional |
| Préconditions | Le navigateur est sur /register. |
| Données de test | `{'email': 'limite@example.com', 'password': 'Aa1', 'confirmation': 'Aa1'}` |
| Résultat attendu | Le message « au moins 8 caractères » s'affiche et le compte n'est pas créé. |

**Étapes**

1. Saisir un e-mail valide
2. Saisir un mot de passe de 7 caractères ou moins
3. Soumettre

#### TC-US01-004 — Vérifier le refus d'une adresse e-mail déjà inscrite.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US01-004` |
| User Story | `US-01` |
| Type | negative |
| Technique | Règle métier / unicité |
| Critère couvert | AC-04 |
| Statut | validated |
| Automatisation | `US01_DUPLICATE_EMAIL` |
| Suites | functional |
| Préconditions | Un compte existe déjà avec duplicate@example.com. |
| Données de test | `{'email': 'duplicate@example.com', 'password': 'Secret123', 'confirmation': 'Secret123'}` |
| Résultat attendu | Le message « déjà utilisée » s'affiche et aucun second compte n'est créé. |

**Étapes**

1. Ouvrir /register
2. Saisir l'e-mail déjà utilisé et un mot de passe valide
3. Soumettre

#### TC-US01-005 — Vérifier la validation serveur des champs obligatoires à l'inscription.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US01-005` |
| User Story | `US-01` |
| Type | negative |
| Technique | Classes d'équivalence |
| Critère couvert | AC-05 |
| Statut | validated |
| Automatisation | `US01_EMPTY_FIELDS` |
| Suites | functional |
| Préconditions | Le navigateur est sur /register. |
| Données de test | `{'email': '', 'password': '', 'confirmation': ''}` |
| Résultat attendu | Des messages d'erreur indiquent que l'e-mail et le mot de passe sont obligatoires. |

**Étapes**

1. Soumettre le formulaire sans renseigner les champs

## US-02 — Connexion et déconnexion

*User Story :* En tant qu'utilisateur inscrit, je veux me connecter et me déconnecter afin de protéger l'accès à mes tâches.

**Critères d'acceptation**

- `AC-01` — Des identifiants valides ouvrent la session et affichent la liste des tâches.
- `AC-02` — Un mot de passe erroné ou un e-mail inconnu affiche une erreur générique.
- `AC-03` — Les champs e-mail et mot de passe sont obligatoires.
- `AC-04` — La déconnexion ferme la session et les pages protégées redeviennent inaccessibles.

**Règles métier**

- `RG-01` — Le message d'erreur ne révèle pas si l'adresse e-mail existe.
- `RG-02` — Le cookie de session est HttpOnly et SameSite=Lax.
- `RG-03` — Une page protégée redirige un visiteur non authentifié vers la connexion.

### Cas de test

#### TC-US02-001 — Vérifier la connexion avec des identifiants valides.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US02-001` |
| User Story | `US-02` |
| Type | positive |
| Technique | Transition d'états |
| Critère couvert | AC-01 |
| Statut | validated |
| Automatisation | `US02_LOGIN_VALID` |
| Suites | cross_browser, functional, performance, responsive |
| Préconditions | Un compte existe ; l'utilisateur est déconnecté. |
| Données de test | `{'email': 'compte.test@example.com', 'password': 'Secret123'}` |
| Résultat attendu | La session est ouverte et la page Mes tâches s'affiche. |

**Étapes**

1. Ouvrir /login
2. Saisir l'e-mail et le mot de passe
3. Cliquer sur Se connecter

#### TC-US02-002 — Vérifier le refus d'un mot de passe erroné.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US02-002` |
| User Story | `US-02` |
| Type | negative |
| Technique | Classes d'équivalence |
| Critère couvert | AC-02 |
| Statut | validated |
| Automatisation | `US02_WRONG_PASSWORD` |
| Suites | functional |
| Préconditions | Un compte existe ; l'utilisateur est déconnecté. |
| Données de test | `{'email': 'compte.test@example.com', 'password': 'MauvaisMotDePasse'}` |
| Résultat attendu | Le message générique « E-mail ou mot de passe incorrect » s'affiche et la session reste fermée. |

**Étapes**

1. Ouvrir /login
2. Saisir l'e-mail valide et un mauvais mot de passe
3. Soumettre

#### TC-US02-003 — Vérifier le refus d'un e-mail inconnu sans révéler son existence.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US02-003` |
| User Story | `US-02` |
| Type | negative |
| Technique | Règle métier / sécurité |
| Critère couvert | AC-02 |
| Statut | rejected |
| Automatisation | `US02_UNKNOWN_USER` |
| Suites | functional |
| Préconditions | Aucun compte n'existe avec cette adresse. |
| Données de test | `{'email': 'inconnu@example.com', 'password': 'Secret123'}` |
| Résultat attendu | Le même message générique que pour un mauvais mot de passe s'affiche. |

**Étapes**

1. Ouvrir /login
2. Saisir un e-mail inconnu et un mot de passe
3. Soumettre

> Commentaire de validation : Scénario déjà couvert par TC-US02-002 ; conservé pour la démonstration du refus.

#### TC-US02-004 — Vérifier la validation des identifiants vides.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US02-004` |
| User Story | `US-02` |
| Type | negative |
| Technique | Classes d'équivalence |
| Critère couvert | AC-03 |
| Statut | validated |
| Automatisation | `US02_EMPTY_FIELDS` |
| Suites | functional |
| Préconditions | L'utilisateur est déconnecté. |
| Données de test | `{'email': '', 'password': ''}` |
| Résultat attendu | Un message d'erreur s'affiche et l'accès aux tâches reste impossible. |

**Étapes**

1. Ouvrir /login
2. Soumettre le formulaire vide

#### TC-US02-005 — Vérifier la déconnexion et la protection des pages.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US02-005` |
| User Story | `US-02` |
| Type | positive |
| Technique | Transition d'états |
| Critère couvert | AC-04 |
| Statut | validated |
| Automatisation | `US02_LOGOUT` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté. |
| Données de test | `{}` |
| Résultat attendu | La session est fermée et l'accès direct à /tasks redirige vers /login. |

**Étapes**

1. Cliquer sur Déconnexion
2. Tenter d'ouvrir /tasks directement

## US-03 — Ajout de tâches

*User Story :* En tant qu'utilisateur connecté, je veux ajouter une tâche avec un titre, une description, une priorité et une échéance afin d'organiser mon travail.

**Critères d'acceptation**

- `AC-01` — Le titre est obligatoire et limité à 100 caractères.
- `AC-02` — La description est facultative et limitée à 500 caractères.
- `AC-03` — La priorité vaut basse, moyenne ou haute ; moyenne est la valeur par défaut.
- `AC-04` — L'échéance est facultative, au format AAAA-MM-JJ, et ne peut pas être passée.
- `AC-05` — La tâche créée appartient à l'utilisateur et apparaît dans sa liste et ses compteurs.

**Règles métier**

- `RG-01` — Les espaces en début et fin de titre sont supprimés.
- `RG-02` — Les caractères HTML sont échappés à l'affichage pour empêcher l'injection de script.
- `RG-03` — La date de création et l'état initial « à faire » sont définis automatiquement.

### Cas de test

#### TC-US03-001 — Vérifier l'ajout d'une tâche valide avec toutes ses données.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US03-001` |
| User Story | `US-03` |
| Type | positive |
| Technique | Classes d'équivalence |
| Critère couvert | AC-05 |
| Statut | validated |
| Automatisation | `US03_ADD_VALID` |
| Suites | cross_browser, functional, performance, responsive |
| Préconditions | L'utilisateur est connecté et se trouve sur /tasks. |
| Données de test | `{'title': 'Préparer le rapport', 'description': 'Version finale', 'priority': 'high', 'due_date': '2027-01-15'}` |
| Résultat attendu | La tâche apparaît dans la liste avec l'état À faire et les compteurs sont incrémentés. |

**Étapes**

1. Saisir le titre, la description, la priorité et l'échéance
2. Cliquer sur Ajouter la tâche

#### TC-US03-002 — Vérifier le refus d'une tâche sans titre.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US03-002` |
| User Story | `US-03` |
| Type | negative |
| Technique | Classes d'équivalence |
| Critère couvert | AC-01 |
| Statut | validated |
| Automatisation | `US03_EMPTY_TITLE` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté. |
| Données de test | `{'title': '   ', 'description': 'Sans titre', 'priority': 'medium'}` |
| Résultat attendu | Le message « titre de la tâche est obligatoire » s'affiche et aucune tâche n'est créée. |

**Étapes**

1. Saisir uniquement des espaces dans le titre
2. Soumettre le formulaire

#### TC-US03-003 — Vérifier la limite de 100 caractères du titre.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US03-003` |
| User Story | `US-03` |
| Type | negative |
| Technique | Valeurs limites |
| Critère couvert | AC-01 |
| Statut | validated |
| Automatisation | `US03_TITLE_TOO_LONG` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté. |
| Données de test | `{'title': '101 caractères', 'priority': 'medium'}` |
| Résultat attendu | Le message « ne doit pas dépasser 100 caractères » s'affiche et la tâche n'est pas créée. |

**Étapes**

1. Saisir un titre de 101 caractères
2. Soumettre le formulaire

#### TC-US03-004 — Vérifier le refus d'une échéance dans le passé.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US03-004` |
| User Story | `US-03` |
| Type | negative |
| Technique | Règle métier / valeurs limites |
| Critère couvert | AC-04 |
| Statut | validated |
| Automatisation | `US03_PAST_DUE_DATE` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté. |
| Données de test | `{'title': 'Tâche en retard', 'due_date': '2020-01-01'}` |
| Résultat attendu | Le message « ne peut pas être dans le passé » s'affiche et la tâche n'est pas créée. |

**Étapes**

1. Saisir un titre valide
2. Saisir une date passée
3. Soumettre

#### TC-US03-005 — Vérifier l'échappement des caractères HTML dans une tâche.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US03-005` |
| User Story | `US-03` |
| Type | positive |
| Technique | Robustesse / sécurité |
| Critère couvert | AC-01 |
| Statut | generated |
| Automatisation | `US03_SPECIAL_CHARS` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté. |
| Données de test | `{'title': "<script>alert('xss')</script>", 'description': '<b>test</b>'}` |
| Résultat attendu | Le texte est affiché littéralement, aucune balise script n'est exécutée et la tâche est créée. |

**Étapes**

1. Saisir un titre contenant du HTML
2. Ajouter la tâche
3. Observer le rendu

> Commentaire de validation : En attente de validation humaine.

## US-04 — Modification de tâches

*User Story :* En tant qu'utilisateur connecté, je veux modifier une de mes tâches afin de corriger ou préciser les informations saisies.

**Critères d'acceptation**

- `AC-01` — Seul le propriétaire de la tâche peut ouvrir le formulaire de modification.
- `AC-02` — Les mêmes règles de validation que l'ajout s'appliquent.
- `AC-03` — Enregistrer met à jour la tâche ; Annuler ne modifie aucune donnée.
- `AC-04` — La date de mise à jour est actualisée après une modification.

**Règles métier**

- `RG-01` — Une tâche inconnue ou appartenant à un autre utilisateur renvoie une erreur 404.
- `RG-02` — Un titre de 100 caractères est accepté, 101 caractères sont refusés.
- `RG-03` — Un titre vide est refusé et les valeurs saisies sont conservées dans le formulaire.

### Cas de test

#### TC-US04-001 — Vérifier la modification du titre d'une tâche existante.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US04-001` |
| User Story | `US-04` |
| Type | positive |
| Technique | Classes d'équivalence |
| Critère couvert | AC-03 |
| Statut | validated |
| Automatisation | `US04_EDIT_TITLE` |
| Suites | functional, performance |
| Préconditions | L'utilisateur est connecté et possède une tâche « Ancien titre ». |
| Données de test | `{'title': 'Nouveau titre'}` |
| Résultat attendu | Le nouveau titre apparaît dans la liste et un message de succès s'affiche. |

**Étapes**

1. Cliquer sur Modifier
2. Remplacer le titre
3. Cliquer sur Enregistrer

#### TC-US04-002 — Vérifier le refus d'un titre vide lors de la modification.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US04-002` |
| User Story | `US-04` |
| Type | negative |
| Technique | Classes d'équivalence |
| Critère couvert | AC-02 |
| Statut | validated |
| Automatisation | `US04_EDIT_EMPTY_TITLE` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté et possède une tâche. |
| Données de test | `{'title': ''}` |
| Résultat attendu | Le message « titre de la tâche est obligatoire » s'affiche et la tâche reste inchangée. |

**Étapes**

1. Ouvrir la modification
2. Effacer le titre
3. Enregistrer

#### TC-US04-003 — Vérifier que le bouton Annuler ne modifie pas la tâche.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US04-003` |
| User Story | `US-04` |
| Type | positive |
| Technique | Transition d'états |
| Critère couvert | AC-03 |
| Statut | validated |
| Automatisation | `US04_EDIT_CANCEL` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté et possède une tâche. |
| Données de test | `{'title': 'Titre modifié puis annulé'}` |
| Résultat attendu | La liste affiche toujours le titre initial. |

**Étapes**

1. Ouvrir la modification
2. Changer le titre
3. Cliquer sur Annuler

#### TC-US04-004 — Vérifier l'interdiction de modifier la tâche d'un autre utilisateur.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US04-004` |
| User Story | `US-04` |
| Type | negative |
| Technique | Règle métier / autorisation |
| Critère couvert | AC-01 |
| Statut | validated |
| Automatisation | `US04_EDIT_OTHER_USER` |
| Suites | functional |
| Préconditions | Deux comptes existent ; l'utilisateur A est connecté ; une tâche appartient à B. |
| Données de test | `{'task_id': 'tâche de B'}` |
| Résultat attendu | Le serveur répond 404 et aucune donnée de B n'est exposée. |

**Étapes**

1. Envoyer une requête GET /tasks/<id_de_B>/edit en étant connecté comme A

#### TC-US04-005 — Vérifier l'acceptation d'un titre de exactement 100 caractères.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US04-005` |
| User Story | `US-04` |
| Type | positive |
| Technique | Valeurs limites |
| Critère couvert | AC-02 |
| Statut | rejected |
| Automatisation | `US04_EDIT_TITLE_LIMIT` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté et possède une tâche. |
| Données de test | `{'title': '100 caractères'}` |
| Résultat attendu | La modification est acceptée et le titre complet est visible dans la liste. |

**Étapes**

1. Ouvrir la modification
2. Saisir un titre de 100 caractères
3. Enregistrer

> Commentaire de validation : Doublon de la couverture limites ; à remplacer par un cas plus prioritaire.

## US-05 — Suppression de tâches

*User Story :* En tant qu'utilisateur connecté, je veux supprimer une de mes tâches afin de retirer les éléments devenus inutiles.

**Critères d'acceptation**

- `AC-01` — Seul le propriétaire peut supprimer une tâche.
- `AC-02` — La suppression utilise une requête POST et demande une confirmation dans l'interface.
- `AC-03` — La tâche supprimée disparaît de la liste et les compteurs sont mis à jour.
- `AC-04` — Une tâche inconnue ou appartenant à un autre utilisateur renvoie une erreur 404.

**Règles métier**

- `RG-01` — La suppression est définitive dans la base de données.
- `RG-02` — Aucune suppression n'est possible par une simple requête GET.

### Cas de test

#### TC-US05-001 — Vérifier la suppression d'une tâche après confirmation.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US05-001` |
| User Story | `US-05` |
| Type | positive |
| Technique | Scénario nominal |
| Critère couvert | AC-03 |
| Statut | validated |
| Automatisation | `US05_DELETE_TASK` |
| Suites | cross_browser, functional |
| Préconditions | L'utilisateur est connecté et possède une tâche. |
| Données de test | `{}` |
| Résultat attendu | La tâche disparaît de la liste et les compteurs sont décrémentés. |

**Étapes**

1. Cliquer sur Supprimer
2. Accepter la confirmation

#### TC-US05-002 — Vérifier que l'annulation de la confirmation conserve la tâche.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US05-002` |
| User Story | `US-05` |
| Type | positive |
| Technique | Transition d'états |
| Critère couvert | AC-02 |
| Statut | validated |
| Automatisation | `US05_DELETE_CANCEL` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté et possède une tâche. |
| Données de test | `{}` |
| Résultat attendu | La tâche reste présente dans la liste. |

**Étapes**

1. Cliquer sur Supprimer
2. Refuser la confirmation

#### TC-US05-003 — Vérifier l'interdiction de supprimer la tâche d'un autre utilisateur.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US05-003` |
| User Story | `US-05` |
| Type | negative |
| Technique | Règle métier / autorisation |
| Critère couvert | AC-01 |
| Statut | validated |
| Automatisation | `US05_DELETE_OTHER_USER` |
| Suites | functional |
| Préconditions | Deux comptes existent ; une tâche appartient à B ; A est connecté. |
| Données de test | `{}` |
| Résultat attendu | Le serveur répond 404 et la tâche de B existe toujours. |

**Étapes**

1. Envoyer une requête POST /tasks/<id_de_B>/delete en tant que A

#### TC-US05-004 — Vérifier la persistance de la suppression après actualisation.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US05-004` |
| User Story | `US-05` |
| Type | positive |
| Technique | Persistance des données |
| Critère couvert | AC-03 |
| Statut | validated |
| Automatisation | `US05_DELETE_PERSISTENCE` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté et possède une tâche. |
| Données de test | `{}` |
| Résultat attendu | La tâche ne réapparaît pas après actualisation. |

**Étapes**

1. Supprimer la tâche
2. Accepter la confirmation
3. Actualiser la page

#### TC-US05-005 — Vérifier la réponse 404 lors de la suppression d'un identifiant inconnu.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US05-005` |
| User Story | `US-05` |
| Type | negative |
| Technique | Robustesse |
| Critère couvert | AC-04 |
| Statut | generated |
| Automatisation | `US05_DELETE_UNKNOWN_ID` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté. |
| Données de test | `{'task_id': 999999}` |
| Résultat attendu | Le serveur répond 404 sans erreur serveur. |

**Étapes**

1. Envoyer une requête POST /tasks/999999/delete

> Commentaire de validation : En attente de validation humaine.

## US-06 — Recherche et changement d'état

*User Story :* En tant qu'utilisateur connecté, je veux rechercher mes tâches et les marquer terminées ou à faire afin de suivre mon avancement.

**Critères d'acceptation**

- `AC-01` — La recherche porte sur le titre et la description, sans tenir compte de la casse.
- `AC-02` — Le filtre d'état propose Toutes, À faire et Terminées.
- `AC-03` — Une recherche sans résultat affiche un message dédié.
- `AC-04` — Le bouton Terminer/Rouvrir inverse l'état de la tâche et actualise les compteurs.
- `AC-05` — La recherche et les changements d'état ne concernent que les tâches de l'utilisateur.

**Règles métier**

- `RG-01` — Le terme de recherche est tronqué à 100 caractères et les espaces superflus sont retirés.
- `RG-02` — La transition d'état est réversible : à faire -> terminée -> à faire.
- `RG-03` — Les compteurs total, à faire et terminées restent cohérents après chaque action.

### Cas de test

#### TC-US06-001 — Vérifier une recherche exacte sur le titre.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US06-001` |
| User Story | `US-06` |
| Type | positive |
| Technique | Classes d'équivalence |
| Critère couvert | AC-01 |
| Statut | validated |
| Automatisation | `US06_SEARCH_EXACT` |
| Suites | cross_browser, functional, performance, responsive |
| Préconditions | L'utilisateur est connecté et possède une tâche « Acheter du lait ». |
| Données de test | `{'q': 'Acheter du lait'}` |
| Résultat attendu | Seule la tâche correspondante est affichée. |

**Étapes**

1. Saisir le titre complet dans la recherche
2. Cliquer sur Rechercher

#### TC-US06-002 — Vérifier une recherche partielle insensible à la casse.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US06-002` |
| User Story | `US-06` |
| Type | positive |
| Technique | Classes d'équivalence |
| Critère couvert | AC-01 |
| Statut | validated |
| Automatisation | `US06_SEARCH_PARTIAL` |
| Suites | functional |
| Préconditions | L'utilisateur possède des tâches dont « Préparer la soutenance ». |
| Données de test | `{'q': 'souten'}` |
| Résultat attendu | Les tâches contenant ce fragment dans le titre ou la description sont affichées. |

**Étapes**

1. Saisir un fragment en minuscules
2. Lancer la recherche

#### TC-US06-003 — Vérifier l'affichage d'un message quand aucun résultat ne correspond.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US06-003` |
| User Story | `US-06` |
| Type | negative |
| Technique | Classes d'équivalence |
| Critère couvert | AC-03 |
| Statut | validated |
| Automatisation | `US06_SEARCH_NO_RESULT` |
| Suites | functional |
| Préconditions | L'utilisateur est connecté et possède au moins une tâche. |
| Données de test | `{'q': 'zzz-aucun-resultat'}` |
| Résultat attendu | Le message « Aucune tâche ne correspond à votre recherche » s'affiche. |

**Étapes**

1. Saisir un terme sans correspondance
2. Lancer la recherche

#### TC-US06-004 — Vérifier la transition À faire -> Terminée.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US06-004` |
| User Story | `US-06` |
| Type | positive |
| Technique | Transition d'états |
| Critère couvert | AC-04 |
| Statut | validated |
| Automatisation | `US06_TOGGLE_COMPLETE` |
| Suites | cross_browser, functional, responsive |
| Préconditions | L'utilisateur possède une tâche à faire. |
| Données de test | `{}` |
| Résultat attendu | La tâche passe à Terminée, le compteur Terminées augmente et À faire diminue. |

**Étapes**

1. Cliquer sur Terminer
2. Observer l'état et les compteurs

#### TC-US06-005 — Vérifier la transition Terminée -> À faire.

| Champ | Valeur |
|---|---|
| Identifiant | `TC-US06-005` |
| User Story | `US-06` |
| Type | positive |
| Technique | Transition d'états |
| Critère couvert | AC-04 |
| Statut | validated |
| Automatisation | `US06_TOGGLE_REOPEN` |
| Suites | functional |
| Préconditions | L'utilisateur possède une tâche terminée. |
| Données de test | `{}` |
| Résultat attendu | La tâche redevient À faire et les compteurs sont cohérents. |

**Étapes**

1. Cliquer sur Rouvrir
2. Observer l'état et les compteurs


# Plan de développement — YAZIO MCP

## Mission

Construire en Python un serveur MCP non officiel et maintenable pour l’API
privée YAZIO v22, sans reprendre l’ancien package npm `yazio` limité à la v15.

Le projet utilise Python 3.11+, `uv`, FastMCP 4 (stdio par défaut),
`httpx.AsyncClient`, Pydantic v2, pytest, respx, Ruff et mypy.

Référence communautaire :
<https://github.com/yazio-community/yazio-api-specification>.

## Règles impératives

- YAZIO ne fournit aucune API publique : ne jamais présenter les routes ou
  schémas observés comme un contrat stable.
- Ne jamais écrire sur un compte YAZIO réel sans annoncer précisément
  l’opération et obtenir l’accord explicite de l’utilisateur.
- Les validations initiales sont locales ou en lecture seule.
- Les tests standards ne doivent jamais toucher un compte réel.
- Ne jamais journaliser identifiants, mots de passe, tokens OAuth, en-têtes
  d’authentification ou données de santé.
- Ne pas inventer une route, un payload ou une sémantique. Toute observation
  doit devenir une fixture sanitisée et un test.
- Conserver la couche FastMCP fine, sans logique d’accès à YAZIO.
- Ne pas réinitialiser Git ou `uv` et préserver les changements existants.
- Ne pas ajouter d’abstraction sans cas d’usage ou test qui la justifie.

## Architecture

[ARCHITECTURE.md](ARCHITECTURE.md) est la référence pour la structure, les
décisions et les comportements observés de l’API. La mettre à jour avec tout
changement qui la contredit.

- `YazioGateway` reste un `typing.Protocol` asynchrone.
- Les modèles de réponse utilisent `ConfigDict(extra="allow")`.
- Un outil MCP ne renvoie jamais un modèle de réponse YAZIO directement : il
  passe par une vue en liste blanche de `views.py`.
- Rien d’autre que le protocole MCP ne doit être écrit sur stdout.

## État d’avancement

### Phase 1 — Socle local : terminée

- Package et distribution nommés `yazio_mcp`.
- Point d’entrée `yazio-mcp = "yazio_mcp.server:main"`.
- FastMCP servi en Streamable HTTP sur `127.0.0.1:8000/mcp` par défaut.
- Hôte, port et chemin configurables par arguments CLI.
- Route `GET /health` et outil MCP `health_check`, sans appel à YAZIO.
- Tests locaux, Ruff, mypy et fichier `uv.lock` opérationnels.

### Phase 2 — Configuration et modèles : terminée

- Configuration YAZIO chargée par `pydantic-settings`, avec secrets masqués.
- URL v22 et timeouts HTTP configurables et validés localement.
- Modèles d’authentification, utilisateur, produits et journal tolérants aux
  champs inconnus.
- Catégories `products`, `simple_products` et `recipe_portions` distinctes.
- Dates et heures connues normalisées par la validation des réponses.
- Fixtures sanitisées et tests locaux, sans appel réseau.

### Phase 3 — Port, adaptateur et authentification : terminée

- Port asynchrone `YazioGateway` défini pour les cinq lectures déjà observées.
- `YazioHttpClient` fondé sur un `httpx.AsyncClient` partagé et fermable.
- Authentification JSON sur `oauth/token`, relativement à la base v22.
- Token conservé en mémoire avec expiration et verrou anti-concurrence.
- Refresh token utilisé lorsqu’il existe, avec réauthentification de secours.
- `User-Agent` centralisé et erreurs applicatives stables, dont
  `version_blocked`.
- Service de journal testé avec un faux gateway, sans HTTP.
- Authentification, expiration, refresh et erreurs couverts par `respx`.

### Phase 4 — Lecture seule : terminée

- Cinq outils de lecture, validés manuellement sur un compte réel.

### Phase 5 — Socle de distribution : terminée

- stdio par défaut, HTTP local en option.
- `YAZIO_READ_ONLY`, User-Agent par défaut, sorties en liste blanche.
- Licence MIT, pre-commit et CI.

### Phase 6 — Outils d’écriture : terminée

- `add_manual_food_entry` (Quick Add) : une macro absente est omise.
- `search_products(query)` : sexe et pays lus dans le profil et mis en cache.
- Quantité en unité de base, ou portion convertie par le serveur.
- Repas limité aux quatre créneaux ; jour et heure facultatifs.
- Ajouts, Quick Add et suppression validés manuellement sur le compte de test.

### Phase 7 — Validation réelle : terminée

- `pytest -m live`, ignoré par défaut, sur un compte dédié.
- Les tests d’écriture échouent avant tout ajout si `YAZIO_TEST_ACCOUNT` n’est
  pas égal à `YAZIO_USERNAME`.
- Couvre les ajouts (poids, volume, portion), le Quick Add et la suppression.

## Plan restant

### Phase 8 — Publication

- Pousser un tag `vX.Y.Z` identique à la version de `pyproject.toml` publie sur
  PyPI par Trusted Publishing (`release.yml`). Ne jamais pousser ce tag sans
  accord explicite : un numéro de version ne peut pas être réutilisé.
- Avant chaque publication : `uv run pytest -m live` sur le compte de test.

Aucun agent dédié n’est prévu : le serveur s’utilise depuis un client MCP
existant, comme Claude. L’ancien projet d’agent est archivé.

## MVP fonctionnel visé

| Outil | Nature | Rôle |
|---|---|---|
| `health_check` | Locale | Vérifier le processus MCP |
| `get_user` | Lecture | Obtenir le profil utilisateur |
| `get_user_daily_summary` | Lecture | Lire le résumé nutritionnel quotidien |
| `get_user_consumed_items` | Lecture | Lire les trois catégories du journal |
| `search_products` | Lecture | Rechercher un produit YAZIO |
| `get_product` | Lecture | Lire les détails d’un produit |
| `add_consumed_product` | Écriture | Ajouter un produit YAZIO au journal |
| `add_manual_food_entry` | Écriture | Ajouter une entrée manuelle |
| `delete_consumed_item` | Destructive | Supprimer une entrée par identifiant |

La modification d’une entrée reste hors MVP jusqu’à déterminer si YAZIO
utilise une route dédiée, une réécriture avec le même identifiant ou une
suppression suivie d’une création.

## Stratégie de tests

- `tests/unit/` : modèles, services, configuration et faux gateway.
- `tests/integration/` : adaptateur HTTP simulé avec respx et serveur MCP.
- `tests/fixtures/` : réponses JSON sanitisées sans données personnelles.
- `pytest -m live` : tests réels optionnels, ignorés par défaut.

Commandes obligatoires avant de terminer une phase :

```bash
uv run pre-commit run --all-files
uv run pytest
```

## Points à confirmer par observation

- Routes, paramètres et schémas v22 exacts.
- Unités de l’énergie et des macronutriments.
- Sémantique de `date` et gestion du fuseau horaire.
- Format et durée de vie des tokens, disponibilité du refresh token.
- Pagination et localisation de la recherche.
- Mécanisme de modification d’une entrée.

Chaque réponse YAZIO utilisée pour les tests doit être sanitisée avant son
ajout au dépôt.

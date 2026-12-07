# Argos

Argos est une plateforme auto-hébergée de veille RSS/Atom. Elle collecte, classe et déduplique des signaux, génère des rapports thématiques et permet d’interroger le corpus avec un assistant RAG local.

## Fonctionnalités

- catalogue de sources et taxonomie configurables en YAML ;
- collecte concurrente, scoring, tags hérités et déduplication dans SQLite ;
- recherche, filtres multisélection et vues sauvegardées ;
- favoris, signaux masqués et visualisations éditoriales ;
- index vectoriel Chroma et assistant conversationnel avec citations ;
- rapports thématiques et bot Telegram interactif ;
- suivi de la collecte, des sources et de l’index RAG.

## Architecture

- `backend/` : API Flask, collecte, stockage et RAG ;
- `web/` : SPA React/Vite servie par nginx ;
- `config/` : sources, modèles, prompts, vues et Telegram ;
- `data/` : SQLite, Chroma et rapports persistants ;
- `systemd/` : exemple de planification des collectes.

SQLite est la source de vérité. Chroma est un index dérivé reconstructible. Les fonctions IA utilisent un serveur compatible Ollama configuré dans `config/ai.yaml`.

## Démarrage

Prérequis : Docker Engine et Docker Compose.

```bash
docker compose up -d --build
curl --fail http://127.0.0.1:1207/api/health
```

L’interface est disponible sur <http://localhost:1207>. Les données de `data/` et `data-cyber/` doivent être conservées entre les reconstructions.

## Deux modes de veille

Le sélecteur **IA / Cybersécurité**, dans le header, ouvre deux espaces avec les mêmes vues. Le mode IA conserve son catalogue et son comportement. Le mode cyber démarre avec huit flux RSS publics, sans restriction de technologies ni enrichissement CVE.

| | IA | Cybersécurité |
|---|---|---|
| Backend | `api` | `api-cyber` |
| API publique | `/api/*` | `/api/cyber/*` |
| Configuration | `config/` | `config/cyber/` |
| SQLite, Chroma, rapports | `data/` | `data-cyber/` |
| Collecte quotidienne | 9 h 15 | 10 h 15 |
| Token du bot dans `.env` | `TELEGRAM_BOT_TOKEN` | `CYBER_TELEGRAM_BOT_TOKEN` |

Les deux backends exécutent le même code dans des processus et volumes séparés. Le backend cyber ajoute une limite mémoire de 700 Mo. Les horaires suivent le fuseau de l’hôte : le décalage est d’une heure entre les démarrages programmés, sans attente de la fin du cycle IA.

Sur l'hôte Docker, les backends écrivent leurs logs sur le disque local. Pour la copie NAS vers Kiosk, installer le timer utilisateur décrit dans [la procédure de journalisation](docs/logging.md).

Dans **Cybersécurité → Config → YAML → Profil de recherche**, les listes `filter.include_tags`, `filter.include_keywords`, `filter.exclude_tags` et `filter.exclude_keywords` contrôlent l’ingestion. Une inclusion quelconque suffit ; les exclusions priment. Listes vides : tout accepter. Les mots-clés sont recherchés dans le titre/résumé RSS, sans distinction de casse. Les articles refusés ne sont pas stockés. Les changements de filtre portent sur les ingestions suivantes et ne purgent pas l’historique déjà accepté.

Le bot cyber est dédié : renseigner `CYBER_TELEGRAM_BOT_TOKEN` dans le `.env` hôte, puis `chat_ids` et `enabled: true` dans `config/cyber/telegram.yaml`. Aucun token ne doit être placé dans le YAML. Après synchronisation et build, installer le nouveau timer sur l’hôte :

```bash
sudo cp systemd/argos-cyber-collect.service systemd/argos-cyber-collect.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now argos-cyber-collect.timer
curl --fail http://127.0.0.1:1207/api/cyber/health
```

`rsync.sh` protège les configurations cyber et `data-cyber/` ; seules les configurations absentes sont amorcées. Le filtre est couvert par [`test_feed_filtering.py`](tests/tdd/test_feed_filtering.py), l’isolation par [`test_watch_modes.py`](tests/tdd/test_watch_modes.py), le navigateur par [`watch_modes.browser.cjs`](tests/tdd/watch_modes.browser.cjs).

## Développement

Prérequis supplémentaires : Python, Node.js et les dépendances du backend.

```bash
PYTHONPATH=backend python -m flask --app app run --host 127.0.0.1 --port 8000
npm --prefix web install
npm --prefix web run dev
```

Vite proxifie `/api` vers Flask. Les chemins et services externes se configurent par YAML ou variables d’environnement.

## Configuration

- `config/sources.yml` : sources, catégories, tags, priorités et rétention ;
- `config/ai.yaml` : modèles, embeddings, Chroma et retrieval ;
- `config/prompt.yaml` : prompts de l’assistant et des rapports ;
- `config/profile.yaml` : intérêts, exclusions et axes de rapport préférés ;
- `config/report_template.md` : structure Markdown du rapport ;
- `config/views.yaml` : vues sauvegardées de Flux ;
- `config/telegram.yaml` : activation et destinataires Telegram ;
- `config/sentences.yaml` : phrases optionnelles du sommaire Telegram.

Les secrets, notamment `TELEGRAM_BOT_TOKEN`, doivent rester dans `.env` et ne jamais être versionnés.

## Vérifications

```bash
ruff check backend tests
black --check backend tests
PYTHONPATH=backend python -m unittest discover -s tests/tdd
npm --prefix web run lint
npm --prefix web run build
docker compose config --quiet
```

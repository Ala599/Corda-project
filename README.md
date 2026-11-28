# Middleware Corda–Hedera — partie B

Cette partie reçoit les événements du webserver Corda du partenaire A, publie une preuve minimale sur Hedera Consensus Service (HCS), puis expose des moyens de consulter et vérifier cette preuve. Les documents médicaux restent hors chaîne.

## Architecture et flux

```mermaid
flowchart LR
    A[État médical fictif sur Corda] --> B[Event Listener de A]
    B -->|GET /events, port 10050| C[bridge.py]
    C -->|POST /events, 5 champs autorisés| D[FastAPI]
    D --> E[(SQLite : PENDING / PUBLISHED / FAILED)]
    E --> F[queue_worker.py]
    F -->|preuve JSON minimale| G[Topic HCS Hedera]
    H[Verification Engine] -->|lecture Mirror Node| G
    H --> E
    I[Interface /ui] --> D
    J[Hash recalculé du fichier, hook futur] --> H
```

1. Corda conserve le hash SHA-256 du fichier et le webserver expose les événements sur `GET /events?after=N`. Chaque événement source contient notamment `seq`, `artifact_id`, `document_type` et `status` en plus du contrat partagé.
2. `bridge.py` interroge ce endpoint et ne transmet que `case_id`, `document_hash`, `corda_tx_id`, `event_type` et `timestamp` vers `POST /events`. Le timestamp `Instant.toString()` est ISO-8601 UTC ; le pont le remplace par l'heure de réception UTC s'il manque ou est illisible.
3. FastAPI enregistre l'événement dans SQLite sous le statut `PENDING`. `corda_tx_id` est la clé d'idempotence : une nouvelle réception de la même transaction est renvoyée comme `DUPLICATE`.
4. Le worker crée la preuve, l'envoie au topic HCS, puis marque la ligne `PUBLISHED`. Une `ValueError` rend immédiatement la ligne `FAILED`. Une indisponibilité Hedera reste `PENDING` et suit un backoff exponentiel plafonné à 60 secondes ; le maximum par défaut est six tentatives.
5. La preuve peut être relue par Mirror Node. L'API vérifie qu'elle correspond à l'événement et au `proof_id` enregistrés. Le Verification Engine compare les hashes Corda et Hedera ; un hash recalculé hors chaîne peut être envoyé à `/verify/{case_id}?offchain_hash=...`.

## Modules

| Module | Rôle |
| --- | --- |
| `bridge.py` | Polling de Corda, filtrage du contrat et reprise après erreur réseau. |
| `api.py` | Réception des événements, consultation des preuves, vérification, interface et commandes de démonstration. |
| `proof_generator.py` | Validation SHA-256, liste blanche et génération de `proof_id`. |
| `hedera_connector.py` | Publication HCS et lecture d'une preuve par Mirror Node ; mode mock avec `HEDERA_MOCK=1`. |
| `sync_manager.py` | File SQLite, idempotence et transitions de statut. |
| `queue_worker.py` | Publication en arrière-plan, reprises Hedera et backoff. |
| `verification_b.py` | Sélection d'une preuve publiée et lecture du hash, du `proof_id` et du timestamp de consensus. |
| `benchmark.py` | Envoi de 30 événements synthétiques par défaut, statistiques de délai et export CSV. |
| `ui.html` | Interface légère servie sur `/ui`. |
| `tests/` | Tests pytest en SQLite temporaire et Hedera mocké. |

## Confidentialité

Le message public HCS contient seulement les cinq champs autorisés par le contrat ainsi qu'un `proof_id` aléatoire. Aucun document, contenu clinique, `artifact_id` ni `document_type` n'est envoyé sur Hedera. `case_id` et `corda_tx_id` doivent rester pseudonymisés. Le fichier original et son stockage (`storage/<case_id>`) ne sont pas lus par cette partie.

Un hash publié reste une donnée publique et permanente ; un hash ne chiffre pas le document et peut être comparé à des fichiers devinés. N'utilisez donc que des données fictives pour la démonstration et n'incluez aucun identifiant réel ou champ médical dans les messages.

## Configuration et exécution

Les paramètres Hedera sont fournis à l'exécution par l'environnement local, notamment `HEDERA_ACCOUNT_ID`, `HEDERA_PRIVATE_KEY`, `HEDERA_NETWORK`, `HEDERA_TOPIC_ID` et `HEDERA_MOCK`. Ne publiez pas `.env`. Le `.gitignore` et le `.dockerignore` excluent ce fichier.

Lancer l'API en mode simulé :

```bash
HEDERA_MOCK=1 uvicorn api:app --host 0.0.0.0 --port 8000
```

Lancer le pont dans un autre terminal lorsque le serveur A est disponible :

```bash
python bridge.py
```

Par défaut, le pont lit `http://localhost:10050/events` et publie sur `http://localhost:8000/events`. Les variables `CORDA_EVENTS_URL`, `MIDDLEWARE_EVENTS_URL`, `BRIDGE_POLL_INTERVAL_SECONDS` et `BRIDGE_REQUEST_TIMEOUT_SECONDS` permettent de changer ces valeurs.

Ouvrir ensuite `http://localhost:8000/ui`. L'API fournit aussi `GET /proofs/{case_id}`, `GET /proofs/{case_id}/{corda_tx_id}/onchain` et `GET /verify/{case_id}`. Le paramètre optionnel `corda_tx_id` choisit une transaction précise ; sans lui, la route utilise la preuve publiée la plus récente.

Docker et les scénarios détaillés sont décrits dans [DEMO.md](DEMO.md). Pour exécuter le benchmark, démarrer d'abord l'API et lancer `python benchmark.py`. Il envoie 30 événements synthétiques ; `BENCHMARK_COUNT`, `API_BASE_URL`, `BENCHMARK_TIMEOUT_SECONDS` et `BENCHMARK_CSV` sont configurables. Le CSV par défaut est `benchmark_results.csv`.

## Tests

Installer les dépendances de développement puis lancer la suite :

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Les tests fixent `HEDERA_MOCK=1`, neutralisent le chargement de `.env` et utilisent une base SQLite temporaire. Ils ne contactent ni Corda ni Hedera Testnet.

## Limites connues

- La livraison est **at-least-once**. Après un redémarrage, le pont repart de `seq=0` ; les doublons sont neutralisés côté middleware par `corda_tx_id`.
- La liste d'événements du listener Corda est en mémoire et reconstruite au démarrage depuis le vault ; le curseur du pont n'est pas persisté.
- La route de comparaison avec le fichier attend encore le hash recalculé d'A. Il faut le fournir à `offchain_hash` ; aucun fichier de `storage/<case_id>` n'est ouvert ici.
- Les routes `/admin/outage/{state}` et `/admin/retry-failed` ne sont pas protégées. Ne les exposez pas à un réseau non fiable.
- La lecture Mirror Node du connecteur est actuellement configurée pour Hedera Testnet. La base SQLite et le worker conviennent à une démonstration mono-instance, pas à un déploiement hautement disponible.
- Les messages HCS sont publics et immuables ; une erreur publiée ne peut pas être supprimée, seulement suivie d'un nouvel événement correctif.

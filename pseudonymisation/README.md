# API de pseudonymisation - Partie A

Cette API cree des dossiers medicaux fictifs, pseudonymise les identifiants directs,
stocke la version pseudonymisee hors chaine et l'enregistre sur Corda.

## Installation

```bash
cd pseudonymisation
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Variables d'environnement

- `PSEUDO_SECRET` : cle HMAC-SHA-256 obligatoire. Ne pas committer cette cle.
- `PSEUDO_ALLOW_DEFAULT=1` : uniquement pour un usage local de demonstration. Si cette variable
  est absente, l'application refuse de demarrer sans `PSEUDO_SECRET`.
- `OFFCHAIN_BASE_DIR` : dossier racine du stockage hors chaine. Par defaut :
  `<dossier pseudonymisation>/storage`.
- `CORDA_GATEWAY` : URL de la passerelle Corda, par defaut `http://localhost:10050`.

## Ordre de demarrage

1. Notary Corda.
2. PartyA Corda.
3. PartyB Corda.
4. Passerelle Spring Boot sur le port 10050.
5. API de la Partie A :

```bash
PSEUDO_SECRET='cle-locale-fictive-uniquement' \
OFFCHAIN_BASE_DIR="$(pwd)/storage" \
uvicorn api:app --host 127.0.0.1 --port 8001
```

Le format public du chemin reste `storage/<case_id>/<artifact_id>.json`, meme si
`OFFCHAIN_BASE_DIR` pointe vers un autre dossier reel.

## Tests

```bash
python -m pytest pseudonymisation/tests -q
```

## Curl

```bash
curl http://localhost:8001/health

curl -X POST http://localhost:8001/cases \
  -H 'Content-Type: application/json' \
  -d '{"document":{"national_id":"12345678","name":"Fictif","date_of_birth":"1990-01-01","diagnosis":"test"},"document_type":"lab_report"}'

curl http://localhost:8001/cases/CASE-000000000000/history
curl http://localhost:8001/cases/CASE-000000000000/artifacts/ART-00000000
```

# Scénarios de démonstration

Le service FastAPI écoute sur `http://localhost:8000`. Le webserver Corda du dépôt A doit écouter sur le port `10050`, et `bridge.py` tourne dans un terminal séparé.

## Démarrage principal

Pour une démonstration locale sans réseau Hedera, démarrer le middleware en mode mock :

```bash
HEDERA_MOCK=1 uvicorn api:app --host 0.0.0.0 --port 8000
```

Dans un second terminal, démarrer le pont :

```bash
python bridge.py
```

Le pont interroge `http://localhost:10050/events` et transmet les événements à `http://localhost:8000/events`. Déclencher ensuite l'enregistrement d'un dossier fictif côté Corda. Ouvrir `http://localhost:8000/ui` pour rechercher son `case_id`, voir son statut, ouvrir son topic dans HashScan et lancer la vérification.

Pour utiliser Hedera Testnet, fournir les variables Hedera dans `.env`, démarrer le middleware avec `HEDERA_MOCK=0`, puis vérifier le topic dans l'explorateur. Les messages HCS ne contiennent que les champs autorisés de la preuve.

Le middleware peut aussi être lancé avec Docker Compose :

```bash
docker compose up --build
```

La configuration Docker attend `.env` à l'exécution. Ce fichier est exclu de l'image.

## Hedera indisponible puis reprise

Depuis l'interface, cliquer sur **Panne Hedera : on**, puis déclencher un nouvel événement Corda. Dans la recherche UI, son statut doit rester `PENDING`. Cliquer sur **Panne Hedera : off**, le worker réessaie, puis le statut passe à `PUBLISHED` en mode mock. Le même scénario fonctionne avec une indisponibilité réseau Testnet, sous réserve du backoff du worker.

Les routes équivalentes sont :

```bash
curl -X POST http://localhost:8000/admin/outage/on
curl -X POST http://localhost:8000/admin/outage/off
```

## Vérification et incohérence

Dans l'interface, saisir un hash hors chaîne différent du hash enregistré pour obtenir `MODIFIED`. Sans hash hors chaîne, `VALID` confirme uniquement la concordance Corda–Hedera et `offchain_checked` reste `false`.

Le cas `INCOHERENT` est reproduit dans le test mock qui altère le hash relu depuis HCS, puis appelle `/verify/{case_id}`. Le test correspondant est :

```bash
python -m pytest tests/test_verification.py::test_verify_route_reports_valid_modified_and_incoherent -q
```

L'endpoint de lecture détaillée `/proofs/{case_id}/{corda_tx_id}/onchain` détecte aussi la preuve altérée et répond HTTP 409.

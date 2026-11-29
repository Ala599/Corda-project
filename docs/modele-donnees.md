# Modele de donnees Corda

## MedicalRecordState

| Champ | Type | Description |
|---|---|---|
| `caseId` | `String` | Identifiant pseudonymise `CASE-` suivi de 12 caracteres hexadecimaux. |
| `artifactId` | `String` | Identifiant de l'artifact hors chaine. |
| `documentHash` | `String` | SHA-256 canonique du document, 64 caracteres hexadecimaux. |
| `documentType` | `String` | Type documentaire, par exemple `lab_report`. |
| `createdAt` | `Instant` | Horodatage de creation du record. |
| `owner` | `Party` | Hopital proprietaire; participant de l'etat. |
| `status` | `RecordStatus` | `REGISTERED`, `UPDATED` ou `REVOKED`. |
| `offChainRef` | `String` | Chemin relatif `storage/<case_id>/<artifact_id>.json`. |
| `linearId` | `UniqueIdentifier` | Identifiant lineaire Corda. |

## Regles du MedicalRecordContract

1. L'enregistrement ne contient aucune entree.
2. Une seule sortie est attendue.
3. `caseId` ne doit pas etre vide.
4. `documentHash` doit contenir exactement 64 caracteres hexadecimaux.
5. Le statut initial doit etre `REGISTERED`.
6. La cle du `owner` doit signer la transaction.

## Format de l'evenement relayé

| Champ | Description |
|---|---|
| `seq` | Numero sequentiel du journal en memoire. |
| `case_id` | Identifiant pseudonymise. |
| `artifact_id` | Identifiant de l'artifact. |
| `document_hash` | Empreinte SHA-256. |
| `document_type` | Type documentaire. |
| `corda_tx_id` | Hash de la reference de transaction Corda. |
| `event_type` | Toujours `RECORD_REGISTERED` pour l'enregistrement initial. |
| `timestamp` | Horodatage ISO de la creation Corda. |
| `status` | Statut Corda. |
| `off_chain_ref` | Reference du stockage hors chaine. |

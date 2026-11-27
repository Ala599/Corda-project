import hashlib, hmac, json, os, sys, uuid
from pathlib import Path

SECRET = os.environ.get("PSEUDO_SECRET", "dev-secret-change-me").encode()
DIRECT_IDENTIFIERS = {"name", "first_name", "last_name", "national_id",
                      "phone", "email", "address", "date_of_birth"}


def pseudonymize(raw):
    if not isinstance(raw, dict) or "national_id" not in raw:
        raise ValueError("Invalid file: a JSON object with 'national_id' is expected")
    # HMAC with a secret key: the case ID cannot be recomputed by guessing the ID number
    digest = hmac.new(SECRET, str(raw["national_id"]).encode(), hashlib.sha256).hexdigest()
    case_id = "CASE-" + digest[:12]
    clean = {k: v for k, v in raw.items() if k not in DIRECT_IDENTIFIERS}
    if "date_of_birth" in raw:
        clean["birth_year"] = str(raw["date_of_birth"])[:4]  # generalisation
    clean["case_id"] = case_id
    return case_id, clean


def canonical(doc):
    # Same content always gives the same bytes, so the same hash
    return json.dumps(doc, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def main(path, document_type):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    case_id, clean = pseudonymize(raw)
    data = canonical(clean)
    document_hash = hashlib.sha256(data).hexdigest()

    artifact_id = "ART-" + uuid.uuid4().hex[:8]
    folder = Path("storage") / case_id
    folder.mkdir(parents=True, exist_ok=True)
    file_path = folder / (artifact_id + ".json")
    file_path.write_bytes(data)

    result = {
        "case_id": case_id,
        "artifact_id": artifact_id,
        "document_hash": document_hash,
        "document_type": document_type,
        "off_chain_ref": str(file_path),
    }
    print(json.dumps(result, indent=2))
    print("\nCorda command:")
    print(f"flow start RegisterMedicalRecordFlow caseId: {case_id}, artifactId: {artifact_id}, "
          f"documentHash: {document_hash}, documentType: {document_type}, "
          f"offChainRef: {file_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

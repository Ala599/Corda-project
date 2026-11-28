import os, json, base64
import requests
from dotenv import load_dotenv

load_dotenv()

MIRROR = "https://testnet.mirrornode.hedera.com/api/v1"
MOCK = os.getenv("HEDERA_MOCK", "0") == "1"
_mock_store: dict = {}          # (topic, seq) -> proof, utilisé en mode simulé


class HederaUnavailable(Exception):
    """Levée quand Hedera est injoignable : le worker devra réessayer."""


def _client():
    from hiero_sdk_python import Client, Network, AccountId, PrivateKey
    key = PrivateKey.from_string(os.environ["HEDERA_PRIVATE_KEY"])
    client = Client(Network(os.getenv("HEDERA_NETWORK", "testnet")))
    client.set_operator(AccountId.from_string(os.environ["HEDERA_ACCOUNT_ID"]), key)
    return client, key


def publish_proof(proof: dict) -> dict:
    topic = os.environ.get("HEDERA_TOPIC_ID", "0.0.0")
    payload = json.dumps(proof, separators=(",", ":"))
    if len(payload.encode()) > 1000:
        raise ValueError("Preuve trop grande pour un message HCS")

    if MOCK:
        seq = len(_mock_store) + 1
        _mock_store[(topic, seq)] = proof
        return {"topic_id": topic, "sequence_number": seq, "transaction_id": f"mock-{seq}"}

    from hiero_sdk_python import TopicId, TopicMessageSubmitTransaction
    try:
        client, key = _client()
        receipt = (
            TopicMessageSubmitTransaction(topic_id=TopicId.from_string(topic), message=payload)
            .freeze_with(client).sign(key).execute(client)
        )
    except Exception as e:
        raise HederaUnavailable(str(e)) from e

    return {
        "topic_id": topic,
        "sequence_number": getattr(receipt, "topic_sequence_number", None),
        "transaction_id": str(getattr(receipt, "transaction_id", "")),
    }


def read_proof(topic_id: str, sequence_number: int) -> dict:
    if MOCK:
        return _mock_store[(topic_id, sequence_number)]
    try:
        r = requests.get(f"{MIRROR}/topics/{topic_id}/messages/{sequence_number}", timeout=10)
        r.raise_for_status()
    except requests.RequestException as e:
        raise HederaUnavailable(str(e)) from e
    data = r.json()
    proof = json.loads(base64.b64decode(data["message"]))
    proof["_consensus_timestamp"] = data["consensus_timestamp"]
    return proof
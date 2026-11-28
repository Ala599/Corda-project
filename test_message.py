import os, json, time, base64
import requests
from dotenv import load_dotenv
from hiero_sdk_python import (
    Client, Network, AccountId, PrivateKey, TopicId,
    TopicMessageSubmitTransaction,
)

load_dotenv()

operator_id = AccountId.from_string(os.environ["HEDERA_ACCOUNT_ID"])
operator_key = PrivateKey.from_string(os.environ["HEDERA_PRIVATE_KEY"])
topic_id_str = os.environ["HEDERA_TOPIC_ID"]

client = Client(Network(os.getenv("HEDERA_NETWORK", "testnet")))
client.set_operator(operator_id, operator_key)

# 1. Preuve de test (aucune donnée médicale)
proof = {
    "proof_id": "test-0001",
    "case_id": "CASE-TEST-001",
    "document_hash": "a" * 64,
    "corda_tx_id": "FAKE-CORDA-TX-123",
    "event_type": "CREATE",
    "timestamp": "2026-11-26T12:00:00Z",
}

# 2. Publication sur le topic
tx = (
    TopicMessageSubmitTransaction(
        topic_id=TopicId.from_string(topic_id_str),
        message=json.dumps(proof, separators=(",", ":")),
    )
    .freeze_with(client)
    .sign(operator_key)
)
receipt = tx.execute(client)

seq = getattr(receipt, "topic_sequence_number", None)
print("Publié. sequence_number =", seq)

# 3. Relecture via le Mirror Node (délai de propagation de quelques secondes)
MIRROR = "https://testnet.mirrornode.hedera.com/api/v1"
for attempt in range(10):
    time.sleep(3)
    r = requests.get(f"{MIRROR}/topics/{topic_id_str}/messages/{seq}", timeout=10)
    if r.status_code == 200:
        data = r.json()
        print("Relu :", json.loads(base64.b64decode(data["message"])))
        print("consensus_timestamp =", data["consensus_timestamp"])
        break
    print(f"Pas encore disponible (essai {attempt + 1}), nouvelle tentative...")
else:
    print("Message introuvable après 30 s")
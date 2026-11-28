import os
from dotenv import load_dotenv
from hiero_sdk_python import (
    Client, Network, AccountId, PrivateKey, TopicCreateTransaction,
)

load_dotenv()

operator_id = AccountId.from_string(os.environ["HEDERA_ACCOUNT_ID"])
operator_key = PrivateKey.from_string(os.environ["HEDERA_PRIVATE_KEY"])

client = Client(Network(os.getenv("HEDERA_NETWORK", "testnet")))
client.set_operator(operator_id, operator_key)

tx = (
    TopicCreateTransaction(
        memo="Proofs Corda-Hedera medical prototype",
        submit_key=operator_key.public_key(),
    )
    .freeze_with(client)
    .sign(operator_key)
)
receipt = tx.execute(client)

print("topic_id =", receipt.topic_id)

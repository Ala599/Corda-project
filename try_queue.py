import json, time
import sync_manager as sm
import queue_worker as qw

sm.init_db()
event = json.load(open("sample_event.json"))
event["corda_tx_id"] = f"TX-{int(time.time())}"      # id unique à chaque essai

# 1. Hedera "tombe", l'événement arrive quand même
qw.SIMULATE_OUTAGE["on"] = True
sm.add_event(json.dumps(event), event["corda_tx_id"], event["case_id"])
qw.run_once()
print("Pendant la panne :", sm.get_by_tx(event["corda_tx_id"])["status"],
      "| tentatives =", sm.get_by_tx(event["corda_tx_id"])["attempts"])

# 2. Hedera revient, la reprise réussit
qw.SIMULATE_OUTAGE["on"] = False
qw.run_once()
row = sm.get_by_tx(event["corda_tx_id"])
print("Après reprise    :", row["status"], "| seq =", row["hedera_seq"])

# 3. Doublon rejeté (idempotence)
print("Doublon accepté ?", sm.add_event(json.dumps(event), event["corda_tx_id"], event["case_id"]))
import json
from proof_generator import generate_proof
from hedera_connector import publish_proof, read_proof

event = json.load(open("sample_event.json"))   # le fichier commun avec A
proof = generate_proof(event)
print("Preuve :", proof)

res = publish_proof(proof)
print("Publié :", res)

import time; time.sleep(5)                      # propagation Mirror Node (inutile en mock)
print("Relu   :", read_proof(res["topic_id"], res["sequence_number"]))
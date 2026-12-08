import json
import os
import random

import pandas as pd

SEED_PATH = os.path.join("career", "fixtures", "curriculum_seed.json")
NUM_QUESTIONS = 25
SAMPLES_PER_DOMAIN = 200


def build_question_option_map():
    with open(SEED_PATH, "r", encoding="utf-8") as f:
        payload = json.load(f)

    q_map = {q: {} for q in range(1, NUM_QUESTIONS + 1)}
    for opt in payload["interest_options"]:
        qid = int(opt["question_id"])
        if 1 <= qid <= NUM_QUESTIONS:
            idx = ord(opt["option_label"].upper()) - ord("A")
            q_map[qid][idx] = opt.get("domain_id")
    return q_map


def main():
    rng = random.Random(42)
    q_map = build_question_option_map()
    data = []

    for domain_id in range(1, 26):
        for _ in range(SAMPLES_PER_DOMAIN):
            row = []
            for q in range(1, NUM_QUESTIONS + 1):
                opt_domains = q_map.get(q, {})
                matching_opts = [opt for opt, dom in opt_domains.items() if dom == domain_id]
                if matching_opts and rng.random() < 0.78:
                    chosen_option = rng.choice(matching_opts)
                else:
                    chosen_option = rng.randint(0, 3)
                row.append(chosen_option)
            row.append(domain_id)
            data.append(row)

    columns = [f"Q{i}" for i in range(1, NUM_QUESTIONS + 1)] + ["DomainID"]
    df = pd.DataFrame(data, columns=columns)
    df.to_csv("interest_training_data.csv", index=False)
    print(f"Generated {len(df)} domain-aligned samples in interest_training_data.csv")


if __name__ == "__main__":
    main()

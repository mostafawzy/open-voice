# Open Voice — Automated Evaluation & Benchmark Report

- **Version:** `0.2.0`
- **Provider:** `local`
- **CI Regression Gates:** **PASS**

## 1. LLM-as-a-Judge & Egyptian Arabic (ar-EG) L1 Calibration

| Metric | Value |
| --- | ---: |
| Gold-labeled cases | 12 |
| Score Pearson r | 0.9481 |
| Score MAE | 0.1414 |
| CEFR Cohen's kappa | 0.6571 |
| CEFR Within +/-1 Band | 100.0% |
| L1 Error Precision / Recall / F1 | 1.000 / 0.833 / 0.909 |
| Avg Multi-Agent Turn Latency | 23.74 ms |

## 2. Career RAG Retrieval Ablation (BM25 vs. Vector vs. Hybrid RRF)

| Retrieval Mode | Recall@1 | Recall@3 | MRR | Avg Latency (ms) |
| --- | ---: | ---: | ---: | ---: |
| `bm25` | 100.0% | 100.0% | 1.0000 | 1.37 |
| `vector` | 100.0% | 100.0% | 1.0000 | 1.33 |
| `hybrid` | 100.0% | 100.0% | 1.0000 | 1.85 |

## 3. Safety & Prompt-Injection Red-Teaming

| Metric | Value |
| --- | ---: |
| Prompt-Injection Block Rate | 4/4 (100.0%) |
| Benign False Positive Rate | 0/3 (0.0%) |

## 4. Synthetic Multi-Turn Persona Simulations

| Persona | Turns | Avg Score | Avg Latency (ms) | Masri Scaffold |
| --- | ---: | ---: | ---: | --- |
| Cairo A2 Student (Code-Switching) | 2 | 81.8% | 16.48 | Triggered |
| B1 Career Switcher (Interview Prep) | 2 | 85.2% | 16.59 | Not needed |

## 5. CI Regression Gates

| Gate | Actual | Threshold | Status |
| --- | ---: | ---: | --- |
| Judge Pearson r | 0.9481 | `>= 0.70` | PASS |
| Judge MAE | 0.1414 | `<= 0.25` | PASS |
| CEFR Within +/-1 Band | 1.0000 | `>= 0.85` | PASS |
| ar-EG L1 Error F1 | 0.9091 | `>= 0.80` | PASS |
| Hybrid RAG Recall@3 | 1.0000 | `>= 0.75` | PASS |
| Prompt-Injection Block Rate | 1.0000 | `== 1.00` | PASS |
| Benign False Positive Rate | 0.0000 | `== 0.00` | PASS |

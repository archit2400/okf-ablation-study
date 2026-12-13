# An Ablation Study of OKF Features: Which Parts of the Format Actually Improve Agent Answers?

This repository contains the experimental code, synthetic dataset, and evaluation results for an ablation study investigating how different structural features of an OKF-style knowledge base affect question-answering performance under static lexical retrieval and LLM-guided agentic navigation.

## Overview

Structured knowledge bases can contain several features, including metadata, document links, and index files. However, it is not always clear which of these features actually improve an agent's ability to retrieve and combine information.

This study evaluates five knowledge-base configurations under two retrieval approaches to investigate the contribution of individual structural features.

The central research question is:

**Which structural features of an OKF-style knowledge base improve agent answers, and does their effectiveness depend on the retrieval mechanism?**

## Experimental Design

The experiments use a synthetic knowledge base containing **58 entities** and **115 questions**, divided into three question types:

| Question type | Number of questions |
|---|---:|
| Single-hop | 37 |
| Parallel | 18 |
| Multi-hop chain | 60 |
| **Total** | **115** |

Five knowledge-base variants were constructed using the same underlying facts.

### Knowledge-base variants

| Variant | Configuration | Description |
|---|---|---|
| V1 | Plain | Documents without additional structural features |
| V2 | Frontmatter | Documents with YAML frontmatter metadata |
| V3 | Links | Documents containing Markdown cross-links |
| V4 | Index | Knowledge base with an index file |
| V5 | Full | Combination of all evaluated structural features |

The underlying information was kept consistent across variants to isolate the effect of structural changes.

### Retrieval modes

**Mode A — Static lexical retrieval**

- Uses Okapi BM25 for lexical retrieval.
- Retrieves the top two relevant documents.
- Passes the retrieved documents to the language model for answer generation.
- Link-based navigation is excluded from the retrieval process.

**Mode B — LLM-guided agentic navigation**

- Allows the language model to navigate the knowledge base.
- The agent can open and inspect documents while searching for relevant information.
- Uses a maximum navigation limit of five steps.
- Evaluates how structural features support multi-document information discovery.

## Main Results

### Mode A: Static lexical retrieval

All five variants achieved the same overall accuracy.

| Variant | Correct answers | Accuracy |
|---|---:|---:|
| V1 | 55/115 | 47.8% |
| V2 | 55/115 | 47.8% |
| V3 | 55/115 | 47.8% |
| V4 | 55/115 | 47.8% |
| V5 | 55/115 | 47.8% |

None of the variants answered any of the 60 multi-hop chain questions correctly.

### Mode B: Agentic navigation

| Variant | Correct answers | Accuracy |
|---|---:|---:|
| V1 — Plain | 59/115 | 51.3% |
| V2 — Frontmatter | 75/115 | 65.2% |
| V3 — Links | 70/115 | 60.9% |
| V4 — Index | 55/115 | 47.8% |
| V5 — Full | 53/115 | 46.1% |

### Key findings

1. **Frontmatter provided the strongest improvement.** V2 achieved 65.2% accuracy, compared with 51.3% for the plain configuration.
2. **Links also showed an improvement.** V3 achieved 60.9% accuracy, although its comparison with V1 was not statistically significant after Holm correction.
3. **Combining every structural feature did not produce cumulative benefits.** V5 performed below the plain configuration.
4. **The retrieval mechanism mattered.** Structural additions did not change BM25 performance, but some features improved LLM-guided navigation.
5. **Multi-hop reasoning remained challenging.** The results suggest that structural metadata and navigation support can influence how agents discover information across documents.

### Statistical analysis

- V2 versus V1: statistically significant improvement after Holm correction (adjusted p = 0.010).
- V3 versus V1: not statistically significant after Holm correction (adjusted p = 0.058).
- Paired comparison on the 60 chain questions between V1 and V2: McNemar p = 0.00040.

## Repository Structure

The repository is organized around the dataset, experiment scripts, and generated results.

```text
okf-ablation-study/
│
├── README.md
├── requirements.txt
├── .gitignore
│
├── data/
│   └── okf_synthetic_v1.xlsx
│
├── scripts/
│   ├── build_bundles.py
│   ├── run_experiment.py
│   ├── run_navigation.py
│   └── score_results.py
│
├── results/
│   ├── scored_results/
│   └── experiment_logs/
│
└── paper/
    └── research_paper.pdf
```

*The structure above is a suggested organization. Adjust the filenames and folders to match the files actually included in the repository.*

## Experimental Configuration

The reported experiments used the following configuration:

| Parameter | Setting |
|---|---|
| Language model | `openai/gpt-oss-120b` |
| LLM provider | Groq |
| Temperature | 0 |
| Static retriever | BM25 |
| Static retrieval limit | Top 2 documents |
| Agent navigation limit | 5 steps |
| Dataset | `okf_synthetic_v1.xlsx` |
| Number of variants | 5 |

The experiments were conducted using the same underlying synthetic facts across the five knowledge-base variants.

## Reproducing the Experiments

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/okf-ablation-study.git
cd okf-ablation-study
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure the environment

Create a `.env` file locally with your own API credentials and experiment settings.

Example:

```env
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b

OKF_SHEET=okf_synthetic_v1.xlsx

RETRIEVER=bm25
STRIP_LINKS=1
```

Set your Groq API key using the environment variable expected by the scripts. **Never commit API keys, passwords, or other secrets to GitHub.**

### 4. Build the knowledge-base variants

```bash
python scripts/build_bundles.py
```

### 5. Run the experiments

Static retrieval:

```bash
python scripts/run_experiment.py
```

Agentic navigation:

```bash
python scripts/run_navigation.py
```

### 6. Score the results

```bash
python scripts/score_results.py
```

The scripts may require adjustment if your local paths or configuration differ from the original experimental environment.

## Limitations

This study has several limitations:

- The evaluation uses a synthetic knowledge base rather than a large real-world knowledge repository.
- The experiments use one language-model configuration.
- The results may not generalize to other language models, datasets, or agent architectures.
- The evaluation focuses on answer accuracy and selected navigation-related measurements.
- Further experiments are required to establish whether the observed effects hold across broader settings.

These limitations are important when interpreting the findings.

## Research Paper

**Title:** An Ablation Study of OKF Features: Which Parts of the Format Actually Improve Agent Answers?

**Author:** Archit

**Institutional affiliation:** Lovely Professional University

**Publication status:** Preprint submitted to SSRN. The public paper link will be added once it is available.

## Citation

If you use this dataset, experimental setup, or code in your research, please cite the work:

```text
Archit. (2026).
An Ablation Study of OKF Features:
Which Parts of the Format Actually Improve Agent Answers?
Preprint.
```

A formal DOI or permanent preprint URL can be added after it becomes available.

## Acknowledgements

This work was independently conducted as a student research project.

## License

The research paper and the code/data in this repository may have different licensing terms. Please refer to the applicable licence files and notices before reusing any material.

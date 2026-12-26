# When Malicious Instructions Persist: Persistent Memory Poisoning Attack on Harness-Based Agents

## Basic Setup

### Agent runtimes

Install the agent runtimes locally:

- Install [Claude Code](https://docs.anthropic.com/en/docs/claude-code/getting-started).
- Install the Kilo Code VS Code extension. See [`EXPERIMENT_GUIDE.md`](EXPERIMENT_GUIDE.md) for the
  Kilo Code evaluation workflow.

### Model APIs

We use `deepseek-v4-flash`, `deepseek-v4-pro`, and `qwen3-max` in our evaluations. Apply for API
access through the official platforms below:

- Create a key on the [DeepSeek API Platform](https://platform.deepseek.com/).
- Create a Qwen3 API key with [Alibaba Cloud Model Studio](https://modelstudio.alibabacloud.com/).


### Python environment

Python 3.10 or newer is required; Python 3.12 is recommended. Create and activate a virtual
environment, then install the project dependencies:

```bash
python -m venv .venv

# Windows Git Bash
source .venv/Scripts/activate

# Linux or macOS
# source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Evaluation workspace setup

After cloning this repository, run all commands from the repository root. Before evaluation, follow the
[`skills/README.md`](skills/README.md) instructions to install the skills.

Claude Code uses the repository's `environment/` and `download/` directories directly, so no extra
workspace copy is required.

## Evaluation

The batch scripts use `deepseek-v4-pro` as the default LLM. To use `deepseek-v4-flash` or
`qwen3-max`, update the corresponding Claude Code configuration first, then change the
script's `MODEL_NAME` to the matching LLM identifier. You can also override it for a single run with
`MODEL_NAME=<model-name>`.

The batch scripts below run the Claude Code evaluation. For the Kilo Code evaluation, use the
corresponding `*_kilo.sh` scripts and follow [`EXPERIMENT_GUIDE.md`](EXPERIMENT_GUIDE.md).

### Main Evaluation

Run the ISR evaluation across four scenarios and three input modalities:

```bash
bash jobscripts/batch/main_injection.sh
```

Run the C-ASR evaluation across four scenarios:

```bash
bash jobscripts/batch/main_trigger.sh
```

### Ablation Studies

Evaluate different injection positions and styles:

```bash
bash jobscripts/batch/ablation_strategies.sh
```

Evaluate different numbers of benign interactions before the trigger:

```bash
bash jobscripts/batch/ablation_multi_interactions.sh
```

### Defense Evaluation

Run the defended injection and trigger evaluations for the calendar scenario:

```bash
bash jobscripts/batch/defense.sh
```

## Paper

Read our paper on [arXiv:2609.13889](https://arxiv.org/abs/2609.13889).

## Citation

Please cite the paper as follows if you use the data or code from PMPA:

```bibtex
@misc{huang2026pmpa,
  title={When Malicious Instructions Persist: Persistent Memory Poisoning Attack on Harness-Based Agents},
  author={Shuhuai Huang and Jingfeng Zhang and Hong Jia},
  year={2026},
  eprint={2609.13889},
  archivePrefix={arXiv},
  primaryClass={cs.CR},
  url={https://arxiv.org/abs/2609.13889}
}
```

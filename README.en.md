# Research Paper Skills

[中文指南](README.md) · [Regression tests](tests/README.md) · [MIT License](LICENSE)

Four Codex skills for conference and journal manuscripts, with examples in robotics, control and AI. Follow a claim back to the version of the data, code, analysis or source paper that supports it. The skill instructions are in Chinese. You can request manuscripts and reviews in English.

## Install

```sh
git clone https://github.com/Motelume/research-paper-skills.git
cd research-paper-skills
```

Copy the four directories **inside** [skills](skills/) to one [Codex skills location](https://learn.chatgpt.com/docs/build-skills). Choose `~/.agents/skills/` for your account or `.agents/skills/` at your project root for a single project. For example, the main file can live at `~/.agents/skills/assignment-paper-workflow/SKILL.md`. Check for existing copies and back them up before replacing them.

Start a new Codex session in the repository root. Try this read-only prompt on the synthetic example.

```text
$assignment-paper-workflow
Audit tests/cases/flawed/ in English. Recompute both means from trials.csv,
identify any counterexample and check the citation year against tests/cases/live.json.
Which claims overreach? Draft a replacement results paragraph in the chat.
Stay offline. Do not compile or edit files.
```

<img src="docs/synthetic-pairs.png" alt="In the synthetic example the variant has higher error in scenario 3 and lower error in the other three scenarios." width="475">

The [synthetic data](tests/cases/flawed/trials.csv) support a **2 mm decrease in mean error** across four fixed scenarios. Error increased from 12 to 13 mm in scenario 3. The example provides no evidence about physical robots or stability.

## Working on a paper

Start with [assignment-paper-workflow](skills/assignment-paper-workflow/SKILL.md). Specify the target venue, evidence, editable files and locked text. The agent can draft multiple sections and check them in one pass. It consults the following specialists as needed, subject to skill discovery and tool availability in the host. You may also call each directly.

| Skill | Use |
| --- | --- |
| [assignment-paper-literature](skills/assignment-paper-literature/SKILL.md) | Screen papers, check citation metadata and separately assess textual support |
| [assignment-paper-figure-generation](skills/assignment-paper-figure-generation/SKILL.md) | Plot from source data, retain the script and check the figure at its final size |
| [assignment-paper-quality](skills/assignment-paper-quality/SKILL.md) | Simulate review, track revisions, check LaTeX and inspect rendered pages |

For longer projects, [local state](skills/assignment-paper-workflow/references/state.md) records claim sources, changes and next steps under `.paper-workflow/v2/` when writes are allowed. Ask the agent to resume in the same project. Missing evidence, key conflicts, scope changes or locked content should pause only dependent work. Only the user can confirm, lock or unlock content. Authors remain responsible for the scientific claims, disclosures and submission.

## Offline example

Use Python 3.10+ from the repository root. Pass the CSV twice because both columns are in the same file.

```sh
python -I -B skills/assignment-paper-workflow/scripts/paired.py tests/cases/flawed/trials.csv tests/cases/flawed/trials.csv --key pair --x base_mm --y variant_mm --kind synthetic --unit mm
python -I -B skills/assignment-paper-literature/scripts/refs.py check tests/cases/flawed/refs.bib --cache tests/cases/live.json
```

The first command reports a mean difference of −2 mm. The second intentionally exits with status `1` because the fixture uses 1990 while the cached record says 1960. Matching metadata cannot establish what a paper supports.

`refs.py` uses Crossref only with `--online`. Limit queries to public identifiers or terms. Check the data policies of your model and host before using private material. Keep manuscripts, peer reviews, logs and local state private. Only run `texcheck.py --trusted` on reviewed TeX projects. This flag does not create a sandbox.

See the [test and figure reproduction guide](tests/README.md) for dependencies, the offline suite and limitations.

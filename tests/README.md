# Offline regression suite

[中文指南](../README.md) · [English guide](../README.en.md)

Run all commands from the repository root. The suite works on copies of the fixtures in a **new, empty location**. Give it an output directory that does not exist yet, outside `skills/` and `tests/cases/`. Use a local filesystem that supports hard links.

## Dependencies

- Python 3.10+ with a virtual environment. Use Python 3.12+ on Windows for junction detection. The commands below assume `python` runs the activated environment. Isolated mode (`-I`) ignores user-site packages.
- The packages in [requirements.txt](requirements.txt). The reference run used Python 3.14.6 on Windows 11 with Matplotlib 3.11.1, Pillow 12.3.0, pypdf 6.19.0 and PyYAML 6.0.3.
- A preconfigured TeX installation with `pdflatex`, `xelatex`, `lualatex`, `bibtex` and `biber` on PATH. Include IEEEtran, graphicx, booktabs, amsmath, amsfonts, biblatex and the associated fonts. The reference run used TeX Live 2025.
- Poppler's `pdftoppm` on PATH for rasterization.

Install dependencies first. Package setup can require internet access. For an offline run, preinstall the TeX packages and disable automatic downloads. The suite uses local cached bibliography records and makes no live literature queries.

```sh
python -m venv .venv
```

Activate with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Then run the following commands.

```sh
python -m pip install -r tests/requirements.txt
python -I -B tests/replay.py --skills skills --out ../paper-skills-test
```

**Trust boundary**. Review scripts and fixtures before running them. The suite executes Python and builds the supplied TeX examples with `--trusted`. TeX can access local files even with shell escape disabled. Use an isolated environment for any unfamiliar inputs.

## What to check

A complete passing run prints `84 / 84` and exits with status 0. Each assertion checks an expected outcome, including intended failures. Inspect `results.json` for individual assertions, `runtime.json` for input and tool hashes, and `logs/` for command output. Keep generated files local as they can contain machine paths. Choose a fresh sibling directory for each repeat.

| Fixture | Purpose |
| --- | --- |
| [flawed](cases/flawed/) | Synthetic pairs and an intentionally misleading draft with a wrong citation year, undefined reference and unsupported hardware claim |
| [live.json](cases/live.json) | Frozen bibliographic metadata for [Kalman's paper](https://doi.org/10.1115/1.3662552) for offline comparison |
| [robot](cases/robot/) | Two-column IEEEtran fixture. The runner supplies the synthetic figure in the working copy before building with pdfLaTeX |
| [control](cases/control/) | A mathematical example built with LuaLaTeX |
| [ai](cases/ai/) | XeLaTeX with biblatex and Biber |

The other checks cover malformed inputs, paired IDs, repeated plotting, missing glyphs, source changes, locks, concurrent saves, read-only checks and skill discovery metadata. Rendering and font metrics can vary across systems. The suite compares repeated plots in a single environment. It does not measure the quality of generated prose, model routing, actual peer review or venue acceptance.

## Reproduce the README figure

Run this with Matplotlib installed. Pick a new destination for each run.

```sh
python -I -B skills/assignment-paper-figure-generation/scripts/plot.py tests/cases/flawed/trials.csv --kind synthetic --mode paired --x pair --y base_mm variant_mm --labels Baseline Variant --xlabel "Scenario ID" --ylabel "Terminal error (mm)" --width-mm 84 --out ../paper-skills-figure
```

Compare `preview.png` with the [example](../docs/synthetic-pairs.png). Inspect `figure.pdf` at 84 mm width and `gray.png` in grayscale. The manifest records the input digest and plotting settings.

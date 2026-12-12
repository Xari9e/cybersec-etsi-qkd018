# SDN Orchestration of Multi-Domain QKD Networks: the ETSI GS QKD 018 Interface

Cybersecurity course, Politecnico di Torino.

## Contents

- `paper/`: LaTeX sources of the paper and the rendered PDF (`qkd018_paper.pdf`).
- `presentation/`: LaTeX source of the presentation (single file, figures included) and the rendered PDF (`qkd018_presentation.pdf`).

## Build

Paper (XeLaTeX + biber), from `paper/`:

    latexmk -xelatex main.tex

or `xelatex main.tex`, `biber main`, `xelatex main.tex`, `xelatex main.tex`.

Presentation (pdfLaTeX, two passes), from `presentation/`:

    pdflatex qkd018_presentation.tex
    pdflatex qkd018_presentation.tex

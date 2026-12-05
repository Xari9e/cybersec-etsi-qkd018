# Slide Beamer: ETSI GS QKD 018

Due versioni della presentazione, tratte dal paper in `../paper/`:

- `it/`: versione italiana → `qkd018_slides_it.pdf`
- `en/`: versione inglese → `qkd018_slides_en.pdf`

Stile Beamer classico: tema standard `Warsaw` con i suoi colori di
default, formato 4:3, 10pt, indice all'inizio di ogni sezione. Le figure in
`figures/` sono le stesse figure TikZ del paper, estratte dall'ambiente
`figure` e ridimensionate con `\slidefig`.

Struttura di ciascuna cartella:

```
main.tex            le slide
preamble.tex        tema, font, listati, stili TikZ
figures/            figure TikZ del paper
bibliography/       references.bib (copia di quella del paper)
```

## Compilazione

Si compila con pdfLaTeX normale (bibliografia con biber):

```
cd it            # oppure: cd en
latexmk -pdf main.tex
```

oppure `pdflatex main.tex ; biber main ; pdflatex main.tex ; pdflatex main.tex`.
Funziona anche con XeLaTeX/LuaLaTeX: in quel caso la matematica usa Cambria
Math, se installato. Su Overleaf va bene il compilatore di default.

## Versione breve per la presentazione in classe (15 minuti)

- `en_15min/qkd018_presentazione.tex`: il deck per l'esposizione in classe
  (22 frame, 62 pagine con i `\pause`), con i contenuti della versione
  preparata per la classe e lo stile Beamer delle slide complete (Warsaw,
  16:9) → `en_15min/qkd018_presentazione.pdf`. Le figure TikZ sono nel
  file; l'ultima slide è una demo animata del simulatore
  (`qkd_sim/Simulazione_2.py`), fatta con il pacchetto `animate` a partire
  dai fotogrammi in `en_15min/sim_frames/` (catturati ogni 0,4 s).
  L'animazione parte in Adobe Acrobat/Reader, Foxit, PDF-XChange e Okular;
  gli altri lettori (browser, Edge, anteprima di Windows) mostrano solo il
  primo fotogramma. Nessuna bibliografia da compilare:

```
cd en_15min
pdflatex qkd018_presentazione.tex ; pdflatex qkd018_presentazione.tex
```

  `en_15min/main.tex` è la stessa versione nello stile grafico originale
  (blu/teal) del file caricato.

- `en_15min_overlay_96p/`: prima ricostruzione più lunga (96 pagine),
  scartata; tenuta solo come riferimento.

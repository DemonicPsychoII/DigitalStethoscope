# latexmk decides itself what needs rebuilding, so the PDF target always runs.
.PHONY: Bachelorarbeit.pdf all clean

all: Bachelorarbeit.pdf

Bachelorarbeit.pdf: Bachelorarbeit.tex
	latexmk -pdf -pdflatex="pdflatex -interaction=nonstopmode" -use-make Bachelorarbeit.tex

clean:
	latexmk -CA Bachelorarbeit.tex
	rm -f *.bbl *.Ridx

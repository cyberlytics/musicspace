MAIN = TeamCyan_Technical_Report_Music-Mapping
DATE := $(shell date +%Y%m%d)
OUTPUT = $(DATE)_$(MAIN)
LATEX = pdflatex -interaction=nonstopmode
BIBER = biber

.PHONY: all clean

all: $(OUTPUT).pdf

$(OUTPUT).pdf: $(MAIN).tex cs-techrep.cls *.bib
	$(LATEX) $(MAIN)
	$(LATEX) $(MAIN)
	$(BIBER) $(MAIN)
	$(LATEX) $(MAIN)
	$(LATEX) $(MAIN)
	mv $(MAIN).pdf $(OUTPUT).pdf
	rm -f $(MAIN).aux $(MAIN).bbl $(MAIN).bcf $(MAIN).blg \
	      $(MAIN).log $(MAIN).out $(MAIN).run.xml \
	      $(MAIN).synctex.gz $(MAIN).upa $(MAIN).upb

clean:
	rm -f $(MAIN).aux $(MAIN).bbl $(MAIN).bcf $(MAIN).blg \
	       $(MAIN).log $(MAIN).out $(MAIN).run.xml \
	       $(MAIN).synctex.gz $(MAIN).upa $(MAIN).upb \
	       $(MAIN).pdf [0-9]*_$(MAIN).pdf $(MAIN).fls $(MAIN).fdb_latexmk

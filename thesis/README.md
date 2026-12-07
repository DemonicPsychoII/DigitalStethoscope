# Bachelorarbeit

Die Arbeit basiert auf der THA-Vorlage `COMMON/abschlussarbeit` aus dem THA-Repository.
Titelblatt, Seitenlayout und Gliederung folgen der Word-Vorlage `THA_Bachelorarbeit2024.docx`
und dem Deckblatt `THA_Deckblatt Abschlussarbeit_FKE.docx` der Fakultät Elektrotechnik.

## PDF erzeugen

```sh
make
```

Notwendig ist eine TeX-Installation mit `latexmk` und `biber`, zum Beispiel TeX Live oder
das Docker-Image `texlive/texlive`. `make clean` löscht alle erzeugten Dateien.

## Aufbau

| Datei / Ordner | Inhalt |
|---|---|
| `Bachelorarbeit.tex` | Angaben für das Titelblatt (Paketoptionen) und Reihenfolge der Teile |
| `vorspann/` | Kurzfassung und Abstract, Abkürzungsverzeichnis, Vorwort, Erklärung zur Nutzung von KI-Werkzeugen |
| `kapitel/` | Kapitel 1 bis 7 mit den Hinweisen der Vorlage, was in das jeweilige Kapitel gehört |
| `anhang/` | Anhänge und Glossar |
| `THA-Abschlussarbeit.sty` | Gestaltung: Titelblatt, Seitenränder, Schriften, Kopfzeile, Literaturverzeichnis |
| `i18n/` | Texte für Deutsch und Englisch, darunter die Erklärung zur Abschlussarbeit |
| `Literatur_Abschlussarbeit.bib` | Beispielquellen der Vorlage, die Kapitel 5 zitiert |

Die Quellen der Arbeit stehen in `../thesis-material/quellen.bib`. Diese Datei wird erzeugt:
neue Einträge gehören in `thesis-material/_build/`, danach `python thesis-material/_build/build.py`
ausführen.

Kapitel 5 erklärt die Gestaltungsregeln der Vorlage mit Beispielen. Es fällt vor der Abgabe
weg, zusammen mit `Literatur_Abschlussarbeit.bib` und `karl_friedrich_gauss.jpg`.

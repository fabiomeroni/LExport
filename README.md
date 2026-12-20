# LExport

A multi-tool Streamlit app for converting lexical XML dictionaries into
various output formats. Upload your XML dictionary once, then convert in any of the available formats.

Developed by Fabio Meroni and Alexandre François.

## How to cite

LExport is presented in:

> Meroni, F., & François, A. (in press). Human-friendly and machine-ready: Dual-purpose XML architectures for electronic dictionaries. *International Journal of Lexicography*, *40*(1).

```bibtex
@article{meroni_francois_lexport,
  author  = {Meroni, Fabio and Fran{\c{c}}ois, Alexandre},
  title   = {Human-friendly and machine-ready: {D}ual-purpose {XML} architectures for electronic dictionaries},
  journal = {International Journal of Lexicography},
  volume  = {40},
  number  = {1},
  year    = {in press}
}
```

Please use this reference when citing LExport in your works.

## Available converters

| Converter | Output |
|-----------|--------|
| Wiktionary | Wikitext ready to paste into Wiktionary |
| NooJ | NooJ `.dic` dictionary |
| DIG4EL | `.json` parallel corpus of examples |
| EvoSem | `.json` files `adjacency_list`, `senses`, `links` and `borrowed` |

We welcome suggestions for new formats to include!

## Deployment Notice

This project is deployed on **Streamlit Community Cloud**. Because Streamlit Community Cloud automatically puts inactive applications to sleep after a period of inactivity, the application may occasionally be unavailable if it has not been accessed recently. `keepalive.yml` should prevent this from happening but, if the deployed application is unavailable, it can be redeployed by following these steps:

1. Opening the project in Streamlit Community Cloud (https://streamlit.io/).
2. Selecting this GitHub repository.
3. Deploying the application again.

Alternatively, the application can be run locally by cloning this repository and executing:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## How to use

LExport can be used with any lexical XML file, since it contains no element 
or attribute names of any particular dictionary schema. Just follow the 
wizard!

Every value is read  through a mapping that the compiler sets in the wizard:

- **field paths** relative to the entry, sense, example or etymon
  (a tag, an ElementTree XPath such as `./form[@lang='en']/text`, or an
  attribute such as `@source`), discovered from the uploaded file and offered
  in drop-down lists;
- **language filters**, an attribute and a value, which may sit on the text
  element itself (`<text lang="en">`) or on one of its containers
  (`<form lang="en"><text>`);
- **clean-up rules** for dictionary-specific notation (one rule per line:
  `A => B`, `A =>` to delete, `re:` for regular expressions);
- **link patterns** with placeholders (`{lemma}`, `{form}`, `{citation}`,
  `{homonym}`, `{first_letter}`, `{lang_code}`; text between `<<` and `>>`
  is kept only when its placeholders are non-empty).

Before conversion, each wizard shows a **coverage report** counting, for every
mapped field, the entries (or, for DIG4EL, the examples) in which it is
present.

## AI use statement
Parts of LExport's source code were revised and corrected with the assistance of 
Claude Opus 5.5 (Anthropic), in particular the testing of the outputs against 
reference data. All code was reviewed, tested and approved by the authors, who 
take full responsibility for it.

## License
 
LExport is released under the [MIT License](LICENSE): anyone may use, modify and
redistribute it, provided the copyright and licence notice is kept. If you use
LExport in your work, please cite the article above (see also `CITATION.cff`).
import io
import re
import xml.etree.ElementTree as ET

import streamlit as st
from lp_utils import (
    require_xml, sidebar_file_status, tag_selector, show_sample_values,
    wizard_progress, nav_buttons, collect_child_tags, get_unique_text_values,
    get_unique_attr_values, sample_entries, find_text, get_elem_plain_text,
    collect_corpus_ids, ensure_period, close_unbalanced, bold_lemma,
    normalize_lemma, to_relative_xpath, fill_link_pattern, validate_field_coverage,
    render_coverage_report, iter_path, get_field_value, get_unique_field_values,
    collect_element_attrs, parse_field_spec, coverage_panel,
    value_at, values_at, path_picker, lang_filter_ui, norm_spec, rules_editor,
    parse_rules, apply_rules, corpus_source_id,
)

st.set_page_config(page_title="LExport | Wiktionary", layout="wide")

sidebar_file_status()
root, fname = require_xml()

# Session state
WIKT_DEFAULTS = {
    "wikt_step": 0,
    "wikt_lang_name": "",
    "wikt_lang_code": "",
    "wikt_entry_tag": "",
    "wikt_lemma_path": "",
    "wikt_lemma_unwrap": "",
    "wikt_ipa_path": "",
    "wikt_citation_path": "",
    "wikt_det_prefixes": "",
    "wikt_form_ignore": "",
    "wikt_det_label": "",
    "wikt_det_ipa_prefixes": "",
    "wikt_stem_ipa_rules": "",
    "wikt_pos_path": "",
    "wikt_pos_attr": "",
    "wikt_group_path": "",
    "wikt_pos_labels": {},
    "wikt_verb_transitivity": {},
    "wikt_pos_skip": {},
    "wikt_sense_path": "",
    "wikt_subsense_path": "",
    "wikt_def_path": "",
    "wikt_def_lang_attr": "",
    "wikt_def_lang_value": "",
    "wikt_sem_label_path": "",
    "wikt_sem_label_lang_attr": "",
    "wikt_sem_label_lang_value": "",
    "wikt_sem_label_map": {},
    "wikt_example_path": "",
    "wikt_corpus_link_path": "",
    "wikt_ex_text_path": "",
    "wikt_ex_lang_attr": "",
    "wikt_ex_mlv_lang_value": "",
    "wikt_ex_eng_lang_value": "",
    "wikt_ex_translation_path": "",
    "wikt_ex_translation_lang_value": "",
    "wikt_ex_tr_lang_attr": "",
    "wikt_ex_require_link": False,
    "wikt_link_pattern": "",
    "wikt_homonym_path": "",
    "wikt_corpus_id_regex": "",
    "wikt_rel_path": "",
    "wikt_rel_resolve_guid": False,
    "wikt_rel_entry_id_attr": "id",
    "wikt_rel_type_path": "",
    "wikt_rel_type_attr": "",
    "wikt_rel_target_path": "",
    "wikt_rel_target_attr": "",
    "wikt_rel_id_attrs": [],
    "wikt_rel_id_suffix_sep": "",
    "wikt_rel_target_rules": "",
    "wikt_synonym_value": "",
    "wikt_antonym_value": "",
    "wikt_etym_path": "",
    "wikt_etym_source_attr": "",
    "wikt_etym_form_path": "",
    "wikt_etym_lang_path": "",
    "wikt_etym_gloss_path": "",
    "wikt_etym_rules": "",
    # {value: {"code": Wiktionary language code, "rel": "inh" | "bor" | "der" | "cog"}}
    "wikt_etym_lang_map": {},
    "wikt_corpus_sources": {},
    "wikt_output": "",
}
for k, v in WIKT_DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Conversion engine
def get_corpus_citation(url, corpus_sources, id_regex=""):
    url = url.strip()
    wikilink = f"([{url} read online])"
    sid = corpus_source_id(url, id_regex)
    src = corpus_sources.get(sid, {}) if sid else {}
    author_title = src.get("author_title", "").strip()
    description = src.get("description", "").strip()
    if author_title:
        parts = [author_title] + ([description] if description else [])
        return ". ".join(parts) + ". " + wikilink
    return wikilink


def render_examples(sense_elem, lemma_base, cfg):
    ex_tag    = cfg["wikt_example_path"]
    if not ex_tag:
        return ""
    src_path  = norm_spec(cfg["wikt_ex_text_path"])
    src_attr  = cfg["wikt_ex_lang_attr"]
    src_val   = cfg["wikt_ex_mlv_lang_value"]
    tr_path   = norm_spec(cfg.get("wikt_ex_translation_path") or cfg["wikt_ex_text_path"])
    tr_attr   = cfg.get("wikt_ex_tr_lang_attr") or src_attr
    tr_val    = cfg.get("wikt_ex_translation_lang_value") or cfg["wikt_ex_eng_lang_value"]
    link_spec = norm_spec(cfg["wikt_corpus_link_path"])
    require   = cfg.get("wikt_ex_require_link", False)
    sources   = cfg["wikt_corpus_sources"]
    id_regex  = cfg.get("wikt_corpus_id_regex", "")

    lines = []
    for ex in sense_elem.findall(to_relative_xpath(ex_tag)):
        link = value_at(ex, link_spec) if cfg["wikt_corpus_link_path"] else ""
        if require and not link:
            continue
        src_text = value_at(ex, src_path, src_attr, src_val)
        if not src_text:
            continue
        tr_text = value_at(ex, tr_path, tr_attr, tr_val) if (tr_val or tr_path != src_path) else ""
        if tr_text == src_text:
            tr_text = ""
        if link:
            lines.append(f"#*: {get_corpus_citation(link, sources, id_regex)}")
        lines.append(f"#*: ''{bold_lemma(src_text, lemma_base)}''")
        if tr_text:
            lines.append(f"#*: {tr_text}")
    return "\n".join(lines)


def run_conversion(root, cfg):
    out = io.StringIO()

    lang_name    = cfg["wikt_lang_name"]
    lang_code    = cfg["wikt_lang_code"]
    entry_tag    = cfg["wikt_entry_tag"]
    lemma_path   = cfg["wikt_lemma_path"]
    ipa_path     = cfg["wikt_ipa_path"]
    cit_path     = cfg["wikt_citation_path"]
    det_prefixes = [p.strip() for p in cfg["wikt_det_prefixes"].split(",") if p.strip()]
    pos_path     = cfg["wikt_pos_path"]
    pos_labels   = cfg["wikt_pos_labels"]
    verb_trans   = cfg["wikt_verb_transitivity"]
    sense_path   = cfg["wikt_sense_path"]
    def_tag      = cfg["wikt_def_path"]
    def_la       = cfg["wikt_def_lang_attr"]
    def_lv       = cfg["wikt_def_lang_value"]
    sem_tag      = cfg["wikt_sem_label_path"]
    sem_la       = cfg["wikt_sem_label_lang_attr"]
    sem_lv       = cfg["wikt_sem_label_lang_value"]
    sem_map      = cfg["wikt_sem_label_map"]
    rel_path     = cfg["wikt_rel_path"]
    rel_type     = cfg["wikt_rel_type_path"]
    rel_tgt      = cfg["wikt_rel_target_path"]
    syn_val      = cfg["wikt_synonym_value"]
    ant_val      = cfg["wikt_antonym_value"]
    etym_path    = cfg["wikt_etym_path"]
    etym_form    = cfg["wikt_etym_form_path"]
    etym_lang    = cfg["wikt_etym_lang_path"]
    ref_templates       = cfg.get("wikt_reference_templates", [])
    subsense_path       = cfg.get("wikt_subsense_path", "")
    ex_translation_path = cfg.get("wikt_ex_translation_path", "")
    ex_transl_lang_val  = cfg.get("wikt_ex_translation_lang_value", "")
    rel_resolve_guid    = cfg.get("wikt_rel_resolve_guid", False)
    rel_id_attrs        = list(cfg.get("wikt_rel_id_attrs") or [])
    if not rel_id_attrs and cfg.get("wikt_rel_entry_id_attr"):
        rel_id_attrs = [cfg["wikt_rel_entry_id_attr"]]
    rel_id_sep          = cfg.get("wikt_rel_id_suffix_sep", "")
    rel_target_rules    = parse_rules(cfg.get("wikt_rel_target_rules", ""))
    lemma_unwrap        = cfg.get("wikt_lemma_unwrap", "")
    form_ignore         = cfg.get("wikt_form_ignore", "")
    det_label           = cfg.get("wikt_det_label") or "Prefixed form"
    group_path          = cfg.get("wikt_group_path", "")

    _id_to_lemma = {}
    if rel_resolve_guid and entry_tag:
        for _e in root.iter(entry_tag):
            _lem = value_at(_e, lemma_path)
            if not _lem:
                continue
            for _a in rel_id_attrs:
                _eid = _e.get(_a, "")
                if _eid:
                    _id_to_lemma[_eid] = _lem
                    if rel_id_sep and rel_id_sep in _eid:
                        _sfx = _eid.rsplit(rel_id_sep, 1)[-1]
                        if _sfx:
                            _id_to_lemma[_sfx] = _lem

    def resolve_target(raw):
        if rel_resolve_guid and raw in _id_to_lemma:
            return _id_to_lemma[raw]
        return apply_rules(raw, rel_target_rules).strip()

    def _gloss_text(raw):
        text = re.sub(r"\s+", " ", raw)
        for o, c in (("(", ")"), ("[", "]"), ("‹", "›"), ("«", "»")):
            text = close_unbalanced(text, o, c)
        return ensure_period(text)

    def get_gloss(d_elem):
        if not def_tag:
            return ""
        raw = value_at(d_elem, def_tag, def_la, def_lv)
        if raw:
            return _gloss_text(raw)
        if subsense_path:
            for ss in d_elem.findall(to_relative_xpath(subsense_path)):
                raw = value_at(ss, def_tag, def_la, def_lv)
                if raw:
                    return _gloss_text(raw)
        return ""

    def get_sem_labels(d_elem):
        if not sem_tag:
            return []
        return [sem_map[v] for v in values_at(d_elem, sem_tag, sem_la, sem_lv)
                if sem_map.get(v)]

    etym_gloss   = cfg.get("wikt_etym_gloss_path", "")
    etym_map     = cfg.get("wikt_etym_lang_map", {}) or {}
    etym_rules   = parse_rules(cfg.get("wikt_etym_rules", ""))
    if not etym_lang and cfg.get("wikt_etym_source_attr"):
        etym_lang = "@" + cfg["wikt_etym_source_attr"]

    # From {{inh|...}}, from {{inh|...}}. (unmapped languages: {{m|und|...}})
    def build_etymology(entry):
        if not etym_path:
            return ""
        parts = []
        for e in entry.findall(to_relative_xpath(etym_path)):
            form = value_at(e, norm_spec(etym_form)) if etym_form else ""
            form = apply_rules(form, etym_rules).strip()
            lang_raw = value_at(e, norm_spec(etym_lang)) if etym_lang else ""
            gloss = value_at(e, norm_spec(etym_gloss)) if etym_gloss else ""
            t_arg = f"|t={gloss}" if gloss else ""

            m = etym_map.get(lang_raw, {}) if lang_raw else {}
            code = (m.get("code") or "").strip()
            rel  = (m.get("rel") or "inh").strip()

            if form and code:
                # Wiktionary reconstructions start with *
                if code.endswith("-pro") and not form.startswith("*"):
                    form = "*" + form
                if rel == "bor":
                    parts.append(f"borrowed from {{{{bor|{lang_code}|{code}|{form}{t_arg}}}}}")
                elif rel == "der":
                    parts.append(f"from {{{{der|{lang_code}|{code}|{form}{t_arg}}}}}")
                elif rel == "cog":
                    parts.append(f"compare {{{{cog|{code}|{form}{t_arg}}}}}")
                else:
                    parts.append(f"from {{{{inh|{lang_code}|{code}|{form}{t_arg}}}}}")
            elif form:
                label = (m.get("name") or "").strip() or lang_raw
                parts.append(f"from {label + ' ' if label else ''}{{{{m|und|{form}{t_arg}}}}}")
            elif code and rel == "bor":
                parts.append(f"borrowed from {{{{bor|{lang_code}|{code}}}}}")
            elif lang_raw:
                parts.append(f"borrowed from {lang_raw}")
        if not parts:
            return ""
        text = ", ".join(parts)
        return text[0].upper() + text[1:] + "."

    def sense_line(lb, gloss, ex):
        return f"# {lb}{gloss}" + ("\n" + ex if ex else "")

    # placeholders {lemma}, {base}, {lang_code}; {base} falls back to {lemma}
    link_pattern = cfg.get("wikt_link_pattern", "")
    homonym_path = cfg.get("wikt_homonym_path", "")

    def entry_link(entry, form, citation):
        if not link_pattern or not form:
            return ""
        return fill_link_pattern(link_pattern, {
            "form": form, "citation": citation,
            "homonym": value_at(entry, homonym_path) if homonym_path else "",
            "first_letter": form[0].lower(), "lang_code": lang_code,
        })

    def ref_lines(lemma, base, link=""):
        fields = {
            "{lemma}": lemma,
            "{base}": base if base else lemma,
            "{lang_code}": lang_code,
            "{link}": link,
        }
        lines = []
        for ref in ref_templates:
            if not ref.get("enabled", True):
                continue
            pattern = ref.get("template", "").strip()
            if not pattern:
                continue
            rendered = pattern
            for placeholder, value in fields.items():
                rendered = rendered.replace(placeholder, value)
            lines.append(f"* {rendered}")
        return lines

    def write_pos_sections(page, verb_senses, other_groups, lang_code):
        if verb_senses:
            page += f"===Verb===\n{{{{head|{lang_code}|verb}}}}\n\n"
            for vl, labels, gloss, ex in verb_senses:
                lb = "{{lb|" + lang_code + "|" + "|".join([vl] + labels) + "}} "
                page += sense_line(lb, gloss, ex) + "\n"
            page += "\n"

        for pos_code, senses, _, __ in other_groups:
            if not senses:
                continue
            pos_title, head_pos = pos_labels.get(pos_code, (pos_code, pos_code))
            page += f"==={pos_title}===\n{{{{head|{lang_code}|{head_pos}}}}}\n\n"
            for labels, gloss, ex in senses:
                lb = ("{{lb|" + lang_code + "|" + "|".join(labels) + "}} ") if labels else ""
                page += sense_line(lb, gloss, ex) + "\n"
            page += "\n"
        return page

    SEP = "\n" + "=" * 80 + "\n\n"

    # IPA of each prefix, stripped from the IPA of a prefixed form to get the stem's
    ipa_prefixes = {}
    for line in cfg.get("wikt_det_ipa_prefixes", "").splitlines():
        if "=>" in line:
            a, b = line.split("=>", 1)
            ipa_prefixes[a.strip()] = b.strip()
    stem_ipa_rules = parse_rules(cfg.get("wikt_stem_ipa_rules", ""))

    def pron_block(ipa_str, level=3):
        if not ipa_str:
            return ""
        eq = "=" * level
        return f"{eq}Pronunciation{eq}\n* {{{{IPA|{lang_code}|/{ipa_str}/}}}}\n\n"

    def rel_blocks(syns, ants):
        s = ""
        if syns:
            s += "===Synonyms===\n" + ", ".join(f"{{{{l|{lang_code}|{x}}}}}" for x in sorted(set(syns))) + "\n\n"
        if ants:
            s += "===Antonyms===\n" + ", ".join(f"{{{{l|{lang_code}|{x}}}}}" for x in sorted(set(ants))) + "\n\n"
        return s

    def one_level_down(text):
        return re.sub(r"(?m)^(=+)([^=\n].*?)(=+)$", r"=\1\2\3=", text)

    # Homonyms share a page: one Pronunciation if they agree, and
    # Etymology 1, 2... when they have etymologies or different pronunciations
    def render_page(members):
        parts = list(dict.fromkeys((ipa_, etym_, body_) for ipa_, etym_, body_, _ in members))
        refs = list(dict.fromkeys(r for *_, lines in members for r in lines))
        prons = list(dict.fromkeys(ipa_ for ipa_, _, _ in parts if ipa_))
        page = f"=={lang_name}==\n\n"
        if len(prons) <= 1 and (len(parts) == 1 or not any(e for _, e, _ in parts)):
            page += pron_block(prons[0] if prons else "")
            if parts[0][1]:
                page += f"===Etymology===\n{parts[0][1]}\n\n"
            page += "".join(body_ for _, _, body_ in parts)
        else:
            if len(prons) == 1:
                page += pron_block(prons[0])
            for n, (ipa_, etym_, body_) in enumerate(parts, 1):
                page += f"===Etymology {n}===\n" + (f"{etym_}\n\n" if etym_ else "\n")
                if len(prons) > 1:
                    page += pron_block(ipa_, 4)
                page += one_level_down(body_)
        if refs:
            page += "===References===\n" + "\n".join(refs) + "\n"
        return page

    pages = {}

    def add_page(title, *member):
        pages.setdefault(title, []).append(member)

    for entry in root.iter(entry_tag):
        lemma = value_at(entry, lemma_path)
        if not lemma:
            continue

        lemma_base = normalize_lemma(lemma, lemma_unwrap)
        ipa        = value_at(entry, ipa_path) if ipa_path else ""
        citation   = value_at(entry, cit_path) if cit_path else ""

        has_det = False
        det_prefix = None
        if citation:
            for prefix in det_prefixes:
                if citation.lstrip(form_ignore).startswith(prefix):
                    has_det = True
                    det_prefix = prefix
                    break

        base = lemma_base if has_det else None
        link = entry_link(entry, lemma, citation)

        verb_senses    = []
        verb_synonyms  = []
        verb_antonyms  = []
        other_groups   = []

        _pos_attr_val = cfg.get("wikt_pos_attr", "")
        pos_spec = f"{pos_path}@{_pos_attr_val}" if _pos_attr_val else pos_path
        _rel_type_attr_val = cfg.get("wikt_rel_type_attr", "")
        _rel_tgt_attr_val  = cfg.get("wikt_rel_target_attr", "")
        rel_type_spec = (f"{norm_spec(rel_type)}@{_rel_type_attr_val}" if _rel_type_attr_val
                         else norm_spec(rel_type))
        rel_tgt_spec  = (f"{norm_spec(rel_tgt)}@{_rel_tgt_attr_val}" if _rel_tgt_attr_val
                         else norm_spec(rel_tgt))
        _pos_skip = cfg.get("wikt_pos_skip", {})

        _groups = entry.findall(to_relative_xpath(group_path)) if group_path else []
        for group in (_groups or [entry]):
            pos_code = value_at(group, pos_spec) if pos_spec else ""
            if _pos_skip.get(pos_code, False):
                continue
            senses, synonyms, antonyms = [], [], []

            for sense in (group.findall(to_relative_xpath(sense_path)) if sense_path else []):
                gloss = get_gloss(sense)
                if not gloss:
                    continue
                labels      = get_sem_labels(sense)
                ex_wikitext = render_examples(sense, lemma_base, cfg)
                senses.append((labels, gloss, ex_wikitext))

                if rel_path:
                    for rel in sense.findall(to_relative_xpath(rel_path)):
                        typ = value_at(rel, rel_type_spec) if rel_type else ""
                        raw_tgt = value_at(rel, rel_tgt_spec) if rel_tgt else ""
                        tgt = resolve_target(raw_tgt)
                        if typ == syn_val and tgt:
                            synonyms.append(tgt)
                        elif typ == ant_val and tgt:
                            antonyms.append(tgt)

            trans_label = verb_trans.get(pos_code, "none")
            if trans_label != "none":
                for labels, gloss, ex in senses:
                    verb_senses.append((trans_label, labels, gloss, ex))
                verb_synonyms.extend(synonyms)
                verb_antonyms.extend(antonyms)
            else:
                other_groups.append((pos_code, senses, synonyms, antonyms))

        if rel_path:
            for rel in entry.findall(to_relative_xpath(rel_path)):
                typ = value_at(rel, rel_type_spec) if rel_type else ""
                raw_tgt = value_at(rel, rel_tgt_spec) if rel_tgt else ""
                tgt = resolve_target(raw_tgt)
                if typ == syn_val and tgt:
                    verb_synonyms.append(tgt)
                elif typ == ant_val and tgt:
                    verb_antonyms.append(tgt)

        etym = build_etymology(entry)
        body = (write_pos_sections("", verb_senses, other_groups, lang_code)
                + rel_blocks(verb_synonyms, verb_antonyms))

        if has_det:
            # a stem whose written form was unwrapped (b[a]lak) is not the prefixed
            # form minus its prefix: spell it out with the rules, or give no IPA
            ipa_prefix = ipa_prefixes.get(det_prefix, "")
            if lemma != lemma_base:
                stem_ipa = apply_rules(lemma_base, stem_ipa_rules) if stem_ipa_rules else ""
            elif ipa_prefix and ipa.startswith(ipa_prefix):
                stem_ipa = ipa[len(ipa_prefix):]
            else:
                stem_ipa = ipa
            refs = ref_lines(lemma, base, link)
            add_page(lemma_base, stem_ipa, etym, body, refs)
            add_page(citation.lstrip(form_ignore), ipa,
                     f"From {{{{affix|{lang_code}|{det_prefix}|{base}}}}}.",
                     f"===Noun===\n{{{{head|{lang_code}|noun form}}}}\n\n"
                     f"# {{{{form of|{lang_code}|{det_label}|{base}}}}}\n\n",
                     refs)
        else:
            add_page(lemma_base, ipa, etym, body, ref_lines(lemma, None, link))

    for members in pages.values():
        out.write(render_page(members) + SEP)

    return out.getvalue()


# Wizard steps
STEPS = [
    "Language", "Pronunciation", "POS", "Definitions",
    "Examples", "Relations", "Etymology", "Sources", "References", "Convert",
]

st.title("Wiktionary Converter")
st.markdown(f"*Working with: **{fname}***")
wizard_progress(STEPS, st.session_state.wikt_step)

step = st.session_state.wikt_step

# Step 0: Language & entry structure
if step == 0:
    st.markdown("### Language & entry structure")
    all_tags = sorted({el.tag for el in root.iter()})

    c1, c2 = st.columns(2)
    with c1:
        st.session_state.wikt_lang_name = st.text_input(
            "Language name", value=st.session_state.wikt_lang_name,
            placeholder="e.g. English")
    with c2:
        st.session_state.wikt_lang_code = st.text_input(
            "Wiktionary language code", value=st.session_state.wikt_lang_code,
            placeholder="e.g. eng")

    tag_selector("Entry tag (wraps each dictionary entry)", "wikt_entry_tag", all_tags)

    if st.session_state.wikt_entry_tag:
        count = sum(1 for _ in root.iter(st.session_state.wikt_entry_tag))
        st.info(f"Found **{count}** `<{st.session_state.wikt_entry_tag}>` entries.")
        child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)
        tag_selector("Lemma tag (the headword text)", "wikt_lemma_path", child_tags)
        if st.session_state.wikt_lemma_path:
            show_sample_values(root, st.session_state.wikt_entry_tag, st.session_state.wikt_lemma_path)
        st.session_state.wikt_lemma_unwrap = st.text_input(
            "Delimiters to remove from headwords (optional)",
            value=st.session_state.wikt_lemma_unwrap, placeholder="e.g. [] ‹›",
            help="Opening/closing pairs used inside headwords, separated by spaces. "
                 "The delimiters are removed, their content kept.")
        with st.expander("Preview: first 2 entries (raw XML)"):
            for s in sample_entries(root, st.session_state.wikt_entry_tag):
                st.code(s[:1500], language="xml")

    ready = bool(st.session_state.wikt_lang_name and st.session_state.wikt_lang_code
                 and st.session_state.wikt_entry_tag and st.session_state.wikt_lemma_path)
    nav_buttons("wikt_step", len(STEPS), next_disabled=not ready, back=False)

# Step 1: Pronunciation
elif step == 1:
    st.markdown("### Pronunciation")
    child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)

    tag_selector("IPA transcription tag", "wikt_ipa_path", child_tags, allow_none=True)
    if st.session_state.wikt_ipa_path:
        show_sample_values(root, st.session_state.wikt_entry_tag, st.session_state.wikt_ipa_path)

    tag_selector("Citation form tag (if it has additional morphological material)", "wikt_citation_path", child_tags, allow_none=True)

    st.markdown("**Prefixes of citation forms** (comma-separated, leave blank if not applicable)")
    st.session_state.wikt_det_prefixes = st.text_input(
        "Prefixes", value=st.session_state.wikt_det_prefixes,
        placeholder="")
    if st.session_state.wikt_det_prefixes:
        c1, c2 = st.columns(2)
        with c1:
            st.session_state.wikt_form_ignore = st.text_input(
                "Characters to ignore at the start of citation forms",
                value=st.session_state.wikt_form_ignore, placeholder="e.g. *",
                help="Leading symbols your dictionary prefixes to some forms, "
                     "skipped when testing for the prefixes above.")
        with c2:
            st.session_state.wikt_det_label = st.text_input(
                "Label of the prefixed form (in {{form of}})",
                value=st.session_state.wikt_det_label, placeholder="Prefixed form")
        if st.session_state.wikt_ipa_path:
            st.session_state.wikt_det_ipa_prefixes = st.text_area(
                "IPA of each prefix (one per line, e.g. ne- => nɛ)",
                value=st.session_state.wikt_det_ipa_prefixes,
                help="Removed from the start of the IPA of a prefixed form, "
                     "to give the pronunciation of the stem on its own page.")
            if st.session_state.wikt_lemma_unwrap:
                rules_editor(
                    "Spelling to IPA, for stems that change after a prefix (optional)",
                    "wikt_stem_ipa_rules",
                    help_text="Used for headwords with unwrapped segments, e.g. b[a]lak "
                              "against na-mlak, whose stem cannot be read off the prefixed "
                              "form. Without rules, such stems get no pronunciation.",
                    placeholder="e.g. e => ɛ")

    nav_buttons("wikt_step", len(STEPS))

# Step 2: POS
elif step == 2:
    st.markdown("### Part of speech")
    child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)

    tag_selector("POS tag", "wikt_pos_path", child_tags, allow_none=True)

    if st.session_state.wikt_pos_path:
        _pos_attrs = collect_element_attrs(root, st.session_state.wikt_entry_tag,
                                           st.session_state.wikt_pos_path)
        if _pos_attrs:
            _pa_opts = ["(text content)"] + list(_pos_attrs.keys())
            _cur_pa  = st.session_state.wikt_pos_attr or "(text content)"
            _pa_sel  = st.selectbox("POS value is in", _pa_opts,
                index=_pa_opts.index(_cur_pa) if _cur_pa in _pa_opts else 0,
                format_func=lambda x: f"attribute `{x}`" if x != "(text content)" else "text content",
                key="wikt_pos_attr_sel")
            st.session_state.wikt_pos_attr = "" if _pa_sel == "(text content)" else _pa_sel
        tag_selector("Grammatical sub-group tag (optional)", "wikt_group_path", child_tags,
                     allow_none=True,
                     help_text="If your entries are divided into sub-groups that each carry "
                               "their own part of speech and senses, select the sub-group "
                               "element here. Otherwise leave (none).")
        _pos_spec_ui = (f"{st.session_state.wikt_pos_path}@{st.session_state.wikt_pos_attr}"
                        if st.session_state.wikt_pos_attr else st.session_state.wikt_pos_path)
        pos_values = get_unique_field_values(root, st.session_state.wikt_entry_tag, _pos_spec_ui)
        st.info(f"Found **{len(pos_values)}** unique POS codes.")
        TRANS_OPTIONS = ["(not a verb)", "intransitive", "transitive", "transitive and intransitive"]
        pos_labels = st.session_state.wikt_pos_labels.copy()
        verb_trans = st.session_state.wikt_verb_transitivity.copy()

        pos_skip = st.session_state.wikt_pos_skip.copy()
        st.caption(
            "**head= category** fills automatically as the lowercase of **Section title**. "
            "Override it manually if needed. Tick **Skip** to exclude a POS from the output entirely."
        )
        for code in pos_values:
            st.markdown(f"---\n**`{code}`**")
            c1, c2, c3, c4 = st.columns([3, 3, 3, 1])
            with c1:
                title = st.text_input("Section title", value=pos_labels.get(code, ("",""))[0],
                                      key=f"wikt_pt_{code}", placeholder="e.g. Noun")
            with c2:
                saved_head = pos_labels.get(code, ("",""))[1]
                default_head = saved_head if saved_head else title.lower()
                head = st.text_input("head= category", value=default_head,
                                     key=f"wikt_ph_{code}", placeholder="e.g. noun")
            with c3:
                cur = verb_trans.get(code, "(not a verb)")
                trans = st.selectbox("Verb transitivity", TRANS_OPTIONS,
                                     index=TRANS_OPTIONS.index(cur) if cur in TRANS_OPTIONS else 0,
                                     key=f"wikt_pv_{code}")
            with c4:
                skip = st.checkbox("Skip", value=pos_skip.get(code, False),
                                   key=f"wikt_pskip_{code}",
                                   help="Exclude entries with this POS from the output.")
            pos_labels[code] = (title, head)
            verb_trans[code] = trans if trans != "(not a verb)" else "none"
            pos_skip[code] = skip

        st.session_state.wikt_pos_labels = pos_labels
        st.session_state.wikt_verb_transitivity = verb_trans
        st.session_state.wikt_pos_skip = pos_skip

    nav_buttons("wikt_step", len(STEPS))

# Step 3: Definitions
elif step == 3:
    st.markdown("### Definitions & senses")
    child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)

    tag_selector("Sense wrapper tag", "wikt_sense_path", child_tags, allow_none=True)
    tag_selector("Subsense tag (optional, e.g. LIFT subsense)", "wikt_subsense_path",
                 child_tags, allow_none=True,
                 help_text="For LIFT/FLEx: glosses from subsenses are flattened into the parent sense.")
    tag_selector("Definition text tag", "wikt_def_path", child_tags, allow_none=True)

    if st.session_state.wikt_def_path:
        _senses = (list(iter_path(root, st.session_state.wikt_sense_path,
                                  st.session_state.wikt_entry_tag))
                   if st.session_state.wikt_sense_path
                   else list(root.iter(st.session_state.wikt_entry_tag)))
        lang_filter_ui("wikt_def_lang_attr", "wikt_def_lang_value", _senses,
                       st.session_state.wikt_def_path,
                       label="Definition language")

    st.markdown("---")
    st.markdown("**Semantic / usage labels** (optional)")
    tag_selector("Semantic label tag", "wikt_sem_label_path", child_tags, allow_none=True)

    if st.session_state.wikt_sem_label_path:
        sem_codes = get_unique_text_values(root, st.session_state.wikt_entry_tag, st.session_state.wikt_sem_label_path)
        sem_map = st.session_state.wikt_sem_label_map.copy()
        if sem_codes:
            st.markdown(f"Found **{len(sem_codes)}** label codes. Map each to a Wiktionary label (blank = skip):")
            cols = st.columns(3)
            for i, code in enumerate(sem_codes):
                with cols[i % 3]:
                    sem_map[code] = st.text_input(f"`{code}`", value=sem_map.get(code, ""),
                                                  key=f"wikt_sem_{code}", placeholder="e.g. figurative")
            st.session_state.wikt_sem_label_map = sem_map

    nav_buttons("wikt_step", len(STEPS))

# Step 4: Examples
elif step == 4:
    st.markdown("### Usage examples")
    child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)

    tag_selector("Example wrapper tag", "wikt_example_path", child_tags, allow_none=True)

    if st.session_state.wikt_example_path:
        _examples = list(iter_path(root, st.session_state.wikt_example_path,
                                   st.session_state.wikt_entry_tag))
        st.markdown("**Example sentence**")
        path_picker("Path to the example text (relative to the example)",
                    "wikt_ex_text_path", _examples)
        if st.session_state.wikt_ex_text_path:
            lang_filter_ui("wikt_ex_lang_attr", "wikt_ex_mlv_lang_value", _examples,
                           st.session_state.wikt_ex_text_path, label="Example language")

        st.markdown("**Translation**")
        path_picker("Path to the translation (blank = same path as the example, "
                    "distinguished by language)", "wikt_ex_translation_path", _examples)
        _tr_spec = st.session_state.wikt_ex_translation_path or st.session_state.wikt_ex_text_path
        if _tr_spec:
            lang_filter_ui("wikt_ex_tr_lang_attr", "wikt_ex_eng_lang_value", _examples,
                           _tr_spec, label="Translation language")
            st.session_state.wikt_ex_translation_lang_value = ""

        st.markdown("**Corpus source** (optional)")
        path_picker("Path to a link to the example's source (URL/DOI)",
                    "wikt_corpus_link_path", _examples)
        if st.session_state.wikt_corpus_link_path:
            st.session_state.wikt_corpus_id_regex = st.text_input(
                "Source identifier pattern (regular expression, optional)",
                value=st.session_state.wikt_corpus_id_regex,
                placeholder=r"e.g. doc-\d+",
                help="Part of the link identifying the source text, so that examples from "
                     "one text share a citation. Blank: the link without #fragment and ?query.")
            st.session_state.wikt_ex_require_link = st.checkbox(
                "Only export examples that have a source link",
                value=st.session_state.wikt_ex_require_link)

    nav_buttons("wikt_step", len(STEPS))

# Step 5: Semantic relations
elif step == 5:
    st.markdown("### Semantic relations (synonyms & antonyms)")
    child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)

    tag_selector("Relation wrapper tag", "wikt_rel_path", child_tags, allow_none=True)
    if st.session_state.wikt_rel_path:
        st.session_state.wikt_rel_resolve_guid = st.checkbox(
            "Relation targets are entry identifiers (resolve them to headwords)",
            value=st.session_state.wikt_rel_resolve_guid)
        if st.session_state.wikt_rel_resolve_guid:
            _entry_attrs = sorted({a for e in root.iter(st.session_state.wikt_entry_tag)
                                   for a in e.attrib})
            c1, c2 = st.columns([3, 2])
            with c1:
                st.session_state.wikt_rel_id_attrs = st.multiselect(
                    "Entry attribute(s) holding the identifier", _entry_attrs,
                    default=[a for a in st.session_state.wikt_rel_id_attrs if a in _entry_attrs],
                    key="wikt_rel_id_attrs_sel")
            with c2:
                st.session_state.wikt_rel_id_suffix_sep = st.text_input(
                    "Also match the part after this separator (optional)",
                    value=st.session_state.wikt_rel_id_suffix_sep, placeholder="e.g. _",
                    help="For identifiers of the form <prefix><sep><id> where relations "
                         "only quote the final part.")
        rel_child_tags = sorted({child.tag
            for rel in iter_path(root, st.session_state.wikt_rel_path,
                                 st.session_state.wikt_entry_tag)
            for child in rel})
        _rel_elems = list(iter_path(root, st.session_state.wikt_rel_path,
                                    st.session_state.wikt_entry_tag))
        _rel_attrs = sorted({a for r in _rel_elems for a in r.attrib})
        for _lbl, _pk, _ak in (("Relation type", "wikt_rel_type_path", "wikt_rel_type_attr"),
                               ("Relation target", "wikt_rel_target_path", "wikt_rel_target_attr")):
            c1, c2 = st.columns(2)
            with c1:
                _opts = ["(none)", "(the relation element itself)"] + rel_child_tags
                _cur = st.session_state[_pk]
                _cur_o = "(the relation element itself)" if _cur == "." else (_cur or "(none)")
                _sel = st.selectbox(f"{_lbl}: element", _opts,
                                    index=_opts.index(_cur_o) if _cur_o in _opts else 0,
                                    key=f"_sel_{_pk}")
                st.session_state[_pk] = {"(none)": "", "(the relation element itself)": "."}.get(_sel, _sel)
            with c2:
                _el_attrs = (_rel_attrs if st.session_state[_pk] == "." else sorted({
                    a for r in _rel_elems for c in r.findall(to_relative_xpath(st.session_state[_pk]) or ".")
                    for a in c.attrib}) if st.session_state[_pk] else [])
                _aopts = ["(text content)"] + _el_attrs
                _cur_a = st.session_state[_ak] or "(text content)"
                _asel = st.selectbox(f"{_lbl}: value is in", _aopts,
                                     index=_aopts.index(_cur_a) if _cur_a in _aopts else 0,
                                     key=f"_sel_{_ak}")
                st.session_state[_ak] = "" if _asel == "(text content)" else _asel
        rules_editor("Clean-up rules for relation targets (optional)", "wikt_rel_target_rules",
                     help_text="Applied to targets that are not resolved as identifiers, "
                               "e.g. to drop sense numbers appended to headwords.",
                     placeholder="re:_.*$ =>")
        if st.session_state.wikt_rel_type_path:
            _rel_type_spec = (f"{norm_spec(st.session_state.wikt_rel_type_path)}@{st.session_state.wikt_rel_type_attr}"
                              if st.session_state.get("wikt_rel_type_attr") else norm_spec(st.session_state.wikt_rel_type_path))
            type_vals = sorted({v for r in _rel_elems for v in [value_at(r, _rel_type_spec)] if v})
            c1, c2 = st.columns(2)
            with c1:
                opts = ["(none)"] + type_vals
                syn = st.selectbox("Value meaning 'synonym'", opts, key="wikt_syn_sel",
                    index=opts.index(st.session_state.wikt_synonym_value) if st.session_state.wikt_synonym_value in opts else 0)
                st.session_state.wikt_synonym_value = "" if syn == "(none)" else syn
            with c2:
                ant = st.selectbox("Value meaning 'antonym'", opts, key="wikt_ant_sel",
                    index=opts.index(st.session_state.wikt_antonym_value) if st.session_state.wikt_antonym_value in opts else 0)
                st.session_state.wikt_antonym_value = "" if ant == "(none)" else ant

    nav_buttons("wikt_step", len(STEPS))

# Step 6: Etymology
elif step == 6:
    st.markdown("### Etymology (optional)")
    child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)

    tag_selector("Etymon wrapper tag", "wikt_etym_path", child_tags, allow_none=True)
    if st.session_state.wikt_etym_path:
        _etymons = list(iter_path(root, st.session_state.wikt_etym_path,
                                  st.session_state.wikt_entry_tag))
        if st.session_state.wikt_etym_source_attr and not st.session_state.wikt_etym_lang_path:
            st.session_state.wikt_etym_lang_path = "@" + st.session_state.wikt_etym_source_attr
        st.session_state.wikt_etym_source_attr = ""

        path_picker("Etymon form (source or reconstructed form)", "wikt_etym_form_path", _etymons)
        path_picker("Source language (name or code)", "wikt_etym_lang_path", _etymons,
                    help_text="May be a child element or an attribute (@...) of the etymon element.")
        path_picker("Etymon gloss (optional, rendered as t=)", "wikt_etym_gloss_path", _etymons)
        rules_editor("Clean-up rules for etymon forms (optional)", "wikt_etym_rules",
                     help_text="E.g. to remove uncertainty marks or other notation "
                               "that should not appear inside Wiktionary templates.",
                     placeholder="(?) =>")

        # Source languages -> Wiktionary templates
        _lang_spec = norm_spec(st.session_state.wikt_etym_lang_path)
        _lang_vals = ({v for e in _etymons for v in [value_at(e, _lang_spec)] if v}
                      if st.session_state.wikt_etym_lang_path else set())
        if _lang_vals:
            st.markdown("#### Source languages")
            st.caption(
                "For each source-language value found in your etymologies, give "
                "its Wiktionary language code (see [Wiktionary:List of languages]"
                "(https://en.wiktionary.org/wiki/Wiktionary:List_of_languages)) "
                "and the relation it bears to the headword. LExport then writes "
                "`{{inh}}`, `{{bor}}`, `{{der}}` or `{{cog}}` accordingly. "
                "Values left without a code are rendered as a generic mention, "
                "`{{m|und|...}}`, after the display name if one is given."
            )
            _rel_opts = {"inh": "inherited ({{inh}})", "bor": "borrowed ({{bor}})",
                         "der": "derived ({{der}})", "cog": "cognate ({{cog}})"}
            _emap = dict(st.session_state.wikt_etym_lang_map)
            for i, v in enumerate(sorted(_lang_vals)):
                c1, c2, c3, c4 = st.columns([2, 2, 3, 3])
                with c1:
                    st.markdown(f"**`{v}`**")
                with c2:
                    code = st.text_input("Wiktionary code", value=_emap.get(v, {}).get("code", ""),
                                         key=f"wikt_etym_code_{i}", label_visibility="collapsed",
                                         placeholder="Wiktionary code")
                with c3:
                    _cur = _emap.get(v, {}).get("rel", "inh")
                    rel = st.selectbox("Relation", list(_rel_opts), format_func=_rel_opts.get,
                                       index=list(_rel_opts).index(_cur) if _cur in _rel_opts else 0,
                                       key=f"wikt_etym_rel_{i}", label_visibility="collapsed")
                with c4:
                    name = st.text_input("Display name", value=_emap.get(v, {}).get("name", ""),
                                         key=f"wikt_etym_name_{i}", label_visibility="collapsed",
                                         placeholder="Display name (no code)")
                _emap[v] = {"code": code.strip(), "rel": rel, "name": name.strip()}
            st.session_state.wikt_etym_lang_map = _emap

    nav_buttons("wikt_step", len(STEPS))

# Step 7: Corpus sources
elif step == 7:
    st.markdown("### Corpus source citations")
    corpus_tag = st.session_state.wikt_corpus_link_path
    if not corpus_tag:
        st.info("No corpus link tag configured. Skipping.")
    else:
        _examples = list(iter_path(root, st.session_state.wikt_example_path,
                                   st.session_state.wikt_entry_tag))
        corpus_ids = collect_corpus_ids(_examples, norm_spec(corpus_tag),
                                        st.session_state.wikt_corpus_id_regex)
        if not corpus_ids:
            st.info("No source links found (check the identifier pattern in Step 5).")
        else:
            st.markdown(
                f"Found **{len(corpus_ids)}** corpus sources. "
                "Fill in metadata for citation formatting (leave blank for bare URL)."
            )
            sources = st.session_state.wikt_corpus_sources.copy()
            for pid, example_url in corpus_ids.items():
                st.markdown(f"---\n**`{pid}`** <small>{example_url}</small>", unsafe_allow_html=True)
                c1, c2 = st.columns(2)
                with c1:
                    at = st.text_input("Author, ''Title''", value=sources.get(pid, {}).get("author_title", ""),
                                       key=f"wikt_at_{pid}", placeholder="e.g. Jane Smith, ''The Story''")
                with c2:
                    desc = st.text_input("Description", value=sources.get(pid, {}).get("description", ""),
                                         key=f"wikt_desc_{pid}", placeholder="")
                sources[pid] = {"author_title": at, "description": desc}
            st.session_state.wikt_corpus_sources = sources

    nav_buttons("wikt_step", len(STEPS))

# Step 8: References
elif step == 8:
    st.markdown("### Reference templates")
    st.markdown(
        "Define which Wiktionary reference template(s) should appear in the "
        "**===References===** section of every generated entry. You can use "
        "one of Wiktionary's existing language-specific reference templates (see "
        " "
        "[Category:Reference templates by language]"
        "(https://en.wiktionary.org/wiki/Category:Reference_templates_by_language)), "
        "or write your own template call."
    )
    st.caption(
        "Each row is rendered as its own `*` bullet line. Use `{lemma}` for the "
        "entry headword and `{base}` for the base form of a prefixed citation form "
        "(falls back to `{lemma}` when there is no base form). `{lang_code}` "
        "inserts the language code from Step 1, and `{link}` the link to the entry "
        "defined below."
    )

    child_tags = collect_child_tags(root, st.session_state.wikt_entry_tag)
    tag_selector("Homonym number (optional)", "wikt_homonym_path", child_tags, allow_none=True)
    st.session_state.wikt_link_pattern = st.text_input(
        "Link to each entry (optional)", value=st.session_state.wikt_link_pattern,
        placeholder="e.g. https://example.org/dictionary/{first_letter:raw}.htm#{form}",
        help="Placeholders: {form} (headword as written in the XML), {citation}, "
             "{homonym}, {first_letter}, {lang_code}. Values are URL-encoded unless "
             "written {name:raw}. <<...>> is left out when one of its placeholders "
             "is empty, e.g. #{form}<<-{homonym}>>.")
    if st.session_state.wikt_link_pattern:
        _e0 = next(root.iter(st.session_state.wikt_entry_tag), None)
        if _e0 is not None:
            _f = value_at(_e0, st.session_state.wikt_lemma_path)
            _h = (value_at(_e0, st.session_state.wikt_homonym_path)
                  if st.session_state.wikt_homonym_path else "")
            st.caption("Example: `" + fill_link_pattern(st.session_state.wikt_link_pattern, {
                "form": _f, "citation": "", "homonym": _h,
                "first_letter": _f[:1].lower(),
                "lang_code": st.session_state.wikt_lang_code,
            }) + "`")

    if not st.session_state.get("wikt_reference_templates"):
        default_code = st.session_state.wikt_lang_code or "lang_code"
        st.session_state.wikt_reference_templates = [
            {
                "name": "Lexicon dictionary",
                "template": f"{{{{R:{default_code}:lex|{{lemma}}}}}}",
                "enabled": True,
            }
        ]

    templates = st.session_state.wikt_reference_templates

    remove_idx = None
    for i, ref in enumerate(templates):
        st.markdown(f"---\n**Reference {i + 1}**")
        c1, c2, c3, c4 = st.columns([3, 5, 1, 1])
        with c1:
            ref["name"] = st.text_input(
                "Label (for your reference only)", value=ref.get("name", ""),
                key=f"wikt_ref_name_{i}", placeholder="e.g. my dictionary")
        with c2:
            ref["template"] = st.text_input(
                "Template call", value=ref.get("template", ""),
                key=f"wikt_ref_tpl_{i}",
                placeholder="")
        with c3:
            ref["enabled"] = st.checkbox(
                "On", value=ref.get("enabled", True), key=f"wikt_ref_on_{i}")
        with c4:
            if st.button("Remove", key=f"wikt_ref_del_{i}") and len(templates) > 1:
                remove_idx = i

    if remove_idx is not None:
        templates.pop(remove_idx)
        st.rerun()

    if st.button("+ Add another reference template"):
        templates.append({"name": "", "template": "", "enabled": True})
        st.rerun()

    st.session_state.wikt_reference_templates = templates

    if any(r.get("enabled") and r.get("template", "").strip() for r in templates):
        st.markdown("**Preview** (using a placeholder lemma):")
        preview_fields = {
            "{lemma}": "example",
            "{base}": "example",
            "{lang_code}": st.session_state.wikt_lang_code or "lang_code",
            "{link}": "https://example.org/entry",
        }
        preview_lines = []
        for ref in templates:
            if not ref.get("enabled") or not ref.get("template", "").strip():
                continue
            rendered = ref["template"]
            for placeholder, value in preview_fields.items():
                rendered = rendered.replace(placeholder, value)
            preview_lines.append("* " + rendered)
        st.code("===References===\n" + "\n".join(preview_lines), language=None)

    nav_buttons("wikt_step", len(STEPS))

# Step 9: Convert & download
elif step == 9:
    st.markdown("### Convert & Download")

    cfg = {k: st.session_state[k] for k in WIKT_DEFAULTS}
    cfg["wikt_reference_templates"] = st.session_state.get("wikt_reference_templates", [])

    with st.expander("Configuration summary"):
        st.json({k: v for k, v in cfg.items() if not isinstance(v, dict) or len(str(v)) < 200})

    _pos_spec = (f"{cfg['wikt_pos_path']}@{cfg['wikt_pos_attr']}"
                 if cfg.get("wikt_pos_attr") else cfg["wikt_pos_path"])
    _unmapped = sorted(k for k, m in cfg["wikt_etym_lang_map"].items() if not m.get("code"))
    coverage_panel(root, cfg["wikt_entry_tag"], [
        {"label": "Headword", "path": cfg["wikt_lemma_path"]},
        {"label": "Part of speech", "path": _pos_spec,
         "context": cfg.get("wikt_group_path") or None, "fallback_to_entry": True},
        {"label": "Sense", "path": cfg["wikt_sense_path"]},
        {"label": f"Definition ({cfg['wikt_def_lang_value'] or 'any language'})",
         "context": cfg["wikt_sense_path"] or None, "path": cfg["wikt_def_path"],
         "attr": cfg["wikt_def_lang_attr"], "value": cfg["wikt_def_lang_value"]},
        {"label": "IPA transcription", "path": cfg["wikt_ipa_path"], "required": False},
        {"label": "Usage example", "context": cfg["wikt_example_path"] or None,
         "path": cfg["wikt_ex_text_path"] if cfg["wikt_example_path"] else "",
         "attr": cfg["wikt_ex_lang_attr"], "value": cfg["wikt_ex_mlv_lang_value"],
         "required": False},
        {"label": "Semantic relation", "path": cfg["wikt_rel_path"], "required": False},
        {"label": "Etymon form", "context": cfg["wikt_etym_path"] or None,
         "path": cfg["wikt_etym_form_path"] if cfg["wikt_etym_path"] else "",
         "required": False},
    ], lemma_path=cfg["wikt_lemma_path"])
    if _unmapped:
        st.info("Etymon languages without a Wiktionary code (rendered as generic "
                "`{{m|und|...}}` mentions): " + ", ".join(f"`{v}`" for v in _unmapped))

    c1, c2 = st.columns([1, 5])
    with c1:
        if st.button("Back"):
            st.session_state.wikt_step -= 1
            st.rerun()
    with c2:
        if st.button("Run conversion", type="primary"):
            with st.spinner("Converting..."):
                try:
                    result = run_conversion(root, cfg)
                    st.session_state.wikt_output = result
                    st.success(f"Done: {len(result):,} characters generated.")
                except Exception as e:
                    st.error(f"{e}")
                    import traceback; st.code(traceback.format_exc())

    if st.session_state.wikt_output:
        lang = st.session_state.wikt_lang_name.replace(" ", "_")
        st.download_button("Download wikitext", st.session_state.wikt_output.encode("utf-8"),
                           file_name=f"{lang}_wiktionary.txt", mime="text/plain")
        st.markdown("#### Preview (first 3000 characters)")
        st.code(st.session_state.wikt_output[:3000], language=None)

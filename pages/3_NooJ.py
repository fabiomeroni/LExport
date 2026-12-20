import io
import re
import xml.etree.ElementTree as ET

import streamlit as st
from lp_utils import (
    require_xml, sidebar_file_status, tag_selector, show_sample_values,
    wizard_progress, nav_buttons, collect_child_tags, get_unique_text_values,
    sample_entries, find_text, get_elem_plain_text, get_unique_attr_values,
    get_field_value, get_unique_field_values, collect_element_attrs,
    to_relative_xpath, coverage_panel, value_at, values_at, path_picker,
    lang_filter_ui, norm_spec, rules_editor, parse_rules, apply_rules, iter_path,
)

st.set_page_config(page_title="LExport | NooJ", layout="wide")
sidebar_file_status()
root, fname = require_xml()

# Session state
# NooJ language registry
# label -> {"hints": {step name: markdown}}
# Hints to be updated with actual references to each NooJ module with the help of the NooJ community.
NOOJ_LANGUAGES = {
    "Other": {
        "hints": {},
    },
    "Arabic": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Arabic (verbs)": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Armenian - Western": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Belarusian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Bulgarian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Catalan": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Chinese": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Croatian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "English": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Farsi (Persian)": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "French": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "German": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Greek": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Hebrew": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Hungarian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Indonesian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Italian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Japanese": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Kabyle": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Kiswahili": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Middle French": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Mwotlap": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "ADJ Adjective, ADV Adverb, COORD Coordinator, DEI Deictic, DIR Directional, INT Interjection, LOC Locative, N Noun, NUM Numeral, PART Particle, POSS Possessive classifier, POSTV Postverb, PRO Pronoun, INTENS Intensifier, REL Relativizer, SUB Subordinator, TAM Tense, Aspect, Mood markers, V Verb, DET Determiner, TOP Clause topicalisers, QTF Quantifiers",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Polish": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Portuguese": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Quechua": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Romanian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Russian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Serbian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Slovenian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Spanish - Spain": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Spanish - Argentina": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Turkish": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Ukrainian": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
    "Vietnamese": {
        "hints": {
            "Entry & Lemma": "",
            "POS mapping": "",

            "FLX= rules": "",
            "DRV= rules": "",

        },
    },
}


def hint_box(step_name):
    lang = st.session_state.get("nooj_language", "")
    if not lang or lang not in NOOJ_LANGUAGES:
        return
    lang_data = NOOJ_LANGUAGES[lang]
    hint = lang_data["hints"].get(step_name, "")
    if hint:
        st.info(f"**{lang} guidance**\n\n{hint}")


NOOJ_DEFAULTS = {
    "nooj_step": 0,
    "nooj_language": "",
    "nooj_entry_tag": "",
    "nooj_lemma_path": "",
    "nooj_citation_path": "",
    "nooj_pos_path": "",
    "nooj_pos_attr": "",
    "nooj_pos_map": {},
    "nooj_sense_tag": "",
    "nooj_group_path": "",
    "nooj_form_rules": "",

    # {pos_scope, criterion (node | starts | ends | regexp), node_tag, node_lang_attr,
    #  node_lang_val, node_value_map, pattern, flag}
    "nooj_flag_rules": [],

    # as the flag rules, with flx_value instead of flag
    "nooj_flx_rules": [],

    # as the FLX rules
    "nooj_drv_rules": [],

    # [{tag, lang_attr, lang_val, nooj_key}]
    "nooj_gloss_configs": [],

    # Variants
    "nooj_variant_path": "",
    "nooj_variant_form_path": "",
    "nooj_variant_lang_attr": "",
    "nooj_variant_lang_val": "",
    "nooj_variant_lemma_override": True,

    # Sub-entries
    "nooj_subentry_tag": "",
    "nooj_subentry_lemma_path": "",
    "nooj_subentry_pos_path": "",
    "nooj_subentry_strip_prefix": True,

    # Duplicate suppression
    "nooj_dedup": True,

    "nooj_output": "",
}
for k, v in NOOJ_DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Conversion engine

def clean_form(text, rules=()):
    return apply_rules(text, rules).strip()

# node rules: mapped values found in the entry; starts/ends/regexp: [value] if matched
def apply_criterion(criterion, pattern, form, entry_elem, node_tag,
                    node_lang_attr, node_lang_val, node_value_map):
    if criterion == "node":
        results = []
        if not node_tag:
            return results
        for val in values_at(entry_elem, node_tag, node_lang_attr, node_lang_val):
            if val in node_value_map:
                results.append(node_value_map[val])
        return results

    elif criterion == "starts":
        if pattern and form.startswith(pattern):
            return [pattern]
        return []

    elif criterion == "ends":
        if pattern and form.endswith(pattern):
            return [pattern]
        return []

    elif criterion == "regexp":
        if pattern:
            m = re.search(pattern, form)
            if m:
                return [m.group(0)]
        return []

    return []

def run_conversion(root, cfg):
    out_lines = []
    seen = set()

    entry_tag      = cfg["nooj_entry_tag"]
    lemma_path     = cfg["nooj_lemma_path"]
    citation_path  = cfg["nooj_citation_path"]
    pos_path       = cfg["nooj_pos_path"]
    pos_attr       = cfg.get("nooj_pos_attr", "")
    pos_spec       = f"{pos_path}@{pos_attr}" if pos_attr else pos_path
    pos_map        = cfg["nooj_pos_map"]
    sense_tag      = cfg.get("nooj_sense_tag", "")
    group_path     = cfg.get("nooj_group_path", "")
    form_rules     = parse_rules(cfg.get("nooj_form_rules", ""))
    flag_rules     = cfg["nooj_flag_rules"]
    flx_rules      = cfg["nooj_flx_rules"]
    drv_rules      = cfg["nooj_drv_rules"]
    gloss_configs  = cfg["nooj_gloss_configs"]
    variant_path   = cfg["nooj_variant_path"]
    variant_form_path = cfg.get("nooj_variant_form_path", "")
    variant_lang_attr = cfg.get("nooj_variant_lang_attr", "")
    variant_lang_val  = cfg.get("nooj_variant_lang_val", "")
    variant_lemma_override = cfg["nooj_variant_lemma_override"]
    subentry_tag   = cfg["nooj_subentry_tag"]
    subentry_lemma = cfg["nooj_subentry_lemma_path"]
    subentry_pos   = cfg["nooj_subentry_pos_path"]
    subentry_strip = cfg["nooj_subentry_strip_prefix"]
    dedup          = cfg["nooj_dedup"]

    def get_glosses(elem):
        parts = []
        for gc in gloss_configs:
            tag = gc.get("tag", "")
            if not tag:
                continue
            text_subpath = gc.get("text_subpath", "")
            spec = norm_spec(tag)
            if text_subpath:
                spec = f"{to_relative_xpath(spec) if spec else '.'}/{text_subpath.lstrip('./')}"
            val = value_at(elem, spec, gc.get("lang_attr", ""), gc.get("lang_val", ""))
            if val:
                val = val.replace('"', "'")
                parts.append(f'+{gc["nooj_key"]}="{val}"')
        return "".join(parts)

    def get_flags(pos_code, form, elem):
        flags = []
        for rule in flag_rules:
            scope = rule.get("pos_scope", [])
            if scope and pos_code not in scope:
                continue
            matches = apply_criterion(
                rule["criterion"], rule.get("pattern",""), form, elem,
                rule.get("node_tag",""), rule.get("node_lang_attr",""),
                rule.get("node_lang_val",""), rule.get("node_value_map",{}),
            )
            flag = rule.get("flag","")
            for _ in matches:
                if flag and flag not in flags:
                    flags.append(flag)
            # For node rules with value maps, use the mapped value directly
            if rule["criterion"] == "node":
                for m in matches:
                    if m not in flags:
                        flags.append(m)
                if flag in flags and matches:
                    flags = [f for f in flags if f != flag] + [m for m in matches if m not in flags]
        return "".join(flags)

    def get_flx(pos_code, form, elem):
        for rule in flx_rules:
            scope = rule.get("pos_scope", [])
            if scope and pos_code not in scope:
                continue
            matches = apply_criterion(
                rule["criterion"], rule.get("pattern",""), form, elem,
                rule.get("node_tag",""), rule.get("node_lang_attr",""),
                rule.get("node_lang_val",""), rule.get("node_value_map",{}),
            )
            if matches:
                val = rule.get("flx_value","") or matches[0]
                return f"+FLX={val}" if val else ""
        return ""

    def get_drv(pos_code, form, elem):
        for rule in drv_rules:
            scope = rule.get("pos_scope", [])
            if scope and pos_code not in scope:
                continue
            matches = apply_criterion(
                rule["criterion"], rule.get("pattern",""), form, elem,
                rule.get("node_tag",""), rule.get("node_lang_attr",""),
                rule.get("node_lang_val",""), rule.get("node_value_map",{}),
            )
            if matches:
                val = rule.get("drv_value","") or matches[0]
                return f"+DRV={val}" if val else ""
        return ""

    def emit(form, nooj_tag, flags, glosses, flx, drv, lemma_override=None):
        cleaned = clean_form(form, form_rules)
        if not cleaned:
            return
        info = nooj_tag + flags + glosses + flx + drv
        dedup_key = f"{cleaned}|{lemma_override or ''}|{nooj_tag}|{flx}|{drv}"
        if dedup and dedup_key in seen:
            return
        seen.add(dedup_key)
        if lemma_override:
            out_lines.append(f"{cleaned},{clean_form(lemma_override, form_rules)},{info}")
        else:
            out_lines.append(f"{cleaned},{info}")

    def process_entry_elem(elem, form, pos_code, citation="", lemma_override=None):
        nooj_tag = pos_map.get(pos_code, "")
        if not nooj_tag:
            return
        senses = (elem.findall(to_relative_xpath(sense_tag)) if sense_tag else []) or [None]
        for sense_ctx in senses:
            ctx = sense_ctx if sense_ctx is not None else elem
            flags   = get_flags(pos_code, form, ctx)
            glosses = get_glosses(ctx)
            flx     = get_flx(pos_code, form, ctx)
            drv     = get_drv(pos_code, form, ctx)
            emit(form, nooj_tag, flags, glosses, flx, drv, lemma_override)

    var_spec = norm_spec(variant_form_path)

    def variant_forms(parent):
        if not variant_path:
            return []
        out = []
        for var_el in parent.findall(to_relative_xpath(variant_path)):
            v = value_at(var_el, var_spec, variant_lang_attr, variant_lang_val)
            if v:
                out.append(v)
        return out

    for entry in root.iter(entry_tag):
        form = value_at(entry, lemma_path)
        if not form:
            continue
        pos_code = value_at(entry, pos_spec) if pos_spec else ""
        citation = value_at(entry, citation_path) if citation_path else ""

        if pos_code:
            process_entry_elem(entry, form, pos_code, citation)

        groups = entry.findall(to_relative_xpath(group_path)) if group_path else []
        group_set = set(groups)

        # Variants of the entry (not those inside a sub-group, handled below)
        if variant_path and pos_code:
            inside_groups = {id(v) for g in groups
                             for v in g.findall(to_relative_xpath(variant_path))}
            for var_el in entry.findall(to_relative_xpath(variant_path)):
                if id(var_el) in inside_groups:
                    continue
                var_form = value_at(var_el, var_spec, variant_lang_attr, variant_lang_val)
                if var_form:
                    process_entry_elem(
                        entry, var_form, pos_code, citation,
                        lemma_override=form if variant_lemma_override else None
                    )

        for group in groups:
            g_form = value_at(group, lemma_path) or form
            g_pos  = (value_at(group, pos_spec) if pos_spec else "") or pos_code
            g_cit  = value_at(group, citation_path) if citation_path else ""
            if g_form and g_pos:
                process_entry_elem(group, g_form, g_pos, g_cit)
                for var_form in variant_forms(group):
                    process_entry_elem(
                        group, var_form, g_pos, g_cit,
                        lemma_override=g_form if variant_lemma_override else None
                    )

        # Sub-entries
        if subentry_tag:
            for sous in entry.findall(to_relative_xpath(subentry_tag)):
                if sous in group_set:
                    continue
                s_form = value_at(sous, subentry_lemma) if subentry_lemma else ""
                s_pos  = value_at(sous, subentry_pos) if subentry_pos else ""
                if subentry_strip and "-" in s_form:
                    s_form = s_form.split("-", 1)[1].strip()
                if s_form and s_pos:
                    process_entry_elem(sous, s_form, s_pos)

    return "\n".join(out_lines)

# Shared rule editor component
def rule_editor(rules_key, label, value_field_label, value_field_key_suffix,
                pos_options, child_tags, root):
    rules = st.session_state[rules_key]

    st.markdown(f"#### {label}")

    CRITERIA = {
        "node":   "Node content (value of an XML tag)",
        "starts": "Form starts with (string/prefix)",
        "ends":   "Form ends with (string/suffix)",
        "regexp": "Regexp match on form",
    }

    for i, rule in enumerate(rules):
        with st.expander(f"Rule {i+1}: {rule.get('criterion','?')}: {rule.get('flag') or rule.get('flx_value') or rule.get('drv_value','?')}", expanded=True):
            c1, c2 = st.columns([4, 1])
            with c2:
                if st.button("Remove", key=f"{rules_key}_rm_{i}"):
                    rules.pop(i)
                    st.session_state[rules_key] = rules
                    st.rerun()

            scope = st.multiselect(
                "Apply to POS codes (leave empty = all)",
                options=pos_options,
                default=rule.get("pos_scope", []),
                key=f"{rules_key}_scope_{i}",
            )
            rule["pos_scope"] = scope

            crit = st.selectbox(
                "Criterion",
                list(CRITERIA.keys()),
                index=list(CRITERIA.keys()).index(rule.get("criterion","node")),
                format_func=lambda x: CRITERIA[x],
                key=f"{rules_key}_crit_{i}",
            )
            rule["criterion"] = crit

            if crit == "node":
                col1, col2, col3 = st.columns(3)
                with col1:
                    node_tag = st.selectbox(
                        "XML tag to read",
                        ["(none)"] + child_tags,
                        index=(["(none)"] + child_tags).index(rule.get("node_tag","(none)"))
                              if rule.get("node_tag","") in child_tags else 0,
                        key=f"{rules_key}_ntag_{i}",
                    )
                    rule["node_tag"] = "" if node_tag == "(none)" else node_tag

                with col2:
                    node_lang_attr = st.text_input(
                        "Language attr (optional)",
                        value=rule.get("node_lang_attr",""),
                        key=f"{rules_key}_nla_{i}",
                        placeholder="",
                    )
                    rule["node_lang_attr"] = node_lang_attr

                with col3:
                    node_lang_val = st.text_input(
                        "Language value",
                        value=rule.get("node_lang_val",""),
                        key=f"{rules_key}_nlv_{i}",
                        placeholder="e.g. eng",
                    )
                    rule["node_lang_val"] = node_lang_val

                if rule.get("node_tag"):
                    unique_vals = set()
                    for el in root.iter(rule["node_tag"]):
                        if rule["node_lang_attr"] and el.get(rule["node_lang_attr"]) != rule["node_lang_val"]:
                            continue
                        if el.text:
                            unique_vals.add(el.text.strip())
                    unique_vals = sorted(unique_vals)
                    st.markdown(f"**Found {len(unique_vals)} unique values.** Map each to a NooJ tag (leave blank to skip):")
                    node_value_map = rule.get("node_value_map", {})
                    cols = st.columns(3)
                    for j, val in enumerate(unique_vals[:30]):
                        with cols[j % 3]:
                            mapped = st.text_input(
                                f"`{val}`",
                                value=node_value_map.get(val, ""),
                                key=f"{rules_key}_nvm_{i}_{j}",
                                placeholder="",
                            )
                            node_value_map[val] = mapped
                    if len(unique_vals) > 30:
                        st.caption(f"...and {len(unique_vals)-30} more values. Edit the config directly for full coverage.")
                    rule["node_value_map"] = node_value_map
                    rule["flag"] = ""

            else:
                pattern = st.text_input(
                    "Pattern (string or regexp)",
                    value=rule.get("pattern",""),
                    key=f"{rules_key}_pat_{i}",
                    placeholder="e.g. ^[aeiou]  |  \\[",
                )
                rule["pattern"] = pattern

                out_val = st.text_input(
                    value_field_label,
                    value=rule.get("flag") or rule.get("flx_value") or rule.get("drv_value",""),
                    key=f"{rules_key}_val_{i}",
                    placeholder="",
                )
                if value_field_key_suffix == "flag":
                    rule["flag"] = out_val
                elif value_field_key_suffix == "flx":
                    rule["flx_value"] = out_val
                elif value_field_key_suffix == "drv":
                    rule["drv_value"] = out_val

    st.session_state[rules_key] = rules

    if st.button(f"Add {label} rule", key=f"{rules_key}_add"):
        rules.append({
            "pos_scope": [], "criterion": "node",
            "node_tag": "", "node_lang_attr": "", "node_lang_val": "",
            "node_value_map": {}, "pattern": "", "flag": "",
            "flx_value": "", "drv_value": "",
        })
        st.session_state[rules_key] = rules
        st.rerun()

# Wizard steps
STEPS = [
    "Language",
    "Entry & Lemma",
    "POS mapping",
    "Subcategory flags",
    "FLX= rules",
    "DRV= rules",
    "Glosses",
    "Variants & Sub-entries",
    "Convert",
]

st.title("NooJ Dictionary Converter")
st.markdown(f"*Working with: **{fname}***")
wizard_progress(STEPS, st.session_state.nooj_step)

step = st.session_state.nooj_step

# Step 0: Language selection
if step == 0:
    st.markdown("### NooJ target language")
    st.markdown(
        "Select the language your NooJ dictionary is for. "
        "If it is already implemented in NooJ, subsequent steps will show "
        "guidance specific to that language's tagset. See [this page](https://nooj.univ-fcomte.fr/resources.html) for reference."
    )

    lang_options = list(NOOJ_LANGUAGES.keys())
    current_lang = st.session_state.get("nooj_language", "")
    default_idx = lang_options.index(current_lang) if current_lang in lang_options else 0

    chosen = st.selectbox(
        "NooJ language",
        lang_options,
        index=default_idx,
        key="nooj_lang_sel",
    )
    st.session_state.nooj_language = chosen

    if chosen and chosen != "Other":
        st.success(f"**{chosen}**")
        st.markdown(
            "Language-specific hints will appear in each subsequent step."
        )
    else:
        st.session_state.nooj_language = ""
        custom = st.text_input(
            "Specify your language name",
            value="",
            placeholder="e.g. Basque",
        )
        if custom:
            st.session_state.nooj_language = custom

    nav_buttons("nooj_step", len(STEPS), back=False)

# Step 1: Entry & Lemma
elif step == 1:
    hint_box("Entry & Lemma")
    st.markdown("### Entry & Lemma structure")
    all_tags = sorted({el.tag for el in root.iter()})

    tag_selector("Entry tag (wraps each dictionary entry)", "nooj_entry_tag", all_tags)

    if st.session_state.nooj_entry_tag:
        count = sum(1 for _ in root.iter(st.session_state.nooj_entry_tag))
        st.info(f"Found **{count}** `<{st.session_state.nooj_entry_tag}>` entries.")
        child_tags = collect_child_tags(root, st.session_state.nooj_entry_tag)

        tag_selector("Lemma tag (the headword/base form)", "nooj_lemma_path", child_tags)
        if st.session_state.nooj_lemma_path:
            show_sample_values(root, st.session_state.nooj_entry_tag, st.session_state.nooj_lemma_path)

        tag_selector("Citation form tag (optional, used to detect prefix patterns)",
                     "nooj_citation_path", child_tags, allow_none=True)
        if st.session_state.nooj_citation_path:
            show_sample_values(root, st.session_state.nooj_entry_tag, st.session_state.nooj_citation_path)

        tag_selector("Grammatical sub-group tag (optional)", "nooj_group_path", child_tags,
                     allow_none=True,
                     help_text="If entries are divided into sub-groups carrying their own "
                               "lemma, POS or citation form, select the sub-group element. "
                               "The lemma, POS and citation tags above are then also read "
                               "inside each sub-group.")
        rules_editor("Clean-up rules for forms (optional)", "nooj_form_rules",
                     help_text="Applied to every lemma and variant before output, e.g. to "
                               "remove notational symbols that NooJ should not see.",
                     placeholder="re:\\[[^\\]]*\\] =>\n~ =>")

        with st.expander("Preview: first 2 entries (raw XML)"):
            for s in sample_entries(root, st.session_state.nooj_entry_tag):
                st.code(s[:1500], language="xml")

    ready = bool(st.session_state.nooj_entry_tag and st.session_state.nooj_lemma_path)
    nav_buttons("nooj_step", len(STEPS), next_disabled=not ready, back=False)

# Step 2: POS mapping
elif step == 2:
    hint_box("POS mapping")
    st.markdown("### Part-of-speech mapping")
    st.markdown(
        "For each POS code found in your XML, provide the NooJ tag string "
        "that should appear in the output (e.g. `N`, `V+Trans`, `ADJ`). "
        "**Leave blank** to skip entries with that POS."
    )
    child_tags = collect_child_tags(root, st.session_state.nooj_entry_tag)
    tag_selector("POS tag", "nooj_pos_path", child_tags, allow_none=True)

    if st.session_state.nooj_pos_path:
        _pos_attrs = collect_element_attrs(root, st.session_state.nooj_entry_tag,
                                           st.session_state.nooj_pos_path)
        if _pos_attrs:
            _pa_opts = ["(text content)"] + list(_pos_attrs.keys())
            _cur_pa  = st.session_state.nooj_pos_attr or "(text content)"
            _pa_sel  = st.selectbox("POS value is in", _pa_opts,
                index=_pa_opts.index(_cur_pa) if _cur_pa in _pa_opts else 0,
                format_func=lambda x: f"attribute `{x}`" if x != "(text content)" else "text content",
                key="nooj_pos_attr_sel",
                help="LIFT/FLEx: pick the attribute holding the POS value (e.g. value).")
            st.session_state.nooj_pos_attr = "" if _pa_sel == "(text content)" else _pa_sel
        _pos_spec = (f"{st.session_state.nooj_pos_path}@{st.session_state.nooj_pos_attr}"
                     if st.session_state.nooj_pos_attr else st.session_state.nooj_pos_path)
        pos_values = get_unique_field_values(root, st.session_state.nooj_entry_tag, _pos_spec)
        st.info(f"Found **{len(pos_values)}** unique POS codes.")
        pos_map = st.session_state.nooj_pos_map.copy()
        cols = st.columns(3)
        for i, code in enumerate(pos_values):
            with cols[i % 3]:
                pos_map[code] = st.text_input(
                    f"`{code}`",
                    value=pos_map.get(code, ""),
                    key=f"nooj_pos_{code}",
                    placeholder="e.g. N",
                )
        st.session_state.nooj_pos_map = pos_map

    nav_buttons("nooj_step", len(STEPS))

# Step 3: Subcategory flags
elif step == 3:
    hint_box("Subcategory flags")
    st.markdown("### Subcategory flags")
    st.markdown(
        "Define rules that add **`+TAG`** flags to NooJ entries based on properties "
        "of each entry. Each rule specifies a criterion and produces one or more flags.\n\n"
    )
    child_tags = collect_child_tags(root, st.session_state.nooj_entry_tag)
    pos_options = list(st.session_state.nooj_pos_map.keys())

    rule_editor("nooj_flag_rules", "Subcategory flag", "Flag (e.g. +UNAMB)", "flag",
                pos_options, child_tags, root)

    nav_buttons("nooj_step", len(STEPS))

# Step 4: FLX= rules
elif step == 4:
    hint_box("FLX= rules")
    st.markdown("### FLX= inflectional paradigm rules")
    st.markdown(
        "Define rules that assign a `+FLX=VALUE` tag. Rules are evaluated **in order** "
        "and the first matching rule wins for each entry.\n\n"
    )
    child_tags = collect_child_tags(root, st.session_state.nooj_entry_tag)
    pos_options = list(st.session_state.nooj_pos_map.keys())

    rule_editor("nooj_flx_rules", "FLX", "FLX value (e.g. VE_N)", "flx",
                pos_options, child_tags, root)

    nav_buttons("nooj_step", len(STEPS))

# Step 5: DRV= rules
elif step == 5:
    hint_box("DRV= rules")
    st.markdown("### DRV= derivational paradigm rules")
    st.markdown(
        "Define rules that assign a `+DRV=VALUE` tag. Same structure as FLX rules. "
        "First matching rule wins.\n\n"
    )
    child_tags = collect_child_tags(root, st.session_state.nooj_entry_tag)
    pos_options = list(st.session_state.nooj_pos_map.keys())

    rule_editor("nooj_drv_rules", "DRV", "DRV value (e.g. VE)", "drv",
                pos_options, child_tags, root)

    nav_buttons("nooj_step", len(STEPS))

# Step 6: Glosses
elif step == 6:
    hint_box("Glosses")
    st.markdown("### Glosses")
    st.markdown(
        "Configure gloss fields that will appear in the output as `+KEY=\"value\"`. "
        "Each gloss is pulled from a specific XML tag filtered by a language attribute. "
        "If the gloss text sits in a child of the tag (e.g. `<gloss><text>`), give that "
        "child in **Text sub-path**. The language filter may be on the tag itself or on "
        "a container of the text."
    )
    child_tags = collect_child_tags(root, st.session_state.nooj_entry_tag)
    _st_opts = ["(none: one line per entry)"] + child_tags
    _cur_st  = st.session_state.nooj_sense_tag or "(none: one line per entry)"
    _st_sel  = st.selectbox("Sense wrapper tag", _st_opts,
        index=_st_opts.index(_cur_st) if _cur_st in _st_opts else 0,
        key="nooj_sense_tag_sel",
        help="Element wrapping each sense: one NooJ line is produced per sense, with "
             "that sense's glosses. Leave (none) for one line per entry.")
    st.session_state.nooj_sense_tag = "" if _st_sel.startswith("(none") else _st_sel
    gloss_configs = st.session_state.nooj_gloss_configs.copy()

    for i, gc in enumerate(gloss_configs):
        with st.expander(f"Gloss {i+1}: +{gc.get('nooj_key','?')}=\"...\"", expanded=True):
            c1, c2 = st.columns([5,1])
            with c2:
                if st.button("Remove", key=f"nooj_gloss_rm_{i}"):
                    gloss_configs.pop(i)
                    st.session_state.nooj_gloss_configs = gloss_configs
                    st.rerun()
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                gc_tag = st.selectbox("XML tag", ["(none)"] + child_tags,
                    index=(["(none)"] + child_tags).index(gc.get("tag","")) if gc.get("tag","") in child_tags else 0,
                    key=f"nooj_gtag_{i}")
                gc["tag"] = "" if gc_tag == "(none)" else gc_tag
            with col2:
                gc["lang_attr"] = st.text_input("Language attr", value=gc.get("lang_attr",""),
                    key=f"nooj_gla_{i}", placeholder="")
            with col3:
                gc["lang_val"] = st.text_input("Language value", value=gc.get("lang_val",""),
                    key=f"nooj_glv_{i}", placeholder="e.g. eng")
            with col4:
                gc["nooj_key"] = st.text_input("NooJ key", value=gc.get("nooj_key",""),
                    key=f"nooj_gkey_{i}", placeholder="e.g. EN")
            with col5:
                gc["text_subpath"] = st.text_input("Text sub-path",
                    value=gc.get("text_subpath",""),
                    key=f"nooj_gtsp_{i}", placeholder="e.g. text",
                    help="Child of the gloss tag holding the text, if any. Blank = all text inside the tag.")
        gloss_configs[i] = gc

    st.session_state.nooj_gloss_configs = gloss_configs

    if st.button("Add gloss field"):
        gloss_configs.append({"tag":"","lang_attr":"","lang_val":"","nooj_key":""})
        st.session_state.nooj_gloss_configs = gloss_configs
        st.rerun()

    nav_buttons("nooj_step", len(STEPS))

# Step 7: Variants & Sub-entries
elif step == 7:
    hint_box("Variants & Sub-entries")
    st.markdown("### Variants & Sub-entries")
    child_tags = collect_child_tags(root, st.session_state.nooj_entry_tag)

    st.markdown("**Variants**: alternate forms of the same lemma")
    tag_selector("Variant wrapper tag", "nooj_variant_path", child_tags, allow_none=True,
                 help_text="Element wrapping each variant form, wherever it occurs in the entry.")
    if st.session_state.nooj_variant_path:
        _vars = list(iter_path(root, st.session_state.nooj_variant_path,
                               st.session_state.nooj_entry_tag))
        path_picker("Variant form (relative to the variant element)", "nooj_variant_form_path",
                    _vars, allow_none=False)
        lang_filter_ui("nooj_variant_lang_attr", "nooj_variant_lang_val", _vars,
                       st.session_state.nooj_variant_form_path, label="Variant language")
        st.session_state.nooj_variant_lemma_override = st.checkbox(
            "Output variant as: `variant_form, main_lemma, info` (lemma override)",
            value=st.session_state.nooj_variant_lemma_override,
            help="If checked, the variant form points back to the main lemma in the NooJ entry."
        )

    st.markdown("---")
    st.markdown("**Sub-entries**: embedded entries (e.g. phrasal entries, collocations)")
    tag_selector("Sub-entry tag", "nooj_subentry_tag", child_tags, allow_none=True)

    if st.session_state.nooj_subentry_tag:
        sub_child_tags = sorted({child.tag for s in iter_path(root, st.session_state.nooj_subentry_tag, st.session_state.nooj_entry_tag) for child in s.iter() if child is not s})
        tag_selector("Sub-entry lemma tag", "nooj_subentry_lemma_path", sub_child_tags, allow_none=True)
        tag_selector("Sub-entry POS tag", "nooj_subentry_pos_path", sub_child_tags, allow_none=True)
        st.session_state.nooj_subentry_strip_prefix = st.checkbox(
            "Strip everything up to the first hyphen in sub-entry forms (e.g. 'x-word' becomes 'word')",
            value=st.session_state.nooj_subentry_strip_prefix,
        )

    nav_buttons("nooj_step", len(STEPS))

# Step 8: Convert & Download
elif step == 8:
    hint_box("Convert")
    st.markdown("### Convert & Download")

    cfg = {k: st.session_state[k] for k in NOOJ_DEFAULTS}

    with st.expander("Configuration summary"):
        st.markdown(f"- **Entry tag:** `{cfg['nooj_entry_tag']}`")
        st.markdown(f"- **Lemma tag:** `{cfg['nooj_lemma_path']}`")
        st.markdown(f"- **POS codes mapped:** {sum(1 for v in cfg['nooj_pos_map'].values() if v)}")
        st.markdown(f"- **Flag rules:** {len(cfg['nooj_flag_rules'])}")
        st.markdown(f"- **FLX rules:** {len(cfg['nooj_flx_rules'])}")
        st.markdown(f"- **DRV rules:** {len(cfg['nooj_drv_rules'])}")
        st.markdown(f"- **Gloss fields:** {len(cfg['nooj_gloss_configs'])}")
        st.markdown(f"- **Variant tag:** `{cfg['nooj_variant_path'] or '(none)'}`")
        st.markdown(f"- **Sub-entry tag:** `{cfg['nooj_subentry_tag'] or '(none)'}`")

    _pos_spec = (f"{cfg['nooj_pos_path']}@{cfg['nooj_pos_attr']}"
                 if cfg.get("nooj_pos_attr") else cfg["nooj_pos_path"])
    _specs = [
        {"label": "Lemma", "path": cfg["nooj_lemma_path"]},
        {"label": "Part of speech", "path": _pos_spec},
    ]
    for gc in cfg["nooj_gloss_configs"]:
        if gc.get("tag"):
            _specs.append({
                "label": f"Gloss +{gc.get('nooj_key') or '?'}",
                "path": f".//{gc['tag']}",
                "attr": gc.get("lang_attr", ""), "value": gc.get("lang_val", ""),
                "required": False,
            })
    if cfg["nooj_variant_path"]:
        _specs.append({"label": "Variant", "path": cfg["nooj_variant_path"], "required": False})
    coverage_panel(root, cfg["nooj_entry_tag"], _specs, lemma_path=cfg["nooj_lemma_path"])
    # POS codes without a NooJ category are skipped by the converter
    if _pos_spec:
        _present = set(get_unique_field_values(root, cfg["nooj_entry_tag"], _pos_spec))
        _unmapped = sorted(c for c in _present if not cfg["nooj_pos_map"].get(c))
        if _unmapped:
            _n = sum(1 for e in root.iter(cfg["nooj_entry_tag"])
                     if get_field_value(e, _pos_spec) in _unmapped)
            st.warning(f"**{_n:,}** entries carry a POS code with no NooJ category "
                       f"and will be skipped: " + ", ".join(f"`{c}`" for c in _unmapped))

    st.session_state.nooj_dedup = st.checkbox(
        "Suppress duplicate entries", value=st.session_state.nooj_dedup
    )
    cfg["nooj_dedup"] = st.session_state.nooj_dedup

    c1, c2 = st.columns([1, 5])
    with c1:
        if st.button("Back"):
            st.session_state.nooj_step -= 1
            st.rerun()
    with c2:
        if st.button("Run conversion", type="primary"):
            with st.spinner("Converting..."):
                try:
                    result = run_conversion(root, cfg)
                    st.session_state.nooj_output = result
                    lines = result.count("\n") + 1 if result else 0
                    st.success(f"Done: {lines:,} entries generated.")
                except Exception as e:
                    st.error(f"{e}")
                    import traceback; st.code(traceback.format_exc())

    if st.session_state.nooj_output:
        st.download_button(
            "Download .txt file (copy into a NooJ .dic file)",
            st.session_state.nooj_output.encode("utf-8"),
            file_name="dictionary.txt",
            mime="text/plain",
        )
        st.markdown("#### Preview (first 50 lines)")
        preview = "\n".join(st.session_state.nooj_output.splitlines()[:50])
        st.code(preview, language=None)

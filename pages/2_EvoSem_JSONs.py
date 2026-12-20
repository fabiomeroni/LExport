import io
import json
import re
import zipfile
from collections import defaultdict
import xml.etree.ElementTree as ET

import streamlit as st
from lp_utils import (
    require_xml, sidebar_file_status, tag_selector, show_sample_values,
    wizard_progress, nav_buttons, collect_child_tags, collect_element_attrs,
    get_unique_field_values, coverage_panel, value_at, values_at, path_picker,
    lang_filter_ui, norm_spec, rules_editor, parse_rules, apply_rules,
    fill_link_pattern, findall_multi,
)

st.set_page_config(page_title="LExport | EvoSem JSONs", layout="wide")
sidebar_file_status()
root, fname = require_xml()

# Session state
DEFAULTS = {
    "evojs_step": 0,

    # Step 0
    "evojs_entry_tag": "",
    "evojs_lemma_path": "",
    "evojs_citation_path": "",
    "evojs_pos_path": "",
    "evojs_pos_attr": "",
    "evojs_homonym_path": "",
    "evojs_citation_pos": [],
    "evojs_reflex_rules": "",
    "evojs_target_code": "",
    "evojs_file_suffix": "",

    # Step 1
    "evojs_etymon_path": "",
    "evojs_etymon_order": "youngest",  # "youngest" or "oldest" first
    "evojs_form_spec": "",
    "evojs_lang_spec": "",
    "evojs_gloss_spec": "",
    "evojs_lang_split": "",
    "evojs_form_rules": "",

    # Step 2
    # value -> {"code": ..., "role": "ancestor" | "loan" | "sister" | "ignore"}
    "evojs_lang_map": {},

    # Step 3
    "evojs_sense_path": "",
    "evojs_def_spec": "",
    "evojs_def_lang_attr": "",
    "evojs_def_lang_val": "",
    "evojs_def_all": True,
    "evojs_def_exclude_tags": "",
    "evojs_strip_parens": True,
    "evojs_gloss_rules": "",
    "evojs_clean_sister_glosses": False,
    "evojs_require_senses": True,

    # Step 4
    "evojs_link_pattern": "",
    "evojs_inherit_glosses": True,

    "evojs_output": None,
}

for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

ROLES = {
    "ancestor": "ancestor (proto-form)",
    "loan": "loan source",
    "sister": "sister language (cognate)",
    "ignore": "ignore",
}


# Conversion engine

def clean_gloss(text, strip_parens, rules):
    text = re.sub(r"\s+", " ", text or "")
    if strip_parens:
        text = re.sub(r"\(.*?\)", "", text)
    return apply_rules(text, rules).strip()


# a value naming several languages gives one layer per language
def etymon_layers(et, cfg, form_rules):
    form = apply_rules(value_at(et, norm_spec(cfg["evojs_form_spec"])), form_rules).strip()
    if not form:
        return []
    lang = value_at(et, norm_spec(cfg["evojs_lang_spec"])) if cfg["evojs_lang_spec"] else ""
    gloss = value_at(et, norm_spec(cfg["evojs_gloss_spec"])) if cfg["evojs_gloss_spec"] else ""
    sep = cfg["evojs_lang_split"]
    if sep and sep in lang:
        return [(form, p.strip(), gloss) for p in lang.split(sep)]
    return [(form, lang, gloss)]


def reflex_senses(entry, cfg, gloss_rules):
    senses = []
    contexts = (findall_multi(entry, cfg["evojs_sense_path"])
                if cfg["evojs_sense_path"] else [entry])
    spec = norm_spec(cfg["evojs_def_spec"])
    for sense in contexts:
        found = values_at(sense, spec, cfg["evojs_def_lang_attr"], cfg["evojs_def_lang_val"],
                          cfg["evojs_def_exclude_tags"].split())
        for raw in (found if cfg["evojs_def_all"] else found[:1]):
            g = clean_gloss(raw, cfg["evojs_strip_parens"], gloss_rules)
            if g:
                senses.append(g)
    return senses


def run_conversion(root, cfg):
    entry_tag   = cfg["evojs_entry_tag"]
    target      = cfg["evojs_target_code"].strip()
    lang_map    = cfg["evojs_lang_map"]
    form_rules  = parse_rules(cfg["evojs_form_rules"])
    reflex_rules = parse_rules(cfg["evojs_reflex_rules"])
    gloss_rules = parse_rules(cfg["evojs_gloss_rules"])
    strip_par   = cfg["evojs_strip_parens"]
    citation_pos = set(cfg["evojs_citation_pos"])
    pos_spec    = (f"{cfg['evojs_pos_path']}@{cfg['evojs_pos_attr']}"
                   if cfg["evojs_pos_attr"] else cfg["evojs_pos_path"])
    oldest_first = cfg["evojs_etymon_order"] == "oldest"

    adjacency = defaultdict(set)
    senses = defaultdict(set)
    links = {}
    borrowed = set()
    target_nodes = {}              # (reflex, parent) -> node id
    form_counter = defaultdict(int)
    target_ids = set()
    stats = defaultdict(int)

    def rename(old_id, new_id):
        if old_id in senses:
            senses[new_id] = senses.pop(old_id)
        if old_id in links:
            links[new_id] = links.pop(old_id)
        if old_id in borrowed:
            borrowed.discard(old_id)
            borrowed.add(new_id)
        for kids in adjacency.values():
            if old_id in kids:
                kids.discard(old_id)
                kids.add(new_id)
        target_ids.discard(old_id)
        target_ids.add(new_id)

    for entry in root.iter(entry_tag):
        etymons = findall_multi(entry, cfg["evojs_etymon_path"])
        if not etymons:
            continue
        stats["with etymology"] += 1

        chain, sisters = [], []
        for et in etymons:
            for form, lang, gloss in etymon_layers(et, cfg, form_rules):
                m = lang_map.get(lang) or {}
                code, role = (m.get("code") or "").strip(), m.get("role", "ignore")
                if not code or role == "ignore":
                    continue
                if role == "sister":
                    if gloss:
                        sisters.append((form, code, gloss))
                else:
                    chain.append((form, code, gloss, role))
        if not chain:
            stats["no mapped ancestor"] += 1
            continue

        glosses = reflex_senses(entry, cfg, gloss_rules)
        if cfg["evojs_require_senses"] and not glosses:
            stats["no definition"] += 1
            continue

        repr_form = value_at(entry, cfg["evojs_lemma_path"])
        cit_form = value_at(entry, cfg["evojs_citation_path"]) if cfg["evojs_citation_path"] else ""
        pos = value_at(entry, pos_spec) if pos_spec else ""
        reflex = cit_form if (pos in citation_pos and cit_form) else repr_form
        reflex = apply_rules(reflex, reflex_rules).strip()
        if not reflex:
            stats["no headword"] += 1
            continue

        link = ""
        if cfg["evojs_link_pattern"] and repr_form:
            homonym = value_at(entry, cfg["evojs_homonym_path"]) if cfg["evojs_homonym_path"] else ""
            link = fill_link_pattern(cfg["evojs_link_pattern"], {
                "lemma": cit_form or repr_form, "form": repr_form, "citation": cit_form,
                "reflex": reflex, "homonym": homonym,
                "first_letter": repr_form[0].lower(), "lang_code": target,
            })

        ordered = chain if oldest_first else list(reversed(chain))
        ids = []
        for form, code, gloss, role in ordered:
            node = f"{form}_{code}"
            g = clean_gloss(gloss, strip_par, gloss_rules)
            if g:
                senses[node].add(g)
            ids.append((node, role))
        for (a, _), (b, _) in zip(ids, ids[1:]):
            adjacency[a].add(b)
        parent, parent_role = ids[-1]

        # same reflex under different parents: #1, #2...
        key = (reflex, parent)
        if key in target_nodes:
            node = target_nodes[key]
        else:
            others = [k for k in target_nodes if k[0] == reflex]
            if others:
                if len(others) == 1:
                    old_key = others[0]
                    old_id = target_nodes[old_key]
                    if not re.search(r"#\d+$", old_id):
                        new_id = f"{reflex}_{target}#1"
                        target_nodes[old_key] = new_id
                        rename(old_id, new_id)
                        form_counter[reflex] = 1
                form_counter[reflex] += 1
                node = f"{reflex}_{target}#{form_counter[reflex]}"
            else:
                form_counter[reflex] = 1
                node = f"{reflex}_{target}"
            target_nodes[key] = node
        target_ids.add(node)

        adjacency[parent].add(node)
        for g in glosses:
            senses[node].add(g)
        if link:
            links[node] = link
        if parent_role == "loan":
            borrowed.add(node)
        stats["reflexes"] += 1

        for s_form, s_code, s_gloss in sisters:
            s_id = f"{s_form}_{s_code}"
            adjacency[parent].add(s_id)
            senses[s_id].add(clean_gloss(s_gloss, strip_par, gloss_rules)
                             if cfg["evojs_clean_sister_glosses"] else s_gloss)
            if link and s_id not in links:
                links[s_id] = link

    # a single one-word gloss of a reflex goes up to its unglossed ancestors
    if cfg["evojs_inherit_glosses"]:
        proto_parents = defaultdict(list)
        for p, kids in adjacency.items():
            if p in target_ids:
                continue
            for k in kids:
                proto_parents[k].append(p)

        def single_word(g):
            return g and " " not in g and "," not in g and ";" not in g

        for node, gset in list(senses.items()):
            if node not in target_ids or len(gset) != 1:
                continue
            only = next(iter(gset))
            if not single_word(only):
                continue
            up, cur = [], node
            while len(proto_parents.get(cur, [])) == 1:
                cur = proto_parents[cur][0]
                up.append(cur)
            if up and all(not senses.get(a) for a in up):
                for a in up:
                    senses[a].add(only)

    return {
        "adjacency_list": {k: sorted(v) for k, v in sorted(adjacency.items()) if v},
        "senses": {k: sorted(v) for k, v in sorted(senses.items()) if v},
        "links": {k: [v] for k, v in links.items()},
        "borrowed": sorted(borrowed),
    }, dict(stats)


def to_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


# Wizard
STEPS = [
    "Entries",
    "Etymology",
    "Languages",
    "Definitions",
    "Links",
    "Convert",
]

st.title("EvoSem JSONs")
st.caption(
    "Builds the four JSON files used by EvoSem (`adjacency_list`, `senses`, "
    "`links` and `borrowed`) from the etymologies and definitions of your dictionary."
)
wizard_progress(STEPS, st.session_state.evojs_step)
step = st.session_state.evojs_step
ss = st.session_state


def _entries():
    return list(root.iter(ss.evojs_entry_tag)) if ss.evojs_entry_tag else []


# Step 0: Entries
if step == 0:
    st.markdown("### Entries and reflex forms")
    all_tags = sorted({el.tag for el in root.iter()})
    _opts = ["(choose)"] + all_tags
    _cur = ss.evojs_entry_tag or "(choose)"
    _sel = st.selectbox("Entry tag", _opts, index=_opts.index(_cur) if _cur in _opts else 0)
    ss.evojs_entry_tag = "" if _sel == "(choose)" else _sel

    if ss.evojs_entry_tag:
        child_tags = collect_child_tags(root, ss.evojs_entry_tag)
        st.info(f"Found **{len(_entries()):,}** entries.")
        tag_selector("Headword", "evojs_lemma_path", child_tags, allow_none=False,
                     root=root, entry_tag=ss.evojs_entry_tag)
        if ss.evojs_lemma_path:
            show_sample_values(root, ss.evojs_entry_tag, ss.evojs_lemma_path)
        tag_selector("Citation form (optional)", "evojs_citation_path", child_tags,
                     allow_none=True, root=root, entry_tag=ss.evojs_entry_tag)
        tag_selector("Part of speech (optional)", "evojs_pos_path", child_tags,
                     allow_none=True, root=root, entry_tag=ss.evojs_entry_tag)
        if ss.evojs_pos_path:
            _attrs = collect_element_attrs(root, ss.evojs_entry_tag, ss.evojs_pos_path)
            if _attrs:
                _ao = ["(text content)"] + list(_attrs)
                _ca = ss.evojs_pos_attr or "(text content)"
                _as = st.selectbox("POS value is in", _ao, index=_ao.index(_ca) if _ca in _ao else 0,
                                   key="evojs_pos_attr_sel")
                ss.evojs_pos_attr = "" if _as == "(text content)" else _as
        tag_selector("Homonym number (optional)", "evojs_homonym_path", child_tags,
                     allow_none=True, root=root, entry_tag=ss.evojs_entry_tag)

        if ss.evojs_citation_path and ss.evojs_pos_path:
            _ps = (f"{ss.evojs_pos_path}@{ss.evojs_pos_attr}" if ss.evojs_pos_attr
                   else ss.evojs_pos_path)
            _pv = get_unique_field_values(root, ss.evojs_entry_tag, _ps)
            ss.evojs_citation_pos = st.multiselect(
                "Parts of speech whose reflex is the citation form (otherwise the headword)",
                _pv, default=[p for p in ss.evojs_citation_pos if p in _pv],
                key="evojs_citation_pos_sel")
        rules_editor("Clean-up rules for the reflex form (optional)", "evojs_reflex_rules",
                     placeholder="[ =>\n] =>")

        st.markdown("---")
        c1, c2 = st.columns(2)
        with c1:
            ss.evojs_target_code = st.text_input(
                "Code of the dictionary's language", value=ss.evojs_target_code,
                placeholder="e.g. a Glottocode",
                help="Used in node names: <reflex>_<code>.")
        with c2:
            ss.evojs_file_suffix = st.text_input(
                "File name suffix", value=ss.evojs_file_suffix,
                placeholder="e.g. a language abbreviation",
                help="Files are named adjacency_list_<suffix>.json, senses_<suffix>.json...")

    ready = bool(ss.evojs_entry_tag and ss.evojs_lemma_path and ss.evojs_target_code.strip())
    nav_buttons("evojs_step", len(STEPS), next_disabled=not ready, back=False)

# Step 1: Etymology
elif step == 1:
    st.markdown("### Etymology")
    child_tags = collect_child_tags(root, ss.evojs_entry_tag)
    tag_selector("Etymon element (one per etymological stage)", "evojs_etymon_path",
                 child_tags, allow_none=False, root=root, entry_tag=ss.evojs_entry_tag)

    if ss.evojs_etymon_path:
        _ets = [e for en in _entries() for e in findall_multi(en, ss.evojs_etymon_path)]
        st.caption(f"{len(_ets):,} etymon elements found.")
        _orders = {"youngest": "most recent stage first",
                   "oldest": "oldest stage first"}
        ss.evojs_etymon_order = st.radio(
            "Order of the etymons within an entry", list(_orders), format_func=_orders.get,
            index=list(_orders).index(ss.evojs_etymon_order), horizontal=True)
        path_picker("Etymon form", "evojs_form_spec", _ets, allow_none=False)
        path_picker("Etymon language", "evojs_lang_spec", _ets,
                    help_text="A child element, or an attribute (@...) of the etymon element.")
        path_picker("Etymon gloss (optional)", "evojs_gloss_spec", _ets)
        ss.evojs_lang_split = st.text_input(
            "Separator between several languages in one value (optional)",
            value=ss.evojs_lang_split, placeholder="e.g. ,",
            help="If one etymon is attributed to several stages at once (e.g. \"A, B\"), "
                 "each language becomes its own node with the same form.")
        rules_editor("Clean-up rules for etymon forms (optional)", "evojs_form_rules",
                     help_text="Node names are <form>_<code>: use these rules to remove "
                               "notation that should not be part of the form "
                               "(reconstruction asterisks, uncertainty marks...).",
                     placeholder="* =>\n(?) =>")
        if _ets:
            with st.expander("Preview: sample etymons"):
                for e in _ets[:3]:
                    st.code(ET.tostring(e, encoding="unicode"), language="xml")

    nav_buttons("evojs_step", len(STEPS),
                next_disabled=not (ss.evojs_etymon_path and ss.evojs_form_spec))

# Step 2: Languages
elif step == 2:
    st.markdown("### Languages")
    st.markdown(
        "For each language found in your etymologies, give the **code** used in node "
        "names (e.g. a Glottocode) and its **role**:\n"
        "- **ancestor**: a stage in the history of the word (proto-language);\n"
        "- **loan source**: a language the word was borrowed from; the reflex is "
        "listed in `borrowed`;\n"
        "- **sister language**: a cognate in a related language, attached to the same "
        "ancestor as the reflex (kept only if it has a gloss);\n"
        "- **ignore**: not used. Values left without a code are ignored too.\n\n"
        "Several values may share one code (e.g. a language name and its abbreviation)."
    )
    _cfg = {k: ss[k] for k in DEFAULTS}
    _counts = defaultdict(int)
    for en in _entries():
        for et in findall_multi(en, ss.evojs_etymon_path):
            for _, lang, _ in etymon_layers(et, _cfg, parse_rules(ss.evojs_form_rules)):
                _counts[lang] += 1
    if not _counts:
        st.warning("No etymon languages found: check the previous step.")
    else:
        _map = dict(ss.evojs_lang_map)
        h1, h2, h3 = st.columns([3, 3, 3])
        h1.markdown("**Value in the XML** (occurrences)")
        h2.markdown("**Code**")
        h3.markdown("**Role**")
        for i, (lang, n) in enumerate(sorted(_counts.items(), key=lambda x: (-x[1], x[0]))):
            c1, c2, c3 = st.columns([3, 3, 3])
            with c1:
                st.markdown(f"`{lang or '(empty)'}` ({n})")
            cur = _map.get(lang, {})
            with c2:
                code = st.text_input("Code", value=cur.get("code", ""), key=f"evojs_code_{i}",
                                     label_visibility="collapsed")
            with c3:
                role = st.selectbox("Role", list(ROLES), format_func=ROLES.get,
                                    index=list(ROLES).index(cur.get("role", "ignore")),
                                    key=f"evojs_role_{i}", label_visibility="collapsed")
            _map[lang] = {"code": code.strip(), "role": role}
        ss.evojs_lang_map = _map
        n_used = sum(1 for m in _map.values() if m["code"] and m["role"] != "ignore")
        st.caption(f"{n_used} language value(s) mapped.")

    nav_buttons("evojs_step", len(STEPS))

# Step 3: Definitions
elif step == 3:
    st.markdown("### Definitions")
    st.markdown("The glosses of each reflex come from the definitions of its senses.")
    _paths = set()
    for _e in _entries()[:500]:
        def _walk(el, pre):
            for ch in el:
                q = pre + [ch.tag]
                if len(ch):
                    _paths.add("./" + "/".join(q))
                _walk(ch, q)
        _walk(_e, [])
    _paths = sorted(_paths, key=lambda x: (x.count("/"), x))
    _cur = [p.strip() for p in ss.evojs_sense_path.split(" | ") if p.strip()]
    _sel = st.multiselect(
        "Sense elements (none: definitions are read from the whole entry)",
        sorted(set(_paths) | set(_cur), key=lambda x: (x.count("/"), x)),
        default=_cur, key="evojs_sense_sel",
        help="Choose every place where senses occur, e.g. ./sense and ./group/sense, "
             "leaving out those of sub-entries if they should not count.")
    ss.evojs_sense_path = " | ".join(_sel)
    _ctx = ([s for e in _entries() for s in findall_multi(e, ss.evojs_sense_path)]
            if ss.evojs_sense_path else _entries())
    path_picker("Definition (relative to the sense)", "evojs_def_spec", _ctx, allow_none=False)
    if ss.evojs_def_spec:
        lang_filter_ui("evojs_def_lang_attr", "evojs_def_lang_val", _ctx, ss.evojs_def_spec,
                       label="Definition language")
    ss.evojs_def_all = st.checkbox("Use every matching definition in a sense (not only the first)",
                                   value=ss.evojs_def_all)

    st.markdown("---")
    st.markdown("**Gloss clean-up** (applied to definitions and etymon glosses)")
    _inline = set()
    for c in _ctx[:300]:
        for d in c.iter():
            if d is not c and d.tail and d.tail.strip():
                _inline.add(d.tag)
                for _a, _v in d.attrib.items():
                    if "'" not in _v and len(_v) < 30:
                        _inline.add(f"{d.tag}[@{_a}='{_v}']")
    _inline = sorted(_inline)
    ss.evojs_def_exclude_tags = " ".join(st.multiselect(
        "Inline elements whose content is left out of definitions",
        sorted(set(_inline) | set(ss.evojs_def_exclude_tags.split())),
        default=ss.evojs_def_exclude_tags.split(), key="evojs_excl_sel",
        help="An element name leaves out all such elements; name[@attr='value'] only "
             "those with that attribute value (e.g. labels but not examples)."))
    ss.evojs_strip_parens = st.checkbox("Remove parenthetical content `(...)`",
                                        value=ss.evojs_strip_parens)
    rules_editor("Clean-up rules for glosses (optional)", "evojs_gloss_rules",
                 placeholder="re:‹.*?› => ;")
    ss.evojs_clean_sister_glosses = st.checkbox(
        "Also clean the glosses of sister-language cognates",
        value=ss.evojs_clean_sister_glosses)
    ss.evojs_require_senses = st.checkbox(
        "Leave out entries that have no definition", value=ss.evojs_require_senses)

    nav_buttons("evojs_step", len(STEPS), next_disabled=not ss.evojs_def_spec)

# Step 4: Links
elif step == 4:
    st.markdown("### Links and options")
    ss.evojs_link_pattern = st.text_input(
        "Link to each entry (optional)", value=ss.evojs_link_pattern,
        placeholder="e.g. https://example.org/dictionary/{first_letter:raw}.htm#{form}",
        help="Placeholders: {form}, {citation}, {lemma} (citation form, else headword), "
             "{reflex}, {homonym}, {first_letter}, {lang_code}. Values are URL-encoded "
             "unless written {name:raw}. <<...>> is left out when one of its "
             "placeholders is empty, e.g. #{form}<<-{homonym}>>.")
    if ss.evojs_link_pattern:
        _e0 = next(iter(_entries()), None)
        if _e0 is not None:
            _f = value_at(_e0, ss.evojs_lemma_path)
            _c = value_at(_e0, ss.evojs_citation_path) if ss.evojs_citation_path else ""
            _h = value_at(_e0, ss.evojs_homonym_path) if ss.evojs_homonym_path else ""
            st.caption("Example: `" + fill_link_pattern(ss.evojs_link_pattern, {
                "lemma": _c or _f, "form": _f, "citation": _c, "reflex": _c or _f,
                "homonym": _h, "first_letter": _f[:1].lower(), "lang_code": ss.evojs_target_code,
            }) + "`")
    st.markdown("---")
    ss.evojs_inherit_glosses = st.checkbox(
        "Let a reflex lend its gloss to unglossed ancestors",
        value=ss.evojs_inherit_glosses,
        help="When a reflex has a single one-word gloss, and none of the ancestors in its "
             "(unbranching) chain has a gloss, that gloss is given to the ancestors too.")
    nav_buttons("evojs_step", len(STEPS))

# Step 5: Convert
elif step == 5:
    st.markdown("### Convert")
    cfg = {k: ss[k] for k in DEFAULTS if k != "evojs_output"}
    suffix = ss.evojs_file_suffix.strip() or ss.evojs_target_code.strip()

    with st.expander("Configuration summary"):
        st.json(cfg)

    coverage_panel(root, ss.evojs_entry_tag, [
        {"label": "Headword", "path": ss.evojs_lemma_path},
        {"label": "Etymon form", "context": ss.evojs_etymon_path or None,
         "path": ss.evojs_form_spec, "required": False},
        {"label": "Etymon language", "context": ss.evojs_etymon_path or None,
         "path": ss.evojs_lang_spec, "required": False},
        {"label": f"Definition ({ss.evojs_def_lang_val or 'any language'})",
         "context": ss.evojs_sense_path or None, "path": ss.evojs_def_spec,
         "attr": ss.evojs_def_lang_attr, "value": ss.evojs_def_lang_val},
    ], lemma_path=ss.evojs_lemma_path)

    c1, c2 = st.columns([1, 5])
    with c1:
        if st.button("Back"):
            ss.evojs_step -= 1
            st.rerun()
    with c2:
        if st.button("Run conversion", type="primary"):
            with st.spinner("Building the etymological graph..."):
                ss.evojs_output = run_conversion(root, cfg)

    if ss.evojs_output:
        data, stats = ss.evojs_output
        n_children = sum(len(v) for v in data["adjacency_list"].values())
        st.success(
            f"**{stats.get('reflexes', 0):,}** reflexes from "
            f"{stats.get('with etymology', 0):,} entries with an etymology: "
            f"{len(data['adjacency_list']):,} parent nodes, {n_children:,} edges, "
            f"{len(data['senses']):,} glossed nodes, {len(data['links']):,} links, "
            f"{len(data['borrowed']):,} borrowings.")
        skipped = {k: v for k, v in stats.items() if k not in ("reflexes", "with etymology")}
        if skipped:
            st.caption("Entries left out: " + ", ".join(f"{v:,} {k}" for k, v in skipped.items()))

        files = {f"{name}_{suffix}.json": to_json(obj) for name, obj in data.items()}
        cols = st.columns(len(files) + 1)
        for col, (fn, text) in zip(cols, files.items()):
            with col:
                st.download_button(fn, text.encode("utf-8"), file_name=fn,
                                   mime="application/json", use_container_width=True)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for fn, text in files.items():
                zf.writestr(fn, text)
        with cols[-1]:
            st.download_button("All four (.zip)", buf.getvalue(),
                               file_name=f"evosem_{suffix}.zip", mime="application/zip",
                               use_container_width=True)

        tabs = st.tabs(list(files))
        for tab, (fn, text) in zip(tabs, files.items()):
            with tab:
                st.code(text[:5000] + ("\n..." if len(text) > 5000 else ""), language="json")

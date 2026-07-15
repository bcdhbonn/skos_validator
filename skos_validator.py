# Python implementation of the qSKOS Quality Issues: https://github.com/cmader/qSKOS/wiki/Quality-Issues
import os
import re
import threading
import tkinter as tk
import customtkinter as ctk
from tkinterdnd2 import TkinterDnD, DND_FILES
import rdflib
from rdflib.namespace import SKOS, RDF

def validate_skos(file_path):
    g = rdflib.Graph()
    try:
        g.parse(file_path)
    except Exception as e:
        return {"Parse Error": [f"Could not parse file: {str(e)}"]}
        
    results = {
        "Ambiguous Notation References": [],
        "Cyclic Hierarchical Relations": [],
        "Disconnected Concept Clusters": [],
        "Disjoint Labels Violation": [],
        "Empty Labels": [],
        "Hierarchical Redundancy": [],
        "HTTP URI Scheme Violation": [],
        "Incomplete Language Coverage": [],
        "Inconsistent Preferred Labels": [],
        "Missing Labels": [],
        "Mapping Relations Misuse": [],
        "No Common Languages": [],
        "Orphan Concepts": [],
        "Omitted or Invalid Language Tags": [],
        "Overlapping Labels": [],
        "Omitted Top Concepts": [],
        "Relation Clashes": [],
        "Reflexively Related Concepts": [],
        "Solely Transitively Related Concepts": [],
        "Top Concepts Having Broader Concepts": [],
        "Undocumented Concepts": [],
        "Unprintable Characters in Labels": [],
        "Unidirectionally Related Concepts": [],
        "Valueless Associative Relations": []
    }
    
    concepts = set(g.subjects(RDF.type, SKOS.Concept))
    
    # helper to check language tag validity (BCP47 rough regex)
    bcp47_pattern = re.compile(r'^[a-zA-Z]{1,8}(-[a-zA-Z0-9]{1,8})*$')
    
    # Adjacency maps for hierarchical relationships
    adj = {}
    for c in concepts:
        children = list(g.objects(c, SKOS.narrower)) + list(g.subjects(SKOS.broader, c))
        adj[c] = set(children)
        
    # Helper to check if a path exists from start to end in the hierarchical graph
    def has_hierarchical_path(start, end):
        if start == end:
            return True
        queue = [start]
        visited_bfs = {start}
        while queue:
            curr = queue.pop(0)
            if curr == end:
                return True
            for neighbor in adj.get(curr, []):
                if neighbor not in visited_bfs:
                    visited_bfs.add(neighbor)
                    queue.append(neighbor)
        return False
        
    all_concept_labels = {} # concept -> set of (label_str, lang)
    all_langs = set()
    concept_langs = {}
    
    relation_props = [
        SKOS.semanticRelation, SKOS.mappingRelation,
        SKOS.broader, SKOS.narrower, SKOS.related,
        SKOS.broaderTransitive, SKOS.narrowerTransitive,
        SKOS.broadMatch, SKOS.narrowMatch, SKOS.relatedMatch,
        SKOS.exactMatch, SKOS.closeMatch
    ]
    
    # 1. Ambiguous Notation References
    notation_map = {}
    for c in concepts:
        for n in g.objects(c, SKOS.notation):
            notation_map.setdefault(str(n), set()).add(c)
    for notat, con_set in notation_map.items():
        if len(con_set) > 1:
            results["Ambiguous Notation References"].append(
                f"Notation '{notat}' is shared by concepts: {', '.join(str(x) for x in con_set)}"
            )

    # 2. Cyclic Hierarchical Relations (using DFS)
    visited = set()
    rec_stack = set()
    cycles = set()
    
    def dfs(node, path):
        visited.add(node)
        rec_stack.add(node)
        current_path = path + [node]
        for neighbor in adj.get(node, []):
            if neighbor not in visited:
                dfs(neighbor, current_path)
            elif neighbor in rec_stack:
                cycle_nodes = current_path[current_path.index(neighbor):]
                cycle_str = " -> ".join(str(n) for n in cycle_nodes + [neighbor])
                cycles.add(cycle_str)
        rec_stack.remove(node)

    for c in concepts:
        if c not in visited:
            dfs(c, [])
            
    for cycle in cycles:
        results["Cyclic Hierarchical Relations"].append(f"Cycle detected: {cycle}")
        
    # 3. Disconnected Concept Clusters
    non_orphans = set()
    components_adj = {}
    for c in concepts:
        for prop in relation_props:
            for obj in g.objects(c, prop):
                if obj in concepts:
                    non_orphans.add(c)
                    non_orphans.add(obj)
                    components_adj.setdefault(c, set()).add(obj)
                    components_adj.setdefault(obj, set()).add(c)
            for subj in g.subjects(prop, c):
                if subj in concepts:
                    non_orphans.add(c)
                    non_orphans.add(subj)
                    components_adj.setdefault(c, set()).add(subj)
                    components_adj.setdefault(subj, set()).add(c)
                    
    index = 0
    indices = {}
    lowlinks = {}
    stack = []
    on_stack = set()
    wccs = []

    def strongconnect(node):
        nonlocal index
        indices[node] = index
        lowlinks[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)

        for w in components_adj.get(node, []):
            if w not in indices:
                strongconnect(w)
                lowlinks[node] = min(lowlinks[node], lowlinks[w])
            elif w in on_stack:
                lowlinks[node] = min(lowlinks[node], indices[w])

        if lowlinks[node] == indices[node]:
            wcc = set()
            while True:
                w = stack.pop()
                on_stack.remove(w)
                wcc.add(w)
                if w == node:
                    break
            wccs.append(wcc)

    # To avoid RecursionError for deep graphs in Python
    import sys
    sys.setrecursionlimit(max(sys.getrecursionlimit(), len(non_orphans) + 100))

    for v in non_orphans:
        if v not in indices:
            strongconnect(v)
            
    if len(wccs) > 1:
        for i, comp in enumerate(wccs):
            results["Disconnected Concept Clusters"].append(
                f"Cluster {i+1} ({len(comp)} concepts) is disconnected from the rest of the vocabulary. Sample concepts: {', '.join(str(x) for x in list(comp)[:3])}..."
            )

    # Core concept-by-concept validation loops
    for c in concepts:
        pref_labels = list(g.objects(c, SKOS.prefLabel))
        alt_labels = list(g.objects(c, SKOS.altLabel))
        hidden_labels = list(g.objects(c, SKOS.hiddenLabel))
        
        # 4. Disjoint Labels Violation
        pref_lang_strs = set((str(l), getattr(l, 'language', None)) for l in pref_labels)
        alt_lang_strs = set((str(l), getattr(l, 'language', None)) for l in alt_labels)
        hidden_lang_strs = set((str(l), getattr(l, 'language', None)) for l in hidden_labels)
        
        overlap1 = pref_lang_strs.intersection(alt_lang_strs)
        overlap2 = pref_lang_strs.intersection(hidden_lang_strs)
        overlap3 = alt_lang_strs.intersection(hidden_lang_strs)
        
        def format_overlap(overlaps):
            return ", ".join(f"'{text}'@{lang}" if lang else f"'{text}'" for text, lang in overlaps)
        
        if overlap1:
            results["Disjoint Labels Violation"].append(f"Concept {c} has overlapping literals in prefLabel and altLabel: {format_overlap(overlap1)}")
        if overlap2:
            results["Disjoint Labels Violation"].append(f"Concept {c} has overlapping literals in prefLabel and hiddenLabel: {format_overlap(overlap2)}")
        if overlap3:
            results["Disjoint Labels Violation"].append(f"Concept {c} has overlapping literals in altLabel and hiddenLabel: {format_overlap(overlap3)}")
            
        # 5. Empty Labels & 14. Omitted or Invalid Language Tags & 22. Unprintable Characters in Labels
        for l in pref_labels + alt_labels + hidden_labels:
            s_val = str(l)
            if s_val.strip() == "":
                results["Empty Labels"].append(f"Concept {c} has an empty label")
                
            lang = getattr(l, 'language', None)
            if not lang:
                results["Omitted or Invalid Language Tags"].append(f"Concept {c} has a label without a language tag: '{l}'")
            elif not bcp47_pattern.match(lang):
                results["Omitted or Invalid Language Tags"].append(f"Concept {c} has a label with an invalid language tag '{lang}': '{l}'")
                
            unprintable = [repr(char) for char in s_val if not char.isprintable() and char not in "\n\r\t"]
            if unprintable:
                results["Unprintable Characters in Labels"].append(
                    f"Concept {c} has label with unprintable character(s) {', '.join(unprintable)} in '{s_val}'"
                )
                
        # 8. Incomplete Language Coverage (gathering language usage)
        langs = set()
        for l in pref_labels:
            lang = getattr(l, 'language', None)
            if lang:
                langs.add(lang)
                all_langs.add(lang)
        concept_langs[c] = langs
        
        # 9. Inconsistent Preferred Labels
        lang_map = {}
        for l in pref_labels:
            lang = getattr(l, 'language', None)
            if lang in lang_map:
                lang_map[lang].append(l)
            else:
                lang_map[lang] = [l]
        
        for lang, labels in lang_map.items():
            if len(labels) > 1:
                results["Inconsistent Preferred Labels"].append(f"Concept {c} has multiple prefLabels for language '{lang}': {', '.join(str(x) for x in labels)}")

        # 10. Missing Labels
        if not pref_labels and not alt_labels and not hidden_labels:
            results["Missing Labels"].append(f"Concept {c} has no labels (prefLabel, altLabel, hiddenLabel)")
            
        # 13. Orphan Concepts
        has_rel = False
        for prop in relation_props:
            if (c, prop, None) in g or (None, prop, c) in g:
                has_rel = True
                break
        if not has_rel:
            results["Orphan Concepts"].append(f"Concept {c} is an orphan (no semantic relations)")

        # 15. Register for Overlapping Labels
        for prop in [SKOS.prefLabel, SKOS.altLabel, SKOS.hiddenLabel]:
            for l in g.objects(c, prop):
                lang = getattr(l, 'language', None)
                all_concept_labels.setdefault(c, set()).add((str(l), lang))
            
        # 20. Top Concepts Having Broader Concepts
        is_top = (c, SKOS.topConceptOf, None) in g or (None, SKOS.hasTopConcept, c) in g
        if is_top:
            broader = list(g.objects(c, SKOS.broader)) + list(g.subjects(SKOS.narrower, c))
            if broader:
                results["Top Concepts Having Broader Concepts"].append(
                    f"Top concept {c} has broader concepts: {', '.join(str(x) for x in broader)}"
                )

        # 21. Undocumented Concepts
        note_props = [SKOS.note, SKOS.changeNote, SKOS.definition, SKOS.editorialNote, SKOS.example, SKOS.historyNote, SKOS.scopeNote]
        has_doc = False
        for prop in note_props:
            if (c, prop, None) in g:
                has_doc = True
                break
        if not has_doc:
            results["Undocumented Concepts"].append(f"Concept {c} lacks documentation (skos:note, skos:definition, etc.)")

    # 6. Hierarchical Redundancy
    direct_edges = set()
    for c in concepts:
        for parent in list(g.objects(c, SKOS.broader)) + list(g.subjects(SKOS.narrower, c)):
            if parent in concepts:
                direct_edges.add((c, parent))
                
    for child, parent in direct_edges:
        queue = [[parent]]
        found_alt = False
        visited_bfs = {parent}
        while queue:
            path = queue.pop(0)
            curr = path[-1]
            if curr == child:
                if len(path) > 2:
                    found_alt = True
                    break
                continue
            for neighbor in adj.get(curr, []):
                if curr == parent and neighbor == child:
                    continue
                if neighbor not in visited_bfs:
                    visited_bfs.add(neighbor)
                    queue.append(path + [neighbor])
        if found_alt:
            results["Hierarchical Redundancy"].append(
                f"Redundant hierarchical relation: {child} -> {parent} (alternative path exists)"
            )

    # 7. HTTP URI Scheme Violation
    for c in concepts:
        if isinstance(c, rdflib.URIRef):
            uri_str = str(c)
            if not (uri_str.startswith("http://") or uri_str.startswith("https://")):
                results["HTTP URI Scheme Violation"].append(f"Concept URI does not use HTTP(S) scheme: {c}")

    # 8. Incomplete Language Coverage
    for c, langs in concept_langs.items():
        missing = all_langs - langs
        if missing:
            results["Incomplete Language Coverage"].append(
                f"Concept {c} is missing prefLabel for language(s): {', '.join(missing)}"
            )

    # 11. Mapping Relations Misuse
    mapping_props = [SKOS.broadMatch, SKOS.narrowMatch, SKOS.relatedMatch, SKOS.exactMatch, SKOS.closeMatch]
    for c in concepts:
        schemes_c = set(g.objects(c, SKOS.inScheme)) | set(g.objects(c, SKOS.topConceptOf))
        for prop in mapping_props:
            for obj in g.objects(c, prop):
                if obj in concepts:
                    schemes_obj = set(g.objects(obj, SKOS.inScheme)) | set(g.objects(obj, SKOS.topConceptOf))
                    common_schemes = schemes_c.intersection(schemes_obj)
                    if common_schemes:
                        results["Mapping Relations Misuse"].append(
                            f"Concept {c} uses {prop.split('/')[-1]} to map to {obj} in the same scheme: {', '.join(str(s) for s in common_schemes)}"
                        )

    # 12. No Common Languages
    if concepts:
        common_langs = None
        for c, langs in concept_langs.items():
            if common_langs is None:
                common_langs = langs
            else:
                common_langs = common_langs.intersection(langs)
        if common_langs is not None and len(common_langs) == 0:
            results["No Common Languages"].append("There is no common language tag shared by all concepts in the vocabulary.")

    # 15. Overlapping Labels
    concept_list = list(concepts)
    for i in range(len(concept_list)):
        c1 = concept_list[i]
        labels1 = all_concept_labels.get(c1, set())
        for j in range(i + 1, len(concept_list)):
            c2 = concept_list[j]
            labels2 = all_concept_labels.get(c2, set())
            overlaps = labels1.intersection(labels2)
            for l in overlaps:
                lang_str = f"@{l[1]}" if l[1] else ""
                results["Overlapping Labels"].append(
                    f"Concepts {c1} and {c2} share the label '{l[0]}'{lang_str}"
                )

    # 16. Omitted Top Concepts
    schemes = set(g.subjects(RDF.type, SKOS.ConceptScheme))
    for s in schemes:
        has_top = list(g.objects(s, SKOS.hasTopConcept))
        top_of = list(g.subjects(SKOS.topConceptOf, s))
        if not has_top and not top_of:
            results["Omitted Top Concepts"].append(f"ConceptScheme {s} has no top concepts defined")

    # 17. Relation Clashes
    for c in concepts:
        related_objs = set(g.objects(c, SKOS.related)) | set(g.subjects(SKOS.related, c))
        broader_objs = set(g.objects(c, SKOS.broader)) | set(g.subjects(SKOS.narrower, c))
        narrower_objs = set(g.objects(c, SKOS.narrower)) | set(g.subjects(SKOS.broader, c))
        exact_objs = set(g.objects(c, SKOS.exactMatch)) | set(g.subjects(SKOS.exactMatch, c))
        
        clashes_hier = related_objs.intersection(broader_objs | narrower_objs)
        for clash in clashes_hier:
            if clash in concepts:
                results["Relation Clashes"].append(
                    f"Concept {c} and {clash} are connected by both skos:related and hierarchical relations"
                )
        clashes_exact = related_objs.intersection(exact_objs)
        for clash in clashes_exact:
            if clash in concepts:
                results["Relation Clashes"].append(
                    f"Concept {c} and {clash} are connected by both skos:related and skos:exactMatch"
                )

    # 18. Reflexively Related Concepts
    reflexive_props = [
        SKOS.broader, SKOS.narrower, SKOS.related,
        SKOS.broadMatch, SKOS.narrowMatch, SKOS.relatedMatch,
        SKOS.exactMatch, SKOS.closeMatch
    ]
    for c in concepts:
        for prop in reflexive_props:
            if (c, prop, c) in g:
                results["Reflexively Related Concepts"].append(
                    f"Concept {c} is reflexively related to itself via {prop.split('/')[-1]}"
                )

    # 19. Solely Transitively Related Concepts
    for s, o in g.subject_objects(SKOS.broaderTransitive):
        if s in concepts and o in concepts:
            if not has_hierarchical_path(s, o):
                results["Solely Transitively Related Concepts"].append(
                    f"Concept {s} is solely transitively related to {o} via broaderTransitive (no corresponding broader/narrower path)"
                )
    for s, o in g.subject_objects(SKOS.narrowerTransitive):
        if s in concepts and o in concepts:
            if not has_hierarchical_path(o, s):
                results["Solely Transitively Related Concepts"].append(
                    f"Concept {s} is solely transitively related to {o} via narrowerTransitive (no corresponding broader/narrower path)"
                )

    # 23. Unidirectionally Related Concepts
    symmetric_props = [SKOS.related, SKOS.exactMatch, SKOS.closeMatch]
    for prop in symmetric_props:
        for s, o in g.subject_objects(prop):
            if s in concepts and o in concepts:
                if (o, prop, s) not in g:
                    results["Unidirectionally Related Concepts"].append(
                        f"Relation {prop.split('/')[-1]} from {s} to {o} is unidirectional (missing reverse relation)"
                    )
                    
    inverse_pairs = [
        (SKOS.broader, SKOS.narrower),
        (SKOS.narrower, SKOS.broader),
        (SKOS.broadMatch, SKOS.narrowMatch),
        (SKOS.narrowMatch, SKOS.broadMatch)
    ]
    for prop1, prop2 in inverse_pairs:
        for s, o in g.subject_objects(prop1):
            if s in concepts and o in concepts:
                if (o, prop2, s) not in g:
                    results["Unidirectionally Related Concepts"].append(
                        f"Relation {prop1.split('/')[-1]} from {s} to {o} is unidirectional (missing reverse {prop2.split('/')[-1]} relation)"
                    )

    # 24. Valueless Associative Relations
    reported_pairs = set()
    for c1, c2 in g.subject_objects(SKOS.related):
        if c1 in concepts and c2 in concepts and c1 != c2:
            pair_key = frozenset([c1, c2])
            if pair_key in reported_pairs:
                continue
                
            parents1 = set(g.objects(c1, SKOS.broader)).union(g.subjects(SKOS.narrower, c1))
            parents2 = set(g.objects(c2, SKOS.broader)).union(g.subjects(SKOS.narrower, c2))
            
            children1 = set(g.objects(c1, SKOS.narrower)).union(g.subjects(SKOS.broader, c1))
            children2 = set(g.objects(c2, SKOS.narrower)).union(g.subjects(SKOS.broader, c2))
            
            if parents1.intersection(parents2) or children1.intersection(children2):
                results["Valueless Associative Relations"].append(
                    f"Sibling concept pair ({c1}, {c2}) is connected by an associative relation (skos:related)"
                )
                reported_pairs.add(pair_key)
                
    # Sort results
    sorted_results = {k: sorted(v) for k, v in results.items()}
    return sorted_results

class App(ctk.CTk, TkinterDnD.DnDWrapper):
    def __init__(self):
        super().__init__()
        self.TkdndVersion = TkinterDnD._require(self)
        self.title("SKOS Validator")
        self.geometry("900x700")
        
        # Configure grid
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        
        # Header
        self.header_label = ctk.CTkLabel(self, text="SKOS Validator", font=ctk.CTkFont(size=28, weight="bold"))
        self.header_label.grid(row=0, column=0, padx=20, pady=(20, 10))
        
        # Drag & Drop Zone
        self.drop_frame = ctk.CTkFrame(self, height=120, corner_radius=15, border_width=2, border_color="#555555")
        self.drop_frame.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self.drop_frame.grid_propagate(False)
        self.drop_frame.grid_columnconfigure(0, weight=1)
        self.drop_frame.grid_rowconfigure(0, weight=1)
        
        self.drop_label = ctk.CTkLabel(self.drop_frame, text="Drag & Drop an RDF file here\n(.rdf, .ttl, .nt, .n3, .trig, .trix)", font=ctk.CTkFont(size=16))
        self.drop_label.grid(row=0, column=0)
        
        # Register Drop Target
        self.drop_frame.drop_target_register(DND_FILES)
        self.drop_frame.dnd_bind('<<Drop>>', self.on_drop)
        self.drop_label.drop_target_register(DND_FILES)
        self.drop_label.dnd_bind('<<Drop>>', self.on_drop)
        
        # Report Title
        self.report_title_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=20, weight="bold"))
        self.report_title_label.grid(row=2, column=0, padx=20, pady=(10, 0), sticky="w")
        
        # Results Scrollable Frame
        self.results_frame = ctk.CTkScrollableFrame(self)
        self.results_frame.grid(row=3, column=0, padx=20, pady=(10, 20), sticky="nsew")

    def on_drop(self, event):
        file_path = event.data
        if file_path.startswith('{') and file_path.endswith('}'):
            file_path = file_path[1:-1]
            
        valid_exts = ('.rdf', '.ttl', '.nt', '.n3', '.trig', '.trix')
        if not file_path.lower().endswith(valid_exts):
            self.show_error(f"Please drop a valid RDF file: {', '.join(valid_exts)}")
            return
            
        self.drop_label.configure(text=f"Validating {os.path.basename(file_path)}...")
        self.update()
        
        # Run validation in a separate thread so UI doesn't freeze for large files
        threading.Thread(target=self.run_validation, args=(file_path,), daemon=True).start()

    def run_validation(self, file_path):
        results = validate_skos(file_path)
        self.after(0, lambda: self.report_title_label.configure(text=f"Validation report for {os.path.basename(file_path)}"))
        self.after(0, self.display_results, results)
        self.after(0, lambda: self.drop_label.configure(text="Drag & Drop an RDF file here\n(.rdf, .ttl, .nt, .n3, .trig, .trix)"))
        
    def show_error(self, message):
        for widget in self.results_frame.winfo_children():
            widget.destroy()
        lbl = ctk.CTkLabel(self.results_frame, text=message, text_color="#FF4C4C", font=ctk.CTkFont(size=14, weight="bold"))
        lbl.pack(anchor="w", padx=10, pady=10)
        
    def display_results(self, results):
        for widget in self.results_frame.winfo_children():
            widget.destroy()
            
        if "Parse Error" in results:
            self.show_error(results["Parse Error"][0])
            return
            
        descriptions = {
            "Ambiguous Notation References": "Notation codes shared by more than one concept.",
            "Cyclic Hierarchical Relations": "Cycles in the broader/narrower graph.",
            "Disconnected Concept Clusters": "Groups of concepts connected to each other but entirely disconnected from the parent scheme.",
            "Disjoint Labels Violation": "Overlapping literals across prefLabel, altLabel, and hiddenLabel for a single concept.",
            "Empty Labels": "Labels with empty strings.",
            "Hierarchical Redundancy": "Redundant hierarchical relations (shortcut paths).",
            "HTTP URI Scheme Violation": "Concept URIs that do not start with HTTP(S) scheme.",
            "Incomplete Language Coverage": "Concepts missing preferred labels for languages present elsewhere in the vocabulary.",
            "Inconsistent Preferred Labels": "Multiple prefLabels in the same language.",
            "Missing Labels": "Concepts having no labels whatsoever.",
            "Mapping Relations Misuse": "Mapping properties used to link concepts within the same scheme.",
            "No Common Languages": "Vocabulary has no language in common across all concepts.",
            "Orphan Concepts": "Concepts that don't have associated resources using (subproperties of) skos:semanticRelation.",
            "Omitted or Invalid Language Tags": "Missing or malformed BCP47 language tags.",
            "Overlapping Labels": "Same prefLabel or altLabel literal shared by different concepts.",
            "Omitted Top Concepts": "Concept schemes missing root/top concepts.",
            "Relation Clashes": "Disjoint relation overlaps between concepts (e.g. related and broader/narrower).",
            "Reflexively Related Concepts": "Self-relations (e.g. concept related to itself).",
            "Solely Transitively Related Concepts": "Transitively asserted relations without corresponding path elements.",
            "Top Concepts Having Broader Concepts": "Top concepts that declare parent/broader concepts.",
            "Undocumented Concepts": "Concepts lacking documentation (skos:note, skos:definition, etc.).",
            "Unprintable Characters in Labels": "Finds concepts having labels that contain unprintable characters.",
            "Unidirectionally Related Concepts": "Concepts not including reciprocal relations.",
            "Valueless Associative Relations": "Finds sibling concept pairs that are also connected by an associative relation."
        }
            
        for category, items in results.items():
            color = "#00CC66" if not items else "#FF4C4C"
            status = "OK" if not items else f"{len(items)} Issue(s)"
            
            cat_frame = ctk.CTkFrame(self.results_frame, fg_color="transparent")
            cat_frame.pack(fill="x", pady=10)
            
            header = ctk.CTkLabel(cat_frame, text=f"{category}: {status}", text_color=color, font=ctk.CTkFont(size=18, weight="bold"))
            header.pack(anchor="w")
            
            desc_text = descriptions.get(category, "")
            if desc_text:
                desc_label = ctk.CTkLabel(cat_frame, text=desc_text, font=ctk.CTkFont(size=13, slant="italic"), text_color="#A0A0A0")
                desc_label.pack(anchor="w", padx=5, pady=(2, 5))
            
            if items:
                # Add text box for issues if there are any
                textbox = ctk.CTkTextbox(cat_frame, height=150, wrap="word", font=ctk.CTkFont(size=13))
                textbox.pack(fill="x", pady=(5, 10))
                textbox.insert("0.0", "\n".join(items))
                textbox.configure(state="disabled")

if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    app = App()
    app.mainloop()

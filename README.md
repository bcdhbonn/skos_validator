# SKOS Validator

A desktop GUI application built in Python for validating SKOS (Simple Knowledge Organization System) vocabularies. The application detects and reports on 24 distinct quality issues—based on the [qSKOS Quality Issues](https://github.com/cmader/qSKOS/wiki/Quality-Issues)—by analyzing the structure, relationships, and labels of the vocabulary.

## Features

- **Drag-and-Drop Interface:** Easily validate files by dropping them into the application window.
- **Multiple Formats Supported:** Handles `.rdf`, `.ttl`, `.nt`, `.n3`, `.trig`, and `.trix` files using `rdflib`.
- **Comprehensive Validation:** Performs 24 distinct checks for common SKOS quality issues, including hierarchical redundancies, disjoint label violations, and mapping relation misuse.
- **Detailed Reporting:** Get clear, actionable feedback when validation fails, identifying precisely which concepts or labels are causing problems.
- **Standalone Executable:** Can be compiled to a standalone executable via PyInstaller for easy distribution.

## Validations Performed

The validator checks for the following 24 conditions:

1. Ambiguous Notation References
2. Cyclic Hierarchical Relations
3. Disconnected Concept Clusters
4. Disjoint Labels Violation
5. Empty Labels
6. Hierarchical Redundancy
7. HTTP URI Scheme Violation
8. Incomplete Language Coverage
9. Inconsistent Preferred Labels
10. Missing Labels
11. Mapping Relations Misuse
12. No Common Languages
13. Orphan Concepts
14. Omitted or Invalid Language Tags
15. Overlapping Labels
16. Omitted Top Concepts
17. Relation Clashes
18. Reflexively Related Concepts
19. Solely Transitively Related Concepts
20. Top Concepts Having Broader Concepts
21. Undocumented Concepts
22. Unprintable Characters in Labels
23. Unidirectionally Related Concepts
24. Valueless Associative Relations

## Requirements

- Python 3.6 or higher
- The dependencies listed in `requirements.txt`:
  - `customtkinter` (for the modern GUI)
  - `tkinterdnd2` (for the drag-and-drop capabilities)
  - `rdflib` (for parsing and querying RDF graphs)

## Installation

1. Clone or download the repository.
2. Install the required dependencies using pip:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

### Running the Python Script
You can launch the validator directly via Python:
```bash
python skos_validator.py
```

### Building the Executable
To create a standalone `.exe` (on Windows), you can use [PyInstaller](https://pyinstaller.org/):

```bash
pip install pyinstaller
pyinstaller --noconfirm --onefile --windowed --collect-all customtkinter --collect-all tkinterdnd2 skos_validator.py
```

The resulting executable will be available in the `dist` folder.

import os
import xml.etree.ElementTree as ET

BASE_DIR = "force-app/main/default/objects"
OUTPUT_FILE = "data-model.md"

# Salesforce metadata namespace
NS = {"sf": "http://soap.sforce.com/2006/04/metadata"}


def get_text(root, tag):
    el = root.find(f".//sf:{tag}", NS)
    return el.text if el is not None else None


def is_deprecated(label):
    if not label:
        return False
    return "(deprecated)" in label.lower()


def detect_type_and_length(root):
    """
    Returns:
      display_type (str)
      length_or_none (str | None)
    """
    base_type = get_text(root, "type") or "Text"

    # 🔥 Formula detection
    if get_text(root, "formula") is not None:
        return f"Formula({base_type})", None

    # Checkbox → no length
    if base_type == "Checkbox":
        return "Checkbox", None

    # Text types
    if base_type in ["Text", "LongTextArea", "Html"]:
        return base_type, get_text(root, "length")

    # Number / Currency / Percent → precision only
    if base_type in ["Number", "Currency", "Percent"]:
        return base_type, get_text(root, "precision")

    # Date / DateTime / others
    return base_type, None


def parse_object(object_dir):
    object_name = os.path.basename(object_dir)
    fields_dir = os.path.join(object_dir, "fields")
    object_meta = os.path.join(object_dir, f"{object_name}.object-meta.xml")

    # Read object label (if available)
    object_label = None
    if os.path.isfile(object_meta):
        tree = ET.parse(object_meta)
        root = tree.getroot()
        object_label = get_text(root, "label")

        # ❌ Skip deprecated object
        if is_deprecated(object_label):
            return None

    if not os.path.isdir(fields_dir):
        return None

    fields = []
    relationships = []

    for field_file in sorted(os.listdir(fields_dir)):
        if not field_file.endswith(".field-meta.xml"):
            continue

        tree = ET.parse(os.path.join(fields_dir, field_file))
        root = tree.getroot()

        api_name = field_file.replace(".field-meta.xml", "")
        label = get_text(root, "label") or api_name

        # ❌ Skip deprecated field
        if is_deprecated(label):
            continue

        reference_to = get_text(root, "referenceTo")
        field_type = get_text(root, "type")

        # Relationship field
        if reference_to:
            rel_kind = "MasterDetail" if field_type == "MasterDetail" else "Lookup"
            relationships.append({
                "from": object_name,
                "to": reference_to,
                "kind": rel_kind
            })
        else:
            display_type, length = detect_type_and_length(root)
            fields.append((label, api_name, display_type, length))

    # Skip objects that end up with nothing useful
    if not fields and not relationships:
        return None

    return {
        "name": object_name,
        "fields": fields,
        "relationships": relationships
    }


# -------- Main --------

objects = {}
all_relationships = []

for obj in sorted(os.listdir(BASE_DIR)):
    obj_dir = os.path.join(BASE_DIR, obj)
    if not os.path.isdir(obj_dir):
        continue

    parsed = parse_object(obj_dir)
    if not parsed:
        continue

    # Include:
    # - all custom objects
    # - standard objects only if they have custom fields/relationships
    if "__c" in obj or parsed["fields"] or parsed["relationships"]:
        objects[obj] = parsed
        all_relationships.extend(parsed["relationships"])


with open(OUTPUT_FILE, "w") as f:
    f.write("```mermaid\n")
    f.write("erDiagram\n")

    for obj in objects.values():
        # Bold object name (mermaid.ai compatible)
        f.write(f"    **{obj['name']}** {{\n")

        # Header row
        f.write("        **Field_Type** **API_Name** \"**Label**\"\n")

        for label, api, ftype, length in obj["fields"]:
            if length:
                type_with_len = f"{ftype}({length})"
            else:
                type_with_len = ftype

            f.write(f"        {type_with_len} {api} \"{label}\"\n")

        f.write("    }\n\n")

    # Relationships
    for rel in all_relationships:
        symbol = "||--o{" if rel["kind"] == "Lookup" else "||--||"
        f.write(f"    {rel['to']} {symbol} {rel['from']} : {rel['kind']}\n")

    f.write("```\n")

print(f"Mermaid ER diagram generated: {OUTPUT_FILE}")

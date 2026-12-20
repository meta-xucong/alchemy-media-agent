"""V3 public wire contract. Also shipped in the dependency-free MCP archive."""

# Accepted upload spelling -> canonical internal role value. Omission leaves
# the choice to V3. Never coerce an invalid explicit role to a different one.
UPLOAD_ROLES = {
    "subject_reference": "product_reference",
    "product_reference": "product_reference",
    "style_reference": "style_reference",
    "style_material_reference": "style_reference",
    "logo_reference": "logo_reference",
    "face_reference": "face_reference",
    "portrait_identity": "face_reference",
    "identity_reference": "face_reference",
    "character_reference": "face_reference",
    "body_proportion_reference": "body_proportion_reference",
    "full_body_reference": "body_proportion_reference",
    "body_reference": "body_proportion_reference",
    "body_full_reference": "body_proportion_reference",
    "nonhuman_identity_reference": "nonhuman_identity_reference",
    "nonhuman_subject_identity": "nonhuman_identity_reference",
    "background_reference": "background_reference",
    "composition_reference": "composition_reference",
    "color_reference": "color_reference",
    "negative_reference": "negative_reference",
    "unknown_reference": "unknown_reference",
}

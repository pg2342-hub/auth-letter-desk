"""Fixed facts the desk relies on. Payers, people and IDs are invented; the CPT codes and the 15-minute unit are real."""

# ABA codes (CPT, AMA): 97151 assessment, 97152 supporting assessment, 97153 direct treatment by protocol (RBT),
# 97154 group treatment, 97155 protocol modification (BCBA), 97156 family guidance, 97157 multi-family group,
# 97158 group protocol modification. Every one of them is billed in 15-minute units.
ABA_CODES = {
    "97151": "Behavior identification assessment",
    "97152": "Behavior identification supporting assessment",
    "97153": "Adaptive behavior treatment by protocol",
    "97154": "Group adaptive behavior treatment by protocol",
    "97155": "Adaptive behavior treatment with protocol modification",
    "97156": "Family adaptive behavior treatment guidance",
    "97157": "Multiple-family group adaptive behavior treatment guidance",
    "97158": "Group adaptive behavior treatment with protocol modification",
}
UNITS_PER_HOUR = 4
PER = ["period", "week", "month"]
KINDS = ["approval", "partial", "denial", "pended", "extension"]

# How many days before an authorization ends each payer wants the reauthorization request.
# These are assumptions for the demo, the kind of rule an implementation captures per payer and per contract.
PAYERS = {
    "Harbor Point Health Plan": {"short": "HPHP", "reauth_lead_days": 21},
    "Lantern Family Health": {"short": "LFH", "reauth_lead_days": 30},
    "Keystone Mutual Benefits": {"short": "KMB", "reauth_lead_days": 14},
    "Sentinel Behavioral Health": {"short": "SBH", "reauth_lead_days": 21},
    "Riverbend Care Alliance": {"short": "RCA", "reauth_lead_days": 30},
    "Union Trades Health Fund": {"short": "UTHF", "reauth_lead_days": 14},
}

AS_OF = "2026-12-14"  # the day the desk's calendar is drawn for

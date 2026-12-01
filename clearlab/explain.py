"""Short plain-English explanations for results outside the range or hard to read.

These texts describe what a test measures and which direction the result goes.
They never name a condition, suggest a cause as fact, or give treatment advice:
interpretation is left to the person's clinician.
"""

from __future__ import annotations

from clearlab.analytes import ANALYTES

LOW, HIGH, OK, CHECK = "low", "high", "ok", "check"

CLOSING = "A single result is only one piece of the picture; your doctor can tell you what it means for you."

# what: what the test measures. low/high: what a result in that direction means, descriptively.
TEXTS: dict[str, dict[str, str]] = {
    "hemoglobin": {
        "what": "Hemoglobin is the protein in red blood cells that carries oxygen.",
        "low": "Your result is below the reference range, meaning your blood is carrying less hemoglobin than usual.",
        "high": "Your result is above the reference range, meaning your blood has more hemoglobin than usual.",
    },
    "hematocrit": {
        "what": "Hematocrit is the share of your blood volume made up of red blood cells.",
        "low": "Your result is below the reference range: red cells make up a smaller share of your blood than usual.",
        "high": "Your result is above the reference range: red cells make up a larger share of your blood than usual.",
    },
    "rbc": {
        "what": "This counts the red blood cells, which carry oxygen around the body.",
        "low": "Your count is below the reference range.",
        "high": "Your count is above the reference range.",
    },
    "wbc": {
        "what": "This counts the white blood cells, which are part of the immune system.",
        "low": "Your count is below the reference range.",
        "high": "Your count is above the reference range. This count can change from day to day.",
    },
    "platelets": {
        "what": "Platelets are small blood cells that help blood clot.",
        "low": "Your count is below the reference range.",
        "high": "Your count is above the reference range.",
    },
    "mcv": {
        "what": "MCV is the average size of your red blood cells.",
        "low": "Your result is below the reference range: your red cells are smaller than average.",
        "high": "Your result is above the reference range: your red cells are larger than average.",
    },
    "ferritin": {
        "what": "Ferritin reflects how much iron your body has stored.",
        "low": "Your result is below the reference range, meaning your iron stores are smaller than usual.",
        "high": "Your result is above the reference range. Ferritin can rise for several different reasons, not only iron.",
    },
    "iron": {
        "what": "Serum iron is the amount of iron circulating in your blood at the time of the test.",
        "low": "Your result is below the reference range. Serum iron can vary during the day.",
        "high": "Your result is above the reference range. Serum iron can vary during the day.",
    },
    "glucose": {
        "what": "Fasting glucose is the amount of sugar in your blood after not eating for several hours.",
        "low": "Your result is below the reference range: there was less sugar in your blood than usual at the time of the test.",
        "high": "Your result is above the reference range: there was more sugar in your blood than usual at the time of the test. "
                "It matters whether you had truly fasted beforehand.",
    },
    "hba1c": {
        "what": "HbA1c reflects your average blood sugar over roughly the past two to three months.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range, meaning your average blood sugar has been higher than usual.",
    },
    "total_cholesterol": {
        "what": "Total cholesterol is the overall amount of cholesterol, a type of fat, in your blood.",
        "low": "Your result is below the usual range.",
        "high": "Your result is above the desirable level.",
    },
    "ldl": {
        "what": "LDL cholesterol is often called \"bad\" cholesterol because high levels can build up in blood vessels.",
        "low": "Your result is below the usual range.",
        "high": "Your result is above the target level.",
    },
    "hdl": {
        "what": "HDL cholesterol is often called \"good\" cholesterol because it helps carry cholesterol away from blood vessels.",
        "low": "Your result is below the recommended level.",
        "high": "Your result is above the usual range.",
    },
    "triglycerides": {
        "what": "Triglycerides are a type of fat in your blood.",
        "low": "Your result is below the usual range.",
        "high": "Your result is above the normal level. Triglycerides are affected by what you ate before the test.",
    },
    "creatinine": {
        "what": "Creatinine is a waste product from muscles that the kidneys filter out of the blood.",
        "low": "Your result is below the reference range. Creatinine partly depends on muscle mass.",
        "high": "Your result is above the reference range, meaning there was more creatinine in your blood than usual.",
    },
    "bun": {
        "what": "Blood urea nitrogen (BUN) measures a waste product that the kidneys filter out of the blood.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range. BUN can be affected by recent fluid and protein intake.",
    },
    "urea": {
        "what": "Urea is a waste product that the kidneys filter out of the blood.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range. Urea can be affected by recent fluid and protein intake.",
    },
    "alt": {
        "what": "ALT is an enzyme found mostly in the liver.",
        "low": "Your result is below the reference range. Low ALT values are not usually flagged as a concern on their own.",
        "high": "Your result is above the reference range, meaning more of this enzyme was found in your blood than usual.",
    },
    "ast": {
        "what": "AST is an enzyme found in the liver, muscles and other tissues.",
        "low": "Your result is below the reference range. Low AST values are not usually flagged as a concern on their own.",
        "high": "Your result is above the reference range, meaning more of this enzyme was found in your blood than usual. "
                "Recent hard exercise can raise it.",
    },
    "ggt": {
        "what": "GGT is an enzyme found mainly in the liver and bile ducts.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range, meaning more of this enzyme was found in your blood than usual.",
    },
    "bilirubin": {
        "what": "Bilirubin is a yellow substance made when old red blood cells are broken down; the liver clears it.",
        "low": "Your result is below the reference range. Low bilirubin is not usually flagged as a concern on its own.",
        "high": "Your result is above the reference range, meaning there was more bilirubin in your blood than usual.",
    },
    "tsh": {
        "what": "TSH is a hormone from the pituitary gland that tells the thyroid how much hormone to make.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range.",
    },
    "ft4": {
        "what": "Free T4 is the main hormone made by the thyroid gland, measured in its active, unbound form.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range.",
    },
    # --- v2.1 ---
    "sodium": {
        "what": "Sodium is a salt in the blood that helps control the balance of water in the body.",
        "low": "Your result is below the reference range, meaning there was less sodium in your blood than usual.",
        "high": "Your result is above the reference range, meaning there was more sodium in your blood than usual. "
                "It can change with how much fluid the body holds.",
    },
    "potassium": {
        "what": "Potassium is a salt in the blood that nerves and muscles, including the heart, need to work.",
        "low": "Your result is below the reference range, meaning there was less potassium in your blood than usual.",
        "high": "Your result is above the reference range. Potassium can read falsely high if the blood sample "
                "was handled roughly or waited a long time before testing.",
    },
    "chloride": {
        "what": "Chloride is a salt in the blood that works together with sodium to balance body fluids.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range.",
    },
    "calcium": {
        "what": "Calcium in the blood is needed for bones, muscles and nerves. This is total calcium.",
        "low": "Your result is below the reference range. Total calcium partly depends on the protein albumin "
               "in your blood, so it is often read together with other results.",
        "high": "Your result is above the reference range, meaning there was more calcium in your blood than usual.",
    },
    "magnesium": {
        "what": "Magnesium is a mineral the body needs for muscles, nerves and energy.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range.",
    },
    "vitamin_d": {
        "what": "This test (25-OH vitamin D) shows how much vitamin D your body has available. "
                "Cut-offs differ between guidelines; ClearLab uses 30 to 60 ng/mL (ABIM).",
        "low": "Your result is below this range. Vitamin D levels are often lower in winter and with little sunlight.",
        "high": "Your result is above this range.",
    },
    "vitamin_b12": {
        "what": "Vitamin B12 is needed to make red blood cells and to keep nerves healthy.",
        "low": "Your result is below the reference range, meaning there was less vitamin B12 in your blood than usual.",
        "high": "Your result is above the reference range.",
    },
    "folate": {
        "what": "Folate is a B vitamin needed to make new cells, including red blood cells.",
        "low": "Your result is below the reference range. Serum folate mostly reflects the folate in recent meals.",
        "high": "Your result is above the reference range. Serum folate reflects recent intake, "
                "including fortified foods.",
    },
    "crp": {
        "what": "C-reactive protein (CRP) is a protein the liver releases when there is inflammation in the body.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above the reference range. CRP can rise for many reasons and often goes back "
                "down within days.",
    },
    "hs_crp": {
        "what": "High-sensitivity CRP (hs-CRP) measures low levels of C-reactive protein, a sign of inflammation. "
                "Labs often group results as below 1.0, 1.0 to 3.0, and above 3.0 mg/L.",
        "low": "Your result is below the reference range.",
        "high": "Your result is above 3.0 mg/L, the highest of these groups. A single hs-CRP value can be raised "
                "for a short time for many reasons.",
    },
    "estradiol": {
        "what": "Estradiol is the main form of estrogen, a sex hormone.",
        "low": "Your result is below the range printed by your lab.",
        "high": "Your result is above the range printed by your lab.",
    },
    "lh": {
        "what": "LH (luteinizing hormone) is a hormone from the pituitary gland that controls the ovaries or testes.",
        "low": "Your result is below the range printed by your lab.",
        "high": "Your result is above the range printed by your lab.",
    },
    "fsh": {
        "what": "FSH (follicle-stimulating hormone) is a hormone from the pituitary gland that controls the ovaries or testes.",
        "low": "Your result is below the range printed by your lab.",
        "high": "Your result is above the range printed by your lab.",
    },
    "progesterone": {
        "what": "Progesterone is a sex hormone that changes during the menstrual cycle and in pregnancy.",
        "low": "Your result is below the range printed by your lab.",
        "high": "Your result is above the range printed by your lab.",
    },
    "prolactin": {
        "what": "Prolactin is a hormone from the pituitary gland, best known for its role in making breast milk.",
        "low": "Your result is below the range printed by your lab.",
        "high": "Your result is above the range printed by your lab.",
    },
}

CHECK_TEXT = (
    "We could not read this value with confidence from the photo. "
    "Please compare it with your printed report before relying on it."
)


# Results that are read but never compared with a range (status Check, whatever the value).
HORMONE_TEXT = (
    "Its usual range depends on the phase of the menstrual cycle, on pregnancy and on menopause, "
    "and is different for men, so ClearLab does not compare this value with a range. "
    "Your doctor can tell you which range applies to you."
)
CRP_UNCLEAR_TEXT = (
    "The report does not make clear whether this is a standard CRP test or a high-sensitivity CRP "
    "(hs-CRP) test. They use different ranges, so ClearLab did not compare this value. Your printed "
    "report or your doctor can tell you which test it is."
)


def context_note(analyte: str, reason: str, reading_uncertain: bool = False) -> str:
    """Note for a result marked Check because its range depends on context, not on the reading.

    ``reason`` is "hormone" or "crp_unclear". When the reading itself was also uncertain, the
    usual request to compare with the printed report is added.
    """
    if reason == "hormone":
        text = f"{TEXTS[analyte]['what']} {HORMONE_TEXT}"
    elif reason == "crp_unclear":
        text = CRP_UNCLEAR_TEXT
    else:
        raise ValueError(f"Unknown reason {reason!r}")
    if reading_uncertain:
        text += " " + CHECK_TEXT.replace("this value", "the value")
    return text


def explain(analyte: str, status: str) -> str:
    """Plain-English note for one result. Empty string for results within range."""
    status = status.lower()
    if status == OK:
        return ""
    name = ANALYTES[analyte].name if analyte in ANALYTES else "this test"
    if status == CHECK:
        return f"{name}: {CHECK_TEXT}"
    if status not in (LOW, HIGH):
        raise ValueError(f"Unknown status {status!r}")
    t = TEXTS.get(analyte)
    if t is None:
        direction = "below" if status == LOW else "above"
        return f"Your {name} result is {direction} the reference range. {CLOSING}"
    return f"{t['what']} {t[status]} {CLOSING}"

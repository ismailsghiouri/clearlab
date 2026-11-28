"""Sample report used for the demo (fictional data, copied from design/project/Resultats.dc.html).

Each result dict has the shape render_results() expects:
    name, value, unit, lo, hi, v, range, status, read, note
where status is one of "low", "high", "ok", "check".
"""

SAMPLE_PROFILE = {"age": 34, "sex": "Female"}

SAMPLE_RESULTS = [
    {
        "name": "Hemoglobin", "value": "10.9", "unit": "g/dL", "lo": 12, "hi": 16, "v": 10.9,
        "range": "12 – 16 g/dL", "status": "low", "read": "Read with confidence",
        "note": "Your hemoglobin is slightly low. Hemoglobin carries oxygen in the blood; when it is low "
        "this is called anemia, which can cause tiredness or shortness of breath.",
    },
    {
        "name": "Ferritin", "value": "8", "unit": "ng/mL", "lo": 15, "hi": 150, "v": 8,
        "range": "15 – 150 ng/mL", "status": "low", "read": "Read with confidence",
        "note": "Ferritin reflects your iron stores. A low value often points to low iron, a common cause of anemia.",
    },
    {
        "name": "Fasting glucose", "value": "1.18", "unit": "g/L", "lo": 0.7, "hi": 1.1, "v": 1.18,
        "range": "0.70 – 1.10 g/L", "status": "high", "read": "Read with confidence",
        "note": "Your fasting blood sugar is slightly above the range. One result is not enough on its own: "
        "your doctor may ask for a repeat test.",
    },
    {
        "name": "White blood cells", "value": "6.8", "unit": "G/L", "lo": 4, "hi": 10, "v": 6.8,
        "range": "4 – 10 G/L", "status": "ok", "read": "Read with confidence", "note": "",
    },
    {
        "name": "Platelets", "value": "245", "unit": "G/L", "lo": 150, "hi": 400, "v": 245,
        "range": "150 – 400 G/L", "status": "ok", "read": "Read with confidence", "note": "",
    },
    {
        "name": "Creatinine", "value": "8.2", "unit": "mg/L", "lo": 5, "hi": 11, "v": 8.2,
        "range": "5 – 11 mg/L (female)", "status": "check", "read": "Uncertain reading: check your report",
        "note": "This number is hard to read on the photo. If it matches your report, it is within range.",
    },
    {
        "name": "LDL cholesterol", "value": "1.45", "unit": "g/L", "lo": 0, "hi": 1.6, "v": 1.45,
        "range": "below 1.60 g/L", "status": "ok", "read": "Read with confidence", "note": "",
    },
    {
        "name": "TSH", "value": "2.1", "unit": "mIU/L", "lo": 0.4, "hi": 4, "v": 2.1,
        "range": "0.4 – 4.0 mIU/L", "status": "ok", "read": "Read with confidence", "note": "",
    },
]

SAMPLE_QUESTIONS = [
    "Could my low hemoglobin and ferritin explain my tiredness?",
    "Should we look for the cause of low iron?",
    "My fasting glucose is slightly high. Should I repeat the test?",
]


def sample_report() -> dict:
    """Return a fresh copy of the sample report."""
    return {
        "results": [dict(r) for r in SAMPLE_RESULTS],
        "profile": dict(SAMPLE_PROFILE),
        "questions": list(SAMPLE_QUESTIONS),
        "is_sample": True,
    }

"""Questions to ask your doctor: related results are grouped, nothing is dropped, no diagnosis."""

import re

from clearlab.questions import MAX_QUESTIONS, MIN_QUESTIONS, join_names, questions_for

FORBIDDEN = re.compile(r"\b(you have|diagnos\w*|anemi\w*|diabet\w*|take|dose|prescri\w*|treat\w*|"
                       r"supplement\w*|medication|stop)\b", re.I)


def res(analyte, status, name=None):
    return {"analyte": analyte, "name": name or analyte, "status": status}


def test_related_results_share_one_question():
    qs = questions_for([res("hemoglobin", "low"), res("hematocrit", "low"), res("ferritin", "low"),
                        res("glucose", "high"), res("hba1c", "high"),
                        res("total_cholesterol", "high"), res("ldl", "high"),
                        res("wbc", "ok")])
    assert qs == [
        "My hemoglobin, hematocrit and ferritin are low. Could these be related, and do I need follow-up tests?",
        "My fasting glucose and HbA1c are high. Should I repeat them or do anything differently?",
        "My total and LDL cholesterol are high. What do you recommend checking next?",
    ]


def test_many_abnormal_results_stay_within_five_questions_and_none_is_dropped():
    keys = ["hemoglobin", "glucose", "ldl", "creatinine", "alt", "tsh", "platelets", "potassium",
            "vitamin_d", "crp"]
    rs = [res(k, "high") for k in keys] + [res("ast", "check", "AST")]
    qs = questions_for(rs)
    assert MIN_QUESTIONS <= len(qs) <= MAX_QUESTIONS
    text = " ".join(qs)
    for name in ["hemoglobin", "fasting glucose", "LDL cholesterol", "creatinine", "ALT", "TSH",
                 "platelet count", "potassium", "vitamin D", "CRP", "AST"]:
        assert name in text, name
    assert "could not read clearly" in qs[-1]


def test_mixed_directions_and_single_result_wording():
    qs = questions_for([res("hdl", "low"), res("triglycerides", "high"), res("tsh", "low")])
    assert qs[0] == ("My HDL cholesterol is low and my triglycerides are high. "
                     "What do you recommend checking next?")
    assert qs[1].startswith("My TSH is low. What could explain it")


def test_no_repeated_template_and_at_least_three_questions():
    qs = questions_for([res("glucose", "high")])
    assert len(qs) == MIN_QUESTIONS and len(set(qs)) == len(qs)
    assert len(questions_for([])) == MIN_QUESTIONS


def test_sample_results_without_analyte_key_are_grouped_by_name():
    from clearlab.sample_data import SAMPLE_RESULTS
    qs = questions_for(SAMPLE_RESULTS)
    assert qs[0].startswith("My hemoglobin and ferritin are low.")


def test_questions_are_never_diagnostic():
    statuses = ["low", "high", "check"]
    rs = [res(k, statuses[i % 3]) for i, k in enumerate(
        ["hemoglobin", "ferritin", "iron", "glucose", "hba1c", "ldl", "hdl", "creatinine", "alt", "ggt",
         "tsh", "ft4", "wbc", "sodium", "calcium", "vitamin_b12", "folate", "hs_crp"])]
    for q in questions_for(rs):
        assert not FORBIDDEN.search(q), q
        assert q.endswith("?")


def test_join_names():
    assert join_names(["a"]) == "a"
    assert join_names(["a", "b", "c"]) == "a, b and c"
    assert join_names(["total cholesterol", "LDL cholesterol", "HDL cholesterol"]) == \
        "total, LDL and HDL cholesterol"

# External sample report sources

Sample reports published by laboratories and lab-software vendors as examples, with
placeholder patients. None has an open licence, so **the files are not stored in this
repository**: `python -m eval.external.fetch` downloads each one from the URL below and renders
page 1 to `eval/external/reports/ext_NN.local.png` (git-ignored). Our ground-truth labels are in
`eval/external/labels/` (with each PDF's SHA-256, so a changed source is detected).

All files downloaded and labelled on 2026-11-28. Ground truth was written from the PDF text
layer and checked against the rendered page, never from the pipeline's output.

| File | Report | Source URL | Publisher | Licence / terms |
|---|---|---|---|---|
| ext_01 | Abnormal CBC | <https://images.drlogy.com/assets/uploads/lab/pdf/Abnormal-CBC-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_02 | Normal CBC | <https://images.drlogy.com/assets/uploads/lab/pdf/Normal-CBC-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_03 | CBC | <https://images.drlogy.com/assets/uploads/lab/pdf/CBC-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_04 | Liver function test (LFT) | <https://images.drlogy.com/assets/uploads/lab/pdf/LIVER-PROFILE-LFT-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_05 | Lipid profile | <https://images.drlogy.com/assets/uploads/lab/pdf/LIPID-PROFILE-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_06 | Normal lipid profile | <https://images.drlogy.com/assets/uploads/lab/pdf/Normal-Lipid-profile-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_07 | Abnormal lipid profile | <https://images.drlogy.com/assets/uploads/lab/pdf/Abnormal-Lipid-profile-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_08 | Kidney function test (KFT) | <https://images.drlogy.com/assets/uploads/lab/pdf/KFT-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_09 | Abnormal thyroid profile | <https://images.drlogy.com/assets/uploads/lab/pdf/Abnormal-Thyroid-profile-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_10 | TSH | <https://images.drlogy.com/assets/uploads/lab/pdf/TSH-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_11 | Abnormal HbA1c | <https://images.drlogy.com/assets/uploads/lab/pdf/Abnormal-HbA1c-test-report-format-example-sample-template-Drlogy-lab-report.pdf> | Drlogy | No explicit licence. Terms page not reachable (drlogy.com/terms-and-conditions returned 404 on 2026-11-28); the report-format hub (drlogy.com/pathology-lab-software/report-format) offers the templates as free downloads. Not redistributed. |
| ext_12 | CBC sample report | <https://cdn.flabs.in/webassets/complete-blood-count-(cbc).pdf> | Flabs (Diagnoshuttle Pvt Ltd) | No explicit licence. flabslis.com/terms reserves all rights ("All rights not expressly granted are reserved"); no clause specific to sample reports. Not redistributed. |
| ext_13 | Hemoglobin A1C example report | <https://www.aruplab.com/Testing-Information/resources/HotLines/Sample_Reports/May2018/0070426_Hemoglobin%20A1C_HBA1C.pdf> | ARUP Laboratories | No explicit licence and no terms-of-use page found; site notice "© ARUP Laboratories. All Rights Reserved." Not redistributed. |
| ext_14 | TSH 3rd Generation sample report | <https://www.aruplab.com/Testing-Information/resources/HotLines/Sample_Reports/Feb2022/0070225_Thyroid_Stimulating_Hormone_3rd_Generation_TSH%203.pdf> | ARUP Laboratories | No explicit licence and no terms-of-use page found; site notice "© ARUP Laboratories. All Rights Reserved." Not redistributed. |

## Considered and not used

| Source | Reason |
|---|---|
| testing.com CBC sample report | Terms of use forbid reproduction and distribution. |
| Dr Lal PathLabs sample reports (cdn1.lalpathlabs.com) | Terms of use forbid reproduction and distribution. |
| Labcorp sample report (hosted by canyonhealth.com) | Labcorp terms forbid copying and reproduction. |
| labsystem.in, labsmartlis.com sample reports | Show realistic-looking patient and staff names. |
| Mayo Clinic Laboratories, Innoquest samples | Download refused (HTTP 403). |
| Hod Care PK0016, Warde TSH, uOttawa template, Carepatron | Page 1 has no supported test, an ambiguous result, or no values. |

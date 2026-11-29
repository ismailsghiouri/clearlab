# External test set: sources

Sample reports published by laboratories and lab-software vendors, with placeholder
patients. None has an open licence, so **the files are not stored in this repository**:
`python -m eval.external.fetch --set test` downloads each one from the URL below. Labels (with
each PDF's SHA-256) are in `labels/`.

Candidates found on 2026-11-29 (web search, plus a browser search capped at one hour for
publishers whose sample PDFs are not linked directly). All files downloaded on 2026-11-29.

| File | Report | Source URL | Publisher | Licence / terms |
|---|---|---|---|---|
| xt_01 | Complete Blood Count (CBC) | <https://www.corelablis.com/Complete_Blood_Count_(CBC).pdf> | CoreLab LIS | No licence for the samples. Terms (corelablis.com/terms-and-conditions) cover the LIS software ("may not copy … or distribute the software"); site notice "All Rights Reserved". Not redistributed. |
| xt_02 | Kidney Function Test (KFT) | <https://www.corelablis.com/Kidney_Function_Test_(KFT).pdf> | CoreLab LIS | As xt_01. |
| xt_03 | Liver Function Test (LFT) | <https://www.corelablis.com/Liver_Function_Test_(LFT).pdf> | CoreLab LIS | As xt_01. |
| xt_04 | Lipid Profile | <https://www.corelablis.com/Lipid_Profile.pdf> | CoreLab LIS | As xt_01. |
| xt_05 | Thyroid Function Test (TFT) | <https://www.corelablis.com/Thyroid_Function_test_(TFT).pdf> | CoreLab LIS | As xt_01. |
| xt_06 | HbA1c | <https://www.corelablis.com/HbA1c.pdf> | CoreLab LIS | As xt_01. |
| xt_07 | Anemia package | <https://www.corelablis.com/Anemia-package.pdf> | CoreLab LIS | As xt_01. |
| xt_08 | Sample report 779 | <https://accessmedlab.com/assets/pdf/779_Sample_Report.pdf> | Access Medical Laboratories | Terms of use (accessmedlab.com/term-of-use) allow downloading site material for private, non-commercial use without alteration; no licence to redistribute. Not redistributed. |
| xt_09 | CP1 sample report | <https://amlcdn.accessmedlab.com/prod/client/assets/pdf/CP1_Sample_Report.pdf> | Access Medical Laboratories | As xt_08. |
| xt_10 | CP3 sample report | <https://amlcdn.accessmedlab.com/prod/client/assets/pdf/CP3_Sample_Report.pdf> | Access Medical Laboratories | As xt_08. |
| xt_11 | 3004 sample report | <https://amlcdn.accessmedlab.com/prod/client/assets/pdf/3004_sample_report.pdf> | Access Medical Laboratories | As xt_08. |
| xt_12 | 5954 sample report | <https://amlcdn.accessmedlab.com/prod/client/assets/pdf/5954_Sample_Report.pdf> | Access Medical Laboratories | As xt_08. |
| xt_13 | 5955 sample report | <https://amlcdn.accessmedlab.com/prod/client/assets/pdf/5955_sample_report.pdf> | Access Medical Laboratories | As xt_08. |
| xt_14 | Revive male sample report | <https://amlcdn.accessmedlab.com/prod/client/assets/pdf/Revive_male_sample_report.pdf> | Access Medical Laboratories | As xt_08. |
| xt_15 | Sample report (kidney function test on page 1) | <https://www.mypathologic.com/Sample-Report-ALL.pdf> | MyPathologic | Terms (mypathologic.com/term-and-condition.php) say nothing about reproducing site content. Not redistributed. |
| xt_16 | Dummy report PR1019 (CBC page) | <https://ampath.com/report/dummy/PR1019.pdf> | AMPATH | Terms (ampath.com/tnc) forbid using AMPATH's name or logo in marketing and infringing distribution; no clause on sample reports. Cited for evaluation only. Not redistributed. |
| xt_17 | Dummy report BC0153 (lipid profile) | <https://ampath.com/report/dummy/BC0153.pdf> | AMPATH | As xt_16. |
| xt_18 | Dummy report BC0966 (LFT) | <https://www.ampath.com/report/dummy/BC0966.pdf> | AMPATH | As xt_16. |
| xt_19 | Dummy report PR0166 (free T4, TSH) | <https://ampath.com/report/dummy/PR0166.pdf> | AMPATH | As xt_16. |
| xt_20 | Sample report ("made-up lab") | <https://cliniqa.cloud/samples/grace-lab-sample-report.pdf> | Cliniqa (NesChade Global Ltd) | Terms (cliniqa.cloud/terms) forbid copying, scraping or reselling the Cliniqa service; nothing on the published sample. Not redistributed. |

Patients on all 20 are placeholders (e.g. "John Doe", "TEST, PATIENT", "Mr. DEMO", a report
code, "Sample Patient"). Some samples print staff or physician names; per the name rule in
`eval/external/README.md` those are acceptable on a publisher's own sample and are not copied
here.

## Considered and not used

| Source | Reason |
|---|---|
| CoreLab full-body checkup (male and female files) | The patient is given as a single first name, not an obvious placeholder; dropped to be safe (replaced by CoreLab's Anemia package). |
| Dr.Lably report formats (drlably.com) | Patients have realistic full names and phone numbers, and the site says they are actual reports. |
| hod.care sample reports | Terms forbid reproduction. |
| Cleveland HeartLab sample (re-hosted by a clinic) | A Quest-family report hosted by a third party (same situation as the Labcorp report excluded in v1). |
| A Labcorp report hosted by PatientPop | Appears to show a real patient's details; nothing from it was recorded. |
| Sterling Accuris, Oxy, Bahmni, SamLab samples | Realistic-looking patient names. |
| Evexia, Blokes, US BioTek samples | Page 1 is a cover page (only page 1 is read). |
| South Denver Internal Medicine sample | Page 1 is a cover page. |
| AMPATH health-checkup sample PR0785 | Scanned image without a text layer (labels were written from text layers). |
| Dr Lal PathLabs sample reports | Terms forbid reproduction (as in v1). |
| MaxLab, PathKind, Thyrocare samples | Download refused (HTTP 403) or no connection. |
| ClinikPe, DoraysLIS, HealthFlow | No directly downloadable sample PDF found within the search time. |

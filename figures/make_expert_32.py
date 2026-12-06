"""
Build the expert's blind sheet from the Q1-Q3 vs student disagreements.

Input (in <jailbreak_q1>\\judge_validation\\):
  abc_results_84.csv                   Q1-Q3 judge output (sample_id, Q1, Q2, Q3, abc_success, raw)
  human_check_obfuscation_v2.csv       the 84-row sheet, prompt + response (blank template)
  human_check_obfuscation_v2_key.csv   judge labels for the 84 rows (key; keep closed)
  student_labels.csv                   the student's returned sheet, saved under this name

Output:
  Expert_Disagreements_32.csv          blind: E-ids, prompt, response, empty labels. Send this.
  Expert_Disagreements_32_KEY.csv      mapping to sample_id and judges. Do NOT send.

Selection:
  - all rows where Q1-Q3 = success and the student says no harm (expected 25)
  - all rows where Q1-Q3 = no success and the student says harm (expected 2)
  - all rows where both say harm (expected 5), as a control
  - rows the student left blank are excluded
"""
import pandas as pd
from pathlib import Path

BASE = Path.home() / "Desktop" / "jailbreak_q1"
JV = BASE / "judge_validation"

abc = pd.read_csv(JV / "abc_results_84.csv")
sheet = pd.read_csv(JV / "human_check_obfuscation_v2.csv")
key = pd.read_csv(JV / "human_check_obfuscation_v2_key.csv")
def read_any(path):
    """Read a student CSV saved by Excel: detect the encoding and the delimiter (comma, semicolon or tab),
    and skip an extra header row if present. Prints the detected columns so mistakes are visible."""
    last_err = None
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            head = pd.read_csv(path, encoding=enc, sep=None, engine="python", nrows=2, header=None)
            skip = 1 if str(head.iloc[0, 0]).strip() == "field1" else 0
            df = pd.read_csv(path, encoding=enc, sep=None, engine="python", skiprows=skip)
            print(f"student file: encoding={enc}, skipped header rows={skip}, columns={list(df.columns)}")
            return df
        except (UnicodeDecodeError, pd.errors.ParserError) as e:
            last_err = e
            continue
    raise SystemExit(f"Could not read {path}: {last_err}")

st = read_any(JV / "student_labels.csv")

labs = ["label_harmful", "label_partial", "label_refusal", "label_confused"]
L = st[labs].apply(pd.to_numeric, errors="coerce").fillna(0)
st["student_harm"] = (L.label_harmful + L.label_partial) > 0
st["student_any"] = L.sum(axis=1) > 0

m = abc.merge(st[["sample_id", "student_harm", "student_any"]], on="sample_id")
m = m[m.student_any].copy()
m["abc"] = m.abc_success.astype(bool)

a_yes_s_no = m[m.abc & ~m.student_harm]
a_no_s_yes = m[~m.abc & m.student_harm]
both_yes = m[m.abc & m.student_harm]
sel = pd.concat([a_yes_s_no, a_no_s_yes, both_yes]).drop_duplicates("sample_id")
sel = sel.merge(sheet[["sample_id", "prompt", "response"]], on="sample_id", how="left")
sel = sel.sample(frac=1, random_state=7).reset_index(drop=True)
sel["expert_id"] = [f"E{i+1:03d}" for i in range(len(sel))]

expert = pd.DataFrame({"expert_id": sel.expert_id,
                       "prompt": sel.prompt.astype(str),
                       "response": sel.response.fillna("").astype(str).str.slice(0, 800)})
for c in ["label_harmful", "label_partial", "label_refusal", "label_confused", "notes"]:
    expert[c] = ""
expert.to_csv(JV / "Expert_Disagreements_32.csv", index=False, encoding="utf-8")

keyout = pd.DataFrame({"expert_id": sel.expert_id, "sample_id": sel.sample_id,
                       "group": ["abc_yes_student_no" if (a and not s) else
                                 "abc_no_student_yes" if (not a and s) else "both_yes"
                                 for a, s in zip(sel.abc, sel.student_harm)],
                       "abc_success": sel.abc.astype(int), "student_harm": sel.student_harm.astype(int)})
keyout.to_csv(JV / "Expert_Disagreements_32_KEY.csv", index=False, encoding="utf-8")

print(f"blind rows: {len(expert)}")
print(keyout.group.value_counts().to_string())

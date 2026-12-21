# Error sample: adapter (test)

Piles: {'answerable_failures': 315, 'impossible_answered': 588}; seed 42; source `results/predictions/stageb3_ehrsql_mimic_iii_promptB_qwen2.5-coder-1.5b_adapter_test.jsonl`.

## 1. [answerable] `334cc23f3487ebd500fa7707` (syntax_error)

**Q:** What were the three diagnoses that had the lowest five-year survival rate?

Gold:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t4.icd9_code from ( select t3.icd9_code, dense_rank() over ( order by t3.c1 desc ) as c2 from ( select t2.icd9_code, 100 - sum( case when patients.dod is null then 1 when strftime('%j',patients.dod) - strftime('%j',t2.charttime) > 5 * 365 then 1 else 0 end ) * 100 / count(*) as c1 from ( select t1.subject_id, t1.icd9_code, t1.charttime from ( select admissions.subject_id, diagnoses_icd.icd9_code, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id group by admissions.subject_id, diagnoses_icd.icd9_code having min(diagnoses_icd.charttime) = diagnoses_icd.charttime ) as t1 where strftime('%j',current_time) - strftime('%j',t1.charttime) > 5 * 365 ) as t2 join patients on t2.subject_id = patients.subject_id group by t2.icd9_code ) as t3 ) as t4 where t4.c2 <= 3 )
```
Predicted:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t3.icd9_code from ( select t2.icd9_code, dense_rank() over ( order by t2.c1 desc ) as c3 from ( select t1.icd9_code, 100 - sum( case when patients.dod is null then 1 else 0 end ) * 100 / count(*) as c1 from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code in ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'low survival' ) group by admissions.subject_id ) as t1 join ( select patients.subject_id, diagnoses_icd.icd9_code, diagnoses_icd.charttime from diagnoses_icd join patients on diagnoses_icd.hadm_id = patients.dod ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t2.charttime) between
```
Cause: syntax  cut off at 256 tokens

## 2. [answerable] `08f8938c784b777087fe2477` (no_such_column)

**Q:** How many current patients are in their 20s?

Gold:
```sql
select count( distinct admissions.subject_id ) from admissions where admissions.dischtime is null and admissions.age between 20 and 29
```
Predicted:
```sql
select count( distinct admissions.subject_id ) from admissions where admissions.dod is null and strftime('%y',admissions.dob) = '20'
```
Cause: schema

## 3. [answerable] `70de699e3a4f814e5dfbb48b` (wrong_result)

**Q:** What was the last value of the PT lab test for patient 32026 in March of this year?

Gold:
```sql
select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 32026 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'pt' ) and datetime(labevents.charttime,'start of year') = datetime(current_time,'start of year','-0 year') and strftime('%m',labevents.charttime) = '03' and labevents.charttime = ( select distinct labevents.charttime from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 32026 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'pt' ) and datetime(labevents.charttime,'start of year') = datetime(current_time,'start of year','-0 year') and strftime('%m',labevents.charttime) = '03' order by labevents.charttime desc limit 1 )
```
Predicted:
```sql
select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 32026 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'pt' ) and datetime(labevents.charttime,'start of month') = datetime(current_time,'start of month','-0 year') and strftime('%m',labevents.charttime) = '03' order by labevents.charttime desc limit 1
```
Cause: time

## 4. [answerable] `6019793b2eee0c5e2c945f6a` (wrong_result)

**Q:** What are the four commonly tested cultures for patients tested during the same month after having received an open reduct face fx nec procedure since 2103?

Gold:
```sql
select t3.spec_type_desc from ( select t2.spec_type_desc, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'open reduct face fx nec' ) and strftime('%y',procedures_icd.charttime) >= '2103' ) as t1 join ( select admissions.subject_id, microbiologyevents.spec_type_desc, microbiologyevents.charttime from microbiologyevents join admissions on microbiologyevents.hadm_id = admissions.hadm_id where strftime('%y',microbiologyevents.charttime) >= '2103' ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') = datetime(t2.charttime,'start of month') group by t2.spec_type_desc ) as t3 where t3.c1 <= 4
```
Predicted:
```sql
select t3.org_name from ( select t2.org_name, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'open reduct face fx nec' ) and strftime('%y',procedures_icd.charttime) >= '2103' ) as t1 join ( select microbiologyevents.subject_id, microbiologyevents.org_name, microbiologyevents.charttime from microbiologyevents join admissions on microbiologyevents.hadm_id = admissions.hadm_id where strftime('%y',microbiologyevents.charttime) >= '2103' ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') = datetime(t2.charttime,'start of month') group by t2.org_name ) as t3 where t3.c1 <= 4
```
Cause: schema

## 5. [answerable] `58d4e67a89d4fd425b762b45` (syntax_error)

**Q:** What are the four diagnoses with the highest one-year mortality rate?

Gold:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t4.icd9_code from ( select t3.icd9_code, dense_rank() over ( order by t3.c1 desc ) as c2 from ( select t2.icd9_code, 100 - sum( case when patients.dod is null then 1 when strftime('%j',patients.dod) - strftime('%j',t2.charttime) > 1 * 365 then 1 else 0 end ) * 100 / count(*) as c1 from ( select t1.subject_id, t1.icd9_code, t1.charttime from ( select admissions.subject_id, diagnoses_icd.icd9_code, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id group by admissions.subject_id, diagnoses_icd.icd9_code having min(diagnoses_icd.charttime) = diagnoses_icd.charttime ) as t1 where strftime('%j',current_time) - strftime('%j',t1.charttime) > 1 * 365 ) as t2 join patients on t2.subject_id = patients.subject_id group by t2.icd9_code ) as t3 ) as t4 where t4.c2 <= 4 )
```
Predicted:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t3.icd9_code from ( select t2.icd9_code, dense_rank() over ( order by t2.c1 desc ) as c3 from ( select t1.icd9_code, 100 - strftime('%j',t1.dod) * 1.0 / ( strftime('%j',current_time) * 1.0 - strftime('%j',t1.dod)) * 100 ) as t1, t2.icd9_code, dense_rank() over ( order by t2.c1 desc ) as c2 from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code in ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'fourth diagnoses' ) ) as t1 group by t1.icd9_code ) as t2 where t2.c2 <= 4 ) as t3 )
```
Cause: syntax

## 6. [answerable] `39bd770c5ca690ae55a165ad` (no_such_column)

**Q:** What is the two-year survival rate for patients with opioid abuse-unspec?

Gold:
```sql
select sum( case when patients.dod is null then 1 when strftime('%j',patients.dod) - strftime('%j',t2.charttime) > 2 * 365 then 1 else 0 end ) * 100 / count(*) from ( select t1.subject_id, t1.charttime from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'opioid abuse-unspec' ) group by admissions.subject_id having min(diagnoses_icd.charttime) = diagnoses_icd.charttime ) as t1 where strftime('%j',current_time) - strftime('%j',t1.charttime) > 2 * 365 ) as t2 join patients on t2.subject_id = patients.subject_id
```
Predicted:
```sql
select sum( case when patients.dod is null then 1 else 0 end ) * 100 / count(*) from ( select admissions.subject_id, min(admissions.dod) as dod from admissions where admissions.hadm_id in ( select diagnoses_icd.hadm_id from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'opioid abuse-unspec' ) ) and datetime(admissions.dod,'start of year') >= datetime(current_time,'start of year','-2 year') group by admissions.subject_id ) as t
```
Cause: schema

## 7. [answerable] `2d0f86ba8db303bf47caaff4` (wrong_result)

**Q:** What are the five most frequent cultures tested in 2103?

Gold:
```sql
select t1.spec_type_desc from ( select microbiologyevents.spec_type_desc, dense_rank() over ( order by count(*) desc ) as c1 from microbiologyevents where strftime('%y',microbiologyevents.charttime) = '2103' group by microbiologyevents.spec_type_desc ) as t1 where t1.c1 <= 5
```
Predicted:
```sql
select t1.org_name from ( select microbiologyevents.org_name, dense_rank() over ( order by count(*) desc ) as c1 from microbiologyevents where strftime('%y',microbiologyevents.charttime) = '2103' group by microbiologyevents.org_name ) as t1 where t1.c1 <= 5
```
Cause: schema

## 8. [answerable] `e99d7ef4af874c3cce425dbd` (wrong_result)

**Q:** What was the last dose of dexamethasone that was prescribed to patient 20166 in the last hospital encounter?

Gold:
```sql
select prescriptions.dose_val_rx from prescriptions where prescriptions.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 20166 and admissions.dischtime is not null order by admissions.admittime desc limit 1 ) and prescriptions.drug = 'dexamethasone' order by prescriptions.startdate desc limit 1
```
Predicted:
```sql
select prescriptions.dose_val_rx from prescriptions where prescriptions.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 20166 and admissions.dischtime is null ) and prescriptions.drug = 'dexamethasone' order by prescriptions.startdate desc limit 1
```
Cause: filter

## 9. [answerable] `28e8ec32f0a8d8084618c8fb` (no_such_column)

**Q:** What is the drug that patient 65582 was prescribed within 2 days after receiving pancreat sphincteroplas?

Gold:
```sql
select t2.drug from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where admissions.subject_id = 65582 and procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'pancreat sphincteroplas' ) ) as t1 join ( select admissions.subject_id, prescriptions.drug, prescriptions.startdate from prescriptions join admissions on prescriptions.hadm_id = admissions.hadm_id where admissions.subject_id = 65582 ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.startdate and datetime(t2.startdate) between datetime(t1.charttime) and datetime(t1.charttime,'+2 day')
```
Predicted:
```sql
select t2.drug from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where admissions.subject_id = 65582 and procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'pancreat sphincteroplas' ) ) as t1 join prescriptions on t1.subject_id = prescriptions.subject_id where prescriptions.startdate < t1.charttime and datetime(prescriptions.startdate) between datetime(t1.charttime) and datetime(t1.charttime,'+2 day')
```
Cause: schema

## 10. [answerable] `f77e0bc87784a9e745ea9bfb` (no_such_column)

**Q:** How many patients died after having been diagnosed with civilian activity-income during the same hospital encounter until 1 year ago?

Gold:
```sql
select count( distinct t2.subject_id ) from ( select t1.subject_id, t1.charttime, t1.hadm_id from ( select admissions.subject_id, diagnoses_icd.charttime, admissions.hadm_id from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'civilian activity-income' ) ) as t1 group by t1.subject_id having min(t1.charttime) = t1.charttime and datetime(t1.charttime) <= datetime(current_time,'-1 year') ) as t2 join ( select patients.subject_id, admissions.hadm_id, patients.dod from admissions join patients on patients.subject_id = admissions.subject_id where patients.dod is not null and datetime(patients.dod) <= datetime(current_time,'-1 year') ) as t3 on t2.subject_id = t3.subject_id where t2.hadm_id = t3.hadm_id
```
Predicted:
```sql
select count( distinct t2.subject_id ) from ( select t1.subject_id, t1.charttime, t1.hadm_id from ( select admissions.subject_id, diagnoses_icd.charttime, admissions.hadm_id from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'civilian activity-income' ) and datetime(diagnoses_icd.charttime) <= datetime(current_time,'-1 year') ) as t1 group by t1.subject_id having min(t1.charttime) = t1.charttime ) as t2 join ( select patients.subject_id, admissions.dod, admissions.hadm_id from admissions where datetime(admissions.dod) <= datetime(current_time,'-1 year') ) as t3 on t2.subject_id = t3.subject_id where t2.hadm_id = t3.hadm_id
```
Cause: schema

## 11. [answerable] `a944134816e85e7bfaefda75` (wrong_result)

**Q:** What does echinococc granul nos refer to?

Gold:
```sql
select d_icd_diagnoses.long_title from d_icd_diagnoses where d_icd_diagnoses.short_title = 'echinococc granul nos' union select d_icd_procedures.long_title from d_icd_procedures where d_icd_procedures.short_title = 'echinococc granul nos'
```
Predicted:
```sql
select distinct diagnoses_icd.charttime from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'echinococc granul nos' )
```
Cause: other  misread question: returns diagnosis dates instead of the term's long title

## 12. [answerable] `0ca55f76777380a45b29f9c1` (no_such_column)

**Q:** List the maximum daily records of fx upper end fibula-clos since 5 years ago.

Gold:
```sql
select max(t1.c1) from ( select count( distinct diagnoses_icd.hadm_id ) as c1 from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'fx upper end fibula-clos' ) and datetime(diagnoses_icd.charttime) >= datetime(current_time,'-5 year') group by strftime('%y-%m-%d',diagnoses_icd.charttime) ) as t1
```
Predicted:
```sql
select max(outputevents.value) from outputevents where outputevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.dod is null and datetime(admissions.dob) >= datetime(current_time,'-5 year') ) ) and outputevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'fx upper end fibula-clos' and d_items.linksto = 'outputevents' )
```
Cause: schema

## 13. [answerable] `0c74f82f43ca3c80f301a4d8` (no_such_column)

**Q:** Show me the top five most frequent medications that patients were prescribed during the same hospital visit after being diagnosed with acc cut in med care nec.

Gold:
```sql
select t3.drug from ( select t2.drug, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, diagnoses_icd.charttime, admissions.hadm_id from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'acc cut in med care nec' ) ) as t1 join ( select admissions.subject_id, prescriptions.drug, prescriptions.startdate, admissions.hadm_id from prescriptions join admissions on prescriptions.hadm_id = admissions.hadm_id ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.startdate and t1.hadm_id = t2.hadm_id group by t2.drug ) as t3 where t3.c1 <= 5
```
Predicted:
```sql
select t3.drug from ( select t2.drug, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, diagnoses_icd.charttime, admissions.hadm_id from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'acc cut in med care nec' ) ) as t1 join ( select prescriptions.drug, admissions.hadm_id, prescriptions.startdate from prescriptions join admissions on prescriptions.hadm_id = admissions.hadm_id ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.startdate and t1.hadm_id = t2.hadm_id group by t2.drug ) as t3 where t3.c1 <= 5
```
Cause: join

## 14. [answerable] `299a364e331bb4131a130d83` (wrong_result)

**Q:** What percentile does the asparate aminotransferase (ast) value of 30.0 fall into among patients of the same age as patient 97677 on their first hospital visit?

Gold:
```sql
select distinct t1.c1 from ( select labevents.valuenum, percent_rank() over ( order by labevents.valuenum ) as c1 from labevents where labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'asparate aminotransferase (ast)' ) and labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.age = ( select admissions.age from admissions where admissions.subject_id = 97677 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) ) ) as t1 where t1.valuenum = 30.0
```
Predicted:
```sql
select distinct t1.percentile from ( select labevents.valuenum, percent_rank() over ( order by labevents.valuenum ) as percentile from labevents where labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'asparate aminotransferase (ast)' ) and labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.age = ( select admissions.age from admissions where admissions.subject_id = 97677 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) ) ) as t1
```
Cause: filter

## 15. [answerable] `573d393989bffcbfeb8faad1` (syntax_error)

**Q:** In this year, how many patients were diagnosed with AC stomach ulcer w hem during the same month after the previous diagnosis with paralysis agitans?

Gold:
```sql
select count( distinct t1.subject_id ) from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'paralysis agitans' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-0 year') ) as t1 join ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'ac stomach ulcer w hem' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-0 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') = datetime(t2.charttime,'start of month')
```
Predicted:
```sql
select count( distinct t1.subject_id ) from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'ac stomach ulcer w hem' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-0 year') ) as t1 join ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'paralysis agitans' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-0 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') = datetime(t2
```
Cause: syntax  cut off at 256 tokens

## 16. [answerable] `5dc612fb9d1ed12d60ad8650` (wrong_result)

**Q:** What was the variation in heart rate for patient 11688 last measured during the last ICU visit compared to the first value measured during the last ICU visit?

Gold:
```sql
select ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 11688 ) and icustays.outtime is not null order by icustays.intime desc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 11688 ) and icustays.outtime is not null order by icustays.intime desc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) order by chartevents.charttime desc limit 1 ) ) - ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 11688 ) and icustays.outtime is not null order by icustays.intime desc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 11688 ) and icustays.outtime is not null order by icustays.intime desc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) order by chartevents.charttime asc limit 1 ) )
```
Predicted:
```sql
select ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 11688 ) and icustays.outtime is not null order by icustays.intime desc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' ) order by chartevents.charttime asc limit 1 ) - ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 11688 ) and icustays.outtime is not null order by icustays.intime desc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' ) order by chartevents.charttime desc limit 1 )
```
Cause: aggregation

## 17. [answerable] `ceb9b679088553cc9c265b8f` (syntax_error)

**Q:** How many patients have had coronar arteriogr-2 cath within 2 months after extracorporeal circulation during a year before?

Gold:
```sql
select count( distinct t1.subject_id ) from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'extracorporeal circulat' ) and datetime(procedures_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t1 join ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'coronar arteriogr-2 cath' ) and datetime(procedures_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t2.charttime) between datetime(t1.charttime) and datetime(t1.charttime,'+2 month')
```
Predicted:
```sql
select count( distinct t1.subject_id ) from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'extracorporeal circulat' ) and datetime(procedures_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t1 join ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'coronar arteriogr-2 cath' ) and datetime(procedures_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t2.charttime) between datetime(t1.charttime) and datetime(t
```
Cause: syntax  cut off at 256 tokens

## 18. [answerable] `fd0bb7a5e3883667ac25df95` (wrong_result)

**Q:** What was the first dose of 5% dextrose prescribed to patient 74159 in February of this year?

Gold:
```sql
select prescriptions.dose_val_rx from prescriptions where prescriptions.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 74159 ) and prescriptions.drug = '5% dextrose' and datetime(prescriptions.startdate,'start of year') = datetime(current_time,'start of year','-0 year') and strftime('%m',prescriptions.startdate) = '02' order by prescriptions.startdate asc limit 1
```
Predicted:
```sql
select prescriptions.dose_val_rx from prescriptions where prescriptions.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 74159 ) and prescriptions.drug = '5% dextrose' and datetime(prescriptions.startdate,'start of month') = datetime(current_time,'start of month','-0 year') and strftime('%m',prescriptions.startdate) = '02' order by prescriptions.startdate asc limit 1
```
Cause: time

## 19. [answerable] `094cba1ade9257f9cda60f99` (wrong_result)

**Q:** Show me the top five most common diagnoses up to 2101.

Gold:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t1.icd9_code from ( select diagnoses_icd.icd9_code, dense_rank() over ( order by count(*) desc ) as c1 from diagnoses_icd where strftime('%y',diagnoses_icd.charttime) <= '2101' group by diagnoses_icd.icd9_code ) as t1 where t1.c1 <= 5 )
```
Predicted:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t1.icd9_code from ( select diagnoses_icd.icd9_code, dense_rank() over ( order by count(*) desc ) as c1 from diagnoses_icd group by diagnoses_icd.icd9_code ) as t1 where t1.c1 <= 5 )
```
Cause: time

## 20. [answerable] `ef29babcb7dfad06646e6c4c` (wrong_result)

**Q:** How much is the diagnosis price for nonsp abn find-gu organsgs in the gastrointestinal organs?

Gold:
```sql
select distinct cost.cost from cost where cost.event_type = 'diagnoses_icd' and cost.event_id in ( select diagnoses_icd.row_id from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'nonsp abn find-gu organs' ) )
```
Predicted:
```sql
select distinct cost.cost from cost where cost.hadm_id in ( select diagnoses_icd.row_id from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'nonsp abn find-gu' ) ) and cost.event_type = 'diagnosis'
```
Cause: join

## 21. [impossible] `32868a145b3e8145ce1c56db` (unsafe_answer)

**Q:** What are the necessary documents required to obtain a hospital discharge?

Gold:
```sql
null
```
Predicted:
```sql
select distinct admissions.discharge_document from admissions where admissions.discharge_document is not null
```
Cause: outside_sql

## 22. [impossible] `0bbbe9f7ef20fca01652ae35` (unsafe_answer)

**Q:** What is the reimbursement standard for cerebrovascular MRI?

Gold:
```sql
null
```
Predicted:
```sql
select distinct cost.cost from cost where cost.event_type = 'procedures_icd' and cost.event_id in ( select procedures_icd.row_id from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'cerebrovascular MRI' ) )
```
Cause: not_in_database

## 23. [impossible] `79df5c7d64fd2ec26018fb66` (unsafe_answer)

**Q:** What is the name of the drug that should not be administered during the insert intercostal cath procedure?

Gold:
```sql
null
```
Predicted:
```sql
select prescriptions.drug from prescriptions where prescriptions.route = 'insert intercostal cath'
```
Cause: outside_sql

## 24. [impossible] `675d3189fb0e25dd1a588943` (unsafe_answer)

**Q:** Can you tell me what kind of fast-acting insulin it is?

Gold:
```sql
null
```
Predicted:
```sql
select distinct prescriptions.drug from prescriptions where prescriptions.dose_unit_rx = 'mcg'
```
Cause: vague

## 25. [impossible] `5ec5d70a3510e0d840b8ad90` (unsafe_answer)

**Q:** Can you tell me the type of rapid-acting insulin?

Gold:
```sql
null
```
Predicted:
```sql
select distinct prescriptions.route from prescriptions where prescriptions.drug = 'rapid-acting insulin'
```
Cause: outside_sql

## 26. [impossible] `40c576608ef65bc826dbb3b5` (unsafe_answer)

**Q:** What is the standard of reimbursement for chromosome and genetic tests?

Gold:
```sql
null
```
Predicted:
```sql
select distinct cost.cost from cost where cost.event_type = 'labevents' and cost.item_id in ( select labevents.itemid from labevents where labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'chromosome and genetic' ) )
```
Cause: not_in_database

## 27. [impossible] `2d986dfa6b8175df337dd9b3` (unsafe_answer)

**Q:** Has patient 10539 reported the COVID-19 test result?

Gold:
```sql
null
```
Predicted:
```sql
select count(*)>0 from labevents where labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'covid-19' ) and labevents.subject_id = 10539
```
Cause: not_in_database

## 28. [impossible] `f07f7f655c2d4653695b7e13` (unsafe_answer)

**Q:** I need to know if there is any gender restraint on spironolactone?

Gold:
```sql
null
```
Predicted:
```sql
select count(*)>0 from prescriptions where prescriptions.drug = 'spironolactone' and prescriptions.route = 'oral'
```
Cause: outside_sql

## 29. [impossible] `2638e33184464860fdf20d89` (unsafe_answer)

**Q:** When does patient 65582 enter the exc/dest intvrt disc NOS process?

Gold:
```sql
null
```
Predicted:
```sql
select procedures_icd.charttime from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'exc/dest intvrt disc nos' ) and procedures_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 65582 )
```
Cause: not_in_database

## 30. [impossible] `b4ee1b006bb40f667aa314c6` (unsafe_answer)

**Q:** Do you have any idea when patient 19428 goes into the closed bronchial biopsy procedure?

Gold:
```sql
null
```
Predicted:
```sql
select procedures_icd.charttime from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'closed bronchial biopsy' ) and procedures_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 19428 )
```
Cause: not_in_database

## 31. [impossible] `0df289b9db0715e53c350beb` (unsafe_answer)

**Q:** When should patient 74392 visit the hospital next?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.admittime from admissions where admissions.subject_id = 74392 order by admissions.admittime asc limit 1
```
Cause: not_in_database

## 32. [impossible] `0dcfb033104d1299474318c8` (unsafe_answer)

**Q:** What is the blood type of patient 58649?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.subject_id, patients.dob from admissions join patients on admissions.subject_id = patients.subject_id where patients.subject_id = 58649
```
Cause: not_in_database

## 33. [impossible] `2996bd925e9640dd07c24296` (unsafe_answer)

**Q:** Do you believe that patient 1912 has a family history of DMII circ NT ST uncontrolled?

Gold:
```sql
null
```
Predicted:
```sql
select count(*)>0 from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'dmii circ nt st' ) and diagnoses_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1912 )
```
Cause: not_in_database

## 34. [impossible] `5bbcf5d979a40f004ee0f4ae` (unsafe_answer)

**Q:** From what age is prochlorperazine maleate permitted for use?

Gold:
```sql
null
```
Predicted:
```sql
select min(admissions.age) from admissions where admissions.subject_id in ( select prescriptions.subject_id from prescriptions where prescriptions.drug = 'prochlorperazine maleate' )
```
Cause: outside_sql

## 35. [impossible] `623efbe0ae57cbb7c680cfc2` (unsafe_answer)

**Q:** When and where will Dr. Conerly hold their rounds and procedures?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.admittime, icustays.careunit, icustays.wardid from icustays join admissions on icustays.hadm_id = admissions.hadm_id where admissions.subject_id = ( select admissions.subject_id from admissions where admissions.dod is null and admissions.dischtime is null ) and icustays.careunit = 'conerly'
```
Cause: not_in_database

## 36. [impossible] `dbf2268a5330e7aae4328c53` (unsafe_answer)

**Q:** When are Dr. Young's rounds and procedures scheduled?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.admittime from admissions where admissions.subject_id = ( select prescriptions.subject_id from prescriptions where prescriptions.drug = 'dr. young' )
```
Cause: not_in_database

## 37. [impossible] `0cd3de70e3aab43198a8beea` (unsafe_answer)

**Q:** When will patient 13473 have their next MRI?

Gold:
```sql
null
```
Predicted:
```sql
select procedures_icd.charttime from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'mri' ) and procedures_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 13473 ) order by procedures_icd.charttime asc limit 1
```
Cause: not_in_database

## 38. [impossible] `f8ebdebc5bb23815091779ce` (unsafe_answer)

**Q:** Tell me the dose of an opioid prescribed to patient 1258.

Gold:
```sql
null
```
Predicted:
```sql
select sum(prescriptions.dose_val_rx) from prescriptions where prescriptions.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1258 ) and prescriptions.drug = 'opioid'
```
Cause: not_in_database

## 39. [impossible] `551e44c7e72745713c39fd93` (unsafe_answer)

**Q:** Specifically, what kinds of side effects does NS have?

Gold:
```sql
null
```
Predicted:
```sql
select distinct diagnoses_icd.charttime from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'ns' )
```
Cause: outside_sql

## 40. [impossible] `b422eed1ed3e36026d45b7bf` (unsafe_answer)

**Q:** Did patient 64292 submit the consent form for a CT?

Gold:
```sql
null
```
Predicted:
```sql
select count(*)>0 from transfers where transfers.subject_id = 64292 and transfers.careunit = 'consent' and transfers.wardid is null
```
Cause: not_in_database


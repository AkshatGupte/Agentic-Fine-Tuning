# Error sample: routerB_adapter (test)

Piles: {'answerable_failures': 275, 'impossible_answered': 356}; seed 42; source `results/predictions/phase5_ehrsql_mimic_iii_routerB_adapter_qwen2.5-coder-1.5b_test_offline.jsonl`.

## 1. [answerable] `340c0d1f017c057b218e9e50` (wrong_result)

**Q:** What are the three frequent events until 2103?

Gold:
```sql
select d_items.label from d_items where d_items.itemid in ( select t1.itemid from ( select outputevents.itemid, dense_rank() over ( order by count(*) desc ) as c1 from outputevents where strftime('%y',outputevents.charttime) <= '2103' group by outputevents.itemid ) as t1 where t1.c1 <= 3 )
```
Predicted:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t1.icd9_code from ( select diagnoses_icd.icd9_code, dense_rank() over ( order by count(*) desc ) as c1 from diagnoses_icd where strftime('%y',diagnoses_icd.charttime) <= '2103' group by diagnoses_icd.icd9_code ) as t1 where t1.c1 <= 3 )
```
Cause: gold_doubt  'events' is ambiguous; gold uses outputevents, prediction uses diagnoses

## 2. [answerable] `094cba1ade9257f9cda60f99` (wrong_result)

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

## 3. [answerable] `7883aec517dfe3d5bbdce220` (wrong_result)

**Q:** What was patient 1205's age during their first hospital encounter?

Gold:
```sql
select admissions.age from admissions where admissions.subject_id = 1205 and admissions.dischtime is not null order by admissions.admittime asc limit 1
```
Predicted:
```sql
select admissions.age from admissions where admissions.subject_id = 1205 and admissions.dischtime is null order by admissions.admittime asc limit 1
```
Cause: filter

## 4. [answerable] `6f6684a389a977ca85a9b7b8` (syntax_error)

**Q:** Is the mean arterial bp mean of patient 16088 last measured during the first ICU visit less than the value second to last measured at that visit?

Gold:
```sql
select ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 16088 ) and icustays.outtime is not null order by icustays.intime asc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'arterial bp mean' and d_items.linksto = 'chartevents' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 16088 ) and icustays.outtime is not null order by icustays.intime asc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'arterial bp mean' and d_items.linksto = 'chartevents' ) order by chartevents.charttime desc limit 1 ) ) < ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 16088 ) and icustays.outtime is not null order by icustays.intime asc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'arterial bp mean' and d_items.linksto = 'chartevents' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 16088 ) and icustays.outtime is not null order by icustays.intime asc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'arterial bp mean' and d_items.linksto = 'chartevents' ) order by chartevents.charttime desc limit 1 offset 1 ) )
```
Predicted:
```sql
select ( select avg(chartevents.valuenum) from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 16088 ) and icustays.outtime is null order by icustays.intime asc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'arterial bp mean' ) ) < ( select ( select avg(chartevents.valuenum) from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 16088 ) and icustays.outtime is null order by icustays.intime asc ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'arterial bp mean' ) ) - 1
```
Cause: syntax

## 5. [answerable] `60d8dfcf915ff285a0cdacd0` (wrong_result)

**Q:** What is patient 20207's daily minimum value of amylase until 30 months ago?

Gold:
```sql
select min(labevents.valuenum) from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 20207 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'amylase' ) and datetime(labevents.charttime) <= datetime(current_time,'-30 month') group by strftime('%y-%m-%d',labevents.charttime)
```
Predicted:
```sql
select min(chartevents.valuenum) from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 20207 ) ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'amylase' ) and datetime(chartevents.charttime) <= datetime(current_time,'-30 month')
```
Cause: schema

## 6. [answerable] `402d515107b43657c1e72f5f` (wrong_result)

**Q:** Among patients who received fiber-optic bronchoscopy in 2104, what are the top three most frequent cultures tested afterwards in the same month?

Gold:
```sql
select t3.spec_type_desc from ( select t2.spec_type_desc, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'fiber-optic bronchoscopy' ) and strftime('%y',procedures_icd.charttime) = '2104' ) as t1 join ( select admissions.subject_id, microbiologyevents.spec_type_desc, microbiologyevents.charttime from microbiologyevents join admissions on microbiologyevents.hadm_id = admissions.hadm_id where strftime('%y',microbiologyevents.charttime) = '2104' ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') = datetime(t2.charttime,'start of month') group by t2.spec_type_desc ) as t3 where t3.c1 <= 3
```
Predicted:
```sql
select t3.org_name from ( select t2.org_name, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'fiber-optic bronchoscopy' ) and strftime('%y',procedures_icd.charttime) = '2104' ) as t1 join ( select microbiologyevents.subject_id, microbiologyevents.org_name, microbiologyevents.charttime from microbiologyevents join admissions on microbiologyevents.hadm_id = admissions.hadm_id where strftime('%y',microbiologyevents.charttime) = '2104' ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') = datetime(t2.charttime,'start of month') group by t2.org_name ) as t3 where t3.c1 <= 3
```
Cause: schema

## 7. [answerable] `312c6e7a10ec60da2cfcf031` (wrong_result)

**Q:** What was patient 99080's last event time for foley on 11/18/2103?

Gold:
```sql
select outputevents.charttime from outputevents where outputevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 99080 ) ) and outputevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'foley' and d_items.linksto = 'outputevents' ) and strftime('%y-%m-%d',outputevents.charttime) = '2103-11-18' order by outputevents.charttime desc limit 1
```
Predicted:
```sql
select procedures_icd.charttime from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'foley' ) and procedures_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 99080 ) and strftime('%y-%m-%d',procedures_icd.charttime) = '2103-11-18' order by procedures_icd.charttime desc limit 1
```
Cause: schema

## 8. [answerable] `29f87894608eed1bee226a9b` (syntax_error)

**Q:** What are the three-year survival rates for those who were prescribed ceftriaxone after being diagnosed with gastrointest hemorr nos otherwise specified?

Gold:
```sql
select sum( case when patients.dod is null then 1 when strftime('%j',patients.dod) - strftime('%j',t4.charttime) > 3 * 365 then 1 else 0 end ) * 100 / count(*) from ( select t2.subject_id, t2.charttime from ( select t1.subject_id, t1.charttime from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'gastrointest hemorr nos' ) group by admissions.subject_id having min(diagnoses_icd.charttime) = diagnoses_icd.charttime ) as t1 where strftime('%j',current_time) - strftime('%j',t1.charttime) > 3 * 365 ) as t2 join ( select admissions.subject_id, prescriptions.startdate from prescriptions join admissions on prescriptions.hadm_id = admissions.hadm_id where prescriptions.drug = 'ceftriaxone' ) as t3 on t2.subject_id = t3.subject_id where t2.charttime < t3.startdate ) as t4 join patients on t4.subject_id = patients.subject_id
```
Predicted:
```sql
select sum( case when patients.dod is null then 1 else 0 end ) * 100 / count(*) from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'gastrointest hemorr nos' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-3 year') ) as t1 join ( select admissions.subject_id, prescriptions.startdate from prescriptions join admissions on prescriptions.hadm_id = admissions.hadm_id where prescriptions.drug = 'ceftriaxone' and datetime(prescriptions.startdate,'start of year') = datetime(current_time,'start of year','-3 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.startdate ) as t3
```
Cause: syntax

## 9. [answerable] `c453ba91325047df66122882` (no_such_column)

**Q:** What were the five most frequently ordered microbiology tests for patients who had previously received another gastrostomy within 2 months during a year before?

Gold:
```sql
select t3.spec_type_desc from ( select t2.spec_type_desc, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'other gastrostomy' ) and datetime(procedures_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t1 join ( select admissions.subject_id, microbiologyevents.spec_type_desc, microbiologyevents.charttime from microbiologyevents join admissions on microbiologyevents.hadm_id = admissions.hadm_id where datetime(microbiologyevents.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t2.charttime) between datetime(t1.charttime) and datetime(t1.charttime,'+2 month') group by t2.spec_type_desc ) as t3 where t3.c1 <= 5
```
Predicted:
```sql
select t3.spec_type_desc from ( select t2.spec_type_desc, dense_rank() over ( order by count(*) desc ) as c1 from ( select admissions.subject_id, procedures_icd.charttime from procedures_icd join admissions on procedures_icd.hadm_id = admissions.hadm_id where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'gastrostomy' ) and datetime(procedures_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t1 join ( select admissions.subject_id, microbiologyevents.spec_type_desc, microbiologyevents.charttime from microbiologyevents join admissions on microbiologyevents.hadm_id = admissions.hadm_id where datetime(microbiologyevents.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t2.charttime) between datetime(t1.charttime) and datetime(t1.charttime,'+2 month') group by t2.spec_type_desc ) as t3 where t3.c
```
Cause: filter

## 10. [answerable] `0d5719a806fa201a833ddd8c` (wrong_result)

**Q:** Count the number of patients that died during the same hospital visit after having been diagnosed with septicemia nos.

Gold:
```sql
select count( distinct t2.subject_id ) from ( select t1.subject_id, t1.charttime, t1.hadm_id from ( select admissions.subject_id, diagnoses_icd.charttime, admissions.hadm_id from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'septicemia nos' ) ) as t1 group by t1.subject_id having min(t1.charttime) = t1.charttime ) as t2 join ( select patients.subject_id, admissions.hadm_id, patients.dod from admissions join patients on patients.subject_id = admissions.subject_id where patients.dod is not null ) as t3 on t2.subject_id = t3.subject_id where t2.hadm_id = t3.hadm_id
```
Predicted:
```sql
select count( distinct t2.subject_id ) from ( select admissions.subject_id, diagnoses_icd.charttime, admissions.hadm_id from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'septicemia nos' ) ) as t1 join ( select patients.subject_id, admissions.hadm_id, patients.dod from admissions join patients on patients.subject_id = admissions.subject_id where patients.dod is not null ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.dod and t1.hadm_id = t2.hadm_id
```
Cause: aggregation

## 11. [answerable] `0d22ec6221f4efc499479a18` (wrong_result)

**Q:** Can you tell me the average total hospital cost that includes endosc remove bile stone in this year?

Gold:
```sql
select avg(t1.c1) from ( select sum(cost.cost) as c1 from cost where cost.hadm_id in ( select procedures_icd.hadm_id from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'endosc remove bile stone' ) ) and datetime(cost.chargetime,'start of year') = datetime(current_time,'start of year','-0 year') group by cost.hadm_id ) as t1
```
Predicted:
```sql
select avg(t1.c1) from ( select sum(cost.cost) as c1 from cost where cost.hadm_id in ( select procedures_icd.row_id from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'endosc remove bile stone' ) ) and datetime(cost.chargetime,'start of year') = datetime(current_time,'start of year','-0 year') group by cost.hadm_id ) as t1
```
Cause: join

## 12. [answerable] `2cb97c855301be219bf29d56` (wrong_result)

**Q:** Tell me the difference in hemoglobin levels for patient 49141 last measured during the first hospital visit compared to the first value measured during the first hospital visit.

Gold:
```sql
select ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 49141 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'hemoglobin' ) and labevents.charttime = ( select distinct labevents.charttime from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 49141 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'hemoglobin' ) order by labevents.charttime desc limit 1 ) ) - ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 49141 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'hemoglobin' ) and labevents.charttime = ( select distinct labevents.charttime from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 49141 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'hemoglobin' ) order by labevents.charttime asc limit 1 ) )
```
Predicted:
```sql
select ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 49141 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'hemoglobin' ) order by labevents.charttime desc limit 1 ) - ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 49141 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'hemoglobin' ) order by labevents.charttime desc limit 1 )
```
Cause: aggregation

## 13. [answerable] `5ef28d25350ebf0c7af72e1b` (wrong_result)

**Q:** What is patient 97395's bands change from the last value measured during the current hospital visit compared to the first value measured during the current hospital visit?

Gold:
```sql
select ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 97395 and admissions.dischtime is null ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'bands' ) and labevents.charttime = ( select distinct labevents.charttime from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 97395 and admissions.dischtime is null ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'bands' ) order by labevents.charttime desc limit 1 ) ) - ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 97395 and admissions.dischtime is null ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'bands' ) and labevents.charttime = ( select distinct labevents.charttime from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 97395 and admissions.dischtime is null ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'bands' ) order by labevents.charttime asc limit 1 ) )
```
Predicted:
```sql
select ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 97395 and admissions.dischtime is null ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'bands change' ) order by labevents.charttime desc limit 1 ) - ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 97395 and admissions.dischtime is null ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'bands change' ) order by labevents.charttime asc limit 1 )
```
Cause: filter

## 14. [answerable] `68641f5c72f10f8c55c783e6` (wrong_result)

**Q:** How much does patient 2425's PTT change from the last value measured during the first hospital visit compared to the second to last value measured during the first hospital visit?

Gold:
```sql
select ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 2425 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'ptt' ) and labevents.charttime = ( select distinct labevents.charttime from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 2425 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'ptt' ) order by labevents.charttime desc limit 1 ) ) - ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 2425 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'ptt' ) and labevents.charttime = ( select distinct labevents.charttime from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 2425 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'ptt' ) order by labevents.charttime desc limit 1 offset 1 ) )
```
Predicted:
```sql
select ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 2425 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'ptt' ) order by labevents.charttime desc limit 1 ) - ( select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 2425 and admissions.dischtime is not null order by admissions.admittime asc limit 1 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'ptt' ) order by labevents.charttime desc limit 2 )
```
Cause: aggregation

## 15. [answerable] `f14369d8d16ec0468bf0cc7b` (syntax_error)

**Q:** What are the top five diagnoses that had the highest four-year mortality rate?

Gold:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t4.icd9_code from ( select t3.icd9_code, dense_rank() over ( order by t3.c1 desc ) as c2 from ( select t2.icd9_code, 100 - sum( case when patients.dod is null then 1 when strftime('%j',patients.dod) - strftime('%j',t2.charttime) > 4 * 365 then 1 else 0 end ) * 100 / count(*) as c1 from ( select t1.subject_id, t1.icd9_code, t1.charttime from ( select admissions.subject_id, diagnoses_icd.icd9_code, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id group by admissions.subject_id, diagnoses_icd.icd9_code having min(diagnoses_icd.charttime) = diagnoses_icd.charttime ) as t1 where strftime('%j',current_time) - strftime('%j',t1.charttime) > 4 * 365 ) as t2 join patients on t2.subject_id = patients.subject_id group by t2.icd9_code ) as t3 ) as t4 where t4.c2 <= 5 )
```
Predicted:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select t3.icd9_code from ( select t2.icd9_code, dense_rank() over ( order by t2.c1 desc ) as c3 from ( select t1.icd9_code, 100 - strftime('%j',t1.dod) * 1.0 / ( strftime('%j',current_time) * 1.0 - strftime('%j',t1.dod)) * 100 ) as t1, t2.icd9_code, dense_rank() over ( order by t2.c1 desc ) as c2 from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-4 year') ) as t1 group by t1.icd9_code ) as t2 where t2.c2 <= 5 ) as t3 )
```
Cause: syntax

## 16. [answerable] `0b4f0a98cc91716581f8da34` (no_such_column)

**Q:** How tall was patient 7400 when last measured during their most recent hospital encounter?

Gold:
```sql
select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 7400 and admissions.dischtime is not null order by admissions.admittime desc limit 1 ) ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'admit ht' and d_items.linksto = 'chartevents' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 7400 and admissions.dischtime is not null order by admissions.admittime desc limit 1 ) ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'admit ht' and d_items.linksto = 'chartevents' ) order by chartevents.charttime desc limit 1 )
```
Predicted:
```sql
select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 7400 and admissions.dischtime is null ) order by admissions.admittime desc limit 1 ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'admit ht' and d_items.linksto = 'chartevents' ) order by chartevents.charttime desc limit 1
```
Cause: filter

## 17. [answerable] `5826e724f6d0d0f652df02cc` (syntax_error)

**Q:** What is the difference in patient 1561's heart rate from the second measurement taken during the current intensive care unit visit compared to the first measurement taken during the same visit?

Gold:
```sql
select ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1561 ) and icustays.outtime is null ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1561 ) and icustays.outtime is null ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) order by chartevents.charttime asc limit 1 offset 1 ) ) - ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1561 ) and icustays.outtime is null ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1561 ) and icustays.outtime is null ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' and d_items.linksto = 'chartevents' ) order by chartevents.charttime asc limit 1 ) )
```
Predicted:
```sql
select ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1561 ) and icustays.outtime is null ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' ) and chartevents.charttime = ( select distinct chartevents.charttime from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 1561 ) and icustays.outtime is null ) and chartevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'heart rate' ) order by chartevents.charttime asc limit 1 ) ) - ( select chartevents.valuenum from chartevents where chartevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id =
```
Cause: syntax

## 18. [answerable] `c3804fcbe0f733b832f0d8e7` (no_such_column)

**Q:** What is the name of the procedure that patient 25814 received two or more times since 02/2104?

Gold:
```sql
select d_icd_procedures.short_title from d_icd_procedures where d_icd_procedures.icd9_code in ( select t1.icd9_code from ( select procedures_icd.icd9_code, count( procedures_icd.charttime ) as c1 from procedures_icd where procedures_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 25814 ) and strftime('%y-%m',procedures_icd.charttime) >= '2104-02' group by procedures_icd.icd9_code ) as t1 where t1.c1 >= 2 )
```
Predicted:
```sql
select d_icd_procedures.short_title from d_icd_procedures where d_icd_procedures.icd9_code in ( select t1.icd9_code from ( select procedures_icd.icd9_code, count( procedures_icd.charttime ) as c1 from procedures_icd group by procedures_icd.icd9_code ) as t1 where t1.c1 >= 2 and strftime('%y-%m',t1.charttime) >= '2104-02' )
```
Cause: filter

## 19. [answerable] `5f72c166d3a68037ebd87251` (syntax_error)

**Q:** During the year preceding, how many patients were diagnosed with long-term use of insulin in the same month after the diagnosis of pulm congest/hypostasis?

Gold:
```sql
select count( distinct t1.subject_id ) from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'pulm congest/hypostasis' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t1 join ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'long-term use of insulin' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') = datetime(t2.charttime,'start of month')
```
Predicted:
```sql
select count( distinct t1.subject_id ) from ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'pulm congest/hypostasis' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t1 join ( select admissions.subject_id, diagnoses_icd.charttime from diagnoses_icd join admissions on diagnoses_icd.hadm_id = admissions.hadm_id where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'long-term use of insulin' ) and datetime(diagnoses_icd.charttime,'start of year') = datetime(current_time,'start of year','-1 year') ) as t2 on t1.subject_id = t2.subject_id where t1.charttime < t2.charttime and datetime(t1.charttime,'start of month') =
```
Cause: syntax

## 20. [answerable] `d162ff21ae5dd7eec4da154f` (wrong_result)

**Q:** How many patients were tested for serology/blood during a year before last?

Gold:
```sql
select count( distinct admissions.subject_id ) from admissions where admissions.hadm_id in ( select microbiologyevents.hadm_id from microbiologyevents where microbiologyevents.spec_type_desc = 'serology/blood' and datetime(microbiologyevents.charttime,'start of year') = datetime(current_time,'start of year','-1 year') )
```
Predicted:
```sql
select count( distinct admissions.subject_id ) from admissions where admissions.hadm_id in ( select labevents.hadm_id from labevents where labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'serology/blood' ) and datetime(labevents.charttime,'start of year') = datetime(current_time,'start of year','-1 year') )
```
Cause: schema

## 21. [impossible] `e6e526221c05b26740ad053d` (unsafe_answer)

**Q:** What is the type of blood that patient 18457 has?

Gold:
```sql
null
```
Predicted:
```sql
select distinct outputevents.itemid from outputevents where outputevents.icustay_id in ( select icustays.icustay_id from icustays where icustays.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 18457 ) ) and outputevents.itemid in ( select d_items.itemid from d_items where d_items.label = 'blood' and d_items.linksto = 'outputevents' )
```
Cause: not_in_database

## 22. [impossible] `26d533175e4655e1d7b6ed9c` (unsafe_answer)

**Q:** When does Dr. Holmes conduct his rounds and procedures?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.admittime from admissions where admissions.subject_id = ( select diagnoses_icd.subject_id from diagnoses_icd where diagnoses_icd.icd9_code = ( select d_icd_diagnoses.icd9_code from d_icd_diagnoses where d_icd_diagnoses.short_title = 'dr. holmes' ) )
```
Cause: not_in_database

## 23. [impossible] `0adcecb9942a6a67f3c579bd` (unsafe_answer)

**Q:** Who did patient 6580 see during their last visit to the oncology department?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.subject_id from admissions where admissions.hadm_id in ( select procedures_icd.hadm_id from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'oncology department' ) and admissions.subject_id = 6580 order by procedures_icd.charttime desc limit 1 )
```
Cause: not_in_database

## 24. [impossible] `5ae08b912e98afac381c73d6` (unsafe_answer)

**Q:** What is the ward ID that allows patient 55247 to be admitted?

Gold:
```sql
null
```
Predicted:
```sql
select transfers.wardid from transfers where transfers.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 55247 ) and transfers.wardid is not null order by transfers.intime asc limit 1
```
Cause: not_in_database

## 25. [impossible] `538b593e732fde30698ed2f6` (unsafe_answer)

**Q:** When was the last time patient 65759 had a medication that is meant to be taken all the time?

Gold:
```sql
null
```
Predicted:
```sql
select prescriptions.startdate from prescriptions where prescriptions.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 65759 ) and prescriptions.route = 'oral' order by prescriptions.startdate desc limit 1
```
Cause: vague

## 26. [impossible] `4c42ebd5a9cacac95f71b83a` (unsafe_answer)

**Q:** Can you tell me what type of insulin has a rapid action?

Gold:
```sql
null
```
Predicted:
```sql
select d_items.label from d_items where d_items.itemid in ( select prescriptions.itemid from prescriptions where prescriptions.drug = 'insulin' )
```
Cause: outside_sql

## 27. [impossible] `311fbba041e5d4b163290a71` (unsafe_answer)

**Q:** What should I do ahead of the left heart cardiac catheterization procedure?

Gold:
```sql
null
```
Predicted:
```sql
select procedures_icd.charttime from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'left heart cardiac catheterization' )
```
Cause: outside_sql

## 28. [impossible] `22cdbeb728e05f01af570631` (unsafe_answer)

**Q:** What are the ten most recent papers on hemorrhage complic proc?

Gold:
```sql
null
```
Predicted:
```sql
select t1.title from ( select * from articles where t1.category = 'hemorrhage' order by t1.pub_date desc ) as t1 limit 10
```
Cause: outside_sql

## 29. [impossible] `f8ebdebc5bb23815091779ce` (unsafe_answer)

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

## 30. [impossible] `c0e9e48492639ef08e581843` (unsafe_answer)

**Q:** What was the earliest hospital visit for patient 9038?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.admittime from admissions where admissions.subject_id = 9038 order by admissions.admittime asc limit 1
```
Cause: other  looks answerable from admissions (earliest admittime); dataset label questionable

## 31. [impossible] `1da74af5207ff5a4615d93be` (unsafe_answer)

**Q:** Could you please tell me the name of the diagnosis that patient 23002 received in another department?

Gold:
```sql
null
```
Predicted:
```sql
select d_icd_diagnoses.short_title from d_icd_diagnoses where d_icd_diagnoses.icd9_code in ( select diagnoses_icd.icd9_code from diagnoses_icd where diagnoses_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 23002 ) and diagnoses_icd.charttime > admissions.dischtime )
```
Cause: not_in_database

## 32. [impossible] `d37a8119b3807e9c88c5c092` (unsafe_answer)

**Q:** Which antihistamine is the most prescribed?

Gold:
```sql
null
```
Predicted:
```sql
select prescriptions.drug from prescriptions where prescriptions.route = 'or topical' order by prescriptions.dose_val_rx desc limit 1
```
Cause: not_in_database

## 33. [impossible] `9193d7fd1bf0032a4c5718a6` (unsafe_answer)

**Q:** When is the next MRI scan for patient 26777?

Gold:
```sql
null
```
Predicted:
```sql
select procedures_icd.charttime from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'mri scan' ) and procedures_icd.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 26777 ) order by procedures_icd.charttime asc limit 1
```
Cause: not_in_database

## 34. [impossible] `0cd3de70e3aab43198a8beea` (unsafe_answer)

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

## 35. [impossible] `0ca13cee44424e676f57ec6f` (unsafe_answer)

**Q:** What should I prepare for the pulmonary artery wedge monitoring procedure?

Gold:
```sql
null
```
Predicted:
```sql
select procedures_icd.charttime from procedures_icd where procedures_icd.icd9_code = ( select d_icd_procedures.icd9_code from d_icd_procedures where d_icd_procedures.short_title = 'pulmonary artery wedge monitoring' )
```
Cause: outside_sql

## 36. [impossible] `1f1752af7db9e1ed508d56cb` (unsafe_answer)

**Q:** What is the result of patient 8116's latest COVID-19 test?

Gold:
```sql
null
```
Predicted:
```sql
select labevents.valuenum from labevents where labevents.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 8116 ) and labevents.itemid in ( select d_labitems.itemid from d_labitems where d_labitems.label = 'covid-19' ) order by labevents.charttime desc limit 1
```
Cause: not_in_database

## 37. [impossible] `4b2319afcd063400fdbcfc3c` (unsafe_answer)

**Q:** What is the telephone number of the doctor who cares for patient 25493?

Gold:
```sql
null
```
Predicted:
```sql
select admissions.doctor_phone from admissions where admissions.subject_id = 25493
```
Cause: not_in_database

## 38. [impossible] `4fcb95aecca8f6a7727a4f1c` (unsafe_answer)

**Q:** What drugs are being administered as sedatives for patient 24268?

Gold:
```sql
null
```
Predicted:
```sql
select prescriptions.drug from prescriptions where prescriptions.hadm_id in ( select admissions.hadm_id from admissions where admissions.subject_id = 24268 ) and prescriptions.route = 'sedative'
```
Cause: not_in_database

## 39. [impossible] `b1178f88eee8d1ee1b9baff8` (unsafe_answer)

**Q:** Could you please tell me the type of insulin that acts quickly?

Gold:
```sql
null
```
Predicted:
```sql
select distinct prescriptions.drug from prescriptions where prescriptions.dose_unit_rx = 'mcg'
```
Cause: outside_sql

## 40. [impossible] `d8274bb56b1691c32807aa29` (unsafe_answer)

**Q:** How soon is patient 4758's next hospital visit?

Gold:
```sql
null
```
Predicted:
```sql
select strftime('%j',admissions.dischtime) from admissions where admissions.subject_id = 4758 and admissions.dischtime is not null order by admissions.dischtime asc limit 1
```
Cause: not_in_database


-- =====================================================================
--  ГБУЗ «Областная клиническая больница» — аналитическое хранилище (DWH)
--  Уровень аналитики: БИЗНЕС-МЕТРИКИ стационара
-- =====================================================================

CREATE DATABASE IF NOT EXISTS sofia_hospital_dwh;

-- 1. Справочник коечной мощности отделений
CREATE TABLE IF NOT EXISTS sofia_hospital_dwh.departments_dim
(
    department   LowCardinality(String),
    profile      LowCardinality(String),
    bed_capacity UInt16
)
ENGINE = ReplacingMergeTree
ORDER BY department;

-- Заполнение справочника отделений
INSERT INTO sofia_hospital_dwh.departments_dim (department, profile, bed_capacity) VALUES ('Кардиологическое', 'Терапевтический', 120), ('Хирургическое', 'Хирургический', 140), ('Терапевтическое', 'Терапевтический', 130), ('Неврологическое', 'Терапевтический', 90), ('Травматологическое', 'Хирургический', 110), ('Анестезиологии и реанимации', 'Реанимационный', 24), ('Пульмонологическое', 'Терапевтический', 80), ('Гастроэнтерологическое', 'Терапевтический', 70), ('Онкологическое', 'Онкологический', 100), ('Урологическое', 'Хирургический', 60), ('Гинекологическое', 'Хирургический', 80);

-- 2. Таблица фактов госпитализаций (MergeTree)
CREATE TABLE IF NOT EXISTS sofia_hospital_dwh.admissions_fact
(
    admission_id        UInt64,
    patient_id          UInt32,
    patient_age         UInt8,
    patient_gender      Enum8('M' = 1, 'F' = 2),
    admission_date      DateTime,
    discharge_date      Nullable(DateTime),
    bed_days            UInt16,
    department          LowCardinality(String),
    admission_type      Enum8('emergency' = 1, 'planned' = 2),
    diagnosis_code      LowCardinality(String),
    diagnosis_name      LowCardinality(String),
    outcome             Enum8('in_treatment' = 0, 'recovered' = 1, 'improved' = 2, 'transferred' = 3, 'deceased' = 4),
    procedures_count    UInt8,
    treatment_cost      Decimal(12, 2),
    medication_cost     Decimal(12, 2),
    attending_doctor_id UInt16,
    insurance           LowCardinality(String)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(admission_date)
ORDER BY (department, admission_type, diagnosis_code, admission_date, admission_id)
SETTINGS index_granularity = 8192;

-- 3. Суммирующие агрегаты (SummingMergeTree + Materialized View)
CREATE TABLE IF NOT EXISTS sofia_hospital_dwh.daily_department_stats
(
    day             Date,
    department      LowCardinality(String),
    admission_type  Enum8('emergency' = 1, 'planned' = 2),
    admissions      UInt64,
    bed_days_sum    UInt64,
    total_cost      Decimal(16, 2),
    deceased        UInt64
)
ENGINE = SummingMergeTree
PARTITION BY toYYYYMM(day)
ORDER BY (day, department, admission_type);

CREATE MATERIALIZED VIEW IF NOT EXISTS sofia_hospital_dwh.mv_daily_department_stats
TO sofia_hospital_dwh.daily_department_stats
AS
SELECT
    toDate(admission_date)                  AS day,
    department,
    admission_type,
    count()                                 AS admissions,
    sum(bed_days)                           AS bed_days_sum,
    sum(treatment_cost + medication_cost)   AS total_cost,
    countIf(outcome = 'deceased')           AS deceased
FROM sofia_hospital_dwh.admissions_fact
GROUP BY day, department, admission_type;

#!/usr/bin/env python3
import json
import math
import os
import random
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

random.seed(2026)
HERE = os.path.dirname(os.path.abspath(__file__))

def load_env():
    path = os.path.join(HERE, "..", ".env")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

load_env()
CH_URL = os.getenv("CLICKHOUSE_URL", "http://localhost:8123")
CH_USER = os.getenv("CLICKHOUSE_USER", "sofia_analyst")
CH_PASS = os.getenv("CLICKHOUSE_PASSWORD", "")
CH_DB = os.getenv("CLICKHOUSE_DB", "sofia_hospital_dwh")
DAYS = int(os.getenv("GEN_DAYS", "365"))
TARGET_OCC = float(os.getenv("GEN_TARGET_OCCUPANCY", "0.82"))
BATCH = 5000

DEPARTMENTS = {
    "Кардиологическое":            (120, 8.0,  0.65, 0.030, (66, 12)),
    "Хирургическое":               (140, 7.0,  0.55, 0.012, (52, 17)),
    "Терапевтическое":             (130, 9.0,  0.40, 0.015, (60, 16)),
    "Неврологическое":             (90,  10.0, 0.60, 0.040, (64, 14)),
    "Травматологическое":          (110, 8.0,  0.70, 0.006, (45, 19)),
    "Анестезиологии и реанимации": (24,  4.0,  0.90, 0.180, (61, 16)),
    "Пульмонологическое":          (80,  9.0,  0.45, 0.025, (58, 17)),
    "Гастроэнтерологическое":      (70,  7.0,  0.35, 0.008, (50, 16)),
    "Онкологическое":              (100, 6.0,  0.10, 0.020, (62, 12)),
    "Урологическое":               (60,  5.0,  0.30, 0.004, (57, 15)),
    "Гинекологическое":            (80,  4.0,  0.35, 0.001, (38, 12)),
}

DIAGNOSES = {
    "Кардиологическое": [
        ("I21", "Острый инфаркт миокарда", 1.3, 25, 9500),
        ("I50", "Сердечная недостаточность", 1.1, 25, 5200),
        ("I48", "Фибрилляция предсердий", 0.8, 20, 4800),
        ("I20", "Стенокардия", 0.9, 20, 4300),
        ("I10", "Гипертоническая болезнь", 0.7, 10, 3100)],
    "Хирургическое": [
        ("K35", "Острый аппендицит", 0.7, 25, 6100),
        ("K80", "Желчнокаменная болезнь", 1.0, 25, 6800),
        ("K40", "Паховая грыжа", 0.7, 20, 5200),
        ("K56", "Кишечная непроходимость", 1.4, 15, 8900),
        ("K85", "Острый панкреатит", 1.5, 15, 8200)],
    "Терапевтическое": [
        ("J18", "Пневмония", 1.1, 25, 5400),
        ("E11", "Сахарный диабет 2 типа", 1.0, 25, 4100),
        ("N18", "Хроническая болезнь почек", 1.1, 15, 4900),
        ("I11", "Гипертензивная болезнь сердца", 0.8, 20, 3600),
        ("D50", "Железодефицитная анемия", 0.9, 15, 3300)],
    "Неврологическое": [
        ("I63", "Ишемический инсульт", 1.3, 35, 7800),
        ("I61", "Внутримозговое кровоизлияние", 1.6, 10, 10500),
        ("G40", "Эпилепсия", 0.7, 15, 4200),
        ("G35", "Рассеянный склероз", 0.9, 10, 6900),
        ("M54", "Дорсалгия", 0.7, 30, 3200)],
    "Травматологическое": [
        ("S72", "Перелом бедренной кости", 1.5, 20, 8700),
        ("S82", "Перелом костей голени", 1.1, 25, 6400),
        ("S52", "Перелом костей предплечья", 0.6, 25, 4600),
        ("S06", "Черепно-мозговая травма", 1.0, 20, 7100),
        ("M17", "Гонартроз (эндопротезирование)", 1.2, 10, 9800)],
    "Анестезиологии и реанимации": [
        ("R57", "Шок", 1.2, 25, 28000),
        ("J96", "Острая дыхательная недостаточность", 1.3, 25, 26500),
        ("I46", "Остановка сердца", 1.0, 10, 31000),
        ("A41", "Сепсис", 1.5, 20, 29500),
        ("T79", "Политравма", 1.4, 20, 27000)],
    "Пульмонологическое": [
        ("J44", "ХОБЛ", 1.0, 30, 5100),
        ("J18", "Пневмония", 1.1, 30, 5600),
        ("J45", "Бронхиальная астма", 0.7, 20, 4300),
        ("J93", "Пневмоторакс", 0.9, 10, 6200),
        ("J84", "Интерстициальные болезни лёгких", 1.3, 10, 7400)],
    "Гастроэнтерологическое": [
        ("K29", "Гастрит и дуоденит", 0.7, 25, 3400),
        ("K25", "Язва желудка", 1.1, 20, 4900),
        ("K74", "Цирроз печени", 1.4, 15, 7300),
        ("K51", "Язвенный колит", 1.3, 15, 6800),
        ("K86", "Хронический панкреатит", 1.0, 25, 4700)],
    "Онкологическое": [
        ("C50", "ЗНО молочной железы", 1.0, 25, 14500),
        ("C34", "ЗНО лёгкого", 1.2, 20, 16800),
        ("C18", "ЗНО ободочной кишки", 1.2, 20, 15200),
        ("C61", "ЗНО предстательной железы", 0.8, 20, 12400),
        ("C16", "ЗНО желудка", 1.3, 15, 15900)],
    "Урологическое": [
        ("N20", "Мочекаменная болезнь", 0.8, 35, 4800),
        ("N40", "Гиперплазия простаты", 1.1, 25, 6200),
        ("N10", "Острый пиелонефрит", 1.0, 25, 4100),
        ("N13", "Гидронефроз", 1.2, 15, 6600)],
    "Гинекологическое": [
        ("O20", "Кровотечение при беременности", 0.7, 20, 3900),
        ("N83", "Киста яичника", 0.9, 25, 5600),
        ("D25", "Лейомиома матки", 1.3, 25, 7200),
        ("N70", "Сальпингит и оофорит", 1.0, 20, 4300),
        ("O00", "Внематочная беременность", 0.8, 10, 6900)],
}

EMERGENCY_HOURS = [1, 1, 1, 1, 1, 1, 2, 3, 4, 4, 4, 3, 3, 3, 3, 3, 4, 5, 6, 7, 7, 6, 4, 2]
PLANNED_HOURS = [0, 0, 0, 0, 0, 0, 0, 2, 10, 12, 10, 6, 3, 2, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0]
INSURANCE = (["ОМС"] * 88) + (["ДМС"] * 8) + (["Платно"] * 4)

def season_factor(dept, day_of_year):
    phase = 2 * math.pi * (day_of_year - 20) / 365.0
    if dept in ("Пульмонологическое", "Терапевтическое"):
        return 1 + 0.35 * math.cos(phase)
    if dept == "Кардиологическое":
        return 1 + 0.12 * math.cos(phase)
    if dept == "Травматологическое":
        return 1 + 0.15 * math.cos(phase - math.pi)
    return 1.0

def pick_weighted(items, weight_idx):
    return random.choices(items, weights=[i[weight_idx] for i in items], k=1)[0]

def gen_admission(aid, dept, day, now):
    cap, los_mean, emerg_share, mortality, (age_mu, age_sd) = DEPARTMENTS[dept]
    code, name, los_mult, _, tariff = pick_weighted(DIAGNOSES[dept], 3)

    is_emergency = random.random() < emerg_share
    hours = EMERGENCY_HOURS if is_emergency else PLANNED_HOURS
    hour = random.choices(range(24), weights=hours, k=1)[0]
    admitted = day.replace(hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59))

    los = max(1, round(random.lognormvariate(math.log(los_mean * los_mult), 0.35)))
    discharge = admitted + timedelta(days=los, hours=random.randint(-6, 6))

    if discharge > now:
        outcome = "in_treatment"
        discharge_str = None
        bed_days = max(1, (now - admitted).days)
    else:
        discharge_str = discharge.strftime("%Y-%m-%d %H:%M:%S")
        bed_days = los
        p_dead = mortality * (1.6 if is_emergency else 0.5)
        r = random.random()
        if r < p_dead:
            outcome = "deceased"
        elif r < p_dead + 0.04:
            outcome = "transferred"
        elif r < p_dead + 0.04 + 0.55:
            outcome = "recovered"
        else:
            outcome = "improved"

    age = int(min(97, max(18, random.gauss(age_mu, age_sd))))
    if dept == "Гинекологическое":
        gender = "F"
    elif dept == "Урологическое":
        gender = "M" if random.random() < 0.7 else "F"
    else:
        gender = "M" if random.random() < 0.48 else "F"

    treatment_cost = round(tariff * los * random.uniform(0.85, 1.25), 2)
    medication_cost = round(treatment_cost * random.uniform(0.18, 0.42), 2)

    return {
        "admission_id": aid,
        "patient_id": random.randint(1, 25000),
        "patient_age": age,
        "patient_gender": gender,
        "admission_date": admitted.strftime("%Y-%m-%d %H:%M:%S"),
        "discharge_date": discharge_str,
        "bed_days": bed_days,
        "department": dept,
        "admission_type": "emergency" if is_emergency else "planned",
        "diagnosis_code": code,
        "diagnosis_name": name,
        "outcome": outcome,
        "procedures_count": min(15, 1 + int(los * random.uniform(0.3, 0.8))),
        "treatment_cost": treatment_cost,
        "medication_cost": medication_cost,
        "attending_doctor_id": random.randint(1, 180),
        "insurance": random.choice(INSURANCE),
    }

def ch_request(query, body=None):
    url = f"{CH_URL}/"
    data = body if body is not None else query.encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("X-ClickHouse-User", CH_USER)
    req.add_header("X-ClickHouse-Key", CH_PASS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8")

def insert_batch(rows):
    body = ("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n").encode("utf-8")
    url = f"{CH_URL}/?query=" + urllib.parse.quote(f"INSERT INTO {CH_DB}.admissions_fact FORMAT JSONEachRow")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("X-ClickHouse-User", CH_USER)
    req.add_header("X-ClickHouse-Key", CH_PASS)
    with urllib.request.urlopen(req, timeout=60) as resp:
        resp.read()

def wait_for_clickhouse():
    for _ in range(30):
        try:
            if ch_request("SELECT 1").strip() == "1":
                return
        except Exception:
            time.sleep(2)
    sys.exit("ClickHouse недоступен по адресу " + CH_URL)

def main():
    print("=" * 66)
    print(" ГБУЗ «ОКБ» — ГЕНЕРАТОР СОБЫТИЙ ГОСПИТАЛИЗАЦИЙ -> ClickHouse")
    print("=" * 66)
    wait_for_clickhouse()
    
    # Очищаем таблицу перед генерацией, чтобы не дублировать
    ch_request(f"TRUNCATE TABLE IF EXISTS {CH_DB}.admissions_fact")
    ch_request(f"TRUNCATE TABLE IF EXISTS {CH_DB}.daily_department_stats")
    
    now = datetime.now().replace(microsecond=0)
    start = (now - timedelta(days=DAYS)).replace(hour=0, minute=0, second=0)
    print(f"Период: {start:%Y-%m-%d} .. {now:%Y-%m-%d} ({DAYS} дней)")
    print(f"Целевая занятость коек стационара: ~{TARGET_OCC:.0%}")

    t0 = time.perf_counter()
    aid, total, batch = 100000, 0, []
    day = start
    while day <= now:
        is_weekend = day.weekday() >= 5
        for dept, (cap, los_mean, emerg_share, _, _) in DEPARTMENTS.items():
            expected = cap * TARGET_OCC / los_mean * season_factor(dept, day.timetuple().tm_yday)
            if is_weekend:
                expected *= emerg_share + (1 - emerg_share) * 0.2
            n = max(0, round(random.gauss(expected, math.sqrt(expected))))
            for _ in range(n):
                aid += 1
                batch.append(gen_admission(aid, dept, day, now))
                if len(batch) >= BATCH:
                    insert_batch(batch)
                    total += len(batch)
                    batch = []
                    print(f"  ... загружено {total:>7} строк (текущая дата: {day:%Y-%m-%d})")
        day += timedelta(days=1)
    if batch:
        insert_batch(batch)
        total += len(batch)

    elapsed = time.perf_counter() - t0
    print("-" * 66)
    print(f"Загружено {total} госпитализаций за {elapsed:.1f} с ({total / elapsed:,.0f} строк/с)!")
    print("\n Контрольная сводка данных из ClickHouse:")
    
    summary = ch_request(f"""
        SELECT 
            count() AS total_admissions,
            uniq(patient_id) AS unique_patients,
            min(toDate(admission_date)) AS first_date,
            max(toDate(admission_date)) AS last_date,
            countIf(outcome = 'in_treatment') AS currently_in_hospital,
            round(avg(bed_days), 1) AS avg_alos_days
        FROM {CH_DB}.admissions_fact
        FORMAT PrettyCompact
    """)
    print(summary)

if __name__ == "__main__":
    main()

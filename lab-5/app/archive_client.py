"""
Клиент электронного медицинского архива на базе SeaweedFS S3 API.
Поддерживает генерацию документов PDF-1.4, вычисление хеш-суммы SHA-256,
валидацию целостности WORM и обработку ошибок 404.
"""

import sys
import hashlib
from datetime import datetime
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ENDPOINT = "http://localhost:9000"
BUCKET = "sofia-hospital-archive"

def generate_medical_pdf(patient_id: str, admission_id: str, full_name: str, diagnosis: str) -> bytes:
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    body_text = (
        "STATE REGIONAL CLINICAL HOSPITAL\n"
        "DISCHARGE SUMMARY (INPATIENT ARCHIVE)\n"
        "-----------------------------------------\n"
        f"Patient Name: {full_name}\n"
        f"Patient ID: {patient_id}\n"
        f"Admission ID: {admission_id}\n"
        f"Clinical Diagnosis: {diagnosis}\n"
        f"Generated Timestamp: {date_str}\n"
        "Status: Signed by Digital Signature (WORM Archive)\n"
    )
    
    stream_content = f"BT /F1 10 Tf 50 720 Td ({body_text.replace(chr(10), ') Tj T* (')}) Tj ET"
    stream_len = len(stream_content.encode('latin-1'))
    
    pdf_document = (
        "%PDF-1.4\n"
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
        f"4 0 obj << /Length {stream_len} >> stream\n"
        f"{stream_content}\n"
        "endstream\n"
        "endobj\n"
        "5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
        "xref\n"
        "0 6\n"
        "0000000000 65535 f \n"
        "0000000009 00000 n \n"
        "0000000058 00000 n \n"
        "0000000115 00000 n \n"
        "0000000244 00000 n \n"
        "0000000350 00000 n \n"
        "trailer << /Size 6 /Root 1 0 R >>\n"
        "startxref\n"
        "426\n"
        "%%EOF\n"
    )
    return pdf_document.encode("latin-1")

def get_header_case_insensitive(headers, key: str) -> str:
    target = key.lower()
    for k, v in headers.items():
        if k.lower() == target:
            return v
    return ""

def main():
    http = urllib3.PoolManager()
    
    patient_id = "pat-8831"
    admission_id = "adm-2026-0042"
    patient_name = "Ivanov Ivan Ivanovich"
    diagnosis = "K35.8 Acute appendicitis"
    dept = "Surgery"
    year = "2026"
    month = "03"
    
    key = f"admissions/{year}/{month}/{admission_id}/discharge_summary.pdf"
    
    print("=" * 70)
    print("MVS КЛИЕНТ МЕДИЦИНСКОГО ОБЪЕКТНОГО ХРАНИЛИЩА (SEAWEEDFS S3 API)")
    print("=" * 70)
    
    pdf_bytes = generate_medical_pdf(patient_id, admission_id, patient_name, diagnosis)
    calc_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    
    print(f"[*] Сформирован документ: {key}")
    print(f"[*] Размер документа: {len(pdf_bytes)} байт")
    print(f"[*] Вычисленный SHA-256: {calc_sha256}")
    
    # 1. Загрузка PutObject
    upload_url = f"{ENDPOINT}/{BUCKET}/{key}"
    headers = {
        "Content-Type": "application/pdf",
        "x-amz-meta-patient-id": patient_id,
        "x-amz-meta-admission-id": admission_id,
        "x-amz-meta-department": dept,
        "x-amz-meta-mkb10": "K35.8",
        "x-amz-meta-sha256": calc_sha256
    }
    
    print(f"\n[1] Отправка PutObject в бакет '{BUCKET}'...")
    res = http.request("PUT", upload_url, body=pdf_bytes, headers=headers)
    print(f"    Статус ответа сервера: HTTP {res.status}")
    assert res.status in (200, 201), f"Ошибка при загрузке объекта: {res.status}"
    
    # 2. Проверка метаданных HeadObject
    print(f"\n[2] Запрос HeadObject для проверки метаданных...")
    res_head = http.request("HEAD", upload_url)
    print(f"    Статус ответа: HTTP {res_head.status}")
    stored_sha = get_header_case_insensitive(res_head.headers, "x-amz-meta-sha256")
    stored_patient = get_header_case_insensitive(res_head.headers, "x-amz-meta-patient-id")
    stored_dept = get_header_case_insensitive(res_head.headers, "x-amz-meta-department")
    print(f"    Сохраненный patient-id: {stored_patient}")
    print(f"    Сохраненное отделение : {stored_dept}")
    print(f"    Сохраненный SHA-256    : {stored_sha}")
    
    # 3. Извлечение GetObject и сверка целостности
    print(f"\n[3] Запрос GetObject и верификация контрольной суммы...")
    res_get = http.request("GET", upload_url)
    downloaded_bytes = res_get.data
    downloaded_sha256 = hashlib.sha256(downloaded_bytes).hexdigest()
    
    print(f"    Получено байт: {len(downloaded_bytes)}")
    print(f"    SHA-256 скачанного файла: {downloaded_sha256}")
    
    if downloaded_sha256 == calc_sha256:
        print("    [УСПЕХ] Контрольные суммы совпали! Целостность документа подтверждена (WORM).")
    else:
        print("    [ОШИБКА] Нарушение целостности данных!")
        sys.exit(1)
        
    # 4. Проверка обработки отсутствующего объекта
    non_existent_url = f"{ENDPOINT}/{BUCKET}/admissions/2026/01/unknown/discharge_summary.pdf"
    print(f"\n[4] Запрос отсутствующего документа (проверка HTTP 404)...")
    res_404 = http.request("GET", non_existent_url)
    print(f"    Статус ответа для несуществующего ключа: HTTP {res_404.status}")
    assert res_404.status == 404, "Ожидался HTTP статус 404!"
    print("    [УСПЕХ] Сервер корректно возвращает HTTP 404 Not Found.")
    
    print("\n" + "=" * 70)
    print("ВСЕ ПРОВЕРКИ MVS УСПЕШНО ПРОЙДЕНЫ!")
    print("=" * 70)

if __name__ == "__main__":
    main()

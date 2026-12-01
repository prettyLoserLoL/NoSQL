"""
Генератор непрерывной нагрузки на SeaweedFS S3 для фиксации на дашборде Grafana.
Работает 45 секунд в 12 параллельных потоках (PUT + GET).
"""
import time
import uuid
import threading
import urllib3

urllib3.disable_warnings()

ENDPOINT = "http://localhost:9000"
BUCKET = "sofia-hospital-archive"
DURATION_SEC = 45
CONCURRENCY = 12

stop_flag = False
request_count = 0
lock = threading.Lock()

# 1 КБ фиктивного PDF
DUMMY_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n" * 15

def worker():
    global request_count
    http = urllib3.PoolManager(maxsize=10)
    
    while not stop_flag:
        doc_id = f"test-load-{uuid.uuid4().hex[:8]}"
        url = f"{ENDPOINT}/{BUCKET}/load-test/{doc_id}.pdf"
        headers = {
            "Content-Type": "application/pdf",
            "x-amz-meta-patient-id": "load-tester",
            "x-amz-meta-type": "discharge_summary"
        }
        try:
            # PUT
            r1 = http.request("PUT", url, body=DUMMY_PDF, headers=headers, timeout=2.0)
            # GET
            r2 = http.request("GET", url, timeout=2.0)
            if r1.status in (200, 201) and r2.status == 200:
                with lock:
                    request_count += 2
        except Exception:
            pass

print("=" * 70)
print(f"[*] ЗАПУСК ЖИВОЙ НАГРУЗКИ НА {DURATION_SEC} СЕКУНД ({CONCURRENCY} ПОТОКОВ)...")
print("[*] Переключитесь в окно браузера с Grafana и наблюдайте за графиками!")
print("=" * 70)

threads = [threading.Thread(target=worker, daemon=True) for _ in range(CONCURRENCY)]
for t in threads:
    t.start()

start_time = time.time()
while True:
    elapsed = int(time.time() - start_time)
    remaining = DURATION_SEC - elapsed
    if remaining <= 0:
        break
    with lock:
        current_reqs = request_count
    rps = int(current_reqs / (elapsed + 0.1))
    print(f"\r[Прогресс: {elapsed:02d}/{DURATION_SEC} сек] Выполнено запросов: {current_reqs} | Скорость: ~{rps} req/s ...", end="", flush=True)
    time.sleep(1)

stop_flag = True
for t in threads:
    t.join(timeout=1.0)

print(f"\n\n[ГОТОВО] Нагрузочный цикл завершен! Всего выполнено: {request_count} S3 операций.")

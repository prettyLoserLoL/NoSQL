import urllib.request
import urllib.error
import time
import statistics
import concurrent.futures
from datetime import datetime

S3_ENDPOINT = "http://localhost:9000"
BUCKET = "sofia-hospital-archive"
TOTAL_REQUESTS = 600

def generate_sample_pdf(doc_id: int) -> bytes:
    content = f"Medical Record #{doc_id} - GBUZ OKB Archive - {time.time()}".encode()
    pdf = (
        b"%PDF-1.4\n1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n"
        b"2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj\n"
        b"3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R>> endobj\n"
        b"4 0 obj <</Length " + str(len(content)).encode() + b">> stream\n" +
        content + b"\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f \n"
        b"trailer <</Size 5 /Root 1 0 R>>\nstartxref\n250\n%%EOF\n"
    )
    return pdf

def put_worker(doc_id: int):
    key = f"benchmark/doc_{doc_id}.pdf"
    data = generate_sample_pdf(doc_id)
    url = f"{S3_ENDPOINT}/{BUCKET}/{key}"
    start = time.perf_counter()
    req = urllib.request.Request(url, data=data, method="PUT")
    req.add_header("Content-Type", "application/pdf")
    req.add_header("x-amz-meta-doc-id", str(doc_id))
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            elapsed = (time.perf_counter() - start) * 1000.0
            return True, elapsed, key
    except Exception:
        elapsed = (time.perf_counter() - start) * 1000.0
        return False, elapsed, key

def get_worker(key: str):
    url = f"{S3_ENDPOINT}/{BUCKET}/{key}"
    start = time.perf_counter()
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            _ = resp.read()
            elapsed = (time.perf_counter() - start) * 1000.0
            return True, elapsed
    except Exception:
        elapsed = (time.perf_counter() - start) * 1000.0
        return False, elapsed

def run_suite(workers: int, count: int):
    print(f"\n---> Тестирование с параллельностью (Concurrency) = {workers} потоков...")
    
    # --- ТЕСТ PUT (ЗАПИСЬ) ---
    keys = []
    latencies_put = []
    errors_put = 0
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(put_worker, i) for i in range(count)]
        for f in concurrent.futures.as_completed(futures):
            ok, lat, key = f.result()
            latencies_put.append(lat)
            if ok:
                keys.append(key)
            else:
                errors_put += 1
    total_time_put = time.perf_counter() - t0
    rps_put = count / total_time_put
    avg_put = statistics.mean(latencies_put)
    p95_put = statistics.quantiles(latencies_put, n=100)[94] if len(latencies_put) >= 100 else max(latencies_put)

    # --- ТЕСТ GET (ЧТЕНИЕ) ---
    latencies_get = []
    errors_get = 0
    t0_get = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(get_worker, keys[i % len(keys)]) for i in range(count)]
        for f in concurrent.futures.as_completed(futures):
            ok, lat = f.result()
            latencies_get.append(lat)
            if not ok:
                errors_get += 1
    total_time_get = time.perf_counter() - t0_get
    rps_get = count / total_time_get
    avg_get = statistics.mean(latencies_get)
    p95_get = statistics.quantiles(latencies_get, n=100)[94] if len(latencies_get) >= 100 else max(latencies_get)

    return {
        "workers": workers,
        "put_rps": rps_put, "put_avg": avg_put, "put_p95": p95_put, "put_err": errors_put,
        "get_rps": rps_get, "get_avg": avg_get, "get_p95": p95_get, "get_err": errors_get
    }

def main():
    print("=" * 75)
    print("ГБУЗ «ОКБ» — НАГРУЗОЧНОЕ ТЕСТИРОВАНИЕ АРХИВА ВЫПИСОК (S3 API)")
    print(f"Целевой объем в каждой серии: {TOTAL_REQUESTS} запросов")
    print("=" * 75)

    results = []
    for c in [1, 4, 16]:
        res = run_suite(workers=c, count=TOTAL_REQUESTS)
        results.append(res)

    print("\n" + "=" * 75)
    print("ИТОГОВАЯ СВОДНАЯ ТАБЛИЦА ПРОИЗВОДИТЕЛЬНОСТИ ОБЪЕКТНОГО ХРАНИЛИЩА")
    print("=" * 75)
    print(f"{'Потоки':^8} | {'Операция':^9} | {'RPS (req/s)':^12} | {'Avg (ms)':^10} | {'p95 (ms)':^10} | {'Ошибки':^8}")
    print("-" * 75)
    for r in results:
        print(f"{r['workers']:^8} | {'PUT (write)':^9} | {r['put_rps']:^12.1f} | {r['put_avg']:^10.2f} | {r['put_p95']:^10.2f} | {r['put_err']:^8}")
        print(f"{'':^8} | {'GET (read)':^9} | {r['get_rps']:^12.1f} | {r['get_avg']:^10.2f} | {r['get_p95']:^10.2f} | {r['get_err']:^8}")
        print("-" * 75)

if __name__ == "__main__":
    main()

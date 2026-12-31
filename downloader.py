import os
import requests
import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

class BatchDownloader:
    def __init__(self, tasks, max_workers=4, chunk_workers=4,
                 proxies=None, chunk_size=1024 * 1024, timeout=15):
        """
        :param tasks: [[url, path, sha1], ...]
        :param max_workers: 同时下载多少个文件
        :param chunk_workers: 每个文件内部的分块下载线程数
        :param proxies: dict 或 None，requests 格式，如
                        {"http": "http://127.0.0.1:7890",
                         "https": "http://127.0.0.1:7890"}
        :param chunk_size: 每个分块的字节数（默认 1MB）
        :param timeout: 单次请求超时（秒）
        """
        self.tasks = tasks
        self.max_workers = max_workers
        self.chunk_workers = chunk_workers
        self.proxies = proxies
        self.chunk_size = chunk_size
        self.timeout = timeout

        self._lock = threading.Lock()
        self.progress = {}
        self.failed_tasks = []

    def get_progress(self):
        with self._lock:
            return dict(self.progress)

    def start(self, retries=3, max_workers=None):
        workers = max_workers if max_workers is not None else self.max_workers
        with self._lock:
            self.failed_tasks.clear()

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(self._download_one, task, retries)
                       for task in self.tasks]
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception:
                    pass
        return self.failed_tasks

    # ---------- 单任务 + 重试 ----------
    def _download_one(self, task, retries):
        url, path, sha1 = task
        dest_dir = os.path.dirname(path)
        if dest_dir:
            os.makedirs(dest_dir, exist_ok=True)

        for attempt in range(1, retries + 1):
            with self._lock:
                self.progress[path] = 0.0
            try:
                self._download_file(url, path)
                if sha1:
                    actual = self._calc_sha1(path)
                    if actual.lower() != sha1.lower():
                        raise ValueError("SHA1 mismatch")
                break
            except Exception:
                if attempt < retries:
                    time.sleep(attempt)
                else:
                    with self._lock:
                        self.failed_tasks.append(task)

        with self._lock:
            self.progress.pop(path, None)

    # ---------- 探测大小 / Range ----------
    def _probe(self, url):
        try:
            r = requests.head(url, proxies=self.proxies,
                              timeout=self.timeout, allow_redirects=True)
            if r.status_code < 400:
                total = int(r.headers.get('content-length', 0))
                accept = r.headers.get('accept-ranges', '').lower()
                return total, ('bytes' in accept)
        except Exception:
            pass

        # HEAD 不可用时用 Range 0-0 探测
        try:
            r = requests.get(url, headers={'Range': 'bytes=0-0'},
                             proxies=self.proxies, timeout=self.timeout,
                             stream=True)
            status = r.status_code
            if status == 206:
                cr = r.headers.get('content-range', '')
                total = int(cr.split('/')[-1]) if '/' in cr else 0
                r.close()
                return total, True
            elif status == 200:
                total = int(r.headers.get('content-length', 0))
                r.close()
                return total, False
            r.close()
        except Exception:
            pass
        return 0, False

    # ---------- 下载（自动选择单线程/分块） ----------
    def _download_file(self, url, path):
        total_size, supports_range = self._probe(url)

        # 不支持 Range、大小未知、线程<=1、或文件太小 -> 单线程
        if (not supports_range) or total_size <= 0 \
           or self.chunk_workers <= 1 or total_size <= self.chunk_size:
            self._download_single(url, path, total_size)
            return

        # 切分 Range
        ranges = []
        start = 0
        while start < total_size:
            end = min(start + self.chunk_size - 1, total_size - 1)
            ranges.append((start, end))
            start = end + 1

        # 预分配文件
        with open(path, 'wb') as f:
            f.truncate(total_size)

        downloaded = [0]

        def download_chunk(s, e):
            headers = {'Range': f'bytes={s}-{e}'}
            with requests.get(url, headers=headers, proxies=self.proxies,
                              timeout=self.timeout, stream=True) as r:
                if r.status_code != 206:
                    raise ValueError("Server did not honor Range")
                with open(path, 'r+b') as f:
                    f.seek(s)
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            with self._lock:
                                downloaded[0] += len(chunk)
                                self.progress[path] = round(
                                    downloaded[0] / total_size * 100, 2)

        with ThreadPoolExecutor(
                max_workers=min(self.chunk_workers, len(ranges))) as ex:
            futures = [ex.submit(download_chunk, s, e) for s, e in ranges]
            for fut in as_completed(futures):
                fut.result()  # 任一分块失败 -> 抛异常 -> 整个文件重试

    def _download_single(self, url, path, total_size):
        with requests.get(url, stream=True, proxies=self.proxies,
                          timeout=self.timeout) as r:
            r.raise_for_status()
            total = total_size or int(r.headers.get('content-length', 0))
            downloaded = 0
            with open(path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        with self._lock:
                            if total > 0:
                                self.progress[path] = round(
                                    downloaded / total * 100, 2)
                            else:
                                self.progress[path] = downloaded

    def _calc_sha1(self, filepath):
        h = hashlib.sha1()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                h.update(chunk)
        return h.hexdigest()
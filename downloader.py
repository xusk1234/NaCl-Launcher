import os
import requests
import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

class BatchDownloader:
    """
    批量并发下载器（静默版）
      - 控制并发下载文件的数量
      - SHA1 可选（None 或空字符串跳过校验）
      - 可通过 get_progress() 或直接读取 .progress 实时获取进度
      - 失败自动重试，start() 返回最终失败的任务列表
    """
    def __init__(self, tasks, max_workers=4):
        """
        :param tasks: List[List[str]]，格式 [[url, path, sha1], ...]
        :param max_workers: 默认并发下载的文件数量
        """
        self.tasks = tasks
        self.max_workers = max_workers
        
        # 核心锁，用于保护进度字典和失败列表的线程安全
        self._lock = threading.Lock()
        
        # 进度字典，键为 path，值为进度（0-100 的浮点数，或已下载字节数）
        # 外部可以直接读取此属性，或者调用 get_progress() 获取安全副本
        self.progress = {}
        
        # 失败任务收集
        self.failed_tasks = []

    def get_progress(self):
        """
        安全获取当前进度副本，避免多线程遍历冲突。
        :return: dict {path: progress}
        """
        with self._lock:
            return dict(self.progress)

    def start(self, retries=3, max_workers=None):
        """
        开始批量下载（阻塞调用）。
        :param retries: 每个任务的最大重试次数
        :param max_workers: 覆盖初始化时的并发数
        :return: 最终失败的任务列表 [[url, path, sha1], ...]
        """
        workers = max_workers if max_workers is not None else self.max_workers
        
        with self._lock:
            self.failed_tasks.clear()

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(self._download_one, task, retries) for task in self.tasks]
            for future in as_completed(futures):
                # 这里捕获线程池级别未预期的异常，防止中断整个队列
                try:
                    future.result()
                except Exception:
                    pass

        return self.failed_tasks

    def _download_one(self, task, retries):
        url, path, sha1 = task
        dest_dir = os.path.dirname(path)
        
        # 确保目录存在
        if dest_dir:
            try:
                os.makedirs(dest_dir, exist_ok=True)
            except Exception:
                pass

        # 初始化进度
        with self._lock:
            self.progress[path] = 0.0

        for attempt in range(1, retries + 1):
            try:
                # 1. 执行下载
                self._download_file(url, path)
                
                # 2. SHA1 校验（如果有传）
                if sha1:
                    actual_sha1 = self._calc_sha1(path)
                    if actual_sha1.lower() != sha1.lower():
                        raise ValueError("SHA1 mismatch")
                
                # 成功，跳出重试循环
                break

            except Exception:
                # 失败处理
                if attempt < retries:
                    time.sleep(attempt) # 递增等待重试
                else:
                    # 重试全部耗尽，记录到失败列表
                    with self._lock:
                        self.failed_tasks.append(task)
        
        # 下载结束（无论成功失败），从当前进度字典中移除
        with self._lock:
            if path in self.progress:
                del self.progress[path]

    def _download_file(self, url, path):
        """单次下载执行，实时更新进度字典"""
        # timeout 防止长时间卡死，可以根据需要调整
        with requests.get(url, stream=True, timeout=15) as r:
            r.raise_for_status()
            total_size = int(r.headers.get('content-length', 0))
            
            downloaded = 0
            with open(path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        
                        # 实时更新 self.progress
                        with self._lock:
                            if total_size > 0:
                                # 有总大小，计算百分比
                                self.progress[path] = round((downloaded / total_size) * 100, 2)
                            else:
                                # 无总大小，直接记录已下载字节数
                                self.progress[path] = downloaded

    def _calc_sha1(self, filepath):
        """计算文件 SHA1"""
        sha1_obj = hashlib.sha1()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha1_obj.update(chunk)
        return sha1_obj.hexdigest()
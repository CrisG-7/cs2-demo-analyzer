"""解析器和表格计算都限制为 2 个线程（服务器是 2 核）。

必须在导入 polars、awpy 之前放进环境变量。
AWPY_TICK_SEGMENTS 控制 awpy 并行解码的段数（awpy 文档没写，实测有效）。
"""

THREAD_LIMIT = 2
THREAD_ENV = {
    "AWPY_TICK_SEGMENTS": str(THREAD_LIMIT),
    "RAYON_NUM_THREADS": str(THREAD_LIMIT),
    "POLARS_MAX_THREADS": str(THREAD_LIMIT),
}

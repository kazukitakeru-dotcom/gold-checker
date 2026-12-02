"""HTTP 取得の共通ヘルパー（標準ライブラリのみ）。

外部依存を持たせないことで、GitHub Actions 側で pip install を不要にしている。
"""

from __future__ import annotations

import gzip
import time
import urllib.error
import urllib.request

USER_AGENT = (
    "Mozilla/5.0 (compatible; gold-checker/1.0; "
    "+https://github.com/kazukitakeru-dotcom/gold-checker)"
)

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Language": "ja,en;q=0.8",
    "Accept-Encoding": "gzip",
}


class FetchError(RuntimeError):
    """取得に失敗したことを表す例外。"""


# リトライ前の待ち時間（秒）。要素数 + 1 が最大試行回数になる。
# 取得元の一時的な 503 / 504 をやり過ごせるよう、間隔を広げながら待つ。
# 1 URL あたりの最悪所要時間はおよそ 4 回 × timeout + 50 秒で、
# ワークフローの timeout-minutes: 10 に収まる範囲にしてある。
RETRY_WAITS = (5, 15, 30)


def _is_retryable(error: Exception) -> bool:
    """一時的な失敗かどうか。4xx（429 を除く）は待っても直らないので再試行しない。"""
    if isinstance(error, urllib.error.HTTPError):
        return error.code == 429 or error.code >= 500
    return True


def fetch_bytes(url: str, timeout: int = 30, retries: int | None = None, headers: dict | None = None) -> bytes:
    """URL の内容をバイト列で返す。リトライ付き。"""
    merged = dict(DEFAULT_HEADERS)
    if headers:
        merged.update(headers)

    waits = RETRY_WAITS if retries is None else RETRY_WAITS[: max(retries - 1, 0)]
    last_error: Exception | None = None
    for attempt in range(len(waits) + 1):
        try:
            request = urllib.request.Request(url, headers=merged)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body
        except Exception as error:  # noqa: BLE001 - ネットワーク系はまとめて捕まえ、再試行するかは下で判定
            last_error = error
            if attempt < len(waits) and _is_retryable(error):
                time.sleep(waits[attempt])
                continue
            break
    raise FetchError(f"{url} の取得に失敗しました: {last_error}")


def fetch_text(url: str, encoding: str = "utf-8", **kwargs) -> str:
    """URL の内容を文字列で返す。"""
    return fetch_bytes(url, **kwargs).decode(encoding, errors="replace")

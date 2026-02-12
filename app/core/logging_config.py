import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging():
    """
    アプリケーション全体のロギング設定を初期化します。

    - ログファイル: backend/logs/app.log
    - ローテーション: 10MB × 5ファイル
    - フォーマット: [日時] [レベル] [モジュール名] - メッセージ
    - コンソールとファイルの両方に出力
    """
    # ログディレクトリの作成
    log_dir = Path(__file__).parent.parent.parent / "logs"
    log_dir.mkdir(exist_ok=True)

    log_file = log_dir / "app.log"

    # ロガーの設定
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    # 既存のハンドラをクリア（リロード時の重複を防ぐ）
    root_logger.handlers.clear()

    # フォーマッタの作成
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # ファイルハンドラ（ローテーション付き）
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # コンソールハンドラ
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # Uvicornのロガーも同じ設定を使用
    uvicorn_logger = logging.getLogger("uvicorn")
    uvicorn_logger.handlers = root_logger.handlers

    uvicorn_access_logger = logging.getLogger("uvicorn.access")
    uvicorn_access_logger.handlers = root_logger.handlers

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
import re
import sqlite3
import sys

# テーブル名として許可する文字（英数字とアンダースコアのみ）
_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")


def get_db_path() -> Path:
    """環境変数 sqlite_work から SQLite データベースのパスを取得します。"""
    db_path_str = os.environ.get("sqlite_work")
    if not db_path_str:
        raise RuntimeError("環境変数 'sqlite_work' が設定されていません。")
    return Path(db_path_str)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """起動時のコマンドライン引数から CSV ファイルのパスを取得します。"""
    parser = argparse.ArgumentParser(
        description="CSVの銘柄コードをキーに brand レコード削除と履歴テーブル削除を行います。"
    )
    parser.add_argument(
        "csv_path",
        type=Path,
        help="読み込むCSVファイルのパス（文字コード: UTF-8）",
    )
    return parser.parse_args(argv)


def clean_field(value: str) -> str:
    """先頭と末尾のダブルクォーテーションを取り除きます。"""
    return value.strip().removeprefix('"').removesuffix('"')


def load_brands_from_csv(csv_path: Path) -> list[tuple[str, str]]:
    """UTF-8 の CSV から (brand_code, brand_name) のリストを読み込みます。"""
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSVファイルが見つかりません: {csv_path}")

    brands: list[tuple[str, str]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        for line_no, row in enumerate(reader, start=1):
            if not row or all(col.strip() == "" for col in row):
                continue
            if len(row) < 2:
                raise ValueError(
                    f"{line_no}行目の列数が不足しています（2列必要）: {row}"
                )
            brand_code = clean_field(row[0])
            brand_name = clean_field(row[1])
            if not brand_code:
                raise ValueError(f"{line_no}行目の brand_code が空です。")
            brands.append((brand_code, brand_name))

    return brands


def validate_history_table_name(brand_code: str) -> str:
    """履歴テーブル名 hist_<brand_code> を生成・検証します。"""
    table_name = f"hist_{brand_code}"
    if not _IDENTIFIER_PATTERN.match(table_name):
        raise ValueError(f"不正な履歴テーブル名です: {table_name}")
    return table_name


def table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    """指定したテーブルが SQLite 上に存在するかを確認します。"""
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def delete_brand_data(conn: sqlite3.Connection, brand_code: str) -> tuple[int, str, bool]:
    """処理1・処理2を1銘柄分実行し、(削除レコード数, 履歴テーブル名, 実際に削除したか) を返します。"""
    hist_table_name = validate_history_table_name(brand_code)

    # 処理1: brand テーブルから brand_code が完全一致するレコードを削除
    cursor = conn.execute(
        "DELETE FROM brand WHERE brand_code = ?",
        (brand_code,),
    )
    deleted_rows = cursor.rowcount

    # 処理2: 履歴テーブルが存在する場合のみ DROP TABLE を実行
    exists = table_exists(conn, hist_table_name)
    if exists:
        conn.execute(f'DROP TABLE "{hist_table_name}"')

    return deleted_rows, hist_table_name, exists


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        db_path = get_db_path()
        brands = load_brands_from_csv(args.csv_path)

        total_deleted_rows = 0
        total_dropped_tables = 0

        with sqlite3.connect(db_path) as conn:
            for brand_code, brand_name in brands:
                deleted_rows, hist_table_name, dropped = delete_brand_data(
                    conn, brand_code
                )
                total_deleted_rows += deleted_rows
                if dropped:
                    total_dropped_tables += 1

                table_status = "dropped" if dropped else "not found"
                print(
                    f"brand_code={brand_code}, brand_name={brand_name}, "
                    f"deleted_rows={deleted_rows}, dropped_table={hist_table_name} ({table_status})"
                )

        print(
            f"完了: 削除レコード数={total_deleted_rows}, "
            f"DROP TABLE数={total_dropped_tables}"
        )

    except (
        RuntimeError,
        FileNotFoundError,
        ValueError,
        sqlite3.Error,
        UnicodeDecodeError,
    ) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())


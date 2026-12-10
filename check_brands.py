from __future__ import annotations

import csv
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


def get_env_db_path(env_name: str = "sqlite_work") -> Path:
    """環境変数から SQLite DB のパスを取得する。"""
    db_path_str = os.environ.get(env_name)
    if not db_path_str:
        raise EnvironmentError(f"環境変数 '{env_name}' が設定されていません。")
    return Path(db_path_str)


def load_excel_rows(excel_path: Path) -> list[dict[str, Any]]:
    """単一シート・1行目タイトル行の Excel ファイルを辞書型の配列として読み込む。"""
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel ファイルが見つかりません: {excel_path}")

    wb = load_workbook(filename=excel_path, read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        rows_iter = ws.iter_rows(min_row=1, values_only=True)

        header_row = next(rows_iter, None)
        if header_row is None:
            return []

        headers: list[str] = []
        for idx, col_val in enumerate(header_row, start=1):
            col_name = str(col_val).strip() if col_val is not None else ""
            headers.append(col_name if col_name != "" else f"column_{idx}")

        records: list[dict[str, Any]] = []
        for row in rows_iter:
            if not any(cell is not None and str(cell).strip() != "" for cell in row):
                continue

            record: dict[str, Any] = {}
            for i, key in enumerate(headers):
                record[key] = row[i] if i < len(row) else None
            records.append(record)

        return records
    finally:
        wb.close()


def load_brand_rows(db_path: Path) -> list[dict[str, Any]]:
    """SQLite の brand テーブルから brand_code, brand_name を辞書型の配列として読み込む。"""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite DB ファイルが見つかりません: {db_path}")

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            "SELECT brand_code, brand_name FROM brand WHERE brand_code <> ticker_symbol"
        )
        return [
            {
                "brand_code": row["brand_code"],
                "brand_name": row["brand_name"],
            }
            for row in cursor.fetchall()
        ]


def _normalize_text(value: Any) -> str:
    """比較用に値を文字列化・前後空白除去する。"""
    return "" if value is None else str(value).strip()


def _normalize_key(code: Any, name: Any) -> tuple[str, str]:
    """コードと銘柄名を比較用に正規化する（None は空文字、前後の空白は除去）。"""
    return (_normalize_text(code), _normalize_text(name))


def remove_common_items(
    excel_rows: list[dict[str, Any]],
    brand_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    比較①:
    [コード] & [銘柄名] と [brand_code] & [brand_name] の AND 条件で一致する要素を
    両方の一覧から削除した新しい配列ペアを返す。
    """
    excel_keys = {
        _normalize_key(row.get("コード"), row.get("銘柄名"))
        for row in excel_rows
    }
    brand_keys = {
        _normalize_key(row.get("brand_code"), row.get("brand_name"))
        for row in brand_rows
    }
    common_keys = excel_keys & brand_keys

    filtered_excel_rows = [
        row
        for row in excel_rows
        if _normalize_key(row.get("コード"), row.get("銘柄名")) not in common_keys
    ]
    filtered_brand_rows = [
        row
        for row in brand_rows
        if _normalize_key(row.get("brand_code"), row.get("brand_name")) not in common_keys
    ]

    return filtered_excel_rows, filtered_brand_rows


def check_brand_name_changes(
    remaining_excel_rows: list[dict[str, Any]],
    remaining_brand_rows: list[dict[str, Any]],
) -> list[tuple[Any, Any, Any]]:
    """
    比較②:
    同一コード・同一銘柄を除いた一覧同士で、
    [コード] == [brand_code] かつ [銘柄名] != [brand_name] のデータを抽出する。
    """
    brand_by_code: dict[str, list[dict[str, Any]]] = {}
    for b_row in remaining_brand_rows:
        b_code = _normalize_text(b_row.get("brand_code"))
        brand_by_code.setdefault(b_code, []).append(b_row)

    changes: list[tuple[Any, Any, Any]] = []
    for e_row in remaining_excel_rows:
        e_code_raw = e_row.get("コード")
        e_name_raw = e_row.get("銘柄名")
        e_code = _normalize_text(e_code_raw)
        e_name = _normalize_text(e_name_raw)

        for b_row in brand_by_code.get(e_code, []):
            b_name_raw = b_row.get("brand_name")
            b_name = _normalize_text(b_name_raw)
            if e_name != b_name:
                changes.append((e_code_raw, e_name_raw, b_name_raw))

    return changes


def export_removed_brands_csv(
    remaining_brand_rows: list[dict[str, Any]],
    output_path: Path = Path("./temp/remove_brands.csv"),
) -> None:
    """
    削除銘柄一覧のファイル出力:
    同一コードと同一銘柄を除いた brand テーブルの一覧を CSV ファイルに出力する。
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(["brand_code", "brand_name"])
        for row in remaining_brand_rows:
            brand_code = "" if row.get("brand_code") is None else row.get("brand_code")
            brand_name = "" if row.get("brand_name") is None else row.get("brand_name")
            writer.writerow([brand_code, brand_name])


def export_new_brands_csv(
    remaining_excel_rows: list[dict[str, Any]],
    output_path: Path = Path("./temp/new_brands.csv"),
) -> None:
    """
    新規銘柄一覧のファイル出力:
    remaining_excel_rows の要素（辞書型）のキーを出力項目として CSV ファイルに出力する。
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    headers = list(remaining_excel_rows[0].keys()) if remaining_excel_rows else ["コード", "銘柄名"]

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(headers)
        for row in remaining_excel_rows:
            writer.writerow(["" if row.get(col) is None else row.get(col) for col in headers])


def main() -> int:
    if len(sys.argv) < 2:
        print("使い方: python compare_brands.py <Excelファイルのパス>", file=sys.stderr)
        return 1

    excel_path = Path(sys.argv[1])

    try:
        db_path = get_env_db_path("sqlite_work")
        excel_rows = load_excel_rows(excel_path)
        brand_rows = load_brand_rows(db_path)

        brand_count = len(excel_rows)
        db_record_count = len(brand_rows)

        print(f"銘柄数: {brand_count}, brandテーブルレコード数: {db_record_count}")

        # 比較①: Excel一覧とbrandテーブル一覧の比較（完全一致する要素を双方から削除）
        remaining_excel_rows, remaining_brand_rows = remove_common_items(
            excel_rows, brand_rows
        )

        print(
            f"比較① 削除後の要素数 - Excel一覧: {len(remaining_excel_rows)}, "
            f"brandテーブル一覧: {len(remaining_brand_rows)}"
        )

        # 比較②（銘柄の変更確認）
        name_changes = check_brand_name_changes(
            remaining_excel_rows, remaining_brand_rows
        )
        if not name_changes:
            print("銘柄名の変更は、ありません")
        else:
            for code, excel_name, db_name in name_changes:
                print(f"{code}, {excel_name}, {db_name}")

        # 削除銘柄一覧のファイル出力
        remove_csv_path = Path("./temp/remove_brands.csv")
        export_removed_brands_csv(remaining_brand_rows, remove_csv_path)
        print(f"削除銘柄一覧を出力しました: {remove_csv_path}")

        # 新規銘柄一覧のファイル出力
        new_csv_path = Path("./temp/new_brands.csv")
        export_new_brands_csv(remaining_excel_rows, new_csv_path)
        print(f"新規銘柄一覧を出力しました: {new_csv_path}")

        return 0
    except Exception as exc:
        print(f"エラー: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


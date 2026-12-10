import csv
import os
import sqlite3
import sys


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python new_brands.py <csv_file_path>", file=sys.stderr)
        sys.exit(1)

    csv_path = sys.argv[1]
    if not os.path.isfile(csv_path):
        print(f"Error: CSV file not found: {csv_path}", file=sys.stderr)
        sys.exit(1)

    db_path = os.environ.get("sqlite_work")
    if not db_path:
        print("Error: Environment variable 'sqlite_work' is not set.", file=sys.stderr)
        sys.exit(1)

    # CSV列名とbrandテーブルのカラム名の対応定義
    column_mapping = [
        ("data_date", "日付"),
        ("brand_code", "コード"),
        ("brand_name", "銘柄名"),
        ("market", "市場・商品区分"),
        ("ind33_code", "33業種コード"),
        ("ind33_name", "33業種区分"),
        ("ind17_code", "17業種コード"),
        ("ind17_name", "17業種区分"),
        ("scale_code", "規模コード"),
        ("scale_name", "規模区分"),
    ]

    records: list[tuple] = []

    with open(csv_path, mode="r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        try:
            raw_headers = next(reader)
        except StopIteration:
            print("Error: CSV file is empty.", file=sys.stderr)
            sys.exit(1)

        # ヘッダーの各項目の先頭・末尾のダブルクォーテーションを除去
        headers = [h.strip('"') for h in raw_headers]
        header_index = {name: idx for idx, name in enumerate(headers)}

        # 必要なヘッダーが存在するか確認
        missing_cols = [csv_col for _, csv_col in column_mapping if csv_col not in header_index]
        if missing_cols:
            print(f"Error: Missing expected columns in CSV: {', '.join(missing_cols)}", file=sys.stderr)
            sys.exit(1)

        code_idx = header_index["コード"]

        for row in reader:
            if not row or all(cell.strip() == "" for cell in row):
                continue

            # 各項目の先頭と末尾のダブルクォーテーションを取り除く
            cleaned_row = [cell.strip('"') for cell in row]

            brand_code = cleaned_row[code_idx] if code_idx < len(cleaned_row) else None
            ticker_symbol = f"{brand_code}.T" if brand_code is not None and brand_code != "" else None

            record = tuple(
                cleaned_row[header_index[csv_col]] if header_index[csv_col] < len(cleaned_row) else None
                for _, csv_col in column_mapping
            ) + (ticker_symbol,)  # (11) ticker_symbol は [コード] + '.T'
            records.append(record)

    if not records:
        print("No records found to insert.")
        return

    sql = """
        INSERT INTO brand (
            data_date,
            brand_code,
            brand_name,
            market,
            ind33_code,
            ind33_name,
            ind17_code,
            ind17_name,
            scale_code,
            scale_name,
            ticker_symbol
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.executemany(sql, records)
        conn.commit()
    except sqlite3.Error as e:
        conn.rollback()
        print(f"Error during INSERT. Rolled back transaction: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        conn.close()

    print(f"Successfully inserted {len(records)} records into 'brand' table.")


if __name__ == "__main__":
    main()


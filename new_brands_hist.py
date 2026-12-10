import os
import sqlite3
import subprocess
import sys


def get_existing_tables(conn: sqlite3.Connection) -> set[str]:
    """SQLite上に存在するテーブル名の一覧を取得します。"""
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    return {row[0] for row in cursor.fetchall()}


def get_brands_without_history_table(conn: sqlite3.Connection) -> list[str]:
    """brandテーブルに存在するが、履歴テーブル（hist_[brand_code]）が存在しない銘柄コード一覧を取得します。"""
    existing_tables = get_existing_tables(conn)

    cursor = conn.cursor()
    cursor.execute("SELECT brand_code FROM brand")
    rows = cursor.fetchall()

    missing_codes: list[str] = []
    seen: set[str] = set()

    for (brand_code,) in rows:
        if brand_code is None or str(brand_code).strip() == "":
            continue
        code_str = str(brand_code).strip()
        if code_str in seen:
            continue
        seen.add(code_str)

        hist_table_name = f"hist_{code_str}"
        if hist_table_name not in existing_tables:
            missing_codes.append(code_str)

    return missing_codes


def get_target_brands(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """brandテーブルに存在するが、対応する履歴テーブル（hist_[brand_code]）が存在しない銘柄を取得します。

    ただし、brand_code != ticker_symbol のものを対象とします。
    """
    existing_tables = get_existing_tables(conn)

    cursor = conn.cursor()
    cursor.execute(
        "SELECT brand_code, ticker_symbol FROM brand WHERE brand_code != ticker_symbol"
    )
    brands = cursor.fetchall()

    targets: list[tuple[str, str]] = []
    for brand_code, ticker_symbol in brands:
        if brand_code is None or str(brand_code).strip() == "":
            continue
        if ticker_symbol is None or str(ticker_symbol).strip() == "":
            continue

        code_str = str(brand_code).strip()
        symbol_str = str(ticker_symbol).strip()

        if code_str == symbol_str:
            continue

        hist_table_name = f"hist_{code_str}"
        if hist_table_name not in existing_tables:
            targets.append((code_str, symbol_str))

    return targets


def print_remaining_missing_history_brands(sqlite_path: str) -> None:
    """処理終了時点で履歴テーブルが存在しないbrand_code一覧をコンソールに表示します。"""
    conn = sqlite3.connect(sqlite_path)
    try:
        missing_codes = get_brands_without_history_table(conn)
    finally:
        conn.close()

    print("\n--- Brands in 'brand' table without history table (hist_[brand_code]) ---")
    if not missing_codes:
        print("None (all brands in 'brand' table have a history table).")
    else:
        print(f"Total: {len(missing_codes)}")
        for code in missing_codes:
            print(code)


def main() -> None:
    sqlite_path = os.environ.get("sqlite_work")
    if not sqlite_path:
        print("Error: Environment variable 'sqlite_work' is not set.", file=sys.stderr)
        sys.exit(1)

    if not os.path.isfile(sqlite_path):
        print(f"Error: SQLite database file not found: {sqlite_path}", file=sys.stderr)
        sys.exit(1)

    hist_period = os.environ.get("hist_period")
    if not hist_period:
        print("Error: Environment variable 'hist_period' is not set.", file=sys.stderr)
        sys.exit(1)

    script_dir = os.path.dirname(os.path.abspath(__file__))
    history2db_path = os.path.join(script_dir, "history2db.py")
    if not os.path.isfile(history2db_path):
        history2db_path = "history2db.py"

    conn = sqlite3.connect(sqlite_path)
    try:
        target_brands = get_target_brands(conn)
    except sqlite3.Error as e:
        print(f"Error querying database: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        conn.close()

    if not target_brands:
        print("No new brands found without a history table.")
        try:
            print_remaining_missing_history_brands(sqlite_path)
        except sqlite3.Error as e:
            print(f"Error querying remaining brands without history table: {e}", file=sys.stderr)
        return

    print(f"Found {len(target_brands)} brand(s) without history table.")

    skipped_brands: list[tuple[str, str, int]] = []
    success_count = 0

    for brand_code, ticker_symbol in target_brands:
        resolved_symbol = ticker_symbol if ticker_symbol else f"{brand_code}.T"
        cmd = [
            sys.executable,
            history2db_path,
            "-sqlite_path",
            sqlite_path,
            "-hist_period",
            hist_period,
            "-brand_code",
            brand_code,
            "-target_symbol",
            resolved_symbol,
        ]
        print(f"Running history2db.py for brand_code={brand_code}, target_symbol={resolved_symbol}...")
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            print(
                f"Warning: Skipping brand_code={brand_code} (target_symbol={resolved_symbol}) "
                f"due to history2db.py error (exit code: {result.returncode}).",
                file=sys.stderr,
            )
            skipped_brands.append((brand_code, resolved_symbol, result.returncode))
            continue

        success_count += 1

    print(f"Finished processing: {success_count} succeeded, {len(skipped_brands)} skipped.")

    if skipped_brands:
        print("Skipped brand(s) (e.g., delisted or no history data):", file=sys.stderr)
        for code, symbol, rc in skipped_brands:
            print(f"  - brand_code={code}, target_symbol={symbol} (exit code: {rc})", file=sys.stderr)

    try:
        print_remaining_missing_history_brands(sqlite_path)
    except sqlite3.Error as e:
        print(f"Error querying remaining brands without history table: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()


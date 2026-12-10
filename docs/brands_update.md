1. 最新の銘柄情報をダウンロード<br>
    東証上場銘柄一覧より Excel ファイルをダウンロードする

1. 新規/廃止となった銘柄を抽出<br>
    ```bash
    python check_brands.py path1
    ```
    path1：DLした Excel ファイルのパス<br>
    出力：次項以降で使用する2ファイルを出力する
    - temp/remove_brands.csv
    - temp/new_brands.csv

    注意：銘柄コードが変わらなくても銘柄名が変わった場合、削除対象となり新しい銘柄名で登録する

1. 廃止処理<br>
    brand テーブル から廃止となった銘柄情報を削除する<br>また、履歴テーブルも削除する<br>
    ```bash
    python remove_brands.py temp/remove_brands.csv
    ```
    ※ 引数のファイル名は固定
1. 新規処理<br>
    brand テーブルに新規の銘柄情報を登録する<br>
    ```bash
    python new_brands.py temp/new_brands.csv
    ```
    ※ 引数のファイル名は固定
1. 履歴データの登録<br>
    brand テーブルにある銘柄で、履歴テーブル(hist_銘柄コード)が存在しない場合、履歴データを取得し、保存する
    ```bash
    python new_brands_hist.py
    ```

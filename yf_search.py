import sys
import yfinance as yf

# 引数が1つ（スクリプト名を除いて1つ）でない場合はusageを表示して終了
if len(sys.argv) != 2:
    print(f"Usage: python {sys.argv[0]} <brand_code>")
    sys.exit(1)

brand_code = sys.argv[1]

quotes = yf.Search(brand_code, max_results=10).quotes
for quote in quotes:
    #print('================================')
    #print(quote)
    print(f"[{quote['exchange']}]{quote['symbol']}")

# -*- coding: utf-8 -*-
"""
SmartTrader Web v2.0 - 实时股票/加密货币数据可视化看板
支持: OKX(欧易)数据、多时间周期、操作区间建议、优选汇总
"""

import json
import math
import os
import sqlite3
import urllib.request
import random
import time as time_module
from datetime import datetime, timedelta

from flask import Flask, render_template, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# ==================== 隧道 URL 管理 ====================

TUNNEL_INFO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tunnel_info.json")

def get_tunnel_url():
    """从文件读取当前隧道公网 URL"""
    try:
        if os.path.exists(TUNNEL_INFO_FILE):
            with open(TUNNEL_INFO_FILE, "r") as f:
                data = json.load(f)
                url = data.get("url", "")
                if url and time_module.time() - data.get("time", 0) < 3600:
                    return url
    except Exception:
        pass
    return ""

# ==================== 持久化缓存 (SQLite) ====================

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache.db")

def init_db():
    """初始化数据库表"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS cache (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            expires_at REAL NOT NULL
        )
    """)
    # 清理过期数据
    c.execute("DELETE FROM cache WHERE expires_at < ?", (time_module.time(),))
    conn.commit()
    conn.close()

def db_cache_get(key):
    try:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute("SELECT value, expires_at FROM cache WHERE key = ?", (key,))
        row = c.fetchone()
        conn.close()
        if row and row[1] > time_module.time():
            return json.loads(row[0])
    except Exception:
        pass
    return None

def db_cache_set(key, value, ttl=120):
    try:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute("REPLACE INTO cache (key, value, expires_at) VALUES (?, ?, ?)",
                  (key, json.dumps(value, ensure_ascii=False), time_module.time() + ttl))
        conn.commit()
        conn.close()
    except Exception:
        pass

# 启动时初始化
init_db()

# ==================== 内存缓存（高频访问） ====================

class SimpleCache:
    def __init__(self, default_ttl=30):
        self._data = {}
        self.default_ttl = default_ttl

    def get(self, key):
        if key in self._data:
            entry = self._data[key]
            if time_module.time() - entry["ts"] < entry["ttl"]:
                return entry["value"]
            del self._data[key]
        return None

    def set(self, key, value, ttl=None):
        self._data[key] = {"value": value, "ts": time_module.time(), "ttl": ttl or self.default_ttl}

    def clear(self):
        self._data.clear()


# K线数据缓存（内存30秒 + 磁盘2分钟）
kline_cache = SimpleCache(default_ttl=30)
realtime_cache = SimpleCache(default_ttl=8)   # 实时行情8秒
curated_cache = SimpleCache(default_ttl=10)   # 优选汇总10秒

# ==================== 网络配置 ====================

# 代理设置（部署到云服务器时自动禁用）
import os as _os
PROXY = None
if not _os.environ.get("RENDER"):
    try:
        _test = urllib.request.urlopen("http://127.0.0.1:7897", timeout=1)
        PROXY = "http://127.0.0.1:7897"
    except Exception:
        PROXY = None

# 统一浏览器头（绕过企业代理限制）
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Origin": "https://www.okx.com",
    "Referer": "https://www.okx.com/",
}


def urlopen_with_headers(url, timeout=10, data=None, use_proxy=True):
    """统一网络请求：设置浏览器头 + 可选代理"""
    req = urllib.request.Request(url, data=data, headers=BROWSER_HEADERS)
    if PROXY and use_proxy:
        proxy_h = urllib.request.ProxyHandler({
            "http": PROXY, "https": PROXY
        })
        opener = urllib.request.build_opener(proxy_h)
        return opener.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)

# ==================== 优选标的列表 ====================

CURATED_STOCKS = [
    ("600519", "贵州茅台"), ("000858", "五粮液"), ("000568", "泸州老窖"),
    ("600036", "招商银行"), ("601318", "中国平安"), ("000001", "平安银行"),
    ("600900", "长江电力"), ("601985", "中国核电"), ("600886", "国投电力"),
    ("000333", "美的集团"), ("000651", "格力电器"), ("002415", "海康威视"),
    ("002594", "比亚迪"), ("601012", "隆基绿能"), ("300750", "宁德时代"),
    ("600276", "恒瑞医药"), ("000725", "京东方A"), ("002230", "科大讯飞"),
    ("688981", "中芯国际"), ("600030", "中信证券"),
]

CURATED_CRYPTO = [
    ("BTCUSDT", "Bitcoin"), ("ETHUSDT", "Ethereum"), ("BNBUSDT", "BNB"),
    ("SOLUSDT", "Solana"), ("XRPUSDT", "XRP"), ("DOGEUSDT", "Dogecoin"),
    ("ADAUSDT", "Cardano"), ("AVAXUSDT", "Avalanche"), ("DOTUSDT", "Polkadot"),
    ("MATICUSDT", "Polygon"), ("LINKUSDT", "Chainlink"), ("UNIUSDT", "Uniswap"),
    ("ATOMUSDT", "Cosmos"), ("FILUSDT", "Filecoin"), ("APTUSDT", "Aptos"),
    ("ARBUSDT", "Arbitrum"), ("OPUSDT", "Optimism"), ("INJUSDT", "Injective"),
    ("RNDRUSDT", "Render"), ("FETUSDT", "Fetch.AI"),
]

STOCK_NAMES = {c: n for c, n in CURATED_STOCKS}

# ==================== 离线演示数据 ====================

MOCK_PRICES_STOCK = {c: round(random.uniform(10, 200), 2) for c, _ in CURATED_STOCKS}
MOCK_PRICES_STOCK.update({
    "600519": 1680, "000858": 145, "000568": 195, "300750": 210,
    "002594": 280, "601318": 48, "600036": 38,
})

CRYPTO_PRICES = {
    "BTC": 65000, "ETH": 3200, "BNB": 580, "SOL": 140, "XRP": 0.5,
    "DOGE": 0.12, "ADA": 0.45, "AVAX": 35, "DOT": 7, "MATIC": 0.6,
    "LINK": 14, "UNI": 8, "ATOM": 9, "FIL": 5, "APT": 10,
    "ARB": 1.2, "OP": 2.5, "INJ": 25, "RNDR": 8, "FET": 1.5,
}


def gen_candles(base_price, count, interval_minutes=1440, vol=0.02):
    """生成任意时间周期模拟K线"""
    records = []
    price = base_price
    now = datetime.now()
    for i in range(count):
        if interval_minutes >= 1440:
            d = now - timedelta(days=(count - i))
            if d.weekday() >= 5:
                continue
        else:
            d = now - timedelta(minutes=(count - i) * interval_minutes)
        v = vol * (1 + math.sin(i / 30) * 0.5)
        cp = random.gauss(0, 0.3) * v
        close = price * (1 + cp)
        high = price * (1 + abs(random.gauss(0, 0.5)) * v)
        low = price * (1 - abs(random.gauss(0, 0.5)) * v)
        op = price * (1 + random.gauss(0, 0.2) * v)
        vol_val = random.uniform(1e4, 1e6) * (base_price / 100)
        fmt = "%Y-%m-%d %H:%M" if interval_minutes < 1440 else "%Y-%m-%d"
        records.append({
            "date": d.strftime(fmt),
            "open": round(max(op, 0.01), 2),
            "close": round(max(close, 0.01), 2),
            "high": round(max(high, 0.01), 2),
            "low": round(max(low, 0.01), 2),
            "volume": round(vol_val, 0),
            "amount": round(vol_val * close, 0),
        })
        price = close
    return records


def gen_mock_realtime(name, code, base_price):
    cp = random.uniform(-4, 4)
    ch = base_price * cp / 100
    return {
        "name": name, "code": code,
        "price": round(base_price + ch, 2),
        "change": round(ch, 2), "change_pct": round(cp, 2),
        "high": round(base_price * (1 + random.uniform(0, 0.03)), 2),
        "low": round(base_price * (1 - random.uniform(0, 0.03)), 2),
        "open": round(base_price * (1 + random.uniform(-0.015, 0.015)), 2),
        "volume": round(random.uniform(1e5, 5e6), 0),
        "amount": round(random.uniform(1e7, 5e8), 0),
        "turnover": round(random.uniform(0.5, 8), 2),
    }


# ==================== OKX API ====================

OKX_BARS = {"5m": "5m", "15m": "15m", "1h": "1H", "1d": "1D"}
OKX_LIMITS = {"5m": 96, "15m": 96, "1h": 120, "1d": 150}
BAR_MINUTES = {"5m": 5, "15m": 15, "1h": 60, "1d": 1440}


def fetch_okx_candles(symbol="BTC-USDT", bar="1H", limit=120):
    try:
        url = f"https://www.okx.com/api/v5/market/candles?instId={symbol}&bar={bar}&limit={limit}"
        with urlopen_with_headers(url) as resp:
            data = json.loads(resp.read().decode())
        if data.get("code") != "0":
            return None
        records = []
        for item in data["data"]:
            ts = int(item[0])
            dt = datetime.fromtimestamp(ts / 1000)
            fmt = "%Y-%m-%d %H:%M" if ("H" in bar or "m" in bar) else "%Y-%m-%d"
            records.append({
                "date": dt.strftime(fmt),
                "open": float(item[1]), "high": float(item[2]),
                "low": float(item[3]), "close": float(item[4]),
                "volume": float(item[5]), "amount": float(item[7]),
            })
        records.reverse()
        return records
    except Exception:
        return None


def fetch_okx_ticker(symbol="BTC-USDT"):
    try:
        url = f"https://www.okx.com/api/v5/market/ticker?instId={symbol}"
        with urlopen_with_headers(url) as resp:
            data = json.loads(resp.read().decode())
        if data.get("code") != "0":
            return None
        t = data["data"][0]
        last = float(t["last"])
        op24 = float(t.get("open24h", last))
        return {
            "name": symbol.replace("-", ""), "code": symbol.replace("-", ""),
            "price": last, "change": round(last - op24, 2),
            "change_pct": round((last - op24) / op24 * 100, 2),
            "high": float(t.get("high24h", last)),
            "low": float(t.get("low24h", last)),
            "open": op24,
            "volume": float(t.get("volCcy24h", 0)),
            "amount": float(t.get("volCcy24h", 0)) * last,
        }
    except Exception:
        return None


def code_to_gt(code):
    """股票代码转腾讯财经格式: 600519->sh600519, 000001->sz000001"""
    code = code.strip()
    if code.startswith(("6", "9")):
        return f"sh{code}"
    elif code.startswith(("0", "3", "2")):
        return f"sz{code}"
    return code


def fetch_gt_realtime(symbols):
    """通过腾讯财经接口批量获取A股实时行情（HTTP，不会被代理SSL拦截）"""
    if isinstance(symbols, str):
        symbols = [symbols]
    codes = ",".join(code_to_gt(s) for s in symbols)
    url = f"https://qt.gtimg.cn/q={codes}"
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = resp.read().decode("gbk")

        result = {}
        for line in data.strip().split(";"):
            line = line.strip()
            if not line or "=" not in line:
                continue
            raw = line.split("=", 1)[1].strip('"')
            if not raw:
                continue
            fields = raw.split("~")
            if len(fields) < 40:
                continue
            # 腾讯格式: 0=market,1=name,2=code,3=price,4=last_close,
            # 5=open,6=volume(手),7=outer_disc,8=inner_disc,
            # 9=bid1,10=bid1_vol, ... 33=high,34=low, ... 37=amount
            code = fields[2]
            try:
                price = float(fields[3]) if fields[3] else 0
                last_close = float(fields[4]) if fields[4] else price
                open_p = float(fields[5]) if fields[5] else price
                high = float(fields[33]) if len(fields) > 33 and fields[33] else price
                low = float(fields[34]) if len(fields) > 34 and fields[34] else price
                volume = float(fields[6]) if fields[6] else 0  # 手
                amount = float(fields[37]) if len(fields) > 37 and fields[37] else 0  # 元
                change = round(price - last_close, 2)
                change_pct = round((price - last_close) / last_close * 100, 2) if last_close else 0
                result[code] = {
                    "name": fields[1], "code": code,
                    "price": price, "change": change, "change_pct": change_pct,
                    "high": high, "low": low, "open": open_p,
                    "volume": volume * 100,  # 腾讯返回的是手，转为股
                    "amount": amount,
                    "last_close": last_close,
                }
            except (ValueError, IndexError):
                continue
        return result
    except Exception:
        return None


# ==================== A股数据 ====================

def fetch_gt_daily(symbol, days=120):
    """通过腾讯财经接口获取A股日K线数据（HTTP，不会被代理SSL拦截）"""
    gt_code = code_to_gt(symbol)
    try:
        url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={gt_code},day,,,{days},qfq"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            d = json.loads(resp.read().decode())
        data = d.get("data", {})
        sz = data.get(gt_code, {})
        day = sz.get("day", sz.get("qfqday", []))
        if not day:
            return None
        records = []
        for item in day:
            # 格式: [date, open, close, high, low, volume]
            if len(item) >= 6:
                records.append({
                    "date": item[0],
                    "open": float(item[1]),
                    "close": float(item[2]),
                    "high": float(item[3]),
                    "low": float(item[4]),
                    "volume": float(item[5]),
                    "amount": float(item[5]) * float(item[2]),
                })
        return records
    except Exception:
        return None


def fetch_akshare_history(symbol, start_date, end_date):
    # 优先用腾讯接口（不会被代理拦截）
    days = 180
    try:
        records = fetch_gt_daily(symbol, days)
        if records and len(records) > 5:
            return records
    except Exception:
        pass
    # 降级到 akshare
    try:
        import akshare as ak
        df = ak.stock_zh_a_hist(symbol=symbol, period="daily",
                                start_date=start_date, end_date=end_date, adjust="qfq")
        df = df.rename(columns={"日期": "date", "开盘": "open", "收盘": "close",
                                "最高": "high", "最低": "low", "成交量": "volume",
                                "成交额": "amount", "涨跌幅": "change_pct",
                                "涨跌额": "change", "换手率": "turnover"})
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        return df.to_dict(orient="records")
    except Exception:
        return None


def fetch_akshare_realtime(symbol):
    """通过腾讯财经接口获取A股实时行情（HTTP，不会被代理SSL拦截）"""
    try:
        data = fetch_gt_realtime([symbol])
        if data and symbol in data:
            d = data[symbol]
            d["turnover"] = 0
            d["pe"] = 0
            d["market_cap"] = 0
            return d
    except Exception:
        pass
    # 降级到 akshare
    try:
        import akshare as ak
        df = ak.stock_zh_a_spot_em()
        row = df[df["代码"] == symbol]
        if row.empty:
            return None
        r = row.iloc[0]
        return {
            "name": r.get("名称", ""), "code": symbol,
            "price": float(r.get("最新价", 0)),
            "change": float(r.get("涨跌额", 0)),
            "change_pct": float(r.get("涨跌幅", 0)),
            "high": float(r.get("最高", 0)), "low": float(r.get("最低", 0)),
            "open": float(r.get("今开", 0)),
            "volume": float(r.get("成交量", 0)),
            "amount": float(r.get("成交额", 0)),
            "turnover": float(r.get("换手率", 0)),
            "pe": float(r.get("市盈率-动态", 0)),
            "market_cap": float(r.get("总市值", 0)),
        }
    except Exception:
        return None


# ==================== 技术指标 ====================

def calc_ma(prices, periods=[5, 10, 20, 60]):
    r = {}
    for p in periods:
        if len(prices) >= p:
            r[f"MA{p}"] = [None]*(p-1) + [round(sum(prices[i-p+1:i+1])/p, 2) for i in range(p-1, len(prices))]
        else:
            r[f"MA{p}"] = [None]*len(prices)
    return r

def calc_macd(prices, fast=12, slow=26, signal=9):
    n = len(prices)
    def ema(d, period):
        r, k = [d[0]], 2/(period+1)
        for i in range(1, len(d)):
            r.append(d[i]*k + r[-1]*(1-k))
        return r
    ef, es = ema(prices, fast), ema(prices, slow)
    dif = [ef[i]-es[i] for i in range(n)]
    dea = ema(dif, signal)
    return {"DIF": [round(v,2) for v in dif], "DEA": [round(v,2) for v in dea],
            "MACD": [round(2*(dif[i]-dea[i]),2) for i in range(n)]}

def calc_rsi(prices, period=14):
    n = len(prices)
    rsi = [None]*n
    if n <= period: return {"RSI": rsi}
    gains = losses = 0
    for i in range(1, period+1):
        d = prices[i]-prices[i-1]
        gains += max(d, 0); losses += max(-d, 0)
    ag, al = gains/period, losses/period
    rsi[period] = round(100-100/(1+ag/al) if al else 100, 2)
    for i in range(period+1, n):
        d = prices[i]-prices[i-1]
        ag = (ag*(period-1)+max(d,0))/period
        al = (al*(period-1)+max(-d,0))/period
        rsi[i] = round(100-100/(1+ag/al) if al else 100, 2)
    return {"RSI": rsi}

def calc_bollinger(prices, period=20, std=2):
    n = len(prices)
    mid, up, low = [None]*n, [None]*n, [None]*n
    for i in range(period-1, n):
        c = prices[i-period+1:i+1]
        m = sum(c)/period
        sd = (sum((x-m)**2 for x in c)/period)**0.5
        mid[i] = round(m,2); up[i] = round(m+std*sd,2); low[i] = round(m-std*sd,2)
    return {"MID": mid, "UPPER": up, "LOWER": low}

def calc_kdj(df, period=9):
    n = len(df)
    k_v, d_v, j_v = [None]*n, [None]*n, [None]*n
    k, d = 50, 50
    for i in range(period-1, n):
        chunk = df[i-period+1:i+1]
        h = max(d["high"] for d in chunk)
        lo = min(d["low"] for d in chunk)
        c = df[i]["close"]
        rsv = 50 if h==lo else (c-lo)/(h-lo)*100
        if i == period-1: k, d = rsv, rsv
        else: k = 2/3*k + 1/3*rsv; d = 2/3*d + 1/3*k
        k_v[i]=round(k,2); d_v[i]=round(d,2); j_v[i]=round(3*k-2*d,2)
    return {"K": k_v, "D": d_v, "J": j_v}


# ==================== 综合分析 ====================

def calc_fib_levels(high, low, close):
    """计算斐波那契关键位"""
    diff = high - low
    if diff == 0: diff = close * 0.01
    return {
        "fib_236": round(high - diff * 0.236, 2),
        "fib_382": round(high - diff * 0.382, 2),
        "fib_500": round(high - diff * 0.5, 2),
        "fib_618": round(high - diff * 0.618, 2),
        "fib_786": round(high - diff * 0.786, 2),
    }


def calc_signal_strength(macd_signal, rsi_v, rsi_signal, kdj_signal, trend, last, ma20, ma60, boll, closes):
    """综合信号强度评分 (0-100)"""
    score = 50
    reasons = []

    # 趋势得分 (±20)
    if "上升" in trend and last > ma20:
        score += 15
        reasons.append("趋势多头+10")
    elif "下降" in trend and last < ma20:
        score -= 15
        reasons.append("趋势空头-10")

    # MACD得分 (±15)
    if "金叉" in macd_signal:
        score += 15; reasons.append("MACD金叉+15")
    elif "死叉" in macd_signal:
        score -= 15; reasons.append("MACD死叉-15")
    elif "多方" in macd_signal:
        score += 5; reasons.append("MACD多头+5")
    elif "空方" in macd_signal:
        score -= 5; reasons.append("MACD空头-5")

    # RSI得分 (±15)
    if rsi_v > 80:
        score -= 10; reasons.append(f"RSI超买-10({rsi_v})")
    elif rsi_v < 20:
        score += 10; reasons.append(f"RSI超卖+10({rsi_v})")
    elif rsi_v > 60:
        score += 5; reasons.append(f"RSI偏强+5")
    elif rsi_v < 40:
        score -= 5; reasons.append(f"RSI偏弱-5")

    # KDJ得分 (±10)
    if "超买" in kdj_signal:
        score -= 8
    elif "超卖" in kdj_signal:
        score += 8
    elif "金叉" in kdj_signal:
        score += 5
    elif "死叉" in kdj_signal:
        score -= 5

    # 布林带位置 (±10)
    boll_upper = boll["UPPER"][-1] if boll["UPPER"][-1] else last
    boll_lower = boll["LOWER"][-1] if boll["LOWER"][-1] else last
    boll_mid = boll["MID"][-1] if boll["MID"][-1] else last
    if last > boll_upper:
        score -= 8; reasons.append("触布林上轨-8")
    elif last < boll_lower:
        score += 8; reasons.append("触布林下轨+8")
    elif last > boll_mid:
        score += 3
    else:
        score -= 3

    return max(0, min(100, score))


def calc_pivot_levels(highs, lows, closes, period=20):
    """计算枢轴点 (Pivot Points)"""
    recent_h = max(highs[-period:]) if len(highs) >= period else max(highs)
    recent_l = min(lows[-period:]) if len(lows) >= period else min(lows)
    recent_c = closes[-1]
    pp = (recent_h + recent_l + recent_c) / 3
    r1 = 2 * pp - recent_l
    r2 = pp + (recent_h - recent_l)
    s1 = 2 * pp - recent_h
    s2 = pp - (recent_h - recent_l)
    return {"pp": round(pp,2), "r1": round(r1,2), "r2": round(r2,2),
            "s1": round(s1,2), "s2": round(s2,2)}


def cache_result(mem_cache, db_key, data, mem_ttl=30, db_ttl=120):
    """同时写入内存缓存和磁盘缓存"""
    mem_cache.set(db_key, data, ttl=mem_ttl)
    db_cache_set(db_key, data, ttl=db_ttl)
    return data

def get_cached_or_fetch(mem_cache, db_key, fetch_fn, mem_ttl=30, db_ttl=120, force_refresh=False):
    """多级缓存读取: 内存 -> 磁盘 -> 执行fetch_fn"""
    # 强制刷新跳过所有缓存
    if force_refresh:
        data = fetch_fn()
        if data:
            cache_result(mem_cache, db_key, data, mem_ttl, db_ttl)
        return data
    # 1. 内存缓存
    cached = mem_cache.get(db_key)
    if cached:
        return cached
    # 2. 磁盘缓存
    cached = db_cache_get(db_key)
    if cached:
        mem_cache.set(db_key, cached, ttl=mem_ttl)  # 回填内存
        return cached
    # 3. 执行获取
    data = fetch_fn()
    if data:
        cache_result(mem_cache, db_key, data, mem_ttl, db_ttl)
    return data


def analyze(df, is_crypto=False):
    if not df or isinstance(df, dict): return df
    closes = [d["close"] for d in df]
    highs = [d["high"] for d in df]
    lows = [d["low"] for d in df]
    if len(closes) < 10: return {"error": "数据不足"}

    last = closes[-1]
    ma = calc_ma(closes)
    macd = calc_macd(closes)
    rsi_d = calc_rsi(closes)
    boll = calc_bollinger(closes)
    kdj = calc_kdj(df)

    ma20 = ma["MA20"][-1] if ma.get("MA20") and ma["MA20"][-1] else last
    ma60 = ma.get("MA60", [None]*len(closes))[-1]
    trend = "上升趋势 📈" if last > ma20 and (not ma60 or last > ma60) else \
            "下降趋势 📉" if last < ma20 else "震荡趋势 🔄"

    d_t, dea_t = macd["DIF"], macd["DEA"]
    if len(d_t)>=2:
        ms = "金叉 💹" if d_t[-1]>dea_t[-1] and d_t[-2]<=dea_t[-2] else \
             "死叉 🔻" if d_t[-1]<dea_t[-1] and d_t[-2]>=dea_t[-2] else \
             "多方" if d_t[-1]>dea_t[-1] else "空方"
    else: ms = "—"

    rsi_v = rsi_d["RSI"][-1] if rsi_d["RSI"][-1] else 50
    rs = "超买 ⚠️" if rsi_v>80 else "超卖 💡" if rsi_v<20 else "偏强" if rsi_v>60 else "偏弱" if rsi_v<40 else "中性"

    k_last = kdj["K"][-1] if kdj["K"][-1] else 50
    d_last = kdj["D"][-1] if kdj["D"][-1] else 50
    ks = "超买" if k_last>d_last and k_last>80 else "超卖" if k_last<d_last and k_last<20 else \
         "金叉" if k_last>d_last else "死叉" if k_last<d_last else "中性"

    # ===== 多维度支撑/压力 =====
    pivot = calc_pivot_levels(highs, lows, closes)
    fib = calc_fib_levels(max(highs[-30:]), min(lows[-30:]), last)

    # 综合支撑 = 最近低点 + 布林下轨 + 枢轴S1 + Fib 0.618
    boll_lower = boll["LOWER"][-1] if boll["LOWER"][-1] else last*0.95
    boll_upper = boll["UPPER"][-1] if boll["UPPER"][-1] else last*1.05
    recent_low = min(lows[-20:]) if len(lows) >= 20 else min(lows)
    recent_high = max(highs[-20:]) if len(highs) >= 20 else max(highs)

    support_s1 = pivot["s1"]
    support_bb = boll_lower
    support_fib = fib["fib_618"]
    # 取最接近当前价格的支撑
    supports = sorted([s for s in [support_s1, support_bb, support_fib, recent_low*0.99] if s > 0],
                      key=lambda x: abs(x - last))
    support = round(supports[0], 2) if supports else round(last*0.95, 2)

    res_s1 = pivot["r1"]
    res_bb = boll_upper
    res_fib = fib["fib_382"]
    ress = sorted([r for r in [res_s1, res_bb, res_fib, recent_high*1.01] if r > 0],
                  key=lambda x: abs(x - last))
    resistance = round(ress[0], 2) if ress else round(last*1.05, 2)

    # 斐波那契入场区间
    buy_low = round(fib["fib_618"], 2) if fib["fib_618"] < last else round(support*1.01, 2)
    buy_high = round(min(last, fib["fib_382"]), 2)

    # 目标位 - 确保与入场价有足够差距，避免R/R为0
    target_long = round(resistance * 0.99, 2)
    target_short = round(support * 0.98, 2)
    # 如果目标与当前价太近(小于0.5%)，调整为至少1%
    if abs(target_long - last) / last < 0.005:
        target_long = round(last * 1.01, 2)
    if abs(target_short - last) / last < 0.005:
        target_short = round(last * 0.99, 2)

    stop_long = round(support * 0.97, 2)
    stop_short = round(resistance * 1.03, 2)
    # 止损也不能与入场价太近
    if abs(last - stop_long) / last < 0.005:
        stop_long = round(last * 0.97, 2)
    if abs(stop_short - last) / last < 0.005:
        stop_short = round(last * 1.03, 2)

    # ===== 信号强度 =====
    signal_score = calc_signal_strength(ms, rsi_v, rs, ks, trend, last, ma20, ma60, boll, closes)

    # ===== 波动率 (用于杠杆建议) =====
    recent_returns = [abs(closes[i]-closes[i-1])/closes[i-1] for i in range(1, min(21, len(closes)))]
    avg_volatility = sum(recent_returns) / len(recent_returns) * 100 if recent_returns else 1
    suggest_leverage = 1
    if is_crypto:
        if avg_volatility < 0.5: suggest_leverage = 5
        elif avg_volatility < 1.0: suggest_leverage = 3
        elif avg_volatility < 2.0: suggest_leverage = 2
        else: suggest_leverage = 1

    # ===== 合约建议 =====
    contract = None
    if is_crypto:
        # 风险回报比
        if signal_score >= 60 and "上升" in trend:
            risk = abs(last - stop_long)
            reward = abs(target_long - last)
            rr = round(reward / risk, 2) if risk > 0 else 1
            contract = {
                "direction": "做多 🟢",
                "entry_precise": round(last * 0.998, 2),   # 略低于现价，等回调做多
                "entry_range": f"{round(buy_low,2)} ~ {last}",
                "target": target_long,
                "target2": round(resistance * 1.02, 2),     # 第二目标
                "stop_loss": stop_long,
                "leverage": suggest_leverage,
                "risk_reward": rr,
                "signal_strength": signal_score,
                "reason": (f"趋势多头|均线多头排列|MACD{ms.replace(chr(65039),'').replace(chr(128154),'')}|"
                          f"RSI({rsi_v}){'未超买' if rsi_v<70 else '偏强'}|"
                          f"建议杠杆{suggest_leverage}x|盈亏比{rr}:1"),
            }
        elif signal_score <= 40 and "下降" in trend:
            risk = abs(stop_short - last)
            reward = abs(last - target_short)
            rr = round(reward / risk, 2) if risk > 0 else 1
            contract = {
                "direction": "做空 🔴",
                "entry_precise": round(last * 1.003, 2),    # 略高于现价，等反弹做空
                "entry_range": f"{last} ~ {round(resistance*0.99,2)}",
                "target": target_short,                      # 低于支撑
                "target2": round(support * 0.95, 2),
                "stop_loss": stop_short,                     # 高于阻力
                "leverage": suggest_leverage,
                "risk_reward": rr,
                "signal_strength": signal_score,
                "reason": (f"趋势空头|均线空头排列|MACD{ms.replace(chr(65039),'').replace(chr(128155),'')}|"
                          f"RSI({rsi_v}){'未超卖' if rsi_v>30 else '偏弱'}|"
                          f"建议杠杆{suggest_leverage}x|盈亏比{rr}:1"),
            }
        elif signal_score > 55:
            contract = {
                "direction": "偏多 ⬆️",
                "entry_precise": round(last*0.997, 2),
                "entry_range": f"{round(buy_low,2)} ~ {last}",
                "target": target_long,
                "target2": round(resistance*1.02, 2),
                "stop_loss": stop_long,
                "leverage": max(1, suggest_leverage-1),
                "risk_reward": round(abs(target_long-last)/abs(last-stop_long), 2),
                "signal_strength": signal_score,
                "reason": f"信号偏多(评分{signal_score})|轻仓试探|严格止损",
            }
        elif signal_score < 45:
            contract = {
                "direction": "偏空 ⬇️",
                "entry_precise": round(last*1.005, 2),
                "entry_range": f"{round(last*1.001,2)} ~ {round(resistance*0.99,2)}",
                "target": target_short,
                "target2": round(support*0.96, 2),
                "stop_loss": stop_short,
                "leverage": max(1, suggest_leverage-1),
                "risk_reward": round(abs(last-target_short)/abs(stop_short-last), 2),
                "signal_strength": signal_score,
                "reason": f"信号偏空(评分{signal_score})|轻仓试探|严格止损",
            }
        else:
            contract = {
                "direction": "观望 ⏸️",
                "entry_precise": "--", "entry_range": "--",
                "target": "--", "target2": "--", "stop_loss": "--",
                "leverage": 0, "risk_reward": 0, "signal_strength": signal_score,
                "reason": f"多空平衡(评分{signal_score})|等待MACD/RSI给出明确方向|建议空仓观望",
            }

    # 合并数据
    result = []
    for i in range(len(df)):
        rec = {**df[i]}
        for k, vals in ma.items(): rec[k] = vals[i] if i<len(vals) else None
        for k, vals in macd.items(): rec[k] = vals[i] if i<len(vals) else None
        for k, vals in rsi_d.items(): rec[k] = vals[i] if i<len(vals) else None
        for k, vals in boll.items(): rec[k] = vals[i] if i<len(vals) else None
        for k, vals in kdj.items(): rec[k] = vals[i] if i<len(vals) else None
        result.append(rec)

    return {"data": result, "analysis": {
        "trend": trend, "macd_signal": ms, "rsi_value": round(rsi_v, 1),
        "rsi_signal": rs, "kdj_signal": ks,
        "last_close": last, "ma20": ma20, "ma60": ma60,
        "support": support, "resistance": resistance,
        "buy_zone": f"{buy_low} ~ {buy_high}",
        "target": target_long, "stop_loss": stop_long,
        "signal_score": signal_score,
        "pivot": pivot,
        "fib": fib,
        "contract": contract,
    }}


# ==================== API 路由 ====================

@app.route("/")
def index():
    tunnel_url = get_tunnel_url()
    return render_template("index.html", tunnel_url=tunnel_url)


# --- A股 ---

@app.route("/api/stock/<symbol>")
def api_stock(symbol):
    symbol = symbol.upper().strip()
    days = request.args.get("days", 120, type=int)
    refresh = request.args.get("refresh", "0") == "1"
    cache_key = f"stock_kline:{symbol}:{days}"

    cached = get_cached_or_fetch(kline_cache, cache_key,
                                  lambda: _fetch_stock_data(symbol, days),
                                  mem_ttl=30, db_ttl=120, force_refresh=refresh)
    if cached:
        return jsonify(cached)

    base = MOCK_PRICES_STOCK.get(symbol, 30)
    mock = gen_candles(base, min(days, 120), 1440)
    r = analyze(mock, is_crypto=False)
    if isinstance(r, dict) and "data" in r: r["demo"] = True
    cache_result(kline_cache, cache_key, r, mem_ttl=30, db_ttl=120)
    return jsonify(r)


def _merge_realtime_kline(df, symbol, is_crypto=False):
    """将实时价格合并到K线数据末尾，使分析基于最新价格"""
    try:
        if not df or len(df) == 0:
            return df
        last_candle = df[-1]
        # 自动检测日期格式：看最后一条K线的日期格式
        last_date_str = last_candle.get("date", "")
        now = datetime.now()
        if " " in last_date_str and ":" in last_date_str:
            # 带时间的格式 (如 2026-05-22 17:00)
            now_str = now.strftime("%Y-%m-%d")
            current_period = now_str  # 只匹配日期部分
        else:
            # 仅日期格式 (如 2026-05-22)
            now_str = now.strftime("%Y-%m-%d")
            current_period = now_str

        if is_crypto:
            okx_sym = symbol.replace("USDT", "-USDT") if "USDT" in symbol else symbol
            rt = fetch_okx_ticker(okx_sym)
            if rt and "price" in rt:
                if current_period in last_date_str:
                    last_candle["close"] = rt["price"]
                    last_candle["high"] = max(last_candle.get("high", rt["price"]), rt["price"])
                    last_candle["low"] = min(last_candle.get("low", rt["price"]), rt["price"])
                    last_candle["volume"] = rt.get("volume", last_candle.get("volume", 0))
                else:
                    df.append(dict(last_candle))  # 复制上一根的结构
                    df[-1]["date"] = now_str
                    df[-1]["open"] = last_candle["close"]
                    df[-1]["close"] = rt["price"]
                    df[-1]["high"] = rt.get("high", rt["price"])
                    df[-1]["low"] = rt.get("low", rt["price"])
                    df[-1]["volume"] = rt.get("volume", 0)
        else:
            rt_data = fetch_gt_realtime([symbol])
            if rt_data and symbol in rt_data:
                r = rt_data[symbol]
                if current_period in last_date_str:
                    last_candle["close"] = r["price"]
                    last_candle["high"] = max(last_candle.get("high", r["price"]), r["price"])
                    last_candle["low"] = min(last_candle.get("low", r["price"]), r["price"])
                    last_candle["volume"] = r.get("volume", last_candle.get("volume", 0))
                else:
                    df.append({k: v for k, v in last_candle.items()})
                    df[-1]["date"] = now_str
                    df[-1]["open"] = last_candle["close"]
                    df[-1]["close"] = r["price"]
                    df[-1]["high"] = r.get("high", r["price"])
                    df[-1]["low"] = r.get("low", r["price"])
                    df[-1]["volume"] = r.get("volume", 0)
    except Exception as e:
        pass  # 静默失败，继续用原始数据
    return df


def _fetch_stock_data(symbol, days):
    """获取A股数据的内部函数（含实时价格合并）"""
    end, start = datetime.now(), datetime.now() - timedelta(days=days)
    try:
        df = fetch_akshare_history(symbol, start.strftime("%Y%m%d"), end.strftime("%Y%m%d"))
        if df and len(df) > 0:
            if len(df) > 120:
                df = df[-120:]
            df = _merge_realtime_kline(df, symbol, is_crypto=False)
            return analyze(df, is_crypto=False)
    except Exception:
        pass
    return None


@app.route("/api/stock/<symbol>/realtime")
def api_stock_realtime(symbol):
    symbol = symbol.upper().strip()
    cache_key = f"stock_rt:{symbol}"
    cached = realtime_cache.get(cache_key)
    if cached:
        return jsonify(cached)

    try:
        d = fetch_akshare_realtime(symbol)
        if d:
            realtime_cache.set(cache_key, d)
            return jsonify(d)
    except Exception:
        pass
    try:
        data = fetch_gt_realtime([symbol])
        if data and symbol in data:
            realtime_cache.set(cache_key, data[symbol])
            return jsonify(data[symbol])
    except Exception:
        pass
    base = MOCK_PRICES_STOCK.get(symbol, 30)
    name = STOCK_NAMES.get(symbol, f"股票{symbol}")
    d = gen_mock_realtime(name, symbol, base)
    d["demo"] = True
    realtime_cache.set(cache_key, d)
    return jsonify(d)


# --- 加密货币 (OKX) ---

@app.route("/api/crypto/<symbol>")
def api_crypto(symbol):
    symbol = symbol.upper().strip()
    tf = request.args.get("timeframe", "1h")
    if tf not in OKX_BARS: tf = "1h"
    limit = OKX_LIMITS.get(tf, 120)
    cache_key = f"crypto_kline:{symbol}:{tf}"

    # 多级缓存
    def _fetch():
        okx_sym = symbol.replace("USDT", "-USDT")
        if "-" not in okx_sym: okx_sym = okx_sym + "-USDT"
        try:
            df = fetch_okx_candles(okx_sym, bar=OKX_BARS[tf], limit=limit)
            if df and len(df) > 0:
                df = _merge_realtime_kline(df, symbol, is_crypto=True)
                return analyze(df, is_crypto=True)
        except Exception:
            pass
        # 兜底模拟
        sym_name = symbol.replace("USDT", "").replace("-", "")
        base = CRYPTO_PRICES.get(sym_name, 50000)
        minutes = BAR_MINUTES.get(tf, 60)
        mock = gen_candles(base, limit, minutes, vol=0.03)
        r = analyze(mock, is_crypto=True)
        if isinstance(r, dict) and "data" in r: r["demo"] = True
        return r

    refresh = request.args.get("refresh", "0") == "1"
    result = get_cached_or_fetch(kline_cache, cache_key, _fetch, mem_ttl=30, db_ttl=120, force_refresh=refresh)
    return jsonify(result)


@app.route("/api/crypto/<symbol>/realtime")
def api_crypto_realtime(symbol):
    symbol = symbol.upper().strip()
    cache_key = f"crypto_rt:{symbol}"
    cached = realtime_cache.get(cache_key)
    if cached:
        return jsonify(cached)

    okx_sym = symbol.replace("USDT", "-USDT")
    if "-" not in okx_sym: okx_sym = okx_sym + "-USDT"
    try:
        d = fetch_okx_ticker(okx_sym)
        if d:
            realtime_cache.set(cache_key, d)
            return jsonify(d)
    except Exception:
        pass
    sym_name = symbol.replace("USDT", "").replace("-", "")
    base = CRYPTO_PRICES.get(sym_name, 50000)
    d = gen_mock_realtime(symbol, symbol, base)
    d["demo"] = True
    realtime_cache.set(cache_key, d)
    return jsonify(d)


# --- 优选汇总 ---

@app.route("/api/curated/<market>")
def api_curated(market):
    """获取优选标的行情汇总"""
    cache_key = f"curated:{market}"
    cached = curated_cache.get(cache_key)
    if cached:
        return jsonify(cached)

    if market == "stocks":
        codes = [c for c, _ in CURATED_STOCKS]
        real_data = fetch_gt_realtime(codes)
        result = []
        for code, name in CURATED_STOCKS:
            if real_data and code in real_data:
                d = real_data[code]
                d["demo"] = False
                result.append(d)
            else:
                d = gen_mock_realtime(name, code, MOCK_PRICES_STOCK.get(code, 30))
                d["demo"] = True
                result.append(d)
        curated_cache.set(cache_key, result)
        return jsonify(result)
    elif market == "crypto":
        result = []
        for code, name in CURATED_CRYPTO:
            sym = code.replace("USDT", "")
            d = gen_mock_realtime(name, code, CRYPTO_PRICES.get(sym, 50000))
            d["demo"] = True
            result.append(d)
        curated_cache.set(cache_key, result)
        return jsonify(result)
    return jsonify([])


# --- 搜索 ---

@app.route("/api/search")
def api_search():
    keyword = request.args.get("q", "").strip().upper()
    market = request.args.get("market", "stock")
    if not keyword: return jsonify([])
    results = []
    if market in ("stock", "all"):
        for code, name in CURATED_STOCKS:
            if keyword in code or keyword in name:
                results.append({"code": code, "name": name, "type": "stock", "price": 0})
        # 尝试用腾讯接口搜索
        try:
            import urllib.request, json
            url = f"https://smartbox.gtimg.cn/s3/?v={keyword}&t=all&c=1"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
            import re
            matches = re.findall(r'"(.*?)"', raw)
            for m in matches[1:11]:
                parts = m.split("|")
                if len(parts) >= 3 and parts[2]:
                    code = parts[2]
                    name = parts[3] if len(parts) > 3 else code
                    if not any(x["code"] == code for x in results):
                        results.append({"code": code, "name": name, "type": "stock", "price": 0})
        except Exception:
            pass
    if market in ("crypto", "all"):
        for code, name in CURATED_CRYPTO:
            if keyword in code or keyword in name.upper()[:4]:
                results.append({"code": code, "name": name, "type": "crypto", "price": 0})
    return jsonify(results[:10])


# --- 热门/推荐列表 ---

@app.route("/api/tunnel-url")
def api_tunnel_url():
    return jsonify({"url": get_tunnel_url()})


@app.route("/api/hot")
def api_hot():
    market = request.args.get("market", "stock")
    if market == "stock":
        return jsonify([{"code": c, "name": n} for c, n in CURATED_STOCKS[:12]])
    return jsonify([{"code": c, "name": n} for c, n in CURATED_CRYPTO[:12]])


if __name__ == "__main__":
    try:
        import socket
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
    except Exception:
        local_ip = "192.168.x.x"

    print("=" * 60)
    print("  🔥 SmartTrader Web v2.0 已启动")
    print("  📡 数据源: OKX(币) / 腾讯财经(A股)")
    print("  ⏱️  周期: 5m / 15m / 1h / 1d | 刷新: 10-15秒")
    print("  💾 缓存: 内存 + SQLite持久化(10分钟)")
    print("=" * 60)
    print(f"  📱 本机访问:    http://127.0.0.1:5000")
    print(f"  🌐 局域网访问:  http://{local_ip}:5000")
    print(f"  📲 外网访问:    https://smarttrader.serveousercontent.com")
    print(f"  🔑 提示: 双击 start.bat 一键启动+外网隧道")
    print("=" * 60)
    app.run(debug=False, host="0.0.0.0", port=5000)

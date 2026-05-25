# SmartTrader Web v2 📊

实时股票/加密货币数据可视化看板 + 智能合约分析系统。

基于 **Flask + ECharts + SQLite** 构建，支持 A 股和币圈实时行情、多周期 K 线、技术指标分析、操作区间建议和加密货币合约做单建议。

---

## ✨ 功能特点

### 📈 行情看板
- 🔍 **智能搜索** — 股票代码/名称、币种搜索
- 📈 **K 线图** — MA5/10/20、布林带，支持缩放/平移
- 📊 **技术指标** — MACD、RSI、KDJ 三大指标
- 💹 **实时行情** — 价格、涨跌幅、量价详情
- ⏱️ **多时间周期** — **5分钟/15分钟/1小时/日线**（加密货币）
- 🏆 **优选 20 只** — 精选 A 股 + 币圈汇总

### 🎯 智能分析
- **操作区间建议** — 多维支撑/压力位（枢轴点+布林带+斐波那契）
- **加密货币合约建议** — 做多/做空方向、精确入场价、双目标位、止损位
- **杠杆建议** — 根据波动率自动推荐（1x~5x）
- **盈亏比(R/R)** — 实时计算风险回报比
- **信号强度评分** — 0-100 综合多指标评分

### 🔄 数据更新
- **A 股**: 每 15 秒自动刷新
- **加密货币**: 每 10 秒自动刷新
- **最后更新时间**: 页面底部实时显示

### 💾 数据持久化
- **内存缓存**: 高频访问 2 分钟
- **SQLite 磁盘缓存**: 数据持久化 10 分钟
- 重启服务器后缓存数据仍然可用

---

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 启动服务

```bash
python app.py
```

### 3. 访问方式

| 方式 | 地址 | 说明 |
|------|------|------|
| 💻 **本机** | http://127.0.0.1:5000 | 本机直接访问 |
| 📶 **局域网** | http://192.168.10.107:5000 | 同一 WiFi 下手机访问 |
| 🌐 **外网** | https://smarttrader.serveousercontent.com | **固定域名，手机开流量也能打开** |

> ✅ **固定域名** `smarttrader.serveousercontent.com` 已注册到 serveo 账号，**重启不变**。

---

## 📡 数据源

| 类型 | 数据源 | 协议 |
|------|--------|------|
| 🟢 **A 股实时行情** | **腾讯财经** (`qt.gtimg.cn`) | HTTP ✅ |
| 🟢 **A 股日 K 线** | **腾讯财经** (`web.ifzq.gtimg.cn`) | HTTPS ✅ |
| 🔵 **加密货币实时** | **OKX (欧易)** (通过代理 7897) | HTTPS ✅ |
| 🔵 **加密货币 K 线** | **OKX (欧易)** (5m/15m/1h/1d) | HTTPS ✅ |

---

## 📁 项目结构

```
smart-trader-web/
├── app.py                 # Flask 后端（含 SQLite 缓存）
├── requirements.txt       # Python 依赖
├── cache.db               # SQLite 持久化缓存（自动生成）
├── start.bat              # 一键启动脚本
├── setup_tunnel.bat       # 外网隧道配置脚本（serveo.net 固定域名）
├── start_tunnel.bat       # SSH 隧道备用脚本（localhost.run）
├── templates/
│   └── index.html         # 主页面（含外网地址）
├── static/
│   ├── css/
│   │   └── style.css      # 样式（含手机端适配）
│   └── js/
│       └── app.js         # 前端交互（含自动刷新）
└── README.md
```

---

## 🌐 部署到云端（推荐，24小时在线）

将 SmartTrader 部署到 Render.com 免费服务器，无需本机开机、无需隧道。

### 一键部署步骤

**1. 上传代码到 GitHub**

```bash
# 在项目目录执行
git init
git add .
git commit -m "SmartTrader v2"
# 在 GitHub 新建仓库后
git remote add origin https://github.com/你的用户名/smarttrader-web.git
git push -u origin main
```

**2. 在 Render.com 部署**

1. 打开 https://dashboard.render.com  → 用 GitHub 登录
2. 点击 **New +** → **Web Service**
3. 连接你的 GitHub 仓库
4. 选择 `smarttrader-web` 仓库
5. Render 会自动识别 `render.yaml` 配置
6. 点击 **Create Web Service**
7. 等待 2-3 分钟部署完成

**3. 访问地址**

部署成功后，你的地址为：`https://smarttrader.onrender.com`

> ⚠️ 免费实例 15 分钟无访问会自动休眠，再次访问时会自动唤醒（等待 10-15 秒）

### 本地运行配置

```python
# app.py 顶部 - 代理自动检测
# 部署到云端时自动禁用，本地运行自动检测 7897 端口
```

### 本地隧道（备用方案）

如果不想部署云端，也可以用 SSH 隧道：

双击 **`start.bat`** → 自动启动服务 + 隧道，页面底部会显示外网地址。

---

## ⚠️ 免责声明

> 以上所有分析仅供参考，**不构成投资建议**。投资有风险，入市需谨慎。加密货币合约交易风险极高，请根据自身风险承受能力谨慎决策。

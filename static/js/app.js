// ==================== SmartTrader v2 - 前端应用 ====================

// ---- 状态 ----
let currentMarket = 'stock';
let currentSymbol = '000001';
let currentSymbolName = '平安银行';
let currentTimeframe = '1h';
let currentDays = 30;
let chartData = null;
let realtimeTimer = null;
let lastUpdateTimer = null;
let selectedCurated = 'stocks';

// ---- DOM ----
const $ = id => document.getElementById(id);
const searchInput = $('searchInput');
const tickerBar = $('tickerBar');
const chartTitle = $('chartTitle');
const chartSubtitle = $('chartSubtitle');
const timeDisplay = $('timeDisplay');
const priceValue = $('priceValue');
const priceChange = $('priceChange');
const priceHigh = $('priceHigh');
const priceLow = $('priceLow');
const priceOpen = $('priceOpen');
const priceVolume = $('priceVolume');
const suggestions = $('suggestions');
const curatedGrid = $('curatedGrid');

// ECharts
let klineChart, macdChart, rsiChart, kdjChart;

// ---- 时钟 ----
function updateClock() {
    timeDisplay.textContent = new Date().toLocaleString('zh-CN', {
        hour: '2-digit', minute: '2-digit', second: '2-digit',
        year: 'numeric', month: '2-digit', day: '2-digit'
    });
}
setInterval(updateClock, 1000);
updateClock();

// ---- 工具 ----
function fmt(n, d = 2) {
    if (n == null || n === '--') return '--';
    if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2) + '亿';
    if (Math.abs(n) >= 1e4) return (n / 1e4).toFixed(2) + '万';
    return Number(n).toFixed(d);
}

function fmtVol(n) {
    if (!n || n === '--') return '--';
    if (n >= 1e8) return (n / 1e8).toFixed(2) + '亿';
    if (n >= 1e4) return (n / 1e4).toFixed(2) + '万';
    return Number(n).toFixed(0);
}

// ---- 导航切换 ----
document.querySelectorAll('.nav-tab').forEach(tab => {
    tab.addEventListener('click', async () => {
        document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        currentMarket = tab.dataset.market;

        // 显示/隐藏 时间周期按钮 (仅加密货币显示5m/15m/1h)
        document.getElementById('timeframeGroup').style.display =
            currentMarket === 'crypto' ? 'flex' : 'none';

        if (currentMarket === 'stock') {
            currentSymbol = '000001';
            currentSymbolName = '平安银行';
            searchInput.placeholder = '搜索股票名称/代码...';
        } else {
            currentSymbol = 'BTCUSDT';
            currentSymbolName = 'Bitcoin';
            searchInput.placeholder = '搜索币种 (如 BTC, ETH)...';
        }
        searchInput.value = '';
        await loadAll();
    });
});

// ---- 时间周期切换 ----
document.addEventListener('click', e => {
    const btn = e.target.closest('.tf-btn');
    if (!btn) return;
    document.querySelectorAll('.tf-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentTimeframe = btn.dataset.tf;
    loadData();
});

document.addEventListener('click', e => {
    const btn = e.target.closest('.chart-btn');
    if (!btn) return;
    document.querySelectorAll('.chart-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentDays = parseInt(btn.dataset.days);
    loadData();
});

// ---- 优选汇总切换 ----
document.addEventListener('click', e => {
    const tab = e.target.closest('.curated-tab');
    if (!tab) return;
    document.querySelectorAll('.curated-tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    selectedCurated = tab.dataset.curated;
    loadCurated();
});

// ---- 搜索 ----
let searchTimer = null;
searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    const q = searchInput.value.trim();
    if (q.length < 1) { suggestions.classList.remove('show'); return; }
    searchTimer = setTimeout(() => doSearch(q), 300);
});

searchInput.addEventListener('keydown', e => {
    if (e.key === 'Enter') {
        const q = searchInput.value.trim();
        if (q) selectSymbol(q);
    }
});

document.getElementById('searchBtn').addEventListener('click', () => {
    const q = searchInput.value.trim();
    if (q) selectSymbol(q);
});

document.addEventListener('click', e => {
    if (!e.target.closest('.search-section')) suggestions.classList.remove('show');
});

async function doSearch(q) {
    try {
        const r = await fetch(`/api/search?q=${encodeURIComponent(q)}&market=${currentMarket}`);
        const items = await r.json();
        if (!items || items.length === 0) { suggestions.classList.remove('show'); return; }
        suggestions.innerHTML = items.map(item => `
            <div class="suggestion-item" data-code="${item.code}" data-name="${item.name || item.code}">
                <div><span class="suggestion-code">${item.code}</span>
                <span class="suggestion-name">${item.name || ''}</span></div>
                <span class="suggestion-type">${item.type === 'stock' ? 'A股' : '币圈'}</span>
            </div>
        `).join('');
        suggestions.classList.add('show');
        suggestions.querySelectorAll('.suggestion-item').forEach(el => {
            el.addEventListener('click', () => selectSymbol(el.dataset.code, el.dataset.name));
        });
    } catch (e) { console.error('搜索失败', e); }
}

function selectSymbol(code, name) {
    currentSymbol = code;
    if (name) currentSymbolName = name;
    searchInput.value = code;
    suggestions.classList.remove('show');
    loadAll();
}

// ---- 加载所有数据（并发请求 + 延迟加载非关键内容）----
async function loadAll() {
    // 并发请求 K线 和 实时行情
    await Promise.all([loadData(), loadRealtime()]);
    // 延迟加载优选汇总（不阻塞主内容展示）
    setTimeout(() => loadCurated(), 300);
}

// 防抖 resize
let resizeTimer = null;
window.addEventListener('resize', () => {
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
        [klineChart, macdChart, rsiChart, kdjChart].forEach(c => c?.resize());
    }, 200);
});

// ---- 加载K线 ----
async function loadData() {
    let url;
    if (currentMarket === 'stock') {
        url = `/api/stock/${currentSymbol}?days=${currentDays}`;
    } else {
        url = `/api/crypto/${currentSymbol}?timeframe=${currentTimeframe}`;
    }

    try {
        const resp = await fetch(url);
        const result = await resp.json();
        if (result.error) {
            chartTitle.textContent = `${currentSymbol} - ${result.error}`;
            return;
        }
        chartData = result;

        const demoTag = result.demo ? ' 🎲' : '';
        const tfLabels = { '5m': '5分钟', '15m': '15分钟', '1h': '1小时', '1d': '日线' };
        const tfLabel = currentMarket === 'crypto' ? ` (${tfLabels[currentTimeframe] || '1h'})` : ' (日线)';
        chartTitle.textContent = `${currentSymbol}${demoTag}`;
        chartSubtitle.textContent = currentSymbolName ? `${currentSymbolName}${tfLabel}` : tfLabel;

        renderKline(result);
        renderMacd(result);
        renderRsi(result);
        renderKdj(result);
        updateSignals(result.analysis);
        updateTradeSuggestion(result.analysis);
    } catch (e) { console.error('加载K线失败', e); }
}

// ---- 加载实时行情 ----
async function loadRealtime() {
    let url;
    if (currentMarket === 'stock') {
        url = `/api/stock/${currentSymbol}/realtime`;
    } else {
        url = `/api/crypto/${currentSymbol}/realtime`;
    }
    try {
        const resp = await fetch(url);
        const data = await resp.json();
        if (data.error) return;

        const ch = data.change || 0;
        const cp = data.change_pct || 0;
        const isUp = ch >= 0;
        const demo = data.demo ? ' 🎲' : '';

        priceValue.textContent = `${fmt(data.price)}${demo}`;
        priceValue.style.color = isUp ? 'var(--color-up)' : 'var(--color-down)';
        priceChange.textContent = `${isUp ? '+' : ''}${ch.toFixed(2)} (${isUp ? '+' : ''}${cp.toFixed(2)}%)`;
        priceChange.className = `price-change ${isUp ? 'up' : 'down'}`;
        priceHigh.textContent = fmt(data.high);
        priceLow.textContent = fmt(data.low);
        priceOpen.textContent = fmt(data.open);
        priceVolume.textContent = fmtVol(data.volume);
        document.getElementById('priceLabel').textContent =
            data.name ? `${data.name}` : '当前价格';
    } catch (e) { /* ignore */ }
}

// ---- 加载优选汇总 ----
async function loadCurated() {
    curatedGrid.innerHTML = '<div class="curated-loading">加载中...</div>';
    try {
        const resp = await fetch(`/api/curated/${selectedCurated}`);
        const items = await resp.json();
        if (!items || items.length === 0) {
            curatedGrid.innerHTML = '<div class="curated-loading">暂无数据</div>';
            return;
        }
        curatedGrid.innerHTML = items.map(item => {
            const ch = item.change_pct || 0;
            const isUp = ch >= 0;
            return `
                <div class="curated-item" data-code="${item.code}" data-name="${item.name || item.code}">
                    <div class="curated-item-left">
                        <span class="curated-name">${item.name || item.code}</span>
                        <span class="curated-code">${item.code}</span>
                    </div>
                    <div class="curated-item-right">
                        <div class="curated-price" style="color:${isUp ? 'var(--color-up)' : 'var(--color-down)'}">
                            ${fmt(item.price)}
                        </div>
                        <span class="curated-change ${isUp ? 'up' : 'down'}">
                            ${isUp ? '+' : ''}${ch.toFixed(2)}%
                        </span>
                    </div>
                </div>
            `;
        }).join('');

        curatedGrid.querySelectorAll('.curated-item').forEach(el => {
            el.addEventListener('click', () => {
                const code = el.dataset.code;
                const name = el.dataset.name;
                selectSymbol(code, name);
            });
        });
    } catch (e) {
        curatedGrid.innerHTML = '<div class="curated-loading">加载失败</div>';
    }
}

// ---- 更新信号 ----
function updateSignals(a) {
    if (!a) return;
    setSignal('signalTrend', a.trend, a.trend?.includes('上升') ? 'bullish' : a.trend?.includes('下降') ? 'bearish' : '');
    setSignal('signalMacd', a.macd_signal, a.macd_signal?.includes('金叉') ? 'bullish' : a.macd_signal?.includes('死叉') ? 'bearish' : '');
    setSignal('signalRsi', a.rsi_value ? `RSI: ${a.rsi_value} (${a.rsi_signal})` : '--',
        a.rsi_value > 80 ? 'bearish' : a.rsi_value < 20 ? 'bullish' : '');
    setSignal('signalKdj', a.kdj_signal || '--', '');
    setSignal('signalMa20', fmt(a.ma20), a.last_close > a.ma20 ? 'bullish' : 'bearish');
}

function setSignal(id, text, cls) {
    const el = document.getElementById(id);
    if (el) { el.textContent = text || '--'; el.className = `signal-value ${cls || ''}`; }
}

// ---- 更新操作区间 ----
function updateTradeSuggestion(a) {
    if (!a) return;
    document.getElementById('tradeSupport').textContent = a.support ? fmt(a.support) : '--';
    document.getElementById('tradeResistance').textContent = a.resistance ? fmt(a.resistance) : '--';
    document.getElementById('tradeBuyZone').textContent = a.buy_zone || '--';
    document.getElementById('tradeTarget').textContent = a.target ? fmt(a.target) : '--';
    document.getElementById('tradeStopLoss').textContent = a.stop_loss ? fmt(a.stop_loss) : '--';

    // 合约建议
    const contractCard = document.getElementById('contractCard');
    if (a.contract && currentMarket === 'crypto') {
        contractCard.style.display = 'block';
        const c = a.contract;
        document.getElementById('contractDirection').textContent = c.direction || '--';
        document.getElementById('contractEntryPrecise').textContent = c.entry_precise ? fmt(c.entry_precise) : '--';
        document.getElementById('contractEntryRange').textContent = c.entry_range || '--';
        document.getElementById('contractTarget').textContent = c.target ? fmt(c.target) : '--';
        document.getElementById('contractTarget2').textContent = c.target2 ? fmt(c.target2) : '--';
        document.getElementById('contractStopLoss').textContent = c.stop_loss ? fmt(c.stop_loss) : '--';
        document.getElementById('contractReason').textContent = c.reason || '--';
        document.getElementById('contractLeverage').textContent = c.leverage ? `${c.leverage}x` : '--';
        document.getElementById('contractRR').textContent = c.risk_reward ? `R/R ${c.risk_reward}:1` : '--';
        document.getElementById('contractScore').textContent = c.signal_strength ? `信号 ${c.signal_strength}/100` : '--';
    } else {
        contractCard.style.display = 'none';
    }
}

// ==================== ECharts ====================

function initChart(el) {
    if (!el) return null;
    const c = echarts.init(el);
    window.addEventListener('resize', () => c.resize());
    return c;
}

function getDates(data) { return data.map(d => d.date); }

// ---- K线 ----
function renderKline(result) {
    if (!klineChart) klineChart = initChart($('klineChart'));
    const raw = result.data || [];
    if (!raw.length) return;

    const dates = getDates(raw);
    const ohlc = raw.map(d => [d.open, d.close, d.low, d.high]);
    const volumes = raw.map(d => d.volume || 0);
    const ma5 = raw.map(d => d.MA5);
    const ma10 = raw.map(d => d.MA10);
    const ma20 = raw.map(d => d.MA20);
    const upper = raw.map(d => d.UPPER);
    const mid = raw.map(d => d.MID);
    const lower = raw.map(d => d.LOWER);

    const option = {
        backgroundColor: 'transparent',
        animation: false,
        tooltip: {
            trigger: 'axis', axisPointer: { type: 'cross' },
            backgroundColor: 'rgba(17,24,39,0.95)', borderColor: '#2a3142',
            textStyle: { color: '#e5e7eb', fontSize: 11 },
            formatter: params => {
                const p = params[0]; if (!p) return '';
                const d = raw[p.dataIndex]; if (!d) return '';
                let h = `<div style="font-size:12px;font-weight:600;margin-bottom:4px">${d.date}</div>`;
                h += `开:${fmt(d.open)} 收:<b>${fmt(d.close)}</b> 高:${fmt(d.high)} 低:${fmt(d.low)}`;
                h += `<br/>量:${fmtVol(d.volume)}${d.MA5 ? ` MA5:${d.MA5}` : ''}${d.MA10 ? ` MA10:${d.MA10}` : ''}`;
                return h;
            }
        },
        axisPointer: { link: [{ xAxisIndex: [0, 1] }] },
        grid: [
            { left: '4%', right: '6%', top: '4%', height: '60%' },
            { left: '4%', right: '6%', top: '74%', height: '20%' }
        ],
        xAxis: [
            { type: 'category', data: dates, axisLine: { lineStyle: { color: '#2a3142' } },
              axisLabel: { color: '#6b7280', fontSize: 9, interval: Math.ceil(dates.length / 20) },
              splitLine: { show: true, lineStyle: { color: '#1f2937', type: 'dashed' } },
              axisTick: { show: false } },
            { type: 'category', gridIndex: 1, data: dates, axisLine: { lineStyle: { color: '#2a3142' } },
              axisLabel: { show: false }, splitLine: { show: false }, axisTick: { show: false } }
        ],
        yAxis: [
            { scale: true, axisLine: { lineStyle: { color: '#2a3142' } },
              axisLabel: { color: '#6b7280', fontSize: 9 }, splitLine: { show: true, lineStyle: { color: '#1f2937', type: 'dashed' } },
              position: 'right' },
            { scale: true, gridIndex: 1, axisLine: { lineStyle: { color: '#2a3142' } },
              axisLabel: { color: '#6b7280', fontSize: 9 }, splitLine: { show: false }, position: 'right' }
        ],
        dataZoom: [
            { type: 'inside', xAxisIndex: [0, 1], start: 75, end: 100 },
            { type: 'slider', xAxisIndex: [0, 1], start: 75, end: 100,
              height: 14, borderColor: '#2a3142', backgroundColor: '#111827',
              fillerColor: 'rgba(59,130,246,0.12)', handleStyle: { color: '#3b82f6', size: 6 },
              textStyle: { color: '#6b7280', fontSize: 9 },
              labelFormatter: (v) => '', showDataShadow: false, }
        ],
        series: [
            { name: 'K线', type: 'candlestick', data: ohlc,
              itemStyle: { color: '#22c55e', color0: '#ef4444', borderColor: '#22c55e', borderColor0: '#ef4444' } },
            { name: 'MA5', type: 'line', data: ma5, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#f59e0b' } },
            { name: 'MA10', type: 'line', data: ma10, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#8b5cf6' } },
            { name: 'MA20', type: 'line', data: ma20, smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#3b82f6' } },
            { name: '布林上', type: 'line', data: upper, smooth: true, symbol: 'none',
              lineStyle: { width: 1, color: '#6b7280', type: 'dashed', opacity: 0.5 } },
            { name: '布林下', type: 'line', data: lower, smooth: true, symbol: 'none',
              lineStyle: { width: 1, color: '#6b7280', type: 'dashed', opacity: 0.5 } },
            { name: '成交量', type: 'bar', xAxisIndex: 1, yAxisIndex: 1,
              data: volumes.map((v, i) => ({
                  value: v,
                  itemStyle: { color: raw[i].close >= raw[i].open ? '#22c55e' : '#ef4444', opacity: 0.6 }
              })) }
        ]
    };
    klineChart.setOption(option, true);
    setTimeout(() => klineChart?.resize(), 100);
}

// ---- MACD ----
function renderMacd(result) {
    if (!macdChart) macdChart = initChart($('macdChart'));
    const d = result.data || [];
    if (!d.length) return;
    const dates = getDates(d);
    const option = {
        backgroundColor: 'transparent', animation: false,
        tooltip: { trigger: 'axis', backgroundColor: 'rgba(17,24,39,0.95)', borderColor: '#2a3142', textStyle: { color: '#e5e7eb', fontSize: 10 } },
        grid: { left: '6%', right: '6%', top: '8%', bottom: '10%' },
        xAxis: { type: 'category', data: dates, axisLabel: { show: false }, splitLine: { show: false }, axisTick: { show: false }, axisLine: { lineStyle: { color: '#2a3142' } } },
        yAxis: { scale: true, axisLine: { lineStyle: { color: '#2a3142' } }, axisLabel: { color: '#6b7280', fontSize: 8 }, splitLine: { show: true, lineStyle: { color: '#1f2937', type: 'dashed' } }, position: 'right' },
        series: [
            { name: 'MACD', type: 'bar', data: d.map(v => ({ value: v.MACD, itemStyle: { color: v.MACD >= 0 ? '#22c55e' : '#ef4444', opacity: 0.7 } })) },
            { name: 'DIF', type: 'line', data: d.map(v => v.DIF), smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#3b82f6' } },
            { name: 'DEA', type: 'line', data: d.map(v => v.DEA), smooth: true, symbol: 'none', lineStyle: { width: 1, color: '#f59e0b' } }
        ]
    };
    macdChart.setOption(option, true);
}

// ---- RSI ----
function renderRsi(result) {
    if (!rsiChart) rsiChart = initChart($('rsiChart'));
    const d = result.data || [];
    if (!d.length) return;
    const dates = getDates(d);
    const rsiVals = d.map(v => v.RSI);
    const option = {
        backgroundColor: 'transparent', animation: false,
        tooltip: { trigger: 'axis', backgroundColor: 'rgba(17,24,39,0.95)', borderColor: '#2a3142', textStyle: { color: '#e5e7eb', fontSize: 10 } },
        grid: { left: '6%', right: '6%', top: '8%', bottom: '10%' },
        xAxis: { type: 'category', data: dates, axisLabel: { show: false }, splitLine: { show: false }, axisTick: { show: false }, axisLine: { lineStyle: { color: '#2a3142' } } },
        yAxis: { min: 0, max: 100, axisLine: { lineStyle: { color: '#2a3142' } }, axisLabel: { color: '#6b7280', fontSize: 8 }, splitLine: { show: true, lineStyle: { color: '#1f2937', type: 'dashed' } }, position: 'right' },
        series: [{
            name: 'RSI(14)', type: 'line', data: rsiVals, smooth: false, symbol: 'none',
            lineStyle: { width: 1, color: '#8b5cf6' },
            markLine: { silent: true, symbol: 'none',
                data: [
                    { yAxis: 80, lineStyle: { color: '#ef4444', type: 'dashed', opacity: 0.4 }, label: { formatter: '80', color: '#ef4444', fontSize: 8 } },
                    { yAxis: 20, lineStyle: { color: '#22c55e', type: 'dashed', opacity: 0.4 }, label: { formatter: '20', color: '#22c55e', fontSize: 8 } },
                ] }
        }]
    };
    rsiChart.setOption(option, true);
}

// ---- KDJ ----
function renderKdj(result) {
    if (!kdjChart) kdjChart = initChart($('kdjChart'));
    const d = result.data || [];
    if (!d.length) return;
    const dates = getDates(d);
    const option = {
        backgroundColor: 'transparent', animation: false,
        tooltip: { trigger: 'axis', backgroundColor: 'rgba(17,24,39,0.95)', borderColor: '#2a3142', textStyle: { color: '#e5e7eb', fontSize: 10 } },
        grid: { left: '6%', right: '6%', top: '8%', bottom: '10%' },
        xAxis: { type: 'category', data: dates, axisLabel: { show: false }, splitLine: { show: false }, axisTick: { show: false }, axisLine: { lineStyle: { color: '#2a3142' } } },
        yAxis: { min: 0, max: 100, axisLine: { lineStyle: { color: '#2a3142' } }, axisLabel: { color: '#6b7280', fontSize: 8 }, splitLine: { show: true, lineStyle: { color: '#1f2937', type: 'dashed' } }, position: 'right' },
        series: [
            { name: 'K', type: 'line', data: d.map(v => v.K), smooth: false, symbol: 'none', lineStyle: { width: 1, color: '#3b82f6' } },
            { name: 'D', type: 'line', data: d.map(v => v.D), smooth: false, symbol: 'none', lineStyle: { width: 1, color: '#f59e0b' } },
            { name: 'J', type: 'line', data: d.map(v => v.J), smooth: false, symbol: 'none', lineStyle: { width: 0.8, color: '#8b5cf6', type: 'dashed' } }
        ]
    };
    kdjChart.setOption(option, true);
}

// ---- 最后更新时间显示 ----
function updateLastUpdateTime() {
    const el = document.getElementById('lastUpdateTime');
    if (el) {
        const now = new Date();
        el.textContent = now.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
        el.style.opacity = '1';
    }
}

// ---- 定时刷新 ----
function startRefresh() {
    if (realtimeTimer) clearInterval(realtimeTimer);
    // 加密货币每10秒刷新, A股每15秒刷新
    const interval = currentMarket === 'crypto' ? 10000 : 15000;
    realtimeTimer = setInterval(() => {
        loadRealtime();
        loadCurated();
        updateLastUpdateTime();
    }, interval);
}

// 市场切换时调整刷新频率
const origTabClick = document.querySelector('.nav-tab')?.click;
document.querySelectorAll('.nav-tab').forEach(tab => {
    const oldHandler = tab._listeners?.[0];
    tab.addEventListener('click', () => {
        // 切换市场后重设定时器
        if (realtimeTimer) clearInterval(realtimeTimer);
        startRefresh();
    });
});

// ---- 初始化 ----
async function init() {
    document.getElementById('timeframeGroup').style.display = 'none';
    await loadAll();
    updateLastUpdateTime();
    startRefresh();
}

init();

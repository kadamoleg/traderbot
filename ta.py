"""Индикаторы без внешних библиотек: EMA, RSI (Wilder), ATR, Donchian, Bollinger."""


def closed(series):
    """Убрать последнюю, ещё не закрытую свечу."""
    return series[:-1] if len(series) > 1 else list(series)


def closes(series):
    return [row["close"] for row in series]


def highs(series):
    return [row["high"] for row in series]


def lows(series):
    return [row["low"] for row in series]


def volumes(series):
    return [row["volume"] for row in series]


def sma(values, period):
    if len(values) < period:
        return None
    window = values[-period:]
    return sum(window) / period


def ema(values, period):
    if len(values) < period:
        return None
    multiplier = 2.0 / (period + 1.0)
    value = sum(values[:period]) / period
    for item in values[period:]:
        value = (item - value) * multiplier + value
    return value


def ema_series(values, period):
    if len(values) < period:
        return []
    multiplier = 2.0 / (period + 1.0)
    value = sum(values[:period]) / period
    out = [value]
    for item in values[period:]:
        value = (item - value) * multiplier + value
        out.append(value)
    return out


def rsi(values, period=14):
    if len(values) < period + 1:
        return None
    gains = 0.0
    losses = 0.0
    for index in range(1, period + 1):
        delta = values[index] - values[index - 1]
        gains += max(delta, 0.0)
        losses += max(-delta, 0.0)
    avg_gain = gains / period
    avg_loss = losses / period
    for index in range(period + 1, len(values)):
        delta = values[index] - values[index - 1]
        avg_gain = (avg_gain * (period - 1) + max(delta, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-delta, 0.0)) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def atr(series, period=14):
    if len(series) < period + 1:
        return None
    ranges = []
    for index in range(1, len(series)):
        high = series[index]["high"]
        low = series[index]["low"]
        prev_close = series[index - 1]["close"]
        ranges.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
    value = sum(ranges[:period]) / period
    for item in ranges[period:]:
        value = (value * (period - 1) + item) / period
    return value


def donchian(series, period=20):
    """Максимум и минимум за период, не включая последний бар."""
    if len(series) < period + 1:
        return None, None
    window = series[-(period + 1):-1]
    return max(row["high"] for row in window), min(row["low"] for row in window)


def bollinger(values, period=20, mult=2.0):
    if len(values) < period:
        return None, None, None
    window = values[-period:]
    middle = sum(window) / period
    variance = sum((item - middle) ** 2 for item in window) / period
    deviation = variance ** 0.5
    return middle - mult * deviation, middle, middle + mult * deviation


def volume_z(series, period=20):
    values = volumes(series)
    if len(values) < period + 1:
        return None
    window = values[-period - 1:-1]
    mean = sum(window) / period
    variance = sum((item - mean) ** 2 for item in window) / period
    deviation = variance ** 0.5
    if deviation == 0:
        return None
    return (values[-1] - mean) / deviation


def slope_pct(values, period=10):
    """Наклон в процентах за период, по простой регрессии."""
    if len(values) < period + 1:
        return None
    window = values[-period:]
    first = window[0]
    if first == 0:
        return None
    return (window[-1] - first) / first * 100.0


def swing_low(series, period=10):
    if len(series) < period:
        return None
    return min(row["low"] for row in series[-period:])


def swing_high(series, period=10):
    if len(series) < period:
        return None
    return max(row["high"] for row in series[-period:])


def pct_change(values, back=1):
    if len(values) <= back:
        return None
    older = values[-1 - back]
    if older == 0:
        return None
    return (values[-1] - older) / older * 100.0

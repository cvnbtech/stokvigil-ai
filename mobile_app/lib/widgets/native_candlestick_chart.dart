import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../config/theme.dart';

/// Pure Flutter CustomPainter Candlestick & Indicator Renderer.
/// Eliminates WebView HTML/JS boot latency for instant 0ms chart display,
/// supporting pan, pinch-zoom, and touch crosshair OHLC scrubbing.
class NativeCandlestickChart extends StatefulWidget {
  final List<dynamic> candles;
  final Map<String, dynamic>? camarilla;
  final bool showCamarilla;
  final bool showVwap;
  final bool showChandelier;
  final bool showVolume;
  final ValueChanged<Map<String, dynamic>?>? onCrosshairChanged;

  const NativeCandlestickChart({
    super.key,
    required this.candles,
    this.camarilla,
    this.showCamarilla = true,
    this.showVwap = true,
    this.showChandelier = true,
    this.showVolume = true,
    this.onCrosshairChanged,
  });

  @override
  State<NativeCandlestickChart> createState() => _NativeCandlestickChartState();
}

class _NativeCandlestickChartState extends State<NativeCandlestickChart> {
  int _visibleCount = 60;
  int _endOffset = 0; // bars from the right edge
  int? _crosshairIndex;
  int _scaleBaseCount = 60;

  void _updateCrosshair(Offset localPos, double chartWidth) {
    final total = widget.candles.length;
    if (total == 0) return;
    final count = math.min(total, _visibleCount);
    final startIdx = math.max(0, total - count - _endOffset);
    final endIdx = math.min(total, startIdx + count);
    final span = math.max(1, endIdx - startIdx);
    final usableW = math.max(1.0, chartWidth - 56.0);
    final rel = ((localPos.dx / usableW) * span).floor().clamp(0, span - 1).toInt();
    final absIdx = startIdx + rel;
    if (absIdx >= 0 && absIdx < total) {
      setState(() => _crosshairIndex = absIdx);
      final raw = widget.candles[absIdx];
      if (raw is Map && widget.onCrosshairChanged != null) {
        widget.onCrosshairChanged!(Map<String, dynamic>.from(raw));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        return GestureDetector(
          behavior: HitTestBehavior.opaque,
          onScaleStart: (_) => _scaleBaseCount = _visibleCount,
          onScaleUpdate: (details) {
            if (details.pointerCount >= 2 || (details.scale - 1.0).abs() > 0.04) {
              final next = (_scaleBaseCount / details.scale).round().clamp(16, math.max(20, widget.candles.length)).toInt();
              setState(() => _visibleCount = next);
            } else if (details.focalPointDelta.dx.abs() > 0.5) {
              final step = details.focalPointDelta.dx > 0 ? 1 : -1;
              final maxOff = math.max(0, widget.candles.length - math.min(widget.candles.length, _visibleCount));
              setState(() {
                _endOffset = (_endOffset + step).clamp(0, maxOff).toInt();
              });
            }
          },
          onLongPressStart: (d) => _updateCrosshair(d.localPosition, constraints.maxWidth),
          onLongPressMoveUpdate: (d) => _updateCrosshair(d.localPosition, constraints.maxWidth),
          onLongPressEnd: (_) {
            setState(() => _crosshairIndex = null);
            widget.onCrosshairChanged?.call(null);
          },
          onTapDown: (d) => _updateCrosshair(d.localPosition, constraints.maxWidth),
          child: Container(
            color: const Color(0xFF080B16),
            child: CustomPaint(
              size: Size(constraints.maxWidth, constraints.maxHeight),
              painter: _CandlePainter(
                candles: widget.candles,
                camarilla: widget.camarilla,
                visibleCount: _visibleCount,
                endOffset: _endOffset,
                crosshairIndex: _crosshairIndex,
                showCamarilla: widget.showCamarilla,
                showVwap: widget.showVwap,
                showChandelier: widget.showChandelier,
                showVolume: widget.showVolume,
              ),
            ),
          ),
        );
      },
    );
  }
}

class _CandlePainter extends CustomPainter {
  final List<dynamic> candles;
  final Map<String, dynamic>? camarilla;
  final int visibleCount;
  final int endOffset;
  final int? crosshairIndex;
  final bool showCamarilla;
  final bool showVwap;
  final bool showChandelier;
  final bool showVolume;

  _CandlePainter({
    required this.candles,
    required this.camarilla,
    required this.visibleCount,
    required this.endOffset,
    required this.crosshairIndex,
    required this.showCamarilla,
    required this.showVwap,
    required this.showChandelier,
    required this.showVolume,
  });

  double _num(dynamic v, [double fallback = 0.0]) => (v is num) ? v.toDouble() : fallback;

  @override
  void paint(Canvas canvas, Size size) {
    if (candles.isEmpty || size.width <= 0 || size.height <= 0) return;

    const axisWidth = 56.0;
    const padTop = 12.0;
    const padBottom = 16.0;
    final chartW = math.max(10.0, size.width - axisWidth);
    final chartH = math.max(20.0, size.height - padTop - padBottom);
    final volH = showVolume ? chartH * 0.18 : 0.0;
    final priceH = chartH - volH;

    final total = candles.length;
    final count = math.min(total, visibleCount);
    final startIdx = math.max(0, total - count - endOffset);
    final endIdx = math.min(total, startIdx + count);
    final slice = candles.sublist(startIdx, endIdx);
    if (slice.isEmpty) return;

    double minP = double.infinity;
    double maxP = -double.infinity;
    double maxVol = 1.0;

    for (final c in slice) {
      if (c is! Map) continue;
      final hi = _num(c['high']);
      final lo = _num(c['low']);
      final vw = c['vwap'] != null ? _num(c['vwap']) : null;
      final ch = c['chandelier_sl'] != null ? _num(c['chandelier_sl']) : null;
      if (hi > maxP) maxP = hi;
      if (lo > 0 && lo < minP) minP = lo;
      if (showVwap && vw != null && vw > 0) {
        maxP = math.max(maxP, vw);
        minP = math.min(minP, vw);
      }
      if (showChandelier && ch != null && ch > 0) {
        maxP = math.max(maxP, ch);
        minP = math.min(minP, ch);
      }
      maxVol = math.max(maxVol, _num(c['volume'], 0.0));
    }

    if (!minP.isFinite || !maxP.isFinite || maxP <= minP) {
      minP = 99.0;
      maxP = 101.0;
    }
    final padRange = (maxP - minP) * 0.08;
    minP -= padRange;
    maxP += padRange;
    final pRange = math.max(0.01, maxP - minP);

    double yForPrice(double p) => padTop + priceH - ((p - minP) / pRange) * priceH;

    // 1. Subtle horizontal grid & Y-axis labels
    final gridPaint = Paint()..color = Colors.white.withOpacity(0.06)..strokeWidth = 0.8;
    for (int g = 0; g <= 4; g++) {
      final frac = g / 4.0;
      final y = padTop + frac * priceH;
      canvas.drawLine(Offset(0, y), Offset(chartW, y), gridPaint);
      final labelPx = maxP - frac * pRange;
      final tp = TextPainter(
        text: TextSpan(
          text: labelPx.toStringAsFixed(1),
          style: const TextStyle(color: AppTheme.textMuted, fontSize: 9.5, fontWeight: FontWeight.w700),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, Offset(chartW + 4, y - tp.height / 2));
    }

    // 2. Camarilla Horizontal Pivots (H4, H3, L3, L4)
    if (showCamarilla && camarilla != null) {
      final levels = <String, Color>{
        'h5': const Color(0xFFA855F7),
        'h4': const Color(0xFFEC4899),
        'h3': const Color(0xFF10B981),
        'l3': const Color(0xFF06B6D4),
        'l4': const Color(0xFFF43F5E),
      };
      for (final entry in levels.entries) {
        final raw = camarilla![entry.key];
        if (raw is num && raw > 0) {
          final px = raw.toDouble();
          if (px >= minP && px <= maxP) {
            final y = yForPrice(px);
            final lp = Paint()..color = entry.value.withOpacity(0.55)..strokeWidth = 1.0;
            for (double x = 0; x < chartW; x += 8) {
              canvas.drawLine(Offset(x, y), Offset(math.min(x + 4, chartW), y), lp);
            }
          }
        }
      }
    }

    final slotW = chartW / slice.length;
    final bodyW = math.max(2.0, slotW * 0.62);

    // 3. Candlesticks & Volume Histogram
    final vwapPath = Path();
    bool hasVwap = false;
    final slPath = Path();
    bool hasSl = false;

    for (int i = 0; i < slice.length; i++) {
      final c = slice[i];
      if (c is! Map) continue;
      final o = _num(c['open']);
      final h = _num(c['high']);
      final l = _num(c['low']);
      final cl = _num(c['close']);
      final isUp = cl >= o;
      final col = isUp ? AppTheme.primaryEmerald : AppTheme.dangerRose;

      final cx = (i + 0.5) * slotW;
      final wickPaint = Paint()..color = col..strokeWidth = 1.2;
      canvas.drawLine(Offset(cx, yForPrice(h)), Offset(cx, yForPrice(l)), wickPaint);

      final yTop = yForPrice(math.max(o, cl));
      final yBot = yForPrice(math.min(o, cl));
      final bodyRect = Rect.fromLTWH(
        cx - bodyW / 2,
        yTop,
        bodyW,
        math.max(1.5, yBot - yTop),
      );
      canvas.drawRect(bodyRect, Paint()..color = col);

      if (showVolume) {
        final v = _num(c['volume'], 0.0);
        final vh = (v / maxVol) * (volH - 4.0);
        final volRect = Rect.fromLTWH(
          cx - bodyW / 2,
          padTop + chartH - vh,
          bodyW,
          math.max(1.0, vh),
        );
        canvas.drawRect(volRect, Paint()..color = col.withOpacity(0.26));
      }

      if (showVwap && c['vwap'] is num && (c['vwap'] as num) > 0) {
        final vy = yForPrice((c['vwap'] as num).toDouble());
        if (!hasVwap) {
          vwapPath.moveTo(cx, vy);
          hasVwap = true;
        } else {
          vwapPath.lineTo(cx, vy);
        }
      }

      if (showChandelier && c['chandelier_sl'] is num && (c['chandelier_sl'] as num) > 0) {
        final sy = yForPrice((c['chandelier_sl'] as num).toDouble());
        if (!hasSl) {
          slPath.moveTo(cx, sy);
          hasSl = true;
        } else {
          slPath.lineTo(cx, sy);
        }
      }
    }

    if (showVwap && hasVwap) {
      canvas.drawPath(
        vwapPath,
        Paint()
          ..color = AppTheme.cyan
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.7,
      );
    }

    if (showChandelier && hasSl) {
      canvas.drawPath(
        slPath,
        Paint()
          ..color = const Color(0xFFF59E0B)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.4,
      );
    }

    // 4. Current LTP Pill on Right Axis
    final last = slice.last;
    if (last is Map) {
      final ltp = _num(last['close']);
      if (ltp > 0) {
        final y = yForPrice(ltp).clamp(padTop + 8, padTop + priceH - 8);
        final tagRect = RRect.fromRectAndRadius(
          Rect.fromLTWH(chartW + 2, y - 9, axisWidth - 4, 18),
          const Radius.circular(4),
        );
        canvas.drawRRect(tagRect, Paint()..color = AppTheme.cyan);
        final tp = TextPainter(
          text: TextSpan(
            text: ltp.toStringAsFixed(1),
            style: const TextStyle(color: Colors.black, fontSize: 9.5, fontWeight: FontWeight.w900),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        tp.paint(canvas, Offset(chartW + 6, y - tp.height / 2));
      }
    }

    // 5. Crosshair Vertical & Horizontal Line
    if (crosshairIndex != null && crosshairIndex! >= startIdx && crosshairIndex! < endIdx) {
      final localIdx = crosshairIndex! - startIdx;
      final cx = (localIdx + 0.5) * slotW;
      final crossC = slice[localIdx];
      if (crossC is Map) {
        final cy = yForPrice(_num(crossC['close']));
        final cp = Paint()..color = Colors.white.withOpacity(0.45)..strokeWidth = 1.0;
        canvas.drawLine(Offset(cx, padTop), Offset(cx, padTop + chartH), cp);
        canvas.drawLine(Offset(0, cy), Offset(chartW, cy), cp);
      }
    }
  }

  @override
  bool shouldRepaint(covariant _CandlePainter oldDelegate) => true;
}
